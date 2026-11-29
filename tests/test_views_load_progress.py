import json
from datetime import date, timedelta
from pathlib import Path

from training import pace
from training.repo import ROOT
from training.view import ViewCtx, _default, run
from training.views import load as lv
from training.views import progress as pv

TODAY = date(2026, 11, 29)   # Sunday


def ctx(con=None, root: Path = ROOT, today: date = TODAY) -> ViewCtx:
    return ViewCtx(root=root, con=con, today=today)


# ---------------------------------------------------------------- load: pure rules

def test_acwr_state_thresholds():
    assert lv.acwr_state(None, None)["key"] == "none"
    assert lv.acwr_state(0.5, 200)["key"] == "low"
    assert lv.acwr_state(1.0, 200)["key"] == "sweet"
    assert lv.acwr_state(1.4, 200)["key"] == "high"
    assert lv.acwr_state(1.6, 200)["key"] == "spike"
    assert "überhöht" in lv.acwr_state(1.6, 50)["text"]


def test_usual_and_usual_by_today():
    mon = date(2026, 11, 23)
    daily = {}
    for k in range(1, 5):          # 4 prior weeks: 10 on Monday, 20 on Sunday
        m = mon - timedelta(weeks=k)
        daily[m] = 10.0
        daily[m + timedelta(days=6)] = 20.0
    full, by_wed = lv.usual(daily, mon, weekday=2)
    assert full == 30.0
    assert by_wed == 10.0


def test_polarisation_bands():
    p = lv.polarisation({"Z0": 100, "Z1": 700, "Z2": 100, "Z3": 50, "Z4": 50})
    assert p == {"easy": 80.0, "mid": 15.0, "hard": 5.0, "secs": 1000}
    assert lv.polarisation({})["easy"] is None


def test_kind_mapping():
    assert [lv.kind(s) for s in ("running", "cycling", "training", "walking", None)] == \
        ["run", "bike", "strength", "other", "other"]


# ---------------------------------------------------------------- load: view

def test_weeks_for_range():
    assert [lv.weeks_for(d) for d in (7, 30, 90, 182, 365)] == [1, 5, 13, 26, 53]


def test_trimp_for_sport():
    rows = [(TODAY, "run", 50.0, 30.0), (TODAY, "bike", 20.0, 40.0), (TODAY, "other", 5.0, 20.0)]
    assert lv.trimp_for_sport(rows, "all") == rows
    assert [r[1] for r in lv.trimp_for_sport(rows, "run")] == ["run"]
    assert [r[1] for r in lv.trimp_for_sport(rows, "strength")] == ["other"]


def test_load_without_db():
    out = lv.view(ctx())
    assert out["weeks"] == 13 and len(out["history"]) == 13     # default 90d
    assert out["headline"]["state"]["key"] == "none" and out["pmc"] == []
    json.dumps(out, default=_default)


def test_load_range_param():
    assert lv.view(ctx(), range="30d")["weeks"] == 5
    assert lv.view(ctx(), range="1y")["range"]["days"] == 365
    assert lv.view(ctx(), range="bogus")["weeks"] == 13
    assert lv.view(ctx(), weeks="26")["weeks"] == 26           # legacy param still honoured


def test_load_with_seed_db(seed_db):
    for i in range(10):
        d = TODAY - timedelta(days=3 * i)
        seed_db.add_run(i + 1, f"{d.isoformat()}T07:00:00", 1800, 135, 2.8, km=5.0, ascent=40)
    out = lv.view(ctx(seed_db.con))
    cur = out["history"][-1]
    assert cur["current"] and cur["km"] > 0 and cur["trimp"]["run"] > 0
    assert cur["polar"]["easy"] == 100.0   # HR 135 = Z1
    time = next(m for m in out["weekVsUsual"]["metrics"] if m["key"] == "time")
    assert time["value"] > 0 and time["usual"] > 0
    assert out["headline"]["acwr"] is not None
    assert len(out["pmc"]) == 90 and out["pmc"][-1]["ctl"] > 0
    assert out["fitness"]["ctl"] == out["pmc"][-1]["ctl"]
    bike = lv.view(ctx(seed_db.con), sport="bike")
    assert bike["sport"] == "bike" and all(p["trimp"] == 0 for p in bike["pmc"])


def test_load_real_repo_smoke():
    out = run("load", {"range": "90d"})
    assert {"headline", "weekVsUsual", "history", "plangate", "polarisation", "pmc", "fitness"} <= out.keys()
    json.dumps(out, default=_default)


# ---------------------------------------------------------------- progress: pure rules

MD = """# B

## Race Results

| Date | Race | Time |
|------|------|------|
| 2026-10-18 | Vienna | DNS |
| 2025-10-26 | Cross | 50:00 |

_note_

## Test / Benchmark Runs

| Date | Type |
|---|---|
| 2026-03 | Long |

## Other
| x |
"""


def test_md_tables():
    t = pv.md_tables(MD, "Race Results")
    assert len(t) == 1 and t[0]["headers"] == ["Date", "Race", "Time"]
    assert t[0]["rows"][1] == ["2025-10-26", "Cross", "50:00"]
    assert pv.md_tables(MD, "Test / Benchmark Runs")[0]["rows"] == [["2026-03", "Long"]]
    assert pv.md_tables(MD, "Missing") == []


def test_predictions_newest_first(tmp_path):
    d = tmp_path / "race-predictions"
    d.mkdir()
    (d / "race-prediction-a-week-47-2025.md").write_text("# A\n*Race: Alpha*\n")
    (d / "race-prediction-b-week-03-2026.md").write_text("# B\n*Race: Beta*\n")
    out = pv.predictions(tmp_path)
    assert [p["race"] for p in out] == ["Beta", "Alpha"]
    assert pv.predictions(tmp_path / "nope") == []


def test_months_for_range():
    assert [pv.months_for(d) for d in (7, 30, 90, 182, 365, 730)] == [1, 1, 3, 6, 12, 24]


def test_compare_blocks():
    asof = TODAY

    def pt(k: int, p: float) -> pace.PacePoint:
        end = asof - timedelta(days=28 * k)
        return pace.PacePoint(f"{(end - timedelta(days=27)).isoformat()}..{end.isoformat()}", 900, 3, p)

    c = pv.compare([pt(6, 6.5), pt(3, 6.3), pt(0, 6.0)], asof)
    assert round(c["deltaSec"]) == -30
    assert pv.compare([pt(0, 6.0)], asof)["deltaSec"] is None


# ---------------------------------------------------------------- progress: view

def test_progress_without_db(tmp_path):
    out = pv.view(ctx(root=tmp_path))
    assert out["insights"] is None and out["feldtest"] is None and out["predictions"] == []
    out = pv.view(ctx())   # real repo files, no DB
    assert out["schwelle"] is not None
    json.dumps(out, default=_default)


def test_progress_with_seed_db(seed_db):
    for i in range(6):
        d = TODAY - timedelta(days=4 * i)
        seed_db.add_run(i + 1, f"{d.isoformat()}T07:00:00", 4000, 135, 2.8, km=11.0, ascent=0)
    out = pv.view(ctx(seed_db.con))
    z1 = next(z for z in out["zoneCompare"] if z["zone"] == "Z1")
    assert z1["recent"] is not None
    assert out["decoupling"]["runs"]       # 66-min runs qualify
    assert pv.view(ctx(seed_db.con), range="30d")["months"] == 1
    assert pv.view(ctx(seed_db.con), months="24")["months"] == 24   # legacy param


def test_progress_real_repo_smoke():
    out = run("progress", {"range": "1y"})
    assert out["months"] == 12 and out["range"]["days"] == 365
    assert {"insights", "blocks", "zoneTrend", "decoupling", "predictions"} <= out.keys()
    json.dumps(out, default=_default)


def test_load_without_repo_files(tmp_path, seed_db):
    out = lv.view(ctx(seed_db.con, root=tmp_path))
    assert out["zones"] == [] and out["progression"] is None and out["plangate"] == []
