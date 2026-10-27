#!/usr/bin/env python3
"""Read a local .DS_Store file and emit bounded, provenance-aware JSON."""

from __future__ import annotations

import argparse
import base64
from datetime import date, datetime
import hashlib
import io
import json
import math
import os
from pathlib import Path
import stat
import sys
from typing import Any

from ds_store import DSStore
from ds_store.buddy import BuddyError
from importlib.metadata import version


MAX_FILE_BYTES = 4 * 1024 * 1024
MAX_RECORDS = 20_000
INTERPRETATION_SOURCE = {
    "label": "subdirectory_disclosed_in_list_view",
    "status": "REVERSE_ENGINEERED_INTERPRETATION_NOT_APPLE_SPECIFICATION",
    "statement": (
        "Community format documentation interprets a dscl Boolean record as "
        "whether the named subdirectory is disclosed (expanded) in Finder list view."
    ),
    "source": "https://github.com/forensiclunch/DSStoreParser#ds-store-record-types",
}


def _identity(metadata: os.stat_result) -> tuple[int, int, int, int, int]:
    if not stat.S_ISREG(metadata.st_mode):
        raise ValueError("Input must be a regular file, not a directory or symlink")
    if metadata.st_size > MAX_FILE_BYTES:
        raise ValueError(f"Input exceeds the {MAX_FILE_BYTES}-byte size limit")
    return (
        metadata.st_dev,
        metadata.st_ino,
        metadata.st_size,
        metadata.st_mtime_ns,
        metadata.st_ctime_ns,
    )


def _file_identity(path: Path) -> tuple[int, int, int, int, int]:
    return _identity(path.stat(follow_symlinks=False))


def _digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(64 * 1024):
            hasher.update(chunk)
    return hasher.hexdigest()


def _json_value(value: Any) -> Any:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else {"type": "non-finite-float"}
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {
            "type": "bytes",
            "encoding": "base64",
            "data": base64.b64encode(bytes(value)).decode("ascii"),
        }
    if isinstance(value, (datetime, date)):
        return {"type": type(value).__name__, "iso8601": value.isoformat()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    return {"type": "unsupported-value", "pythonType": type(value).__name__}


def _record_type(type_value: Any) -> str:
    if isinstance(type_value, bytes):
        return type_value.decode("latin-1")
    if isinstance(type_value, str):
        return type_value
    return type(type_value).__name__


def decode_file(
    source_path: str | Path,
    *,
    include_entry_names: bool = False,
    interpret_dscl: bool = False,
) -> dict[str, Any]:
    path = Path(source_path)
    before = _file_identity(path)
    with path.open("rb") as source_file:
        opened_identity = _identity(os.fstat(source_file.fileno()))
        if opened_identity != before:
            raise RuntimeError("Input changed before decoding; retry with a stable file")
        data = source_file.read(MAX_FILE_BYTES + 1)
        read_identity = _identity(os.fstat(source_file.fileno()))
        if len(data) > MAX_FILE_BYTES:
            raise ValueError(f"Input exceeds the {MAX_FILE_BYTES}-byte size limit")
        if read_identity != before or len(data) != before[2]:
            raise RuntimeError("Input changed while being read; retry with a stable file")
    digest_before = hashlib.sha256(data).hexdigest()
    records: list[dict[str, Any]] = []

    with DSStore.open(io.BytesIO(data), "r") as store:
        for entry in store:
            if len(records) >= MAX_RECORDS:
                raise ValueError(f"Input exceeds the {MAX_RECORDS}-record limit")
            type_code = _record_type(entry.type)
            record: dict[str, Any] = {
                "entryName": entry.filename if include_entry_names else None,
                "entryNameStatus": (
                    "INCLUDED_BY_EXPLICIT_OPTION"
                    if include_entry_names
                    else "REDACTED_BY_DEFAULT"
                ),
                "recordCode": entry.code.decode("latin-1"),
                "valueType": type_code,
                "value": _json_value(entry.value),
                "interpretation": None,
            }
            if (interpret_dscl and entry.code == b"dscl" and type_code == "bool"
                    and isinstance(entry.value, bool)):
                record["interpretation"] = INTERPRETATION_SOURCE.copy()
            records.append(record)

    after = _file_identity(path)
    digest_after = _digest(path)
    if before != after or digest_before != digest_after:
        raise RuntimeError("Input changed while it was being decoded; discard this report")

    return {
        "schemaVersion": 1,
        "source": {
            "filename": path.name,
            "byteLength": before[2],
            "sha256": digest_before,
            "sourcePathIncluded": False,
        },
        "decoder": {
            "name": "ds-store",
            "version": version("ds-store"),
            "mode": "read-only",
        },
        "limits": {
            "maxFileBytes": MAX_FILE_BYTES,
            "maxRecords": MAX_RECORDS,
        },
        "interpretationBoundary": (
            "Record decoding is distinct from record meaning. Only dscl Boolean "
            "records receive the cited reverse-engineered interpretation; no "
            "record is treated as an authentication factor or security finding."
        ),
        "records": records,
        "authenticationDecisionInfluence": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="Path to one local .DS_Store file")
    parser.add_argument(
        "--include-entry-names",
        action="store_true",
        help="Include folder-entry names; names are redacted by default for privacy",
    )
    parser.add_argument(
        "--interpret-dscl",
        action="store_true",
        help="Attach the cited reverse-engineered interpretation to dscl booleans",
    )
    parser.add_argument(
        "--out",
        help="Write JSON to a new file; refuse to overwrite an existing file",
    )
    args = parser.parse_args(argv)

    try:
        report = decode_file(
            args.source,
            include_entry_names=args.include_entry_names,
            interpret_dscl=args.interpret_dscl,
        )
        rendered = f"{json.dumps(report, indent=2, ensure_ascii=True)}\n"
        if args.out:
            destination = Path(args.out)
            with destination.open("x", encoding="utf-8") as output:
                output.write(rendered)
        else:
            sys.stdout.write(rendered)
    except (OSError, ValueError, BuddyError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
