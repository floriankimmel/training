from datetime import date

from training import plan, plangate

WEEK = """# Week 49, 2026

## Monday, 2026-11-30

### Easy — 50min 🏃

## Tuesday, 2026-12-01

### Rad — 60min 🚴

### ~~Lauf — 30min 🏃~~

## Wednesday, 2026-12-02

### Kraft Tag 1 — 30min 🏋️

## Sunday, 2026-12-06

### Long Run — 1h 10min 🏃
"""


def test_planned_minutes_skip_cancelled_and_strength():
    w = plan.parse_week(WEEK, 2026, 49)
    assert plangate.planned_minutes(w) == {"run": 120, "bike": 60}


def test_volume_cap_ten_percent():
    ok = plangate.check(110, 0, 100, {"run": 1.0}, 300)
    assert ok.checks[0][0] == "PASS"
    bad = plangate.check(115, 0, 100, {"run": 1.0}, 300)
    assert bad.checks[0][0] == "FAIL" and bad.verdict == "FAIL"


def test_acwr_cap():
    # projected 200 TRIMP, chronic (400 + 200) / 4 = 150 -> 1.33 > 1.3
    g = plangate.check(200, 0, 190, {"run": 1.0}, 400)
    assert g.acwr == g.projected_trimp / g.chronic
    assert g.checks[1][0] == "FAIL"
    assert plangate.check(200, 0, 190, {"run": 1.0}, 500).checks[1][0] == "PASS"   # 200/175 = 1.14


def test_low_chronic_only_warns_and_missing_baseline_warns():
    g = plangate.check(100, 0, None, {"run": 1.0}, 50)   # chronic 37.5 -> ACWR 2.7, but rebuild
    assert [c[0] for c in g.checks] == ["WARN", "WARN"] and g.verdict == "WARN"


def test_bike_minutes_count_into_projection():
    g = plangate.check(100, 60, 100, {"run": 1.0, "bike": 0.5}, 600)
    assert g.projected_trimp == 130


def test_from_db_baseline_is_last_weeks_runs(seed_db):
    mon = date(2026, 11, 30)
    for i, day in enumerate(["2026-11-24", "2026-11-26", "2026-11-29"]):
        seed_db.add_run(i, f"{day} 08:00", 3000, 140, 3.0)                  # 3 × 50 min
    g = plangate.from_db(seed_db.con, mon, {"run": 170.0, "bike": 0.0})
    assert g.baseline_run == 150 and g.checks[0][0] == "FAIL"               # +13 %
    assert plangate.from_db(seed_db.con, mon, {"run": 165.0, "bike": 0.0}).checks[0][0] == "PASS"
