from datetime import date, timedelta

import pytest

from training import context, injuries, plan, plangate, readiness, rules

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


# ------------------------------------------------------------------ baseline week

CFG = rules.load()
PG = CFG["plangate"]
MON = date(2026, 12, 21)


def test_normal_week_skips_illness_and_deload():
    ill = [injuries.Injury("Cold", date(2026, 12, 13), date(2026, 12, 16))]        # Sun W50 .. Wed W51
    assert plangate.normal_week(MON, [], {}, PG) == date(2026, 12, 14)
    assert plangate.normal_week(MON, ill, {}, PG) == date(2026, 11, 30)
    assert plangate.normal_week(MON, [], {date(2026, 12, 14): "Deload"}, PG) == date(2026, 12, 7)
    always = [injuries.Injury("Toe", date(2026, 10, 1), None)]
    assert plangate.normal_week(MON, always, {}, PG) == date(2026, 12, 14)         # nothing normal in reach


@pytest.mark.parametrize("md,ref,err", [
    ("# W52", None, None),
    ("<!-- plangate-baseline: 49-2026 — Familie krank -->", date(2026, 11, 30), None),
    ("<!-- plangate-baseline: 49-2026 -->", None, "ohne Grund"),
    ("<!-- plangate-baseline: 40-2026 — alt -->", None, "4 Wochen"),
    ("<!-- plangate-baseline: 52-2026 — selbst -->", None, "4 Wochen"),
    ("<!-- plangate-baseline: 224 min -->", None, "unlesbar"),
    ("<!-- plangate-baseline: 60-2026 — x -->", None, "gibt es nicht"),
])
def test_marked_week(md, ref, err):
    got, msg = plangate.marked_week(md, MON, PG)
    assert got == ref and (msg is None if err is None else err in msg)


# ------------------------------------------------------------------ readiness + build plan

HARD = "- `@workout run warmup=time:15min@hr:119-129 3x(work=time:6min@hr:153-160;rec=time:2min@hr:119-142)`"
DRAFT = f"""# W52

## Tuesday, 2026-12-22

### Schwelle Z3 — 50min ⚡

{HARD}

## Thursday, 2026-12-24

### Aerobe Hügel 8×90s — 45min 🏃

- **Vert:** 120 hm
- `@workout run time:15min@hr:125-142 8x(work=time:90s@hr:135-150;rec=time:2min@hr:119-142)`

## Sunday, 2026-12-27

### Langer Lauf Z1 — 80min 🏃🏃

- **Vert:** ~50 hm
- `@workout run time:80min@hr:125-142`
"""


def items(md=DRAFT):
    return rules.items([plan.parse_week(md, 2026, 52)])


def ready(verdict):
    return readiness.Readiness("2026-12-21", verdict, *[None] * 10)


def levels(verdict, md=DRAFT):
    return [c[0] for c in plangate.readiness_checks(ready(verdict) if verdict else None, items(md), CFG)]


def test_readiness_levels():
    assert levels("GREEN") == ["PASS"]
    assert levels("AMBER") == ["WARN"]                       # Schwelle only, aerobic hills stay
    assert levels("RED") == ["FAIL", "FAIL"]
    assert levels(None) == ["WARN"]
    assert levels("AMBER", DRAFT.replace("Schwelle Z3", "Feldtest")) == ["FAIL"]
    assert levels("RED", DRAFT.replace(HARD, HARD + "\n<!-- lint-allow: readiness — Test -->")) == ["WARN", "FAIL"]


def test_build_plan_checks():
    cfg = {**CFG, "plangate": {**PG, "min_z3_min": 12, "min_hill_hm": 100}}
    pt = lambda phase="Build 1", lr=80, hm=170: context.LongRunPoint(52, phase, lr, hm)  # noqa: E731
    got = lambda p, md=DRAFT, v="GREEN": [c[0] for c in plangate.build_checks(items(md), p, v, cfg)]  # noqa: E731
    assert got(pt()) == ["PASS"] * 4
    assert got(pt(lr=90, hm=200)) == ["WARN", "WARN", "PASS", "PASS"]
    assert got(pt(), DRAFT.replace(HARD, "- x").replace("120 hm", "90 hm")) == ["PASS", "WARN", "WARN", "WARN"]
    assert got(pt("Deload")) == ["PASS", "PASS"] and got(None) == []
    assert got(pt(), v="RED") == ["PASS"] * 3                # no Z3 demanded when readiness forbids it


def test_evaluate_uses_the_normal_week_and_only_days_ahead(seed_db, tmp_path):
    (tmp_path / "trainings").mkdir()
    (tmp_path / "trainings/week-52-2026.md").write_text(DRAFT, encoding="utf-8")
    (tmp_path / "injuries.md").write_text("## 2026 — Cold\n- **Onset**: 2026-12-13\n- **Status**: resolved (as of 2026-12-16)\n", encoding="utf-8")
    seed_db.add_run(1, "2026-12-01 08:00", 180 * 60, 140, 3.0)
    seed_db.add_run(2, "2026-12-15 08:00", 60 * 60, 140, 3.0)
    for i in range(45):          # resting HR up by 10 and 3 h less sleep in the last week -> RED
        d, late = MON - timedelta(days=i), i < 7
        seed_db.con.execute("INSERT INTO daily_metrics VALUES (?, ?, ?, ?)", [d, 300 if late else 450, 40 + i % 3, 65 if late else 55])
    week = plan.load_week(2026, 52, tmp_path)
    g = plangate.evaluate(seed_db.con, week, tmp_path, MON)
    assert g.baseline_run == 180 and "W49" in g.checks[0][1]
    assert sum("keine Quality" in t for _, t in g.checks) == 2 and g.verdict == "FAIL"
    later = plangate.evaluate(seed_db.con, week, tmp_path, date(2026, 12, 23))
    assert sum("keine Quality" in t for _, t in later.checks) == 1
    stale = plangate.evaluate(seed_db.con, week, tmp_path, date(2026, 12, 25))
    assert any("nicht geprüft" in t for _, t in stale.checks)
