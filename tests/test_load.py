from datetime import date, timedelta

import pytest

from training import load

END = date(2026, 11, 29)


def week(*loads):
    """7 daily loads, oldest first, ending END."""
    return {END - timedelta(days=6 - i): v for i, v in enumerate(loads) if v}


def test_monotony_foster_rest_days_count_as_zero():
    mono, strain = load.monotony(week(100, 0, 100, 0, 100, 0, 100), END)
    # mean 57.1, pstdev 49.5 -> 1.15; strain = 400 * mono
    assert mono == pytest.approx(1.155, abs=0.01)
    assert strain == pytest.approx(400 * mono)


def test_monotony_high_when_every_day_alike():
    mono, _ = load.monotony(week(50, 55, 50, 55, 50, 55, 50), END)
    assert mono > load.MONOTONY_HIGH


def test_monotony_none_without_variation():
    assert load.monotony({}, END) == (None, None)
    assert load.monotony(week(*[40] * 7), END) == (None, None)


def test_acwr():
    daily = {END - timedelta(days=i): 10.0 for i in range(28)}
    assert load.acwr(daily, END) == pytest.approx(1.0)
    assert load.acwr({}, END) is None


def test_daily_trimp_per_sport(seed_db):
    seed_db.add_run(1, "2026-11-28 06:00", 600, 150, 3.0)
    rows = load.daily_trimp(seed_db.con, date(2026, 11, 22), END, rest=50, hmax=180)
    assert [(d, s, round(m)) for d, s, _, m in rows] == [(date(2026, 11, 28), "run", 10)]
    assert rows[0][2] > 0


def test_pmc_ewma_and_form_uses_previous_day():
    from datetime import date
    from training import load
    d0 = date(2026, 1, 1)
    rows = load.pmc({d0: 70.0}, d0, date(2026, 1, 3))
    assert rows[0]["form"] == 0.0                       # starts fresh
    assert rows[0]["ctl"] == round(70 / load.CTL_DAYS, 1)
    assert rows[0]["atl"] == 10.0                        # 70 / 7
    assert rows[1]["form"] == round(rows[0]["ctl"] - rows[0]["atl"], 1)
    assert rows[2]["trimp"] == 0.0 and rows[2]["atl"] < rows[1]["atl"]
