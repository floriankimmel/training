from datetime import date

import pytest

from training import decoupling


def test_pa_hr_steady_run_is_coupled():
    ef1, ef2, pct = decoupling.pa_hr([(140, 3.0)] * 3600)
    assert ef1 == pytest.approx(ef2) and pct == pytest.approx(0.0)


def test_pa_hr_drift_when_hr_rises_at_same_pace():
    samples = [(140, 3.0)] * 600 + [(140, 3.0)] * 1500 + [(154, 3.0)] * 1500
    _, _, pct = decoupling.pa_hr(samples)
    assert pct == pytest.approx((1 - 140 / 154) * 100)   # ~9.1 % -> Drift
    assert pct >= decoupling.HIGH_PCT


def test_pa_hr_skips_warmup_and_standing():
    warmup = [(100, 2.0)] * 600                          # excluded by WARMUP_S
    stops = [(150, 0.5)] * 300                           # walking/standing: below MIN_SPEED
    _, _, pct = decoupling.pa_hr(warmup + [(140, 3.0)] * 1800 + stops + [(140, 3.0)] * 1800)
    assert pct == pytest.approx(0.0)


def test_pa_hr_too_short():
    assert decoupling.pa_hr([(140, 3.0)] * 1000) is None


def test_runs_only_long_ones_and_flat_flag(seed_db):
    seed_db.add_run(1, "2026-11-22 08:00", 3900, 140, 3.0, km=11.7, ascent=50)     # 65 min, flat
    seed_db.add_run(2, "2026-11-23 08:00", 2700, 140, 3.0)                         # 45 min: skipped
    seed_db.add_run(3, "2026-11-29 08:00", 3900, 140, 3.0, km=11.7, ascent=400)    # hilly
    got = decoupling.runs(seed_db.con, date(2026, 11, 20), date(2026, 11, 29))
    assert [(d.activity_id, d.flat, d.verdict) for d in got] == [(1, True, "gekoppelt"), (3, False, "gekoppelt")]
    assert "flach" in decoupling.describe(got[0])
