from datetime import date

from training import report


def test_decoupling_lines_lists_long_runs_in_window(seed_db):
    seed_db.add_run(1, "2026-10-01 08:00", 3900, 140, 3.0, km=11.7)   # outside 28d window
    seed_db.add_run(2, "2026-11-22 08:00", 3900, 140, 3.0, km=11.7)   # 65 min, flat
    seed_db.add_run(3, "2026-11-23 08:00", 2700, 140, 3.0)            # 45 min: too short
    lines = report.decoupling_lines(seed_db.con, date(2026, 11, 29))
    assert len(lines) == 2
    assert "2026-11-22" in lines[0] and "gekoppelt" in lines[0]
    assert lines[-1].startswith("Pa:HR")


def test_decoupling_lines_empty(seed_db):
    lines = report.decoupling_lines(seed_db.con, date(2026, 11, 29))
    assert "no runs" in lines[0]
