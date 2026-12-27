from datetime import date, timedelta

import pytest

from training import readiness

D0 = date(2026, 11, 1)


def seed(con, days=40, hrv=50.0, rhr=55, sleep=420, last=None):
    """`days` normal days ending the day before D0 + optional overrides for the last 7 days."""
    # HRV 47 / 50 / 53: median 50, MAD 3
    con.execute("""INSERT INTO daily_metrics
                   SELECT ?::DATE - (? - i)::INTEGER, ?, ? + (i % 3 - 1) * 3, ? FROM range(?) r(i)""",
                [D0, days, sleep, hrv, rhr, days])
    for d, s, h, r in last or []:
        con.execute("DELETE FROM daily_metrics WHERE day = ?", [d])
        con.execute("INSERT INTO daily_metrics VALUES (?, ?, ?, ?)", [d, s, h, r])


def test_green_when_nothing_off(seed_db):
    seed(seed_db.con)
    g = readiness.gate(seed_db.con, D0 - timedelta(days=1))
    assert (g.verdict, g.hrv_flag, g.rhr_flag, g.sleep_flag) == ("GREEN", False, False, False)


def test_amber_one_flag_red_two(seed_db):
    last = [(D0 - timedelta(days=i), 420, 40.0, 55) for i in range(1, 4)]  # HRV crash 3 days
    seed(seed_db.con, last=last)
    g = readiness.gate(seed_db.con, D0 - timedelta(days=1))
    assert g.verdict == "AMBER" and g.hrv_flag and g.reasons[0].startswith("HRV 3d z=")

    con = seed_db.con
    for i in range(1, 8):  # RHR +8 for a week on top
        con.execute("UPDATE daily_metrics SET resting_hr = 63 WHERE day = ?", [D0 - timedelta(days=i)])
    assert readiness.gate(con, D0 - timedelta(days=1)).verdict == "RED"


def test_no_metrics_gives_no_verdict(seed_db):
    g = readiness.gate(seed_db.con, D0)
    assert g.verdict is None and g.hrv_flag is None
    assert [s.endswith("keine Daten") for s in g.signals] == [True, True, True]


def test_signals_show_value_threshold_and_state(seed_db):
    last = [(D0 - timedelta(days=i), 420, 40.0, 55) for i in range(1, 4)]  # HRV crash 3 days
    seed(seed_db.con, last=last)
    hrv, rhr, sleep = readiness.gate(seed_db.con, D0 - timedelta(days=1)).signals
    assert hrv.startswith("HRV    3d-Median 40.0 vs 30d-Median") and "(MAD)" in hrv
    assert "Flag ≤ -1.0" in hrv and hrv.endswith(": FLAG")
    assert "+0.0 bpm (Flag ≥ +4): ok" in rhr
    assert "+0 min/Nacht (Flag ≤ -45): ok" in sleep


def test_freeze_is_idempotent_and_replaces_v1_table(seed_db):
    con = seed_db.con
    con.execute("CREATE TABLE daily_readiness (day DATE PRIMARY KEY, overall VARCHAR)")  # v1 shape
    seed(con)
    new, rejudged = readiness.freeze(con, today=D0)
    assert (new, rejudged) == (40, 0)
    assert readiness.freeze(con, today=D0) == (0, 0)
    con.execute("UPDATE daily_metrics SET resting_hr = 70 WHERE day = ?", [D0 - timedelta(days=1)])
    assert readiness.freeze(con, today=D0) == (0, 1)


def test_for_days_mixes_frozen_and_live(seed_db):
    con = seed_db.con
    seed(con)
    con.execute("INSERT INTO daily_metrics VALUES (?, 420, 50, 55)", [D0])
    readiness.freeze(con, today=D0)
    got = readiness.for_days(con, [D0 - timedelta(days=1), D0, D0 + timedelta(days=1)])
    assert [(r.day, r.frozen) for r in got] == [((D0 - timedelta(days=1)).isoformat(), True), (D0.isoformat(), False)]


def test_median_mad_is_scaled_and_robust():
    assert readiness.median_mad([]) == (None, None)
    med, mad = readiness.median_mad([47, 50, 53, 50, 90])   # one night from the other source
    assert med == 50 and mad == pytest.approx(3 * readiness.MAD_SCALE)


def test_hrv_baseline_ignores_second_source_nights(seed_db):
    """v3 (ADR 0002): nights from the higher-reading source do not move the median / MAD baseline."""
    con = seed_db.con
    seed(con)
    for i in range(1, 31, 5):
        con.execute("UPDATE daily_metrics SET hrv_night_avg = 75 WHERE day = ?", [D0 - timedelta(days=i + 3)])
    for i in range(3):
        con.execute("UPDATE daily_metrics SET hrv_night_avg = 42 WHERE day = ?", [D0 - timedelta(days=i + 1)])
    g = readiness.gate(con, D0 - timedelta(days=1))
    assert g.hrv_base == 50 and g.hrv_3d == 42 and g.hrv_flag
    assert g.hrv_z == pytest.approx((42 - 50) / (3 * readiness.MAD_SCALE))


def test_hrv_3d_is_median_so_one_outlier_night_does_not_mask_a_dip(seed_db):
    last = [(D0 - timedelta(days=1), 420, 80.0, 55),  # other source
            (D0 - timedelta(days=2), 420, 40.0, 55), (D0 - timedelta(days=3), 420, 40.0, 55)]
    seed(seed_db.con, last=last)
    g = readiness.gate(seed_db.con, D0 - timedelta(days=1))
    assert g.hrv_3d == 40 and g.hrv_flag


def test_hrv_high_z_is_a_note_not_a_flag(seed_db):
    last = [(D0 - timedelta(days=i), 420, 75.0, 55) for i in range(1, 4)]
    seed(seed_db.con, last=last)
    g = readiness.gate(seed_db.con, D0 - timedelta(days=1))
    assert g.hrv_flag is False and g.verdict == "GREEN" and "ungewöhnlich hoch" in g.notes[0]


def test_rhr_missing_today_averages_present_days_and_is_marked(seed_db):
    con = seed_db.con
    seed(con, rhr=55)
    for i in range(1, 7):
        con.execute("UPDATE daily_metrics SET resting_hr = 61 WHERE day = ?", [D0 - timedelta(days=i)])
    con.execute("INSERT INTO daily_metrics VALUES (?, 420, 50, NULL)", [D0])   # today: not synced yet
    g = readiness.gate(con, D0)
    assert g.rhr_7d == 61 and g.rhr_flag                     # mean of the 6 present days, not dragged by 0/NULL
    assert g.rhr_missing == [D0.isoformat()]
    assert "(6/7 T)" in g.signals[1]
    assert any(n.startswith(f"Ruhepuls fehlt {D0:%d.%m.}") and "vorhandene Tage" in n for n in g.notes)


def test_rhr_too_few_days_gives_no_rhr_signal(seed_db):
    con = seed_db.con
    seed(con)
    for i in range(4):
        con.execute("UPDATE daily_metrics SET resting_hr = NULL WHERE day = ?", [D0 - timedelta(days=i + 1)])
    g = readiness.gate(con, D0 - timedelta(days=1))
    assert g.rhr_flag is None and g.rhr_7d is None and len(g.rhr_missing) == 4
    assert g.signals[1] == "RHR    7d nur 3/7 T (min 4): keine Daten"
    assert g.verdict == "GREEN"                               # HRV + sleep still judge
    assert "kein Ruhepuls-Urteil" in g.notes[-1]


def test_freeze_keeps_missing_days_and_upgrades_v2_table(seed_db):
    con = seed_db.con
    con.execute("""CREATE TABLE daily_readiness (day DATE PRIMARY KEY, verdict VARCHAR, hrv_flag BOOLEAN,
        rhr_flag BOOLEAN, sleep_flag BOOLEAN, hrv_3d DOUBLE, hrv_base DOUBLE, hrv_z DOUBLE, rhr_7d DOUBLE,
        rhr_base DOUBLE, sleep_7d DOUBLE, sleep_30d DOUBLE, sleep_min INTEGER, hrv_night_avg DOUBLE,
        resting_hr INTEGER, algo_version INTEGER, judged_at TIMESTAMPTZ)""")          # v2 shape
    con.execute("INSERT INTO daily_readiness (day, verdict, algo_version) VALUES (?, 'RED', 2)",
                [D0 - timedelta(days=1)])
    seed(con)
    con.execute("UPDATE daily_metrics SET resting_hr = NULL WHERE day = ?", [D0 - timedelta(days=2)])
    assert readiness.freeze(con, today=D0) == (40, 0)       # v2 row counts as not frozen
    [r] = readiness.for_days(con, [D0 - timedelta(days=1)])
    assert r.frozen and r.verdict == "GREEN" and r.rhr_missing == [(D0 - timedelta(days=2)).isoformat()]
    assert r.hrv_mad == pytest.approx(3 * readiness.MAD_SCALE)


COLD = """# Injury log

## 2026 — Cold
- **Onset**: 2026-10-29
- **Status**: **resolved** (as of 2026-10-30).
"""


def test_active_injury_raises_green_to_amber_but_is_not_frozen(tmp_path, seed_db):
    con = seed_db.con
    seed(con)
    (tmp_path / "injuries.md").write_text(COLD)
    ill, well = D0 - timedelta(days=2), D0 - timedelta(days=1)   # 30.10. inside the episode, 31.10. after it
    g = readiness.judge(con, ill, tmp_path)
    assert g.verdict == "AMBER" and g.injury == "2026 — Cold"
    assert g.reasons == ["2026 — Cold aktiv (injuries.md)"] and not (g.hrv_flag or g.rhr_flag or g.sleep_flag)
    assert readiness.judge(con, well, tmp_path).verdict == "GREEN"

    readiness.freeze(con, today=D0)
    assert con.execute("SELECT verdict FROM daily_readiness WHERE day = ?", [ill]).fetchone()[0] == "GREEN"
    got = {r.day: (r.verdict, r.frozen) for r in readiness.for_days(con, [ill, well], tmp_path)}
    assert got == {ill.isoformat(): ("AMBER", True), well.isoformat(): ("GREEN", True)}


def test_injury_does_not_lower_red(tmp_path, seed_db):
    con = seed_db.con
    seed(con, last=[(D0 - timedelta(days=i), 300, 30.0, 65) for i in range(1, 8)])
    (tmp_path / "injuries.md").write_text(COLD.replace("**resolved** (as of 2026-10-30).", "active"))
    g = readiness.judge(con, D0 - timedelta(days=1), tmp_path)
    assert g.verdict == "RED" and g.injury and len(g.reasons) >= 3
