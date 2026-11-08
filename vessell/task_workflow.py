# Copyright 2026 Christopher R. Vessell. Licensed under the Apache License, Version 2.0. See LICENSE.
"""Bounded repository discovery and evidence-aware engineering task workflow."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import posixpath
import re
import signal
import subprocess
import sys
import time
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from vessell.validation import validate_record

SCHEMA_VERSION = 1
MAX_FILES = 10_000
MAX_DIRECTORIES = 10_000
MAX_DIRECTORY_ENTRIES = 100_000
MAX_TASK_BYTES = 1_048_576
MAX_SOURCE_BYTES = 1_048_576
MAX_SOURCE_TOTAL_BYTES = 32 * 1_048_576
MAX_TEST_TIMEOUT_SECONDS = 300
MAX_TEST_COMMAND_CHARS = 16_384
MAX_GRAPH_EDGES = 100_000
JS_IMPORT = re.compile(
    r"^\s*(?:import\s+(?:[^'\";\n]*?\s+from\s*)?|export\s+[^'\";\n]*?\s+from\s*)"
    r"['\"]([^'\"]+)['\"]",
    re.MULTILINE,
)
JS_MODULE_SPECIFIER = re.compile(r"^\.{1,2}/")
JS_IDENTIFIER = re.compile(r"\b[A-Za-z_$][\w$]*\b")
JS_CALL = re.compile(r"\b([A-Za-z_$][\w$]*)\s*\(")
DOC_PATH = re.compile(r"(?<![\w.-])(?:\.\.?/)?[\w./-]+\.(?:py|mjs|js|ts|tsx)\b")

SKIP_DIRECTORIES = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    ".vessell",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "__pycache__",
    "build",
    "coverage",
    "dist",
    "node_modules",
    "target",
    "venv",
}

EXTENSIONS = {
    ".c": "c",
    ".go": "go",
    ".h": "c",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".md": "documentation",
    ".py": "python",
    ".rs": "rust",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".json": "configuration",
    ".toml": "configuration",
    ".yaml": "configuration",
    ".yml": "configuration",
}

PROJECT_MARKERS = {
    "Cargo.toml",
    "CMakeLists.txt",
    "application.fam",
    "go.mod",
    "package.json",
    "pyproject.toml",
    "requirements.txt",
}
SOURCE_SUFFIXES = {".py", ".js", ".jsx", ".mjs", ".ts", ".tsx"}
TEST_PARTS = {"test", "tests", "__tests__"}
IMPORT_EXCLUDE_WORDS = {
    "as", "from", "import", "type", "export", "default", "assert", "with",
}


def _is_test_path(relative: str) -> bool:
    path = PurePosixPath(relative)
    return (
        bool(TEST_PARTS.intersection(path.parts))
        or path.name.startswith("test_")
        or ".test." in path.name
        or path.name.endswith("_test.py")
    )


def _project_boundaries(files: list[str]) -> list[dict[str, str]]:
    boundaries = []
    for filename in files:
        if Path(filename).name in PROJECT_MARKERS:
            project_root = Path(filename).parent.as_posix()
            boundaries.append({
                "path": "." if project_root == "." else project_root,
                "marker": filename,
            })
    return sorted(boundaries, key=lambda row: (row["path"].count("/"), row["path"], row["marker"]))


def _python_module_path(relative: str) -> str:
    path = PurePosixPath(relative)
    module = path.with_suffix("")
    parts = list(module.parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _resolve_python_module(module: str, module_paths: dict[str, str]) -> str | None:
    if module in module_paths:
        return module_paths[module]
    package_init = f"{module}.__init__"
    return module_paths.get(package_init)


def _python_imports(
    relative: str,
    tree: ast.Module,
    module_paths: dict[str, str],
) -> tuple[list[dict[str, Any]], dict[str, tuple[str, int, str]]]:
    module_name = _python_module_path(relative)
    module_parts = module_name.split(".") if module_name else []
    package_parts = module_parts if PurePosixPath(relative).name == "__init__.py" else module_parts[:-1]
    imports: list[dict[str, Any]] = []
    bindings: dict[str, tuple[str, int, str]] = {}
    for node in ast.walk(tree):
        names: list[tuple[str, str]] = []
        if isinstance(node, ast.Import):
            names = [(alias.name, alias.asname or alias.name.split(".")[0]) for alias in node.names]
            evidence = "import " + ", ".join(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base_parts = (
                package_parts[: max(0, len(package_parts) - (node.level - 1))]
                if node.level else []
            )
            base = ".".join([*base_parts, *([node.module] if node.module else [])])
            if node.module:
                target = _resolve_python_module(base, module_paths)
                if target:
                    names.extend((base, alias.asname or alias.name) for alias in node.names)
                elif node.level:
                    for alias in node.names:
                        candidate = f"{base}.{alias.name}" if base else alias.name
                        resolved = _resolve_python_module(candidate, module_paths)
                        if resolved:
                            names.append((candidate, alias.asname or alias.name))
                    if not names:
                        names.append((base, node.module.split(".")[-1] if node.module else ""))
                else:
                    names.append((base, node.module.split(".")[-1]))
            else:
                for alias in node.names:
                    target = f"{base}.{alias.name}" if base else alias.name
                    names.append((target, alias.asname or alias.name))
            evidence = (
                f"from {'.' * node.level}{node.module or ''} import "
                + ", ".join(alias.name for alias in node.names)
            )
        else:
            continue
        for imported_name, binding in names:
            target_path = _resolve_python_module(imported_name, module_paths)
            top_level = imported_name.split(".", 1)[0]
            dependency = target_path or (
                f"stdlib:{top_level}" if top_level in sys.stdlib_module_names
                else f"package:{top_level}"
            )
            line = int(getattr(node, "lineno", 1))
            imports.append({
                "target": dependency,
                "targetPath": target_path,
                "binding": binding,
                "line": line,
                "evidence": evidence,
                "resolved": target_path is not None or top_level in sys.stdlib_module_names,
            })
            if target_path:
                bindings[binding] = (target_path, line, evidence)
    return imports, bindings


def _resolve_javascript_module(specifier: str, source: str, files: set[str]) -> str | None:
    if not JS_MODULE_SPECIFIER.match(specifier):
        return None
    base = posixpath.normpath(
        (PurePosixPath(source).parent / specifier).as_posix()
    )
    candidates = [base]
    if not PurePosixPath(base).suffix:
        candidates.extend(
            posixpath.normpath(str(PurePosixPath(base).with_suffix(suffix)))
            for suffix in (".mjs", ".js", ".ts", ".tsx")
        )
        candidates.extend(
            posixpath.normpath(str(PurePosixPath(base) / f"index{suffix}"))
            for suffix in (".mjs", ".js", ".ts", ".tsx")
        )
    return next((candidate for candidate in candidates if candidate in files), None)


def _javascript_imports(
    relative: str,
    source: str,
    files: set[str],
) -> tuple[list[dict[str, Any]], dict[str, tuple[str, int, str]]]:
    imports = []
    bindings: dict[str, tuple[str, int, str]] = {}
    for match in JS_IMPORT.finditer(source):
        specifier = match.group(1)
        line = source.count("\n", 0, match.start()) + 1
        target_path = _resolve_javascript_module(specifier, relative, files)
        if target_path:
            target = target_path
            names = JS_IDENTIFIER.findall(source[match.start():match.end()])
            for name in names:
                if name not in IMPORT_EXCLUDE_WORDS and name != specifier:
                    bindings[name] = (target_path, line, match.group(0).strip())
        else:
            target = f"package:{specifier}" if not JS_MODULE_SPECIFIER.match(specifier) else (
                f"unresolved:{specifier}"
            )
        imports.append({
            "target": target,
            "targetPath": target_path,
            "line": line,
            "evidence": match.group(0).strip(),
            "resolved": target_path is not None or not JS_MODULE_SPECIFIER.match(specifier),
        })
    return imports, bindings


def _graph_edge(
    source: str,
    target: str,
    relationship: str,
    kind: str,
    status: str,
    location: dict[str, Any],
    evidence: str,
) -> dict[str, Any]:
    return {
        "source": source,
        "target": target,
        "relationship": relationship,
        "kind": kind,
        "status": status,
        "sourceLocation": location,
        "evidence": evidence[:500],
    }


def build_repository_graph(
    root: str | Path,
    *,
    files: list[str] | None = None,
) -> dict[str, Any]:
    repository = _repository_root(root)
    if files is None:
        files = build_repository_context(repository)["files"]
    source_files = {
        filename for filename in files if Path(filename).suffix.lower() in SOURCE_SUFFIXES
    }
    doc_files = {filename for filename in files if Path(filename).suffix.lower() == ".md"}
    module_paths = {
        _python_module_path(filename): filename
        for filename in source_files if filename.endswith(".py")
    }
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    unresolved: list[dict[str, str]] = []
    source_total_bytes = 0

    def add_node(identity: str, node_type: str, **attributes: Any) -> None:
        nodes.setdefault(identity, {"id": identity, "type": node_type, **attributes})

    for boundary in _project_boundaries(files):
        add_node(f"project:{boundary['path']}", "project", **boundary)
    for relative in sorted(source_files | doc_files):
        kind = "documentation" if relative in doc_files else (
            "test" if _is_test_path(relative) else "module"
        )
        owners = [
            row for row in _project_boundaries(files)
            if row["path"] == "."
            or relative == row["path"]
            or relative.startswith(row["path"] + "/")
        ]
        owner = max(owners, key=lambda row: len(row["path"])) if owners else None
        add_node(
            f"file:{relative}",
            kind,
            path=relative,
            projectRoot=owner["path"] if owner else "UNRESOLVED",
        )

    for relative in sorted(source_files):
        file_path = repository / relative
        if file_path.is_symlink() or not file_path.is_file():
            unresolved.append({"source": relative, "reason": "SOURCE_PATH_CHANGED"})
            continue
        file_size = file_path.stat().st_size
        if file_size > MAX_SOURCE_BYTES:
            unresolved.append({"source": relative, "reason": "SOURCE_FILE_LIMIT"})
            continue
        source_total_bytes += file_size
        if source_total_bytes > MAX_SOURCE_TOTAL_BYTES:
            unresolved.append({"source": relative, "reason": "SOURCE_TOTAL_LIMIT"})
            break
        try:
            content = file_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            unresolved.append({"source": relative, "reason": "SOURCE_NOT_UTF8"})
            continue
        try:
            if relative.endswith(".py"):
                parsed = ast.parse(content, filename=relative)
                imports, bindings = _python_imports(relative, parsed, module_paths)
                call_nodes = [
                    (node.func.id if isinstance(node.func, ast.Name) else (
                        node.func.value.id if isinstance(node.func, ast.Attribute)
                        and isinstance(node.func.value, ast.Name) else ""
                    ), int(node.lineno), ast.get_source_segment(content, node))
                    for node in ast.walk(parsed)
                    if isinstance(node, ast.Call)
                ]
            else:
                imports, bindings = _javascript_imports(relative, content, source_files)
                import_lines = {
                    content.count("\n", 0, match.start()) + 1 for match in JS_IMPORT.finditer(content)
                }
                call_nodes = [
                    (match.group(1), content.count("\n", 0, match.start()) + 1, match.group(0))
                    for match in JS_CALL.finditer(content)
                    if content.count("\n", 0, match.start()) + 1 not in import_lines
                ]
        except SyntaxError as error:
            unresolved.append({
                "source": relative,
                "reason": "SOURCE_PARSE_ERROR",
                "detail": f"line {error.lineno}: {error.msg}",
            })
            continue

        source_id = f"file:{relative}"
        imported_modules: dict[str, dict[str, Any]] = {}
        for item in imports:
            target = item["targetPath"] or item["target"]
            target_type = (
                "module" if item["targetPath"]
                else "external_dependency" if item["resolved"]
                else "unresolved_dependency"
            )
            target_id = f"file:{target}" if item["targetPath"] else f"{target_type}:{target}"
            add_node(target_id, target_type, name=target)
            edge_status = "SOURCE_CONFIRMED" if item["targetPath"] else "UNRESOLVED"
            import_edge = _graph_edge(
                source_id,
                target_id,
                "A_TO_B",
                "import" if item["resolved"] else "unresolved_import",
                edge_status,
                {"path": relative, "line": item["line"]},
                item["evidence"],
            )
            if len(edges) >= MAX_GRAPH_EDGES:
                unresolved.append({"source": relative, "reason": "GRAPH_EDGE_LIMIT"})
                break
            edges.append(import_edge)
            if item["targetPath"]:
                imported_modules[item["targetPath"]] = item

        for binding, (target_path, import_line, import_evidence) in bindings.items():
            matching_calls = [
                (line, call) for called_name, line, call in call_nodes
                if called_name == binding
                and not (line == import_line and relative.endswith((".js", ".mjs", ".ts", ".tsx")))
            ]
            for line, call in matching_calls:
                if len(edges) >= MAX_GRAPH_EDGES:
                    unresolved.append({"source": relative, "reason": "GRAPH_EDGE_LIMIT"})
                    break
                edges.append(_graph_edge(
                    source_id,
                    f"file:{target_path}",
                    "A_TO_B",
                    "call",
                    "SOURCE_CONFIRMED",
                    {"path": relative, "line": line},
                    f"{call}; imported at line {import_line}: {import_evidence}",
                ))

    file_set = set(files)
    for doc_path in sorted(doc_files):
        content_path = repository / doc_path
        if content_path.is_symlink() or content_path.stat().st_size > MAX_SOURCE_BYTES:
            continue
        try:
            lines = content_path.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            unresolved.append({"source": doc_path, "reason": "DOCUMENT_NOT_UTF8"})
            continue
        for number, document_line in enumerate(lines, start=1):
            for match in DOC_PATH.finditer(document_line):
                raw_path = match.group(0)
                resolved = (PurePosixPath(doc_path).parent / raw_path).as_posix()
                normalized = PurePosixPath(resolved)
                parts: list[str] = []
                for part in normalized.parts:
                    if part in {"", "."}:
                        continue
                    if part == "..":
                        if not parts:
                            parts = []
                            break
                        parts.pop()
                    else:
                        parts.append(part)
                target_path = PurePosixPath(*parts).as_posix()
                if target_path in file_set and target_path in source_files:
                    edges.append(_graph_edge(
                        f"file:{doc_path}",
                        f"file:{target_path}",
                        "A_TO_B",
                        "documentation_reference",
                        "SOURCE_CONFIRMED",
                        {"path": doc_path, "line": number},
                        document_line.strip(),
                    ))

    edge_keys = {(edge["source"], edge["target"]) for edge in edges if edge["kind"] == "import"}
    for source, target in sorted(edge_keys):
        if (target, source) in edge_keys and source != target:
            reciprocal = [
                edge for edge in edges
                if edge["kind"] == "import"
                and (edge["source"], edge["target"]) in {(source, target), (target, source)}
            ]
            edges.append({
                "source": source,
                "target": target,
                "relationship": "A_B_BIDIRECTIONAL",
                "kind": "reciprocal_imports",
                "status": "SOURCE_CONFIRMED",
                "sourceLocation": [edge["sourceLocation"] for edge in reciprocal],
                "evidence": [edge["evidence"] for edge in reciprocal],
            })

    edges.sort(key=lambda edge: (
        edge["source"],
        edge["target"],
        edge["relationship"],
        edge["kind"],
        str(edge["sourceLocation"]),
    ))
    return {
        "schemaVersion": SCHEMA_VERSION,
        "status": "STATIC_SOURCE_GRAPH",
        "nodes": sorted(nodes.values(), key=lambda node: node["id"]),
        "edges": edges[:MAX_GRAPH_EDGES],
        "projectBoundaries": _project_boundaries(files),
        "unresolved": unresolved,
        "unresolvedRelationshipTypes": {
            "B_TO_A": "Only represented when an observed source edge points in that direction.",
            "A_EQUALS_B": "Requires an explicit comparison/equivalence contract; not inferred from names or imports.",
            "A_NOT_EQUALS_B": "Requires an explicit mismatch rule and compared evidence; not inferred from different names.",
        },
        "limits": {
            "importsAndCalls": "Static syntax evidence; runtime communication and semantic contract satisfaction are not established.",
            "documentation": "Explicit path mentions only; documents are not automatically authoritative.",
        },
    }


def _repository_root(root: str | Path) -> Path:
    resolved = Path(root).expanduser().resolve(strict=True)
    if not resolved.is_dir():
        raise ValueError(f"Repository root must be a directory: {root}")
    return resolved


def _validate_repository_relative_path(value: str) -> None:
    if not value or "\x00" in value or "\\" in value:
        raise ValueError(f"Repository paths must be nonempty POSIX-relative paths: {value!r}")
    posix = PurePosixPath(value)
    windows = PureWindowsPath(value)
    if posix.is_absolute() or windows.is_absolute() or windows.drive:
        raise ValueError(f"Repository paths must be relative: {value!r}")
    if not posix.parts or any(part in {"", ".", ".."} for part in posix.parts):
        raise ValueError(f"Repository paths cannot contain traversal segments: {value!r}")


def validate_task_definition(task: Any) -> dict[str, Any]:
    validate_record(task, "task-definition.schema.json")
    if not isinstance(task, dict):
        raise TypeError("Task definition must be a JSON object.")
    if not any(task["completion"].values()):
        raise ValueError("At least one completion criterion must be requested.")
    acceptance_ids = [check["id"] for check in task.get("acceptanceChecks", [])]
    if len(acceptance_ids) != len(set(acceptance_ids)):
        raise ValueError("Acceptance check IDs must be unique.")
    for path in task["expectedOutputs"]:
        _validate_repository_relative_path(path)
    for path in task.get("evidence", []):
        _validate_repository_relative_path(path)
    return task


def load_task_definition(path: str | Path) -> dict[str, Any]:
    task_path = Path(path)
    try:
        with task_path.open("rb") as file:
            content = file.read(MAX_TASK_BYTES + 1)
        if len(content) > MAX_TASK_BYTES:
            raise ValueError(f"Task definition exceeds {MAX_TASK_BYTES} bytes.")
        task = json.loads(content.decode("utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid task JSON in {task_path}: {error}") from error
    except UnicodeDecodeError as error:
        raise ValueError(f"Task JSON must be UTF-8: {task_path}") from error
    return validate_task_definition(task)


def task_digest(task: dict[str, Any]) -> str:
    canonical = json.dumps(
        task, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def load_command_registry(
    path: str | Path,
    root: str | Path,
) -> dict[str, Any]:
    repository = _repository_root(root)
    registry_path = Path(path)
    if not registry_path.is_absolute():
        registry_path = repository / registry_path
    if registry_path.is_symlink():
        raise ValueError("Verification command registry cannot be a symlink.")
    registry_path = registry_path.resolve(strict=True)
    if not registry_path.is_relative_to(repository) or not registry_path.is_file():
        raise ValueError("Verification command registry must be a file inside the repository root.")
    try:
        content = registry_path.read_bytes()
        if len(content) > MAX_TASK_BYTES:
            raise ValueError(f"Command registry exceeds {MAX_TASK_BYTES} bytes.")
        registry = json.loads(content.decode("utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid command registry JSON: {error}") from error
    except UnicodeDecodeError as error:
        raise ValueError("Command registry must be UTF-8 JSON.") from error
    validate_record(registry, "verification-command-registry.schema.json")
    if not isinstance(registry, dict) or not isinstance(registry.get("commands"), list):
        raise TypeError("Command registry must contain a commands array.")
    ids: set[str] = set()
    for command in registry["commands"]:
        if command["id"] in ids:
            raise ValueError(f"Duplicate verification command ID: {command['id']}")
        ids.add(command["id"])
        if command["projectRoot"] != ".":
            _validate_repository_relative_path(command["projectRoot"])
        command_root = (
            repository if command["projectRoot"] == "."
            else repository / command["projectRoot"]
        )
        if command_root.is_symlink() or not command_root.is_dir():
            raise ValueError(
                f"Verification command projectRoot must be a real in-repository directory: "
                f"{command['projectRoot']}"
            )
        _run_test_command_shape(command["argv"])
        if isinstance(command["timeoutSeconds"], bool) or not (
            0 < command["timeoutSeconds"] <= MAX_TEST_TIMEOUT_SECONDS
        ):
            raise ValueError(f"Invalid timeout for command {command['id']}.")
    return registry


def _run_test_command_shape(command: list[str] | None) -> None:
    if (
        not command
        or len(command) > 64
        or any(not isinstance(argument, str) or not argument for argument in command)
        or sum(len(argument) for argument in command) > MAX_TEST_COMMAND_CHARS
    ):
        raise ValueError(
            "Test command must be a nonempty argument list of at most 64 strings "
            f"and {MAX_TEST_COMMAND_CHARS} total characters."
        )


def _default_command_registry(root: Path) -> Path | None:
    candidate = root / "vessell" / "knowledge" / "verification-commands.json"
    return candidate if candidate.is_file() else None


def build_repository_context(
    root: str | Path,
    *,
    max_files: int = MAX_FILES,
) -> dict[str, Any]:
    if isinstance(max_files, bool) or not 1 <= max_files <= MAX_FILES:
        raise ValueError(f"max_files must be between 1 and {MAX_FILES}.")
    repository = _repository_root(root)
    pending = [repository]
    files: list[str] = []
    directory_count = 0
    entry_count = 0

    while pending:
        directory = pending.pop()
        directory_count += 1
        if directory_count > MAX_DIRECTORIES:
            raise ValueError(f"Repository directory limit exceeded ({MAX_DIRECTORIES}).")
        with os.scandir(directory) as entries:
            for entry in entries:
                entry_count += 1
                if entry_count > MAX_DIRECTORY_ENTRIES:
                    raise ValueError(
                        f"Repository directory-entry limit exceeded ({MAX_DIRECTORY_ENTRIES})."
                    )
                if entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if entry.name not in SKIP_DIRECTORIES:
                        pending.append(Path(entry.path))
                elif entry.is_file(follow_symlinks=False):
                    if len(files) >= max_files:
                        raise ValueError(f"Repository file limit exceeded ({max_files}).")
                    files.append(Path(entry.path).relative_to(repository).as_posix())

    files.sort()
    language_counts: dict[str, int] = {}
    for filename in files:
        extension = Path(filename).suffix.lower()
        language = EXTENSIONS.get(extension, "other")
        language_counts[language] = language_counts.get(language, 0) + 1

    return {
        "schemaVersion": SCHEMA_VERSION,
        "framework": "VessellFramework",
        "root": ".",
        "fileCount": len(files),
        "languages": dict(sorted(language_counts.items())),
        "projectMarkers": sorted(
            filename for filename in files if Path(filename).name in PROJECT_MARKERS
        ),
        "instructionFiles": [
            filename for filename in files
            if filename.endswith(".instructions.md")
            or Path(filename).name == "copilot-instructions.md"
        ],
        "contracts": [
            filename for filename in files
            if filename.startswith(("contracts/", "vessell/contracts/", "vessell/schemas/"))
        ],
        "files": files,
    }


def build_task_plan(
    task: dict[str, Any],
    root: str | Path,
    *,
    max_files: int = MAX_FILES,
    command_registry_path: str | Path | None = None,
) -> dict[str, Any]:
    task = validate_task_definition(task)
    repository = _repository_root(root)
    context = build_repository_context(repository, max_files=max_files)
    graph = build_repository_graph(repository, files=context["files"])
    registry_path = (
        Path(command_registry_path)
        if command_registry_path is not None
        else _default_command_registry(repository)
    )
    registry: dict[str, Any] = (
        load_command_registry(registry_path, repository)
        if registry_path is not None else {"schemaVersion": 1, "commands": []}
    )
    relevant = _relevant_task_context(task, graph, context["files"])
    registry_commands = {command["id"]: command for command in registry["commands"]}
    approved_commands = []
    for check in task.get("acceptanceChecks", []):
        command = registry_commands.get(check["commandId"])
        if command is not None:
            approved_commands.append({
                "checkId": check["id"],
                "commandId": command["id"],
                "projectRoot": command["projectRoot"],
                "argv": command["argv"],
                "expectedExitCode": command.get("expectedExitCode", 0),
                "required": check["required"],
                "execution": "REQUIRES_EXPLICIT --run-acceptance",
            })
    components = task.get("components")
    constraints = task["constraints"]
    steps = [
        {
            "stage": "discover",
            "action": "Inspect the discovered project files, tests, dependencies, and existing implementations.",
        },
        {
            "stage": "model",
            "action": (
                f"Use the declared {task['relationship']} relationship."
                if components
                else (
                    f"Use the declared {task['relationship']} relationship; "
                    "component identities are NOT_SUPPLIED."
                )
            ),
        },
        {
            "stage": "build",
            "action": f"Implement the requested objective and expected outputs: {task['objective']}",
        },
        {
            "stage": "verify",
            "action": (
                "Run required project-registered acceptance checks only after explicit "
                "operator approval; a plan is not evidence that implementation or tests passed."
            ),
        },
        {
            "stage": "report",
            "action": "Report measured results and unresolved checks without inferring completion.",
        },
    ]
    return {
        "schemaVersion": SCHEMA_VERSION,
        "status": "PLANNED",
        "taskId": task["taskId"],
        "taskSha256": task_digest(task),
        "project": task["project"],
        "objective": task["objective"],
        "relationship": task["relationship"],
        "components": components if components else "NOT_SUPPLIED",
        "declaredRelationship": {
            "type": task["relationship"],
            "status": "DECLARED_UNVERIFIED",
            "evidence": [],
        },
        "inputs": task["inputs"],
        "expectedOutputs": task["expectedOutputs"],
        "evidence": task.get("evidence", []),
        "acceptanceChecks": task.get("acceptanceChecks", []),
        "constraints": constraints,
        "completionCriteria": task["completion"],
        "projectContext": relevant["projectContext"],
        "relevantFiles": relevant["files"],
        "relationships": relevant["relationships"],
        "references": relevant["references"],
        "approvedVerificationCommands": approved_commands,
        "discovery": {
            "fileCount": context["fileCount"],
            "languages": context["languages"],
            "projectMarkers": context["projectMarkers"],
            "instructionFiles": context["instructionFiles"],
            "contracts": context["contracts"],
        },
        "graphSummary": {
            "nodes": len(graph["nodes"]),
            "edges": len(graph["edges"]),
            "unresolved": len(graph["unresolved"]),
            "limits": graph["limits"],
        },
        "steps": steps,
        "copilotTaskPacket": {
            "taskId": task["taskId"],
            "objective": task["objective"],
            "project": task["project"],
            "components": components if components else "NOT_SUPPLIED",
            "inputs": task["inputs"],
            "expectedOutputs": task["expectedOutputs"],
            "evidence": task.get("evidence", []),
            "constraints": constraints,
            "declaredRelationship": {
                "type": task["relationship"],
                "status": "DECLARED_UNVERIFIED",
            },
            "projectContext": relevant["projectContext"],
            "relevantFiles": relevant["files"],
            "relationships": relevant["relationships"],
            "references": relevant["references"],
            "acceptanceCriteria": task.get("acceptanceChecks", []),
            "approvedVerificationCommands": approved_commands,
            "limitations": [
                "Repository scans provide static evidence, not runtime communication or contract satisfaction.",
                "Markdown references are not automatically authoritative.",
                "This packet is for a human/Copilot handoff; the CLI does not control Copilot.",
            ],
        },
    }


def _relevant_task_context(
    task: dict[str, Any],
    graph: dict[str, Any],
    files: list[str],
) -> dict[str, Any]:
    file_set = set(files)
    explicit = set(task["expectedOutputs"]) | set(task.get("evidence", []))
    for value in task["inputs"]:
        if value in file_set:
            explicit.add(value)
    components = task.get("components", {})
    component_paths = {
        value for value in components.values()
        if isinstance(value, str) and value in file_set
    }
    seeds = explicit | component_paths
    if not seeds:
        raise ValueError(
            "Task planning needs at least one repository path in inputs, components, "
            "expectedOutputs, or evidence to select relevant files."
        )

    project_roots = [row["path"] for row in graph["projectBoundaries"]]
    scoped_roots = [
        project_root for project_root in project_roots
        if any(seed == project_root or seed.startswith(project_root + "/") for seed in seeds)
    ]
    task_project = task["project"].strip("./")
    requested_project_exists = any(
        path == task_project or path.startswith(task_project + "/")
        for path in file_set
    )
    project_root = (
        task_project
        if requested_project_exists
        else max(scoped_roots, key=len) if scoped_roots else "UNRESOLVED"
    )
    marker_project_root = max(scoped_roots, key=len) if scoped_roots else "UNRESOLVED"

    selected: dict[str, set[str]] = {}
    for seed in seeds:
        selected.setdefault(seed, set()).add("explicit task path")

    adjacency: dict[str, list[dict[str, Any]]] = {}
    for edge in graph["edges"]:
        source = edge["source"].removeprefix("file:")
        target = edge["target"].removeprefix("file:")
        if not source.startswith(("package:", "stdlib:", "unresolved:")) and (
            source in file_set and target in file_set
        ):
            adjacency.setdefault(source, []).append(edge)
            adjacency.setdefault(target, []).append(edge)

    for seed in list(seeds):
        for edge in adjacency.get(seed, []):
            neighbor = edge["target"].removeprefix("file:")
            if neighbor == seed:
                neighbor = edge["source"].removeprefix("file:")
            if neighbor not in file_set:
                continue
            selected.setdefault(neighbor, set()).add(f"static relationship to {seed}")

    test_paths = {
        node["path"] for node in graph["nodes"] if node["type"] == "test"
    }
    relevant_tests: set[str] = set()
    for edge in graph["edges"]:
        source = edge["source"].removeprefix("file:")
        target = edge["target"].removeprefix("file:")
        if source in test_paths and target in seeds:
            relevant_tests.add(source)
            selected.setdefault(source, set()).add(f"test imports or calls {target}")
        elif target in test_paths and source in seeds:
            relevant_tests.add(target)
            selected.setdefault(target, set()).add(f"tested by {target}")

    relevant_sources = set(selected)
    relationships = [
        edge for edge in graph["edges"]
        if edge["source"].removeprefix("file:") in relevant_sources
        and edge["target"].removeprefix("file:") in relevant_sources
    ]
    references = [
        {
            "path": edge["source"].removeprefix("file:"),
            "line": edge["sourceLocation"]["line"],
            "target": edge["target"].removeprefix("file:"),
            "evidence": edge["evidence"],
            "standing": "EXPLICIT_REPOSITORY_REFERENCE; authority not inferred",
        }
        for edge in graph["edges"]
        if edge["kind"] == "documentation_reference"
        and edge["target"].removeprefix("file:") in relevant_sources
    ]
    return {
        "projectContext": {
            "requestedProject": task["project"],
            "projectRoot": project_root,
            "status": (
                "TASK_DECLARED_DIRECTORY"
                if requested_project_exists
                else "BOUNDARY_FROM_PROJECT_MARKER"
                if project_root != "UNRESOLVED"
                else "UNRESOLVED"
            ),
            "markerProjectRoot": marker_project_root,
            "marker": next(
                (row["marker"] for row in graph["projectBoundaries"]
                 if row["path"] == marker_project_root),
                None,
            ),
            "relevantTests": sorted(relevant_tests),
        },
        "files": [
            {"path": path, "reasons": sorted(reasons)}
            for path, reasons in sorted(selected.items())
        ],
        "relationships": relationships,
        "references": references,
    }


def _check_path(root: Path, relative_path: str, *, must_be_file: bool) -> dict[str, str]:
    _validate_repository_relative_path(relative_path)
    candidate = root
    for part in PurePosixPath(relative_path).parts:
        candidate = candidate / part
        if candidate.is_symlink():
            return {"path": relative_path, "status": "UNSAFE_SYMLINK"}
    resolved = candidate.resolve(strict=False)
    if not resolved.is_relative_to(root):
        return {"path": relative_path, "status": "OUTSIDE_ROOT"}
    if not candidate.exists():
        return {"path": relative_path, "status": "MISSING"}
    if must_be_file and not candidate.is_file():
        return {"path": relative_path, "status": "NOT_A_FILE"}
    return {"path": relative_path, "status": "PRESENT"}


def _run_test_command(
    command: list[str] | None,
    working_directory: Path,
    timeout_seconds: float,
) -> dict[str, Any]:
    if isinstance(timeout_seconds, bool) or not 0 < timeout_seconds <= MAX_TEST_TIMEOUT_SECONDS:
        raise ValueError(f"Test timeout must be greater than 0 and at most {MAX_TEST_TIMEOUT_SECONDS} seconds.")
    if command is None:
        return {"status": "NOT_RUN", "command": None}
    _run_test_command_shape(command)
    started = time.monotonic()
    try:
        process = subprocess.Popen(
            command,
            cwd=working_directory,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=os.name == "posix",
        )
        try:
            exit_code = process.wait(timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            if os.name == "posix":
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            else:
                process.kill()
            process.wait()
            return {
                "status": "TIMED_OUT",
                "command": command,
                "timeoutSeconds": timeout_seconds,
                "durationSeconds": round(time.monotonic() - started, 3),
                "diagnostics": "stdout and stderr were discarded",
            }
    except OSError as error:
        return {
            "status": "FAILED_TO_START",
            "command": command,
            "error": str(error),
            "durationSeconds": round(time.monotonic() - started, 3),
        }
    return {
        "status": "PASSED" if exit_code == 0 else "FAILED",
        "command": command,
        "exitCode": exit_code,
        "durationSeconds": round(time.monotonic() - started, 3),
        "diagnostics": "stdout and stderr were discarded",
    }


def verify_task(
    task: dict[str, Any],
    root: str | Path,
    *,
    test_command: list[str] | None = None,
    evidence: list[str] | None = None,
    changed_files: list[str] | None = None,
    timeout_seconds: float = 120,
    command_registry_path: str | Path | None = None,
    run_acceptance: bool = False,
) -> dict[str, Any]:
    task = validate_task_definition(task)
    repository = _repository_root(root)
    if test_command is not None and run_acceptance:
        raise ValueError("Use either --test-command or --run-acceptance, not both.")
    if run_acceptance and not task.get("acceptanceChecks"):
        raise ValueError("Task has no declared acceptance checks to run.")
    registry_path = (
        Path(command_registry_path)
        if command_registry_path is not None
        else _default_command_registry(repository)
    )
    registry: dict[str, Any] = (
        load_command_registry(registry_path, repository)
        if registry_path is not None else {"schemaVersion": 1, "commands": []}
    )
    registry_commands = {command["id"]: command for command in registry["commands"]}
    task_checks = task.get("acceptanceChecks", [])
    for check in task_checks:
        if check["commandId"] not in registry_commands:
            raise ValueError(
                f"Acceptance check {check['id']} references unregistered command "
                f"{check['commandId']}."
            )
    output_checks = [
        _check_path(repository, path, must_be_file=False)
        for path in task["expectedOutputs"]
    ]
    evidence_paths = task.get("evidence", []) + (evidence or [])
    evidence_checks = [
        _check_path(repository, path, must_be_file=True)
        for path in dict.fromkeys(evidence_paths)
    ]
    changed_file_checks = [
        _check_path(repository, path, must_be_file=True)
        for path in dict.fromkeys(changed_files or [])
    ]
    test_result = _run_test_command(test_command, repository, timeout_seconds)
    acceptance_runs = []
    for check in task_checks:
        command = registry_commands[check["commandId"]]
        if not run_acceptance:
            run = {"status": "NOT_RUN", "command": command["argv"]}
        else:
            command_root = (
                repository if command["projectRoot"] == "."
                else repository / command["projectRoot"]
            )
            run = _run_test_command(
                command["argv"],
                command_root,
                float(command["timeoutSeconds"]),
            )
        expected_exit_code = command.get("expectedExitCode", 0)
        passed = (
            run["status"] == "PASSED"
            and run.get("exitCode") == expected_exit_code
        )
        acceptance_runs.append({
            "checkId": check["id"],
            "commandId": command["id"],
            "required": check["required"],
            "projectRoot": command["projectRoot"],
            "expectedExitCode": expected_exit_code,
            "result": run,
            "status": "PASS" if passed else (
                "FAIL" if run["status"] not in {"NOT_RUN"} else "NOT_RUN"
            ),
        })
    implementation_status = (
        "PASS"
        if output_checks and all(check["status"] == "PRESENT" for check in output_checks)
        else "INCOMPLETE"
    )
    tests_status = "PASS" if test_result["status"] == "PASSED" else (
        "FAIL" if test_result["status"] in {"FAILED", "TIMED_OUT", "FAILED_TO_START"}
        else "NOT_RUN"
    )
    if task["constraints"]["requireEvidence"]:
        evidence_status = (
            "PASS"
            if evidence_checks and all(check["status"] == "PRESENT" for check in evidence_checks)
            else "INCOMPLETE"
        )
    else:
        evidence_status = (
            "PASS"
            if evidence_checks and all(check["status"] == "PRESENT" for check in evidence_checks)
            else "NOT_REQUIRED"
        )
    required_acceptance = [run for run in acceptance_runs if run["required"]]
    if not required_acceptance or not run_acceptance:
        behavior_status = "NOT_VERIFIED"
    elif any(run["status"] == "FAIL" for run in required_acceptance):
        behavior_status = "FAIL"
    elif all(run["status"] == "PASS" for run in required_acceptance):
        behavior_status = "PASS" if implementation_status == "PASS" else "INCOMPLETE"
    else:
        behavior_status = "NOT_VERIFIED"
    if task_checks and run_acceptance:
        tests_status = (
            "FAIL" if any(run["status"] == "FAIL" and run["required"] for run in acceptance_runs)
            else "PASS" if all(run["status"] == "PASS" for run in required_acceptance)
            else "NOT_RUN"
        )
    if test_result["status"] == "FAILED":
        tests_status = "FAIL"
    elif test_result["status"] == "PASSED" and tests_status not in {"FAIL"}:
        tests_status = "PASS"
    checks = {
        "implementationExists": implementation_status,
        "testsPass": tests_status,
        "behaviorDemonstrated": behavior_status,
        "evidenceAvailable": evidence_status,
    }
    required_checks = [
        name for name, required in task["completion"].items() if required
    ]
    if task["constraints"]["requireTests"] and "testsPass" not in required_checks:
        required_checks.append("testsPass")
    if task["constraints"]["requireEvidence"] and "evidenceAvailable" not in required_checks:
        required_checks.append("evidenceAvailable")
    required_statuses = [checks[name] for name in required_checks]
    status = (
        "FAIL" if "FAIL" in checks.values()
        else "PASS" if required_statuses and all(value == "PASS" for value in required_statuses)
        else "INCOMPLETE"
    )
    return {
        "schemaVersion": SCHEMA_VERSION,
        "status": status,
        "taskId": task["taskId"],
        "taskSha256": task_digest(task),
        "checks": checks,
        "expectedOutputs": output_checks,
        "evidence": evidence_checks,
        "changedFiles": changed_file_checks,
        "testRun": test_result,
        "acceptanceRuns": acceptance_runs,
        "scope": {
            "pathChecks": "Existence and symlink checks only; contents are not semantically validated.",
            "testCommand": "A generic test command establishes only its observed exit status, not feature behavior.",
            "behaviorDemonstrated": (
                "All required, project-registered acceptance commands passed and expected output paths exist; "
                "this is scoped evidence, not proof of all behavior."
            ),
        },
    }


def _read_json(path: str | Path, name: str) -> Any:
    artifact_path = Path(path)
    try:
        with artifact_path.open("rb") as file:
            content = file.read(MAX_TASK_BYTES + 1)
        if len(content) > MAX_TASK_BYTES:
            raise ValueError(f"{name.capitalize()} artifact exceeds {MAX_TASK_BYTES} bytes.")
        return json.loads(content.decode("utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid {name} JSON in {artifact_path}: {error}") from error
    except UnicodeDecodeError as error:
        raise ValueError(f"{name.capitalize()} JSON must be UTF-8: {artifact_path}") from error


def _validate_artifact(
    artifact: Any,
    task: dict[str, Any],
    name: str,
) -> dict[str, Any]:
    if not isinstance(artifact, dict) or artifact.get("schemaVersion") != SCHEMA_VERSION:
        raise ValueError(f"{name.capitalize()} artifact has an unsupported shape or schema version.")
    if artifact.get("taskId") != task["taskId"] or artifact.get("taskSha256") != task_digest(task):
        raise ValueError(f"{name.capitalize()} artifact does not match task {task['taskId']}.")
    if name == "plan":
        if artifact.get("status") != "PLANNED":
            raise ValueError("Plan artifact has an invalid status.")
    elif name == "verification":
        if artifact.get("status") not in {"PASS", "FAIL", "INCOMPLETE"}:
            raise ValueError("Verification artifact has an invalid status.")
        checks = artifact.get("checks")
        test_run = artifact.get("testRun")
        if not isinstance(checks, dict) or not isinstance(test_run, dict):
            raise ValueError("Verification artifact is missing check results.")
        expected_checks = {
            "implementationExists",
            "testsPass",
            "behaviorDemonstrated",
            "evidenceAvailable",
        }
        valid_check_statuses = {
            "PASS",
            "FAIL",
            "INCOMPLETE",
            "NOT_VERIFIED",
            "NOT_RUN",
            "NOT_REQUIRED",
        }
        if not expected_checks.issubset(checks) or any(
            not isinstance(value, str) or value not in valid_check_statuses
            for value in checks.values()
        ):
            raise ValueError("Verification artifact has invalid check results.")
        if not isinstance(artifact.get("scope"), dict):
            raise ValueError("Verification artifact is missing its scope limits.")
        changed_files = artifact.get("changedFiles", [])
        if not isinstance(changed_files, list) or any(
            not isinstance(item, dict)
            or not isinstance(item.get("path"), str)
            or item.get("status") not in {
                "PRESENT", "MISSING", "NOT_A_FILE", "UNSAFE_SYMLINK", "OUTSIDE_ROOT",
            }
            for item in changed_files
        ):
            raise ValueError("Verification artifact has invalid changed-file checks.")
        if test_run.get("status") not in {
            "NOT_RUN",
            "PASSED",
            "FAILED",
            "TIMED_OUT",
            "FAILED_TO_START",
        }:
            raise ValueError("Verification artifact has an invalid test-run status.")
        acceptance_runs = artifact.get("acceptanceRuns")
        if not isinstance(acceptance_runs, list) or any(
            not isinstance(run, dict)
            or run.get("status") not in {"PASS", "FAIL", "NOT_RUN"}
            or not isinstance(run.get("result"), dict)
            for run in acceptance_runs
        ):
            raise ValueError("Verification artifact has invalid acceptance results.")
    else:
        raise ValueError(f"Unknown task artifact kind: {name}")
    return artifact


def _load_artifact(path: str | Path, task: dict[str, Any], name: str) -> dict[str, Any]:
    return _validate_artifact(_read_json(path, name), task, name)


def render_task_report(
    task: dict[str, Any],
    *,
    plan: dict[str, Any] | None = None,
    verification: dict[str, Any] | None = None,
) -> str:
    task = validate_task_definition(task)
    if plan is not None:
        plan = _validate_artifact(plan, task, "plan")
    if verification is not None:
        verification = _validate_artifact(verification, task, "verification")
    components = task.get("components")
    component_summary = (
        f"A: {components['A']}; B: {components['B']}" if components else "NOT_SUPPLIED"
    )
    lines = [
        f"# Vessell task report: {task['taskId']}",
        "",
        f"- Project: {task['project']}",
        f"- Objective: {task['objective']}",
        f"- Task SHA-256: `{task_digest(task)}`",
        f"- Relationship: {task['relationship']}",
        f"- Components: {component_summary}",
        f"- Plan artifact status: {plan['status'] if plan is not None else 'NOT_SUPPLIED'}",
        (
            "- Recorded verification artifact status: "
            f"{verification['status'] if verification is not None else 'NOT_SUPPLIED'}"
        ),
        "",
        "## Completion checks",
        "",
    ]
    checks = verification["checks"] if verification is not None else {}
    for name in (
        "implementationExists",
        "testsPass",
        "behaviorDemonstrated",
        "evidenceAvailable",
    ):
        lines.append(f"- {name}: {checks.get(name, 'NOT_CHECKED')}")
    lines.extend(["", "## Changed files", ""])
    changed_files = verification.get("changedFiles", []) if verification is not None else []
    if changed_files:
        lines.extend(
            f"- `{item['path']}`: {item['status']} "
            "(caller-reported; change provenance not verified)"
            for item in changed_files
        )
    else:
        lines.append("- NOT_SUPPLIED")
    lines.extend(["", "## Verification runs", ""])
    if verification is None:
        lines.append("- NOT_SUPPLIED")
    else:
        test_run = verification["testRun"]
        test_detail = f"- Generic test command: {test_run['status']}"
        if "exitCode" in test_run:
            test_detail += f" (exit {test_run['exitCode']})"
        lines.append(test_detail)
        for run in verification.get("acceptanceRuns", []):
            result = run["result"]
            detail = (
                f"- Acceptance `{run['checkId']}` / `{run['commandId']}`: "
                f"{run['status']} ({result['status']}"
            )
            if "exitCode" in result:
                detail += f", exit {result['exitCode']}"
            lines.append(detail + ")")
    lines.extend(["", "## Failures and unresolved requirements", ""])
    unresolved = [
        f"- {name}: {status}"
        for name, status in checks.items()
        if status not in {"PASS", "NOT_REQUIRED"}
    ]
    failed_runs = [
        f"- Acceptance `{run['checkId']}` failed with status {run['result']['status']}."
        for run in (verification.get("acceptanceRuns", []) if verification else [])
        if run["status"] == "FAIL"
    ]
    if unresolved or failed_runs:
        lines.extend(unresolved)
        lines.extend(failed_runs)
    else:
        lines.append("- None recorded.")
    lines.extend(["", "## Limits", ""])
    if verification is None:
        lines.append("- No verification artifact was supplied; tests and behavior are not reported as passed.")
    elif verification["testRun"]["status"] == "NOT_RUN":
        lines.append("- No test command was run; test success and behavior remain unverified.")
    else:
        lines.append("- Results apply only to the recorded local paths and test invocation.")
        lines.append("- Passing command status does not independently establish test relevance or coverage.")
    lines.append("- This report renders supplied artifacts; it does not rerun or authenticate them.")
    lines.append("")
    return "\n".join(lines)


def report_task(
    task: dict[str, Any],
    *,
    plan_path: str | Path | None = None,
    verification_path: str | Path | None = None,
) -> str:
    task = validate_task_definition(task)
    plan = _load_artifact(plan_path, task, "plan") if plan_path else None
    verification = (
        _load_artifact(verification_path, task, "verification")
        if verification_path else None
    )
    return render_task_report(task, plan=plan, verification=verification)
