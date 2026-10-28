"""Offline, evidence-linked attack-path planning; never executes remediation."""

from __future__ import annotations

import argparse
import hashlib
import html
import ipaddress
import json
import os
import stat
from copy import deepcopy
from dataclasses import asdict, dataclass
from datetime import datetime
from importlib.resources import files
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from vessell.output_files import validate_output_path, write_output_text

MAX_BYTES = 1_048_576
SEVERITY_ORDER = ("critical", "high", "medium", "low", "unknown")


@dataclass(frozen=True)
class Playbook:
    actor: str
    boundary: str
    prerequisites: tuple[str, ...]
    steps: tuple[str, ...]
    impact: str
    alternatives: tuple[str, ...]
    mitigations: tuple[str, ...]
    checks: tuple[str, ...]
    rollback: str


PLAYBOOKS = {
    "ssrf": Playbook(
        "An actor able to influence a server-side request destination.",
        "Untrusted destination -> privileged server network context.",
        ("A reachable caller can influence the URL or a redirect.",
         "The request process can reach the target service.",
         "Destination validation or network egress controls permit that target."),
        ("Influence the destination at a declared intake surface.",
         "Cross the network boundary through an insufficiently constrained request.",
         "Read a sensitive response or cause a privileged request, if the service allows it."),
        "Internal-service access or metadata disclosure, conditional on reachability and response handling.",
        ("The URL may be fixed at all deployed callers.",
         "A public custom feed can be intentional without being an internal-network SSRF.",
         "A timeout bounds waiting, not destination authority."),
        ("Validate scheme, host, credentials, port and every redirect; reject non-public DNS answers.",
         "Pin a validated address while retaining the original TLS hostname; disable ambient proxies.",
         "Apply least-privilege egress and cloud metadata defenses; bound response size and time.",
         "For official-only data, separately allowlist its origin and verify provenance."),
        ("Negative: file/FTP, loopback, private, link-local, IPv4-mapped IPv6 and mixed DNS fail before connect.",
         "Boundary: rebinding cannot change the connected IP; redirects are revalidated or refused.",
         "Positive: intended public feeds and explicitly approved local-provider behavior still work."),
        "Restore the prior reviewed implementation only if containment remains; otherwise disable fetching.",
    ),
    "mitm": Playbook(
        "An on-path actor, compromised proxy or holder of a wrongly trusted certificate.",
        "Network transport -> authenticated peer and trusted response.",
        ("The actor can influence the network path, proxy, DNS or trust store.",
         "Plaintext transport or a certificate/hostname/trust failure permits impersonation.",
         "Sensitive data or executable/decision-relevant content crosses the connection."),
        ("Gain the conditional on-path position.",
         "Exploit missing peer authentication or an overbroad trust decision.",
         "Observe or alter traffic accepted by the client."),
        "Credential/content disclosure or response tampering; HTTPS alone does not prove endpoint integrity.",
        ("DNS control alone does not defeat correctly verified TLS.",
         "An explicitly managed enterprise interception CA may be intentional.",
         "Endpoint compromise is distinct from an on-path transport failure."),
        ("Require HTTPS for sensitive remote traffic and verify certificates and hostnames.",
         "Constrain trusted CAs/proxies deliberately; do not use verify=False or disable hostname checks.",
         "Retain original SNI/hostname when pinning DNS; reject credential-bearing redirects.",
         "Use scoped short-lived credentials and verify signed artifacts through an independent trust root."),
        ("Negative: isolated expired, untrusted and wrong-host certificate fixtures must fail.",
         "Positive: a valid fixture certificate succeeds with hostname verification enabled.",
         "Boundary: redirects/proxies cannot leak Authorization; offline operation remains possible."),
        "Revert trust changes through the approved configuration path; keep traffic disabled if trust is unresolved.",
    ),
    "supply-chain": Playbook(
        "An actor controlling a dependency, build step, distribution channel or publishing credential.",
        "Third-party source/build inputs -> installed or released artifact.",
        ("A compromised component or workflow enters the selected dependency/build graph.",
         "Build or runtime consumes that component with useful privileges.",
         "Integrity, provenance or review controls fail to reject the substituted content."),
        ("Introduce a substituted package, action, build input or artifact.",
         "Reach the install/build/runtime trust boundary.",
         "Use inherited privileges or alter the resulting artifact if execution is possible."),
        "Build/runtime compromise or artifact tampering, conditional on the actual graph and permissions.",
        ("A vulnerable version is not proof of malicious publication or reachable exploitation.",
         "A repository compromise is a separate capability, not evidence that it occurred.",
         "A digest from the same compromised channel is not independent authentication."),
        ("Pin reviewed versions/actions and preserve lockfiles with hashes; install with frozen locks.",
         "Verify advisories and fixed versions against primary sources and the actual installed graph.",
         "Review install scripts, registries, transitive changes and generated mirrors before promotion.",
         "Minimize workflow permissions, isolate builds and disable persisted checkout credentials.",
         "Authenticate release provenance/signatures against independently established identities."),
        ("Negative: altered artifact, lock drift and an unapproved action revision fail the release checks.",
         "Positive: clean locked installation/build and focused runtime regressions pass.",
         "Boundary: verify all lock formats, nested dependencies and generated copies; record unresolved advisories."),
        "Restore the reviewed lock/artifact in isolation; preserve incident evidence and separately approve credential rotation.",
    ),
    "file-path": Playbook(
        "An actor influencing a filesystem path or a filesystem entry traversed by a process.",
        "Untrusted path -> process filesystem permissions.",
        ("A caller controls a path or can replace a traversed filesystem entry.",
         "The process can read or overwrite a sensitive target.",
         "Containment, symlink or file-type controls fail at the access boundary."),
        ("Influence a path or link.", "Traverse or substitute a target.",
         "Read or overwrite bytes under the process permissions."),
        "File disclosure or corruption within the process's actual filesystem access.",
        ("An explicit operator-selected output is not necessarily attacker-controlled.",
         "String containment alone does not prevent symlink races."),
        ("Declare the permitted root or explicit operator path policy; reject traversal.",
         "Reject symlinks/nonregular files, use no-follow/exclusive handles where applicable.",
         "Use atomic outputs and avoid predictable temporary names; minimize filesystem permissions."),
        ("Negative: traversal, symlink and hard-link fixtures do not expose or overwrite protected targets.",
         "Positive: intended operator-selected files work.",
         "Boundary: record concurrent directory-replacement limitations rather than claiming an OS sandbox."),
        "Restore protected files from reviewed backups after containment; retain original evidence.",
    ),
    "xml": Playbook(
        "An actor supplying XML to a parser with unsafe features.",
        "Untrusted document -> parser resource and external-reference permissions.",
        ("Untrusted XML reaches the parser.",
         "The actual parser permits the relevant DTD/entity/resource behavior.",
         "Process resources or external targets are accessible."),
        ("Supply an unsafe XML construct.", "Reach a permissive parser feature.",
         "Trigger resource consumption or external reference handling if supported."),
        "Resource exhaustion or external-reference disclosure, dependent on actual parser semantics.",
        ("Standard parser defaults differ; do not infer external entity support from the API name.",
         "A benign format DOCTYPE can be required by a supported importer."),
        ("Use a hardened parser with an explicit DTD/entity policy and input-size budgets.",
         "Preserve necessary benign-format compatibility while rejecting dangerous expansions."),
        ("Negative: controlled entity/DTD fixtures fail under the chosen policy without external access.",
         "Positive: supported documents still import.",
         "Boundary: verify actual parser/version defaults and large-input limits."),
        "Restore supported-format handling without reopening unsafe parser features.",
    ),
    "token-comparison": Playbook(
        "A caller able to make repeated authentication attempts and observe useful timing.",
        "Untrusted credential -> authentication decision.",
        ("Secret-dependent comparison affects observable timing.",
         "Repeated measurements can distinguish the signal from noise/rate limiting.",
         "Token entropy and other controls permit a useful inference."),
        ("Collect repeated timing observations.", "Infer secret-dependent behavior if distinguishable.",
         "Attempt credential recovery only under the conditional measurement model."),
        "Possible authentication-secret leakage; a comparison operator alone does not prove practical recovery.",
        ("Network noise or rate limits can defeat the assumed measurement.",
         "A constant-time primitive does not make the entire endpoint constant-time."),
        ("Use the platform constant-time primitive on fixed-size secret digests.",
         "Keep error behavior consistent; apply rate limits and scoped credentials.",
         "Keep canonical and generated implementations synchronized."),
        ("Negative: invalid length/value/type credentials fail safely without exceptions.",
         "Positive: the correct credential still authenticates.",
         "Boundary: inspect the actual comparison path; timing tests alone do not prove constant time."),
        "Restore a reviewed authentication implementation without restoring secret-dependent equality.",
    ),
}


def _read(path: Path) -> bytes:
    validate_output_path(path)
    with open(path, "rb", opener=lambda name, flags: os.open(
        name, flags | os.O_NOFOLLOW | os.O_NONBLOCK
    )) as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError(f"Expected regular input file: {path}")
        payload = stream.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise ValueError(f"Input exceeds {MAX_BYTES} bytes: {path}")
    return payload


def _json(payload: bytes) -> Any:
    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    def reject_constant(value: str) -> None:
        raise ValueError(f"Non-finite JSON value: {value}")

    return json.loads(payload, object_pairs_hook=unique, parse_constant=reject_constant)


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def _lineage(evidence: dict[str, dict[str, Any]]) -> dict[str, set[str]]:
    roots: dict[str, set[str]] = {}
    pending = dict(evidence)
    for row in evidence.values():
        for parent in row["derived_from"]:
            if parent not in evidence:
                raise ValueError(f"Unknown evidence reference: {parent}")
    while pending:
        ready = [key for key, row in pending.items()
                 if all(parent in roots for parent in row["derived_from"])]
        if not ready:
            raise ValueError("Cyclic evidence lineage.")
        for key in ready:
            parents = pending.pop(key)["derived_from"]
            roots[key] = set().union(*(roots[parent] for parent in parents)) if parents else {key}
    return roots


def _network_review(context: dict[str, Any] | None) -> dict[str, Any]:
    if context is None:
        return {"state": "NOT_SUPPLIED", "reachability": "NOT_VERIFIED"}
    if "/" not in context["source_interface"]:
        raise ValueError("Source interface requires an explicit CIDR prefix.")
    if "%" in context["source_interface"] or "%" in context["destination_ip"]:
        raise ValueError("Scoped IPv6 needs deployment-specific interface review; not supported here.")
    source = ipaddress.ip_interface(context["source_interface"])
    destination = ipaddress.ip_address(context["destination_ip"])
    if source.version != destination.version:
        raise ValueError("Mixed IP families require an explicit translation model; not supported here.")
    on_prefix = destination in source.network
    flags = {
        "is_global": destination.is_global, "is_private": destination.is_private,
        "is_loopback": destination.is_loopback, "is_link_local": destination.is_link_local,
        "is_multicast": destination.is_multicast, "is_unspecified": destination.is_unspecified,
    }
    questions = [
        "Layer 1: verify medium, optics/cabling, link errors, negotiated rate and redundant paths.",
        "Layer 2: inspect VLAN membership, switch forwarding and the actual local trust boundary.",
        "Layer 3: verify routes, egress ACLs, source/destination scope and any NAT or overlay.",
        "Layer 4: verify protocol/port policy and timeouts; a listening port is not authorization.",
        "Application/security: independently verify peer identity and content provenance.",
    ]
    questions.append(
        "Same-prefix arithmetic is not same-link proof: confirm VLAN/overlay and ARP or IPv6 NDP."
        if on_prefix else
        "Off-prefix arithmetic: inspect the configured next-hop route; no gateway is inferred."
    )
    if context["transport"] == "tcp":
        questions.append("TCP reliability/handshake does not establish encryption or peer identity.")
    elif context["transport"] == "udp":
        questions.append("UDP has no built-in reliable stream; inspect application reliability and security.")
    else:
        questions.append("Transport NOT_SUPPLIED: do not infer TCP/UDP from the port number.")
    questions.append(
        "Reported TLS verification remains a supplied claim, not a certificate test result."
        if context["tls"] == "reported_verified" else
        "Peer verification NOT_VERIFIED: inspect TLS/DTLS or the actual application security mechanism."
    )
    return {
        "state": "DECLARED_CONTEXT_ONLY", "source_network": str(source.network),
        "destination_ip": str(destination), "ip_version": source.version,
        "destination_flags": flags, "destination_in_source_prefix": on_prefix,
        "next_hop": "NOT_SUPPLIED", "reachability": "NOT_VERIFIED",
        "transport": context["transport"], "destination_port": context["destination_port"],
        "medium": context["medium"], "tls_claim": context["tls"],
        "evidence_ids": context["evidence_ids"],
        "concept_ids": ["ch4-media", "ch4-switching", "ch5-cidr", "ch5-neighbors", "ch5-transport"],
        "review_questions": questions,
        "limits": [
            "Address flags use the running Python ipaddress tables; private is not identical to RFC1918.",
            "Prefix membership, TCP establishment and reported TLS do not confer reachability or authority.",
            "No route, ARP/NDP, switch, certificate or network probe was performed.",
        ],
    }


def analyze(document: Any, *, evidence_root: Path | None = None) -> dict[str, Any]:
    """Analyze supplied records, not their truth; no network or patch execution."""
    schema = json.loads(files("vessell").joinpath("schemas/security-triage.schema.json").read_text())
    errors = sorted(Draft202012Validator(schema).iter_errors(document), key=lambda e: str(e.path))
    if errors:
        raise ValueError(f"Invalid triage input at {list(errors[0].path)}: {errors[0].message}")
    document = deepcopy(document)
    evidence = {row["id"]: row for row in document["evidence"]}
    if len(evidence) != len(document["evidence"]):
        raise ValueError("Duplicate evidence IDs.")
    lineage = _lineage(evidence)
    findings = document["findings"]
    if len({row["id"] for row in findings}) != len(findings):
        raise ValueError("Duplicate finding IDs.")
    inspected = []
    for identifier, row in evidence.items():
        if row["observed_at"] != "NOT_AVAILABLE":
            try:
                observed = datetime.fromisoformat(row["observed_at"])
            except ValueError as error:
                raise ValueError(f"Invalid evidence timestamp: {identifier}") from error
            if observed.tzinfo is None:
                raise ValueError(f"Evidence timestamp needs a timezone: {identifier}")
        roots = lineage[identifier]
        binding = "NOT_INSPECTED"
        actual_hash = None
        if "path" in row:
            if evidence_root is None:
                raise ValueError("Local evidence paths require an explicit evidence root.")
            relative = Path(row["path"])
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError("Evidence paths must be relative and cannot traverse parents.")
            path = evidence_root / relative
            validate_output_path(path)
            path.resolve().relative_to(evidence_root.resolve())
            actual_hash = hashlib.sha256(_read(path)).hexdigest()
            if "sha256" in row and actual_hash != row["sha256"]:
                raise ValueError(f"Evidence digest mismatch: {identifier}")
            binding = "LOCAL_BYTES_HASHED_NOT_AUTHENTICATED"
        inspected.append({**row, "declared_roots": sorted(roots), "binding": binding,
                          "actual_sha256": actual_hash})
    results = []
    for finding in sorted(findings, key=lambda row: (SEVERITY_ORDER.index(row["severity"]), row["id"])):
        references = set(finding["evidence_ids"])
        for observation in finding["prerequisites"] + finding["controls"]:
            if observation["state"] != "unknown" and not observation["evidence_ids"]:
                raise ValueError(f"Reported observations require evidence: {finding['id']}")
            references.update(observation["evidence_ids"])
        context = finding.get("network_context")
        if context is not None:
            references.update(context["evidence_ids"])
        unknown = references - evidence.keys()
        if unknown:
            raise ValueError(f"Unknown evidence references: {', '.join(sorted(unknown))}")
        roots = set().union(*(lineage[ref] for ref in references))
        playbook = PLAYBOOKS.get(finding["category"])
        analysis = asdict(playbook) if playbook else {
            "actor": "NOT_SUPPLIED", "boundary": "NOT_SUPPLIED", "prerequisites": (),
            "steps": (), "impact": "NOT_ASSESSED",
            "alternatives": ("Unknown rule/category requires manual source review.",),
            "mitigations": ("Identify the actual sink, caller and trust boundary before proposing a patch.",),
            "checks": ("Create a bounded regression after confirming the behavior.",),
            "rollback": "NOT_SUPPLIED",
        }
        analysis = {key: list(value) if isinstance(value, tuple) else value
                    for key, value in analysis.items()}
        results.append({
            **finding,
            "assessment": "CONDITIONAL_ATTACK_PATH" if playbook else "MANUAL_TRIAGE_REQUIRED",
            "exploitability": "NOT_VERIFIED",
            "evidence_status": "SUPPLIED_RECORDS_NOT_INDEPENDENTLY_VERIFIED",
            "declared_roots": sorted(roots),
            "missing_evidence": [
                "Trace actual caller-to-sink reachability and deployed trust boundaries.",
                "Check every template prerequisite; supplied observations are not automatic matches.",
                "Independently verify control behavior, test results and advisory applicability.",
            ],
            "attack_path_template": analysis,
            "network_review": _network_review(context),
            "patch_plan": {
                "state": "PROPOSED_NOT_EXECUTED", "fixed_version": "NOT_VERIFIED",
                "steps": ["Inspect the exact source/revision and affected dependency graph.",
                          *analysis["mitigations"],
                          "Implement the smallest approved change; preserve supported behavior.",
                          *analysis["checks"],
                          "Review the diff, rollback and residual risks before promotion."],
                "acceptance": "Record actual test inputs/results; missing or failed checks remain unresolved.",
            },
            "residual_risk": "Controls and versions require verification; no finding is automatically closed.",
        })
    report: dict[str, Any] = {
        "schema_version": "1.0", "engine_version": "0.1",
        "assessment_id": document["assessment_id"], "scope": document["scope"],
        "input_sha256": hashlib.sha256(_canonical(document)).hexdigest(),
        "state": "DRAFT_REQUIRES_HUMAN_REVIEW", "release_authorized": False,
        "execution_authorized": False, "game_theory": "NOT_SUPPLIED",
        "priority_policy": "Reported severity then ID; no exploit probabilities or automatic downgrades.",
        "evidence": inspected, "findings": results,
        "coverage": {"findings": len(results), "evidence_records": len(evidence),
                     "manual_findings": sum(row["category"] == "manual" for row in findings),
                     "network_requests": 0, "patches_executed": 0},
        "inquiry": {
            "paradox": "Recheck stated safety controls against measured boundary behavior.",
            "bottleneck": "Identify the actual reachable trust boundary and missing prerequisite evidence.",
            "dual_layer": "Keep reported capabilities separate from observed behavior and inferred intent.",
            "xfactor": "Challenge DNS, proxies, mirrors, transitive dependencies and omitted deployment context.",
            "knowing_field": "Human source/preview-bound completion and affected perspectives NOT_SUPPLIED.",
            "game_theory": "NOT_SUPPLIED; no actors' utilities or motives inferred.",
        },
        "limitations": [
            "Templates are conditional planning aids, not discovered or reproduced attack chains.",
            "No network, source execution, dynamic reachability analysis, installation or patch application.",
            "No live advisory lookup, publication check, credential rotation or deployment verification.",
            "Declared lineage cannot establish independent corroboration; hashes establish bytes, not truth.",
            "Local input containment is not an OS sandbox against concurrent directory replacement.",
            "JSON and Markdown are draft previews, not released human reports.",
        ],
    }
    report["preview_sha256"] = hashlib.sha256(_canonical(report)).hexdigest()
    return report


def import_aikido(payload: Any) -> dict[str, Any]:
    """Normalize a saved scan_paths result; unknown rules require manual triage."""
    if not isinstance(payload, dict) or not isinstance(payload.get("issues"), list):
        raise TypeError("Aikido input must be an object with an issues array.")
    if len(payload["issues"]) > 100:
        raise ValueError("Aikido import exceeds 100 findings; split the export explicitly.")
    if type(payload.get("scanned_files")) is not int or payload["scanned_files"] < 0:
        raise ValueError("Aikido export requires a nonnegative scanned_files count.")
    if not isinstance(payload.get("skipped_paths"), list):
        raise TypeError("Aikido export requires a skipped_paths array.")
    if payload["skipped_paths"]:
        raise ValueError("Aikido export contains skipped paths; resolve them before import.")
    rules = {
        "AIK_py_SSRF": "ssrf", "AIK_py_LFI": "file-path",
    }
    findings = []
    for index, issue in enumerate(payload["issues"], 1):
        required = ("issue_rule_id", "issue_title", "issue_file", "issue_severity")
        if not isinstance(issue, dict) or any(key not in issue for key in required):
            raise ValueError(f"Incomplete Aikido finding at index {index}.")
        severity = issue["issue_severity"]
        if type(severity) is not int or not 0 <= severity <= 100:
            raise ValueError("Aikido severity must be an integer from 0 to 100.")
        if not all(isinstance(issue[key], str) and issue[key].strip() for key in required[:3]):
            raise ValueError("Aikido rule, title and file must be nonempty strings.")
        location = issue["issue_file"]
        if "issue_start_line" in issue:
            line = issue["issue_start_line"]
            if type(line) is not int or line < 1:
                raise ValueError("Aikido line must be a positive integer.")
            location += f":{line}"
        findings.append({
            "id": f"aikido-{index}", "title": issue["issue_title"],
            "category": rules.get(issue["issue_rule_id"], "manual"),
            "severity": ("critical" if severity >= 90 else "high" if severity >= 70
                         else "medium" if severity >= 40 else "low"),
            "location": location, "scanner_rule": issue["issue_rule_id"],
            "evidence_ids": ["aikido-export"],
            "prerequisites": [], "controls": [],
        })
    return {
        "schema_version": "1.0", "assessment_id": "aikido-import",
        "scope": f"Saved Aikido export reports {payload['scanned_files']} scanned files and "
                 "zero skipped paths; source reachability and exploitability NOT_VERIFIED.",
        "evidence": [{
            "id": "aikido-export", "kind": "scanner_report",
            "locator": "Operator-supplied Aikido scan_paths JSON; severity buckets are local policy.",
            "observed_at": "NOT_AVAILABLE", "derived_from": [],
            "sha256": hashlib.sha256(_canonical(payload)).hexdigest(),
        }],
        "findings": findings,
    }


def _markdown(value: Any) -> str:
    text = " ".join(str(value).split())
    escaped = html.escape(text)
    for character in "\\`*_{}[]()#+-.!|":
        escaped = escaped.replace(character, "\\" + character)
    return escaped


def render_markdown(report: dict[str, Any]) -> str:
    lines = ["# Security triage draft", "", f"Scope: {_markdown(report['scope'])}",
             "", "**DRAFT: human review required; no release or execution authority.**",
             "", f"Input digest: {_markdown(report['input_sha256'])}",
             f"Preview digest: {_markdown(report['preview_sha256'])}",
             "", f"Priority policy: {_markdown(report['priority_policy'])}", "", "## Evidence"]
    for row in report["evidence"]:
        lines.append(f"- {_markdown(row['id'])}: {_markdown(row['locator'])}; "
                     f"{_markdown(row['kind'])}; binding: {_markdown(row['binding'])}; "
                     f"declared roots: {_markdown(', '.join(row['declared_roots']))}")
    for finding in report["findings"]:
        lines += ["", f"## {_markdown(finding['id'])}: {_markdown(finding['title'])}",
                  f"- Reported severity: {_markdown(finding['severity'])}",
                  f"- Location: {_markdown(finding['location'])}",
                  f"- Assessment: {_markdown(finding['assessment'])}; exploitability NOT_VERIFIED",
                  f"- Evidence IDs: {_markdown(', '.join(finding['evidence_ids']))}"]
        if "scanner_rule" in finding:
            lines.append(f"- Scanner rule: {_markdown(finding['scanner_rule'])}")
        for title, items in (
            ("Reported prerequisites", finding["prerequisites"]),
            ("Reported controls", finding["controls"]),
        ):
            lines += ["", f"### {title}"]
            lines.extend(
                f"- {_markdown(item['description'])}: {_markdown(item['state'])}; "
                f"evidence: {_markdown(', '.join(item['evidence_ids']))}" for item in items
            )
            if not items:
                lines.append("- NOT_SUPPLIED")
        for key, value in finding["attack_path_template"].items():
            lines += ["", f"### {_markdown(key.replace('_', ' ').title())}"]
            lines.extend(f"- {_markdown(item)}" for item in
                         (value if isinstance(value, (tuple, list)) else [value]))
        lines += ["", "### Network-layer review"]
        for key, value in finding["network_review"].items():
            lines.append(f"- {_markdown(key)}: {_markdown(json.dumps(value, sort_keys=True))}")
        lines += ["", "### Patch plan: PROPOSED_NOT_EXECUTED"]
        lines.extend(f"- {_markdown(step)}" for step in finding["patch_plan"]["steps"])
        lines += ["- Fixed version: NOT_VERIFIED", "", "### Missing evidence"]
        lines.extend(f"- {_markdown(item)}" for item in finding["missing_evidence"])
        lines += ["", f"Residual risk: {_markdown(finding['residual_risk'])}"]
    lines += ["", "## Inquiry"]
    lines.extend(f"- {_markdown(key)}: {_markdown(value)}"
                 for key, value in report["inquiry"].items())
    lines += ["", "## Coverage", _markdown(json.dumps(report["coverage"], sort_keys=True)),
              "", "## Limitations"]
    lines.extend(f"- {_markdown(item)}" for item in report["limitations"])
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Bounded normalized JSON or saved Aikido export")
    parser.add_argument("--aikido", action="store_true", help="Normalize a scan_paths export")
    parser.add_argument("--evidence-root", type=Path, help="Explicit root for local evidence paths")
    parser.add_argument("--json-output", type=Path, required=True)
    parser.add_argument("--markdown-output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        payload = _json(_read(args.input))
        document = import_aikido(payload) if args.aikido else payload
        report = analyze(document, evidence_root=args.evidence_root)
        outputs = (args.json_output, args.markdown_output)
        protected = {args.input.resolve()}
        if args.evidence_root is not None:
            protected.update((args.evidence_root / row["path"]).resolve()
                             for row in document["evidence"] if "path" in row)
        if outputs[0].resolve() == outputs[1].resolve():
            raise ValueError("JSON and Markdown outputs must be distinct.")
        for output in outputs:
            validate_output_path(output)
            if output.exists() or output.resolve() in protected:
                raise ValueError(f"Refusing to overwrite an existing or input path: {output}")
        write_output_text(outputs[0], json.dumps(report, indent=2, ensure_ascii=True) + "\n")
        write_output_text(outputs[1], render_markdown(report))
    except (OSError, ValueError, TypeError, RecursionError) as error:
        parser.exit(2, f"security-triage: {error}\n")
    print(f"Draft written: {len(report['findings'])} findings; no network or patches executed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
