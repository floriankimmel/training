import importlib.util
from pathlib import Path

import pytest

duckdb = pytest.importorskip("duckdb")
pytest.importorskip("garmin_fit_sdk")

_SPEC = importlib.util.spec_from_file_location(
    "import_fit", Path(__file__).resolve().parents[1] / "db" / "import_fit.py")
import_fit = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(import_fit)


def _add(con, aid, day, ascent, altitudes, sport="running"):
    con.execute("INSERT INTO activities VALUES (?, ?, CAST(? AS TIMESTAMPTZ), ?)", [aid, sport, day, ascent])
    if altitudes:
        con.executemany("INSERT INTO records VALUES (?, CAST(? AS TIMESTAMPTZ) + to_seconds(?), ?)",
                        [[aid, day, i, a] for i, a in enumerate(altitudes)])


def test_backfill_ascent_repairs_hill_runs_only():
    con = duckdb.connect()
    con.execute("CREATE TABLE activities (id BIGINT, sport VARCHAR, start_time TIMESTAMPTZ, total_ascent INTEGER)")
    con.execute("CREATE TABLE records (activity_id BIGINT, ts TIMESTAMPTZ, altitude DOUBLE)")
    hill = [i * 0.2 for i in range(600)]                    # steady climb of ~120 m
    _add(con, 1, "2026-02-09", None, hill)                  # missing
    _add(con, 2, "2026-05-26", 6, hill)                     # ~0 in the summary
    _add(con, 3, "2026-06-01", 118, hill)                   # agrees with the track
    _add(con, 4, "2026-06-02", None, [])                    # no altitude: stays unknown
    _add(con, 5, "2026-06-03", None, hill, sport="cycling")
    _add(con, 6, "2025-01-01", None, hill)                  # before `since`

    preview = import_fit.backfill_ascent(con, "2026-01-01", dry_run=True)
    assert [c[0] for c in preview] == [1, 2]
    assert con.execute("SELECT total_ascent FROM activities WHERE id = 1").fetchone() == (None,)

    assert import_fit.backfill_ascent(con, "2026-01-01") == preview
    got = dict(con.execute("SELECT id, total_ascent FROM activities").fetchall())
    assert 110 <= got[1] <= 120 and got[1] == got[2]
    assert (got[3], got[4], got[5], got[6]) == (118, None, None, None)
    assert import_fit.backfill_ascent(con, "2026-01-01") == []
