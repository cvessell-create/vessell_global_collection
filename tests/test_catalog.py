# Copyright 2026 Christopher R. Vessell. Licensed under the Apache License, Version 2.0. See LICENSE.
"""Awesome-list catalog builder tests use fixed, inline fixtures, not live network calls."""

import json

from jsonschema import Draft202012Validator

from vessell.catalog import (
    LinkedRepo,
    build_catalog,
    extract_links,
    main,
    validate_catalog,
)
from vessell.validation import load_schema

README = """\
# Fixture list

- [one](https://github.com/owner/one) - a Python tool
- [two](https://github.com/owner/two.) - trailing dot in repo name
- [one](https://github.com/owner/one) - duplicate link, should dedupe
- not a link at all
"""

FAKE_METADATA = {
    ("owner", "one"): {
        "language": "Python",
        "license": {"spdx_id": "Apache-2.0", "name": "Apache License 2.0"},
        "stargazers_count": 10,
        "description": "A Python tool",
        "archived": False,
    },
    ("owner", "two"): {
        "language": "Go",
        "license": {"spdx_id": "MIT", "name": "MIT License"},
        "stargazers_count": 5,
        "description": "A Go tool",
        "archived": False,
    },
}


def fake_lookup(owner: str, repo: str) -> dict | None:
    return FAKE_METADATA.get((owner, repo))


def test_extract_links_dedupes_and_strips_trailing_dot() -> None:
    links = extract_links(README)
    assert links == [
        LinkedRepo(name="one", url="https://github.com/owner/one", owner="owner", repo="one"),
        LinkedRepo(name="two", url="https://github.com/owner/two", owner="owner", repo="two"),
    ]


def test_build_catalog_filters_by_language_and_reports_counts() -> None:
    catalog = build_catalog(
        README,
        source_list="fixture-list",
        source_url="https://github.com/owner/fixture-list",
        language_filter=["Python", "JavaScript"],
        lookup=fake_lookup,
    )
    validate_catalog(catalog)
    assert catalog["total_links_found"] == 2
    assert catalog["included"] == 1
    assert catalog["excluded_other_language"] == 1
    assert catalog["lookup_errors"] == 0
    assert catalog["catalog"] == [
        {
            "name": "one",
            "url": "https://github.com/owner/one",
            "language": "Python",
            "license_spdx": "Apache-2.0",
            "license_name": "Apache License 2.0",
            "stars": 10,
            "description": "A Python tool",
            "archived": False,
        }
    ]
    assert catalog["excluded"][0]["name"] == "two"
    assert catalog["errors"] == []


def test_build_catalog_records_lookup_errors() -> None:
    catalog = build_catalog(
        "- [missing](https://github.com/owner/missing)",
        source_list="fixture-list",
        source_url="https://github.com/owner/fixture-list",
        language_filter=["Python"],
        lookup=lambda owner, repo: None,
    )
    assert catalog["lookup_errors"] == 1
    assert catalog["errors"] == ["https://github.com/owner/missing"]
    assert catalog["catalog"] == []
    assert catalog["excluded"] == []


def test_catalog_schema_validates_fixture_output() -> None:
    catalog = build_catalog(
        README,
        source_list="fixture-list",
        source_url="https://github.com/owner/fixture-list",
        language_filter=["Python"],
        lookup=fake_lookup,
    )
    schema = load_schema("catalog.schema.json")
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(catalog)


def test_cli_writes_validated_catalog(tmp_path) -> None:
    readme_path = tmp_path / "README.md"
    readme_path.write_text(README, encoding="utf-8")
    out_path = tmp_path / "catalog.json"

    import vessell.catalog as module

    module.gh_api_lookup = fake_lookup  # type: ignore[assignment]
    try:
        exit_code = main(
            [
                str(readme_path),
                "--source-list",
                "fixture-list",
                "--source-url",
                "https://github.com/owner/fixture-list",
                "--language",
                "Python",
                "--out",
                str(out_path),
                "--rate-limit-seconds",
                "0",
            ]
        )
    finally:
        module.gh_api_lookup = module.gh_api_lookup  # no-op restore marker

    assert exit_code == 0
    written = json.loads(out_path.read_text(encoding="utf-8"))
    validate_catalog(written)
    assert written["included"] == 1


def test_no_live_network_calls_are_made_by_build_catalog(monkeypatch) -> None:
    def fail_if_called(*args, **kwargs):
        raise AssertionError("build_catalog must not call subprocess/network directly")

    monkeypatch.setattr("subprocess.run", fail_if_called)
    catalog = build_catalog(
        README,
        source_list="fixture-list",
        source_url="https://github.com/owner/fixture-list",
        language_filter=["Python"],
        lookup=fake_lookup,
    )
    assert catalog["included"] == 1
