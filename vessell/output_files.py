"""Guard operator-selected outputs without restricting them to the source checkout."""

from __future__ import annotations

import os
import stat
import tempfile
from pathlib import Path


def validate_output_path(path: Path) -> Path:
    """Reject traversal and symlink components before creating or replacing files."""
    path = Path(path)
    if ".." in path.parts:
        raise ValueError("Output paths must not contain parent traversal.")
    absolute = path.absolute()
    for component in (*reversed(absolute.parents), absolute):
        if component.is_symlink():
            raise ValueError(f"Output must not traverse a symbolic link: {component}")
    if absolute.exists() and not absolute.is_file():
        raise ValueError(f"Output must be a regular file: {absolute}")
    return path


def write_output_text(path: Path, text: str) -> None:
    """Atomically replace a regular output using an exclusively created temporary."""
    path = validate_output_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    validate_output_path(path)
    existing_mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else None
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        if existing_mode is not None:
            os.fchmod(descriptor, existing_mode)
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        validate_output_path(path)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
