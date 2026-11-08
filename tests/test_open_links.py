from pathlib import Path

from vessell.open_links import (
    collect_urls,
    extract_urls,
    main,
    open_urls,
    repo_files,
    skill_files,
)


def test_extract_urls_dedups_and_ignores_http_and_plain_text() -> None:
    text = "[a](https://x.org/a) [b](https://x.org/a) [c](http://x.org) <https://y.org/z>."
    assert extract_urls(text) == ["https://x.org/a", "https://y.org/z"]


def test_scopes_and_skipped_dirs(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "archive").mkdir()
    (tmp_path / "docs" / "a.md").write_text("[a](https://a.org)")
    (tmp_path / "archive" / "b.md").write_text("[b](https://b.org)")
    (tmp_path / "Game_Theory_SKILL_v1.md").write_text("[s](https://s.org)")
    assert [p.name for p in repo_files(tmp_path)] == ["Game_Theory_SKILL_v1.md", "a.md"]
    assert skill_files(tmp_path, "game_theory")
    assert collect_urls(repo_files(tmp_path)) == ["https://s.org", "https://a.org"]


def test_open_urls_respects_limit() -> None:
    opened: list[str] = []
    result = open_urls(
        ["https://1.org", "https://2.org", "https://3.org"],
        limit=2,
        delay_seconds=0,
        opener=lambda u: opened.append(u) or True,
    )
    assert result == opened == ["https://1.org", "https://2.org"]


def test_cli_requires_selection_and_dry_run_opens_nothing(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    assert main(["--root", str(tmp_path)]) == 2
    (tmp_path / "n.md").write_text("[a](https://a.org)")
    assert main([str(tmp_path / "n.md"), "--dry-run"]) == 0
    assert "https://a.org" in capsys.readouterr().out
