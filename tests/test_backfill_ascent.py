import importlib.util
from pathlib import Path

import pytest

duckdb = pytest.importorskip("duckdb")
pytest.importorskip("garmin_fit_sdk")

_SPEC = importlib.util.spec_from_file_location(
    "import_fit", Path(__file__).resolve().parents[1] / "db" / "import_fit.py")
import_fit = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(import_fit)


def _db():
    con = duckdb.connect()
    con.execute("CREATE TABLE activities (id BIGINT, sport VARCHAR, start_time TIMESTAMPTZ, total_ascent INTEGER, "
                "source_file VARCHAR)")
    con.execute("CREATE TABLE records (activity_id BIGINT, ts TIMESTAMPTZ, altitude DOUBLE)")
    return con


def _add(con, aid, day, ascent, altitudes, sport="running"):
    con.execute("INSERT INTO activities VALUES (?, ?, CAST(? AS TIMESTAMPTZ), ?, ?)",
                [aid, sport, day, ascent, f"run-{aid}.fit"])
    if altitudes:
        con.executemany("INSERT INTO records VALUES (?, CAST(? AS TIMESTAMPTZ) + to_seconds(?), ?)",
                        [[aid, day, i, a] for i, a in enumerate(altitudes)])


def test_backfill_ascent_repairs_hill_runs_only():
    con = _db()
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


def test_ascent_override_wins_over_backfill_and_survives_reruns(tmp_path, capsys):
    f = tmp_path / "overrides.toml"
    f.write_text('[ascent]\n"run-1.fit" = 192\n"run-2.fit" = 50.4\n"typo.fit" = 10\n')
    overrides = import_fit.ascent_overrides(f)
    assert overrides == {"run-1.fit": 192, "run-2.fit": 50, "typo.fit": 10}

    con = _db()
    hill = [i * 0.2 for i in range(600)]
    _add(con, 1, "2026-12-31", 187, hill)
    _add(con, 2, "2026-12-30", None, hill)                  # backfill would set ~118
    _add(con, 3, "2026-12-29", None, hill)

    preview = import_fit.apply_ascent_overrides(con, overrides, dry_run=True)
    assert preview == ([("run-1.fit", 187, 192), ("run-2.fit", None, 50)], ["typo.fit"])
    assert con.execute("SELECT total_ascent FROM activities WHERE id = 1").fetchone() == (187,)

    assert import_fit.apply_ascent_overrides(con, overrides) == preview
    assert [c[0] for c in import_fit.backfill_ascent(con, "2026-01-01", overrides=overrides)] == [3]
    got = dict(con.execute("SELECT id, total_ascent FROM activities").fetchall())
    assert (got[1], got[2]) == (192, 50)
    assert import_fit.apply_ascent_overrides(con, overrides) == ([], ["typo.fit"])


def test_ascent_overrides_missing_file_and_bad_value(tmp_path):
    assert import_fit.ascent_overrides(tmp_path / "none.toml") == {}
    bad = tmp_path / "overrides.toml"
    bad.write_text('[ascent]\n"run-1.fit" = "192"\n')
    with pytest.raises(ValueError, match="run-1.fit"):
        import_fit.ascent_overrides(bad)


def test_parse_activity_uses_override(monkeypatch):
    monkeypatch.setattr(import_fit, "_ASCENT_OVERRIDES", {"hill.fit": 192})
    msgs = {"session_mesgs": [{"total_ascent": 187}]}
    assert import_fit.parse_activity(msgs, Path("hill.fit"), "healthfit", 1, None, 0)["total_ascent"] == 192
    assert import_fit.parse_activity(msgs, Path("other.fit"), "healthfit", 1, None, 0)["total_ascent"] == 187
