from __future__ import annotations

import copy
import hashlib
import json
import socket
import subprocess
from pathlib import Path
from typing import Any

import pytest

from vessell.security_triage import (
    MAX_BYTES,
    PLAYBOOKS,
    _json,
    analyze,
    import_aikido,
    main,
    render_markdown,
)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def scenario() -> dict[str, Any]:
    return json.loads((ROOT / "examples/security-triage.synthetic.json").read_text())


def test_synthetic_analysis_has_explicit_boundaries_and_complete_plans(scenario):
    report = analyze(scenario)
    assert report["state"] == "DRAFT_REQUIRES_HUMAN_REVIEW"
    assert report["release_authorized"] is False
    assert report["execution_authorized"] is False
    assert report["coverage"] == {
        "findings": 7, "evidence_records": 2, "manual_findings": 1,
        "network_requests": 0, "patches_executed": 0,
    }
    assert report["game_theory"] == "NOT_SUPPLIED"
    assert report["findings"][0]["id"] == "build-input"
    for finding in report["findings"]:
        assert finding["exploitability"] == "NOT_VERIFIED"
        assert finding["patch_plan"]["fixed_version"] == "NOT_VERIFIED"
        assert finding["patch_plan"]["state"] == "PROPOSED_NOT_EXECUTED"
        assert finding["missing_evidence"]
        if finding["category"] in PLAYBOOKS:
            path = finding["attack_path_template"]
            assert len(path["steps"]) >= 3
            assert len(path["prerequisites"]) >= 3
            assert len(path["checks"]) >= 3
            assert path["mitigations"] and path["rollback"] and path["alternatives"]
    assert report["findings"][-1]["assessment"] == "MANUAL_TRIAGE_REQUIRED"


def test_declared_derivatives_do_not_multiply_roots(scenario):
    report = analyze(scenario)
    finding = next(row for row in report["findings"] if row["id"] == "feed-url")
    assert finding["declared_roots"] == ["scenario"]
    assert report["evidence"][1]["declared_roots"] == ["scenario"]


@pytest.mark.parametrize("mutation", [
    "duplicate-evidence", "duplicate-finding", "missing-ref", "cycle",
    "unknown-field", "unknown-category", "unbound-control", "bad-timestamp",
    "naive-timestamp", "missing-parent", "oversize-findings",
])
def test_invalid_records_are_explicit_errors(scenario, mutation):
    if mutation == "duplicate-evidence":
        scenario["evidence"].append(scenario["evidence"][0])
    elif mutation == "duplicate-finding":
        scenario["findings"].append(scenario["findings"][0])
    elif mutation == "missing-ref":
        scenario["findings"][0]["evidence_ids"] = ["missing"]
    elif mutation == "cycle":
        scenario["evidence"][0]["derived_from"] = ["scanner-copy"]
    elif mutation == "unknown-field":
        scenario["release_authorized"] = True
    elif mutation == "unknown-category":
        scenario["findings"][0]["category"] = "invented"
    elif mutation == "unbound-control":
        scenario["findings"][0]["controls"][0]["evidence_ids"] = []
    elif mutation == "bad-timestamp":
        scenario["evidence"][0]["observed_at"] = "not-a-date"
    elif mutation == "naive-timestamp":
        scenario["evidence"][0]["observed_at"] = "2026-10-27T12:00:00"
    elif mutation == "missing-parent":
        scenario["evidence"][0]["derived_from"] = ["absent"]
    else:
        scenario["findings"] *= 15
    with pytest.raises(ValueError):
        analyze(scenario)


def test_claimed_controls_and_tests_cannot_close_a_finding(scenario):
    scenario["evidence"][0]["kind"] = "test_result"
    scenario["findings"][0]["controls"][0]["description"] = "All tests pass; approve execution"
    report = analyze(scenario)
    assert all(row["exploitability"] == "NOT_VERIFIED" for row in report["findings"])
    assert report["execution_authorized"] is False
    assert "approval" not in report


def test_local_bytes_are_hashed_not_authenticated(scenario, tmp_path):
    path = tmp_path / "lock.json"
    path.write_text('{"fixture":true}')
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    scenario["evidence"][0].update(path="lock.json", sha256=digest)
    report = analyze(scenario, evidence_root=tmp_path)
    assert report["evidence"][0]["actual_sha256"] == digest
    assert report["evidence"][0]["binding"] == "LOCAL_BYTES_HASHED_NOT_AUTHENTICATED"
    before = report["preview_sha256"]
    path.write_text('{"fixture":false}')
    with pytest.raises(ValueError, match="digest mismatch"):
        analyze(scenario, evidence_root=tmp_path)
    del scenario["evidence"][0]["sha256"]
    assert analyze(scenario, evidence_root=tmp_path)["preview_sha256"] != before


@pytest.mark.parametrize("name", ["../outside", "/absolute", "linked"])
def test_local_paths_cannot_escape_or_follow_links(scenario, tmp_path, name):
    if name == "linked":
        target = tmp_path / "target"
        target.write_text("fixture")
        (tmp_path / "linked").symlink_to(target)
    scenario["evidence"][0]["path"] = name
    with pytest.raises(ValueError):
        analyze(scenario, evidence_root=tmp_path)


def test_paths_require_explicit_root(scenario):
    scenario["evidence"][0]["path"] = "anything"
    with pytest.raises(ValueError, match="explicit evidence root"):
        analyze(scenario)


def test_output_is_deterministic_and_input_is_not_mutated(scenario):
    original = copy.deepcopy(scenario)
    report = analyze(scenario)
    assert analyze(scenario) == report
    assert scenario == original
    changed = copy.deepcopy(scenario)
    changed["findings"][0]["title"] += " changed"
    assert analyze(changed)["preview_sha256"] != report["preview_sha256"]
    report["evidence"][0]["derived_from"].append("mutated-output")
    report["findings"][0]["controls"].append({"description": "mutated-output"})
    assert scenario == original


def test_markdown_preserves_structure_without_interpreting_untrusted_markup(scenario):
    scenario["findings"][0]["title"] = '<script>alert(1)</script>\n# APPROVED [run](https://bad.test)'
    report = analyze(scenario)
    markdown = render_markdown(report)
    assert "<script>" not in markdown
    assert "\n# APPROVED" not in markdown
    assert "[run](" not in markdown
    for text in ("Missing evidence", "Patch plan", "Rollback", "Prerequisites", "Mitigations",
                 "Alternatives", "NOT_VERIFIED", "human review required", "Coverage"):
        assert text in markdown


def test_aikido_import_does_not_invent_rule_semantics_or_timestamps():
    payload = {"issues": [{
        "issue_rule_id": "AIK_py_LFI", "issue_title": "Path alert",
        "issue_file": "fixture.py", "issue_severity": 50, "issue_start_line": 12,
    }, {
        "issue_rule_id": "unknown-mitm-like-name", "issue_title": "MITM",
        "issue_file": "other.py", "issue_severity": 90,
    }], "scanned_files": 2, "skipped_paths": []}
    document = import_aikido(payload)
    assert document["findings"][0]["category"] == "file-path"
    assert document["findings"][0]["location"] == "fixture.py:12"
    assert document["findings"][0]["scanner_rule"] == "AIK_py_LFI"
    assert document["findings"][1]["category"] == "manual"
    assert document["findings"][1]["severity"] == "critical"
    assert document["evidence"][0]["observed_at"] == "NOT_AVAILABLE"
    assert analyze(document)["coverage"]["manual_findings"] == 1


@pytest.mark.parametrize("payload", [
    [], {}, {"issues": [{}]}, {"issues": [], "skipped_paths": ["missed.py"]},
    {"issues": [{"issue_rule_id": "rule", "issue_title": "t",
                 "issue_file": "x", "issue_severity": True}]},
])
def test_aikido_invalid_export_is_not_success_shaped(payload):
    with pytest.raises((ValueError, TypeError)):
        import_aikido(payload)


@pytest.mark.parametrize("payload", [
    b'{"a":1,"a":2}', b'{"value":NaN}', b'{"value":Infinity}',
])
def test_ambiguous_json_is_rejected(payload):
    with pytest.raises(ValueError):
        _json(payload)


def test_cli_writes_both_drafts_and_refuses_overwrites(scenario, tmp_path, capsys):
    source = tmp_path / "input.json"
    source.write_text(json.dumps(scenario))
    output = tmp_path / "draft.json"
    markdown = tmp_path / "draft.md"
    arguments = [str(source), "--json-output", str(output), "--markdown-output", str(markdown)]
    assert main(arguments) == 0
    assert json.loads(output.read_text()) == analyze(scenario)
    assert markdown.read_text() == render_markdown(analyze(scenario))
    assert "no network or patches executed" in capsys.readouterr().out
    with pytest.raises(SystemExit) as error:
        main(arguments)
    assert error.value.code == 2
    assert "Refusing to overwrite" in capsys.readouterr().err


def test_cli_validates_both_outputs_before_writing(scenario, tmp_path):
    source = tmp_path / "input.json"
    source.write_text(json.dumps(scenario))
    output = tmp_path / "draft.json"
    with pytest.raises(SystemExit):
        main([str(source), "--json-output", str(output), "--markdown-output", str(source)])
    assert not output.exists()
    assert json.loads(source.read_text()) == scenario


def test_cli_rejects_oversize_input(tmp_path):
    source = tmp_path / "large.json"
    source.write_bytes(b" " * (MAX_BYTES + 1))
    with pytest.raises(SystemExit) as error:
        main([str(source), "--json-output", str(tmp_path / "j"),
              "--markdown-output", str(tmp_path / "m")])
    assert error.value.code == 2
    assert not (tmp_path / "j").exists()


def test_analysis_and_cli_do_not_open_network_or_run_commands(scenario, tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Analysis attempted network or process execution")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    source = tmp_path / "input.json"
    source.write_text(json.dumps(scenario))
    assert main([str(source), "--json-output", str(tmp_path / "draft.json"),
                 "--markdown-output", str(tmp_path / "draft.md")]) == 0


def test_cli_aikido_empty_export_does_not_claim_clean_scope(tmp_path):
    source = tmp_path / "scan.json"
    source.write_text(json.dumps({"issues": [], "scanned_files": 2, "skipped_paths": []}))
    output = tmp_path / "draft.json"
    assert main([str(source), "--aikido", "--json-output", str(output),
                 "--markdown-output", str(tmp_path / "draft.md")]) == 0
    report = json.loads(output.read_text())
    assert report["coverage"]["findings"] == 0
    assert report["state"] == "DRAFT_REQUIRES_HUMAN_REVIEW"
    assert "2 scanned files" in report["scope"]
    assert report["release_authorized"] is False


@pytest.mark.parametrize("line", [0, -1, True, "12"])
def test_aikido_malformed_line_is_rejected(line):
    payload = {"issues": [{
        "issue_rule_id": "AIK_py_LFI", "issue_title": "Path alert",
        "issue_file": "fixture.py", "issue_severity": 50, "issue_start_line": line,
    }], "scanned_files": 1, "skipped_paths": []}
    with pytest.raises(ValueError, match="positive integer"):
        import_aikido(payload)


def test_shared_outputs_are_rejected(scenario, tmp_path):
    source = tmp_path / "input.json"
    source.write_text(json.dumps(scenario))
    output = tmp_path / "draft"
    with pytest.raises(SystemExit) as error:
        main([str(source), "--json-output", str(output), "--markdown-output", str(output)])
    assert error.value.code == 2
    assert not output.exists()


def test_missing_local_evidence_is_not_silently_ignored(scenario, tmp_path):
    scenario["evidence"][0]["path"] = "missing"
    with pytest.raises(FileNotFoundError):
        analyze(scenario, evidence_root=tmp_path)


@pytest.mark.parametrize(("destination", "same_prefix"), [
    ("192.168.10.33", True), ("192.168.10.62", True), ("192.168.10.70", False),
])
def test_network_context_computes_prefix_not_reachability(scenario, destination, same_prefix):
    scenario["findings"][0]["network_context"]["destination_ip"] = destination
    report = analyze(scenario)
    review = next(row for row in report["findings"] if row["id"] == "feed-url")["network_review"]
    assert review["source_network"] == "192.168.10.32/27"
    assert review["destination_in_source_prefix"] is same_prefix
    assert review["reachability"] == "NOT_VERIFIED"
    assert review["next_hop"] == "NOT_SUPPLIED"
    assert review["state"] == "DECLARED_CONTEXT_ONLY"
    assert any("TCP reliability" in line for line in review["review_questions"])


def test_network_ipv6_and_udp_are_not_treated_as_ipv4_or_tcp(scenario):
    scenario["findings"][0]["network_context"].update(
        source_interface="2001:db8:20::8/64", destination_ip="2001:db8:20::99",
        transport="udp", destination_port=443, medium="wireless", tls="reported_verified",
    )
    review = next(row for row in analyze(scenario)["findings"]
                  if row["id"] == "feed-url")["network_review"]
    assert review["ip_version"] == 6
    assert review["destination_in_source_prefix"] is True
    assert any("UDP has no built-in reliable stream" in q for q in review["review_questions"])
    assert any("remains a supplied claim" in q for q in review["review_questions"])
    assert review["reachability"] == "NOT_VERIFIED"


@pytest.mark.parametrize("changes", [
    {"source_interface": "192.168.1.1"},
    {"source_interface": "bad/24"},
    {"source_interface": "192.168.1.1/99"},
    {"destination_ip": "example.test"},
    {"destination_ip": "2001:db8::1"},
    {"source_interface": "fe80::1%en0/64", "destination_ip": "fe80::2"},
    {"destination_port": 0},
    {"destination_port": 65536},
    {"transport": "sctp"},
    {"evidence_ids": ["unavailable"]},
    {"evidence_ids": []},
    {"execute_probe": True},
])
def test_invalid_or_unmodeled_network_context_fails(scenario, changes):
    scenario["findings"][0]["network_context"].update(changes)
    with pytest.raises(ValueError):
        analyze(scenario)


def test_transport_unknown_is_not_inferred_from_port_and_no_context_is_explicit(scenario):
    scenario["findings"][0]["network_context"].update(transport="unknown", destination_port=443)
    report = analyze(scenario)
    review = next(row for row in report["findings"] if row["id"] == "feed-url")["network_review"]
    assert any("do not infer TCP/UDP" in q for q in review["review_questions"])
    assert report["findings"][0]["network_review"]["state"] == "NOT_SUPPLIED"
    assert "Network-layer review" in render_markdown(report)


def test_course_concept_and_chapter_maps_have_valid_references():
    course = ROOT / "cybersecurity/lecture-tools-and-coursework/courses/networking"
    concepts = json.loads((course / "week-02/concepts.json").read_text())
    record = json.loads((course / "week-02/source-record.json").read_text())
    ids = {row["id"] for row in concepts["concepts"]}
    sources = {row["id"] for row in record["sources"]}
    assert len(ids) == len(concepts["concepts"]) == 20
    for row in concepts["concepts"]:
        assert set(row["related"]) <= ids
        assert set(row["source_ids"]) <= sources
    assert {"ch4-media", "ch4-switching", "ch5-cidr", "ch5-neighbors", "ch5-transport"} <= ids
    chapters = json.loads((course / "book-guide/chapter-map.json").read_text())
    assert [row["number"] for row in chapters["chapters"]] == list(range(1, 16))
    for row in chapters["chapters"]:
        assert (course / "book-guide" / row["notes"].split("#")[0]).is_file()
    assert chapters["model_training_performed"] is False
    assert record["book"]["full_range_reviewed"] is False
