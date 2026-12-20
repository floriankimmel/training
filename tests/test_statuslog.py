from datetime import date

from training import statuslog

LOG = """# Status Log

> head

- 2026-12-20 (new)
- 2026-10-21 (exactly 60 d: stays)
- 2026-10-19 (old, two lines)
  continuation
- 2026-10-18 (old)

Ältere Einträge (vor 2026-10-14): archive.
"""
ARC = """# Archiv

> head

- 2026-10-11 (older)
"""


def test_archive_moves_old_entries_on_top_and_is_idempotent(tmp_path):
    (tmp_path / "STATUS-log.md").write_text(LOG)
    (tmp_path / "STATUS-log-archive.md").write_text(ARC)
    assert statuslog.archive(tmp_path, date(2026, 12, 20)) == 2
    log, arc = (tmp_path / "STATUS-log.md").read_text(), (tmp_path / "STATUS-log-archive.md").read_text()
    assert "2026-10-19" not in log and "continuation" not in log and "- 2026-10-21 (exactly" in log
    assert "Ältere Einträge (vor 2026-10-21): archive." in log
    assert arc == ARC.replace("- 2026-10-11", "- 2026-10-19 (old, two lines)\n  continuation\n- 2026-10-18 (old)\n- 2026-10-11")
    assert statuslog.archive(tmp_path, date(2026, 12, 20)) == 0
    assert (tmp_path / "STATUS-log.md").read_text() == log


def test_archive_creates_missing_archive_and_tolerates_no_log(tmp_path):
    assert statuslog.archive(tmp_path, date(2026, 12, 20)) == 0
    (tmp_path / "STATUS-log.md").write_text(LOG)
    assert statuslog.archive(tmp_path, date(2026, 12, 20)) == 2
    arc = (tmp_path / "STATUS-log-archive.md").read_text()
    assert arc.startswith("# Status Log — Archiv") and "- 2026-10-18 (old)" in arc
