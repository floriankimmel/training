from datetime import date, timedelta
from pathlib import Path

from training.view import ViewCtx, run
from training.views import body, recovery

from training.repo import ROOT  # noqa: E402


def ctx(con=None, today=date(2026, 11, 29)):
    return ViewCtx(root=ROOT, con=con, today=today)


# ---------- recovery ----------

def test_recovery_without_db():
    out = recovery.view(ctx())
    assert out["gate"] is None and out["series"] == [] and out["dbOk"] is False
    assert out["range"] == 90


def test_recovery_seeded(seed_db):
    con = seed_db.con
    start = date(2026, 9, 1)
    for i in range(60):
        d = start + timedelta(days=i)
        bad = i >= 57  # last 3 nights: low HRV, high RHR
        con.execute("INSERT INTO daily_metrics VALUES (?, ?, ?, ?)",
                    [d, 420, 30.0 if bad else 50.0 + (i % 3), 62 if bad else 55])
    out = recovery.view(ctx(con), day="2026-10-30", range="30d")
    assert out["range"] == 30 and len(out["series"]) == 30 and len(out["strip"]) == 14
    g = out["gate"]
    assert g["flags"]["hrv"] is True and g["headline"] in ("Vorsicht", "Erholen")
    assert out["strip"][-1]["day"] == "2026-10-30"
    keys = {t["key"] for t in out["tiles"]}
    assert {"hrv", "rhr", "sleep"} <= keys and "deep" not in keys  # unpopulated columns hidden
    assert out["series"][-1]["hrvBase"] is not None
    short = recovery.view(ctx(con), day="2026-10-30", range="7d")
    assert len(short["series"]) == 7 and len(short["strip"]) == 14  # strip keeps 14 days


def test_rolling_and_baseline():
    d0 = date(2026, 1, 10)
    vals = {d0 - timedelta(days=i): float(i) for i in range(10)}
    assert recovery.rolling(vals, d0, 3) == 1.0          # 0,1,2
    mean, sd = recovery.baseline(vals, d0, 3)           # 1,2,3 (day itself excluded)
    assert mean == 2.0 and sd == 1.0
    assert recovery.rolling({}, d0, 7) is None


def test_pearson_and_text():
    xs = [1, 2, 3, 4, 5, 6]
    assert abs(recovery.pearson(xs, [2 * x for x in xs]) - 1) < 1e-9
    assert recovery.pearson(xs[:3], xs[:3]) is None
    assert recovery.describe_r(-0.6) == "starker negativer Zusammenhang"
    assert recovery.describe_r(0.05) == "kein Zusammenhang"


def test_clock_and_range():
    assert recovery.clock_min("23:30") == 330
    assert recovery.clock_min("00:30") == 390
    assert recovery.clock_min(None) is None
    assert recovery.parse_range("365") == 365       # legacy day links
    assert recovery.parse_range("1y") == 365
    assert recovery.parse_range("7d") == 7
    assert recovery.parse_range("7") == recovery.DEFAULT_RANGE == 90
    assert recovery.parse_range("x") == recovery.DEFAULT_RANGE


def test_recovery_real_repo():
    out = run("recovery", {})
    assert "gate" in out and "series" in out


# ---------- body ----------

def test_body_without_db():
    out = body.view(ctx())
    assert out["weight"] is None and out["nutrition"] is None
    assert out["fueling"]["targets"]  # fueling.md parsed from the repo
    assert out["range"] == 90


def test_linear_slope():
    assert body.linear_slope([(0, 1), (1, 2), (2, 3)]) == 1.0
    assert body.linear_slope([(0, 1), (1, 2)]) is None


FUEL_MD = """# Fueling
**Last updated**: 2026-08-20
- **Race Blend** (powder)

## Targets (carbs per hour)

| Session | Target | Note |
|---------|--------|------|
| Recovery runs | ~60 g/h | gut |
| **Long runs** | ~70 g/h | steady |

## Rules
- x
"""


def test_fueling_parse():
    f = body.fueling(FUEL_MD)
    assert [t["gph"] for t in f["targets"]] == [60, 70]
    assert body.long_run_gph(f["targets"]) == 70
    assert f["product"] == "Race Blend" and f["updated"] == "2026-08-20"
    assert body.fueling("")["targets"] == []


def test_athlete_profile():
    md = "## Basics\n\n- **Name**: X\n- **Experience**: **Advanced.** Long text.\n\n## Goals\n\n- **Primary 2026**: Race A. More.\n"
    p = body.athlete_profile(md)
    assert p["items"] == [{"key": "Experience", "value": "Advanced"}]
    assert p["goal"] == "Race A."


def test_body_seeded_nutrition(seed_db):
    con = seed_db.con
    con.execute("ALTER TABLE daily_metrics ADD COLUMN body_mass_kg DOUBLE")
    con.execute("ALTER TABLE activities ADD COLUMN calories DOUBLE")
    con.execute("CREATE TABLE nutrition_daily (date DATE, kcal DOUBLE, protein_g DOUBLE, carbs_g DOUBLE, fat_g DOUBLE)")
    today = date(2026, 11, 29)
    for i in range(10):
        d = today - timedelta(days=i)
        con.execute("INSERT INTO daily_metrics VALUES (?, 420, 50, 55, ?)", [d, 80.0 + i * 0.1])
    for i, kcal in enumerate([2400, 2500, 2600, 800]):
        con.execute("INSERT INTO nutrition_daily VALUES (?, ?, 160, 300, 80)", [today - timedelta(days=i + 1), kcal])
    out = body.view(ctx(con, today), range="30d")
    n = out["nutrition"]
    assert n["loggedDays"] == 4 and n["partialDays"] == 1      # 800 kcal < 50 % of median
    assert n["avg"]["kcal"] == 2500                             # partial day excluded
    assert abs(n["avg"]["proteinPerKg"] - 2.0) < 0.05
    unlogged = [p for p in n["days"] if p["day"] == today.isoformat()][0]
    assert unlogged["logged"] is False and unlogged["kcal"] is None  # no row = not logged, never 0
    assert out["weight"]["n"] == 10


def test_body_real_repo():
    out = run("body", {})
    assert "weight" in out and "fueling" in out
