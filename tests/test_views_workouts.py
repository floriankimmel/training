"""Einheiten list (training/views/workouts.py) + Einheit-Detail (training/views/workout.py)."""
from datetime import date, datetime, timedelta, timezone

import duckdb
import pytest

from training.repo import ROOT
from training.view import ViewCtx, connect
from training.views import workout, workouts

TODAY = date(2026, 11, 29)


@pytest.fixture
def db():
    """In-memory DB with the activity/lap/record columns both views read."""
    con = duckdb.connect(":memory:")
    con.execute("SET TimeZone = 'Europe/Vienna'")
    con.execute("""CREATE TABLE activities (id BIGINT, start_time TIMESTAMPTZ, sport VARCHAR, sub_sport VARCHAR,
        distance_m DOUBLE, timer_s DOUBLE, elapsed_s DOUBLE, avg_hr INTEGER, max_hr INTEGER, avg_power INTEGER,
        max_power INTEGER, avg_cadence INTEGER, total_ascent INTEGER, total_descent INTEGER, calories INTEGER,
        avg_speed DOUBLE)""")
    con.execute("""CREATE TABLE laps (activity_id BIGINT, lap_index INTEGER, distance_m DOUBLE, timer_s DOUBLE,
        avg_hr INTEGER, max_hr INTEGER, avg_power INTEGER)""")
    con.execute("""CREATE TABLE records (activity_id BIGINT, ts TIMESTAMPTZ, distance_m DOUBLE, hr INTEGER,
        power INTEGER, speed DOUBLE, altitude DOUBLE)""")
    con.execute("CREATE TABLE daily_metrics (day DATE, resting_hr INTEGER)")

    def add(aid, start, sport, secs, km=0.0, hr=140, sub=None, pause_at=None, pause_s=0):
        t0 = datetime.fromisoformat(start).replace(tzinfo=timezone.utc)
        el = secs + pause_s
        con.execute("INSERT INTO activities VALUES (?,?,?,?,?,?,?,?,?,NULL,NULL,80,10,8,300,?)",
                    [aid, t0, sport, sub, km * 1000, secs, el, hr, hr + 10, (km * 1000 / secs) if km else None])
        v = (km * 1000 / secs) if km else None
        pa = secs if pause_at is None else pause_at
        con.execute("""INSERT INTO records SELECT ?, ? + to_seconds(i + CASE WHEN i >= ? THEN ? ELSE 0 END),
                       ? * i / ?, ?, 200, ?, 100.0 + i % 7 FROM range(?) t(i)""",
                    [aid, t0, pa, pause_s, km * 1000, secs, hr, v, secs])

    return con, add


def ctx(con):
    return ViewCtx(root=ROOT, con=con, today=TODAY)


def test_list_without_db():
    out = workouts.view(ViewCtx(root=ROOT, con=None, today=TODAY))
    assert out["rows"] == [] and out["stats"]["sessions"] == 0 and out["range"] == "90d"
    assert len(out["heatmap"]) == 90 and out["heatmap"][-1]["date"] == TODAY
    assert out["usual"] is None and out["prevStats"] is None


def test_detail_without_db_and_bad_id():
    assert workout.view(ViewCtx(root=ROOT, con=None, today=TODAY), id="5")["found"] is False
    assert workout.view(ViewCtx(root=ROOT, con=None, today=TODAY), id="abc")["found"] is False


def test_list_filters_fragments_and_classifies(db):
    con, add = db
    add(1, "2026-11-20 07:00:00", "running", 1800, km=5.0)
    add(2, "2026-11-20 07:40:00", "running", 120, km=0.4)            # GPS fragment
    add(3, "2026-11-21 18:00:00", "generic", 1200, sub="generic")     # Kraft
    add(4, "2026-11-22 10:00:00", "cycling", 3600, km=30.0)
    add(5, "2026-11-23 10:00:00", "training", 1800, sub="yoga")       # other
    out = workouts.view(ctx(con), range="30d")
    assert [r["id"] for r in out["rows"]] == [5, 4, 3, 1]
    by = {r["id"]: r for r in out["rows"]}
    assert by[1]["sport"] == "run" and by[1]["key"] == 5.0 and by[1]["second"] == 6.0       # 6:00 /km
    assert by[4]["sport"] == "bike" and by[4]["second"] == 30.0                               # km/h
    assert by[3]["sport"] == "strength" and by[3]["key"] == 20.0 and by[3]["second"] == 140   # min, Ø HF
    assert by[5]["sport"] == "other" and by[5]["sportLabel"] == "Yoga"
    assert out["stats"]["sessions"] == 4 and out["stats"]["runKm"] == 5.0
    assert all(r["trimp"] and r["trimp"] > 0 for r in out["rows"])
    assert out["stats"]["trimp"] == round(sum(r["trimp"] for r in out["rows"])) or abs(
        out["stats"]["trimp"] - sum(r["trimp"] for r in out["rows"])) <= 2
    run_only = workouts.view(ctx(con), sport="run")
    assert [r["id"] for r in run_only["rows"]] == [1] and run_only["counts"]["all"] == 4


def test_trend_is_last_same_sport_sessions(db):
    con, add = db
    for i in range(10):
        add(10 + i, f"2026-11-{10 + i:02d} 07:00:00", "running", 600, km=2.0 + i)
    rows = workouts.view(ctx(con))["rows"]
    assert rows[0]["trend"] == [float(v) for v in range(4, 12)]  # 8 values, newest last


def test_heatmap_weekly_and_usual(db):
    con, add = db
    add(1, "2026-11-25 07:00:00", "running", 1800, km=5.0)
    add(2, "2026-11-25 18:00:00", "generic", 1200, sub="generic")
    add(3, "2026-11-05 07:00:00", "running", 3600, km=10.0)   # previous 7d periods
    add(4, "2026-10-29 07:00:00", "running", 1800, km=5.0)
    out = workouts.view(ctx(con), range="7d")
    assert len(out["heatmap"]) == 7 and out["from"] == date(2026, 11, 23)
    wed = next(c for c in out["heatmap"] if c["date"] == date(2026, 11, 25))
    assert [i["id"] for i in wed["items"]] == [1, 2] and wed["minutes"] == 50 and wed["trimp"] > 0
    wk = out["weekly"][-1]
    assert wk["monday"] == date(2026, 11, 23) and wk["minutes"]["run"] == 30 and wk["minutes"]["strength"] == 20
    assert out["prevStats"] is None                       # nothing in the 7 days before
    assert out["usual"]["sessions"] == 1.0 and out["usual"]["runKm"] == 7.5   # mean of the 2 periods with data
    runs = workouts.view(ctx(con), range="7d", sport="run")
    assert runs["weekly"][-1]["minutes"]["strength"] == 0 and runs["stats"]["sessions"] == 1


def test_legacy_and_unknown_range(db):
    con, add = db
    add(1, "2026-11-25 07:00:00", "running", 1800, km=5.0)
    assert workouts.view(ctx(con), range="6w")["days"] == 42
    assert workouts.view(ctx(con), range="bogus")["range"] == "90d"
    assert workouts.view(ctx(con), range="all")["days"] == 5


def test_parse_feedback_ownership():
    from training.feedback import parse_feedback
    fb = workouts.FeedbackLookup(None)
    text = ("## 2026-11-26 - Recovery Run Z1 - Thursday Analyse\n### 🎯 **Bewertung: A**\nok\n\n"
            "## 2026-11-26 - Kraft Tag 3 - Thursday Analyse\n### 🎯 **Bewertung: B**\n")
    fb._files[(2026, 48)] = [f.to_dict() for f in parse_feedback(text)]
    assert fb.best(date(2026, 11, 26), "run")["rating"] == "A"
    assert fb.best(date(2026, 11, 26), "strength")["rating"] == "B"
    assert fb.best(date(2026, 11, 26), "bike") is None
    assert workouts.rating_tone("A−") == "g" and workouts.rating_tone("C") == "y" and workouts.rating_tone(None) == "n"


def test_detail_laps_synthetic_tail_and_pauses(db):
    con, add = db
    add(7, "2026-11-22 08:00:00", "running", 4000, km=10.0, pause_at=2000, pause_s=60)
    con.execute("INSERT INTO laps VALUES (7, 0, 5000, 2000, 140, 150, 200)")   # .fit lap covers only half
    out = workout.view(ctx(con), id="7")
    assert out["found"] and out["sport"] == "run"
    laps = out["laps"]
    assert len(laps) == 2 and laps[1]["synthetic"] and abs(laps[1]["km"] - 5.0) < 0.05
    assert abs(laps[1]["secs"] - 2000) <= 2  # pause gap excluded
    assert out["lapsCoverFull"] is True
    assert [p["durSec"] for p in out["pauses"]] == [61]
    assert sum(z["secs"] for z in out["zones"]) == 4000
    assert len(out["series"]["t"]) == workout.CHART_POINTS and out["series"]["alt"]
    assert out["summary"]["pace"] == round(4000 / 60 / 10, 2)
    assert out["decoupling"] is not None  # >= 60 min run
    # laps placed on the chart (elapsed minutes): split at 5 km ≈ 2000 s, tail ends at the last record
    assert laps[0]["tStart"] == 0 and abs(laps[0]["tEnd"] - 2000 / 60) < 1 and laps[1]["tStart"] == laps[0]["tEnd"]
    assert abs(laps[1]["tEnd"] - out["series"]["t"][-1]) < 0.01
    assert out["series"]["power"] and out["series"]["km"]
    c = out["compliance"]   # repo plan may or may not have a run that day
    assert c["doneMin"] == round(4000 / 60, 1) and c["planned"] == (out["plan"] is not None)
    assert c["status"] == ("unplanned" if not c["planned"] else c["status"])


def test_place_laps_by_time_without_distance():
    laps = [{"km": None, "secs": 600}, {"km": None, "secs": 600}]
    workout.place_laps(laps, {"t": [0, 5, 10, 15, 20], "km": []})
    assert [(l["tStart"], l["tEnd"]) for l in laps] == [(0.0, 10.0), (10.0, 20.0)]


def test_detail_neighbours(db):
    con, add = db
    add(1, "2026-11-20 07:00:00", "running", 1800, km=5.0)
    add(2, "2026-11-21 07:00:00", "running", 120, km=0.3)   # fragment, skipped
    add(3, "2026-11-22 07:00:00", "cycling", 1800, km=15.0)
    out = workout.view(ctx(con), id="3")
    assert out["prev"]["id"] == 1 and out["next"] is None and out["series"]["pace"]


def test_real_repo_smoke():
    con = connect(ROOT)
    if con is None:
        pytest.skip("no DB")
    try:
        c = ViewCtx(root=ROOT, con=con, today=date.today())
        lst = workouts.view(c, range="3m")
        assert lst["dbOk"] and isinstance(lst["rows"], list)
        if lst["rows"]:
            d = workout.view(c, id=str(lst["rows"][0]["id"]))
            assert d["found"]
    finally:
        con.close()
