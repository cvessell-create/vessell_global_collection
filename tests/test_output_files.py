import stat

import pytest

from vessell.evaluation import write_reports
from vessell.output_files import write_output_text
from vessell.scan_reporting import write_scan_report


def test_outputs_preserve_explicit_absolute_destinations_and_replace_regular_files(tmp_path):
    output = tmp_path / "nested" / "report.md"
    write_output_text(output, "first\n")
    output.chmod(0o640)
    write_output_text(output, "second\n")
    assert output.read_text() == "second\n"
    assert stat.S_IMODE(output.stat().st_mode) == 0o640
    assert list(output.parent.iterdir()) == [output]


def test_outputs_reject_parent_traversal_before_creating_directories(tmp_path):
    with pytest.raises(ValueError, match="traversal"):
        write_output_text(tmp_path / "nested" / ".." / "report.md", "bad")
    assert not (tmp_path / "nested").exists()


@pytest.mark.parametrize("linked_parent", [False, True])
def test_outputs_reject_symlinks_without_touching_target(tmp_path, linked_parent):
    outside = tmp_path / "outside"
    outside.mkdir()
    target = outside / "report.md"
    target.write_text("unchanged")
    link = tmp_path / "link"
    link.symlink_to(outside if linked_parent else target, target_is_directory=linked_parent)
    with pytest.raises(ValueError, match="symbolic link"):
        write_output_text(link / "report.md" if linked_parent else link, "bad")
    assert target.read_text() == "unchanged"


def test_evaluation_checks_both_destinations_before_replacing_either(tmp_path):
    machine = tmp_path / "evaluation.json"
    machine.write_text("unchanged")
    outside = tmp_path / "outside.md"
    outside.write_text("unchanged")
    (tmp_path / "evaluation.md").symlink_to(outside)
    with pytest.raises(ValueError, match="symbolic link"):
        write_reports({"evaluation": "fixture"}, tmp_path)
    assert machine.read_text() == outside.read_text() == "unchanged"


def test_scan_report_does_not_follow_predictable_temporary_symlink(tmp_path):
    target = tmp_path / "outside"
    target.write_text("unchanged")
    (tmp_path / "report.md.tmp").symlink_to(target)
    result = write_scan_report([{"host": "fixture", "status": "Unknown", "vulns": []}],
                               tmp_path / "report.md")
    assert "fixture" in result.read_text()
    assert target.read_text() == "unchanged"


def test_atomic_replace_does_not_overwrite_hard_link_target(tmp_path):
    original = tmp_path / "original"
    original.write_text("unchanged")
    output = tmp_path / "report.md"
    output.hardlink_to(original)
    write_output_text(output, "new")
    assert original.read_text() == "unchanged"
    assert output.read_text() == "new"
