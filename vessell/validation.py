# Copyright 2026 Christopher R. Vessell. Licensed under the Apache License, Version 2.0. See LICENSE.
"""Schema validation helpers for machine-readable framework records."""

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

PACKAGED_SCHEMA_ROOT = Path(__file__).parent / "_resources" / "schemas"
SOURCE_SCHEMA_ROOT = Path(__file__).parents[1] / "schemas"
PACKAGE_DATA_SCHEMA_ROOT = Path(__file__).parent / "schemas"
SCHEMA_ROOTS = (
    PACKAGED_SCHEMA_ROOT,
    SOURCE_SCHEMA_ROOT,
    PACKAGE_DATA_SCHEMA_ROOT,
)


def load_schema(name: str) -> dict[str, Any]:
    if Path(name).name != name or not name.endswith(".schema.json"):
        raise ValueError("Schema name must identify a packaged schema, not an arbitrary path.")
    path = next((root / name for root in SCHEMA_ROOTS if (root / name).is_file()), None)
    if path is None:
        raise FileNotFoundError(f"Schema not found in configured schema roots: {name}")
    with path.open("r", encoding="utf-8") as file:
        schema = json.load(file)
    if not isinstance(schema, dict):
        raise TypeError(f"Schema must be a JSON object: {path}")
    return schema


def validate_record(record: Any, schema_name: str) -> None:
    registry = Registry().with_resource(
        "field-inquiry.schema.json", Resource.from_contents(load_schema("field-inquiry.schema.json")),
    ).with_resource(
        "game-theory.schema.json", Resource.from_contents(load_schema("game-theory.schema.json")),
    )
    validator = Draft202012Validator(load_schema(schema_name), registry=registry)
    errors = sorted(validator.iter_errors(record), key=lambda error: list(error.path))
    if errors:
        details = "; ".join(error.message for error in errors)
        raise ValueError(details)


# Fields every provenance-tagged intake must carry before a record is
# accepted for validation (doctrine: tag at intake, or do not intake).
REQUIRED_PROVENANCE_FIELDS = ("source", "source_tier", "observed_at", "status")


def require_provenance_fields(record: dict[str, Any]) -> dict[str, Any]:
    """Enforce provenance tagging at validation time.

    Every record accepted for downstream use must name its source, its
    source tier, when it was observed, and its corroboration standing.
    Missing or blank fields raise ValueError naming the gaps — the
    record is rejected at the boundary instead of entering the system
    untagged.
    """
    missing = [
        field
        for field in REQUIRED_PROVENANCE_FIELDS
        if not isinstance(record.get(field), str) or not record[field].strip()
    ]
    if missing:
        raise ValueError(
            "Record rejected: missing provenance fields: " + ", ".join(missing)
        )
    return record
