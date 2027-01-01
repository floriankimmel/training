from datetime import date, datetime, timedelta, timezone

import duckdb
import pytest

from training import readiness, rules, session, workout, zones

ZS = zones.parse_zones("""## Zones — Laufen
| – | AR | bis 124 |
| Z1 | a | 125–142 |
| Z2 | b | 143–152 |
| Z3 | c | 153–160 |
| Z4 | d | 161–179 |
| Z5 | e | 180+ |
""")
CFG = rules.load()["session"]
SPEC = "@workout run warmup=time:10min@hr:119-129 2x(work=time:5min@hr:153-160;rec=time:2min@hr:125-142) cooldown=time:5min"


def steps(spec):
    w = workout.parse(spec)
    return w.flat(), session.roles(w, ZS)


def test_roles():
    assert steps(SPEC)[1] == ["other", "work", "other", "work", "other", "other"]
    assert steps("@workout run time:40min@hr:125-138")[1] == ["steady"]
    assert steps("@workout run warmup=time:10min time:20min@hr:153-160")[1] == ["other", "work"]


def test_match_laps():
    s = steps(SPEC)[0]
    full = [(600, 1), (300, 1), (120, 1), (300, 1), (120, 1), (300, 1)]
    assert session.match_laps(s, full) == 6
    assert session.match_laps(s, full[:3] + [(100, 1)]) == 4       # stopped inside the last rep
    assert session.match_laps(s, [(600, 1), (60, 1), (120, 1)]) == 0
    assert session.match_laps(s, [(1740, 1)]) == 0                 # one lap says nothing about the reps
    assert session.match_laps(s[:1], [(300, 1), (300, 1)]) == 1


def test_segment_uses_zone_cap_for_steady_and_alert_for_work():
    st, _ = steps("@workout run time:40min@hr:125-138")
    x = session.segment(1, "steady", st[0], [140] * 90 + [143] * 10, 100, 300, ZS, 60, "run")
    assert (x.target, x.over) == ([125, 142], 10.0)
    st, _ = steps(SPEC)
    x = session.segment(2, "work", st[1], [140] * 30 + [155] * 60 + [162] * 10, 100, 400, ZS, 60, "run")
    assert (x.target, x.in_target, x.over, x.ramp, x.steady) == ([153, 160], 60.0, 10.0, 30, [155, 162])


def make(shares, *, secs=300, start="12:00", minutes=50.0, kind="quality", role="work", over=0.0):
    segs = [session.Segment(i, role, "active", secs, 5.0, 155, 160, [153, 160], v, over) for i, v in enumerate(shares)]
    return session.Session("2026-12-01", start, "run", minutes, 8, 6.0, 140, 160, 1.0, {}, "x", 50, kind, segs)


@pytest.mark.parametrize("s,grade", [
    (make([85, 85]), "A"), (make([70, 70]), "B+"), (make([60]), "B"), (make([59]), "C"),
    (make([85], start="19:00"), "B+"), (make([85], minutes=30), "B+"), (make([85], minutes=30, start="20:00"), "B"),
    (make([85], secs=90), None),
    (make([90], role="steady", kind="easy", over=5), "A"), (make([90], role="steady", kind="easy", over=21), "C"),
    (make([90], role="steady", kind="easy", over=0, start="21:00"), "A"),
])
def test_grade(s, grade):
    session.judge(s, CFG)
    assert s.grade == grade


def test_fading_is_flagged():
    s = make([95, 70])
    session.judge(s, CFG)
    assert any("fällt" in f for f in s.flags)


def test_analyse_end_to_end(tmp_path, monkeypatch):
    (tmp_path / "zones.md").write_text("## Zones — Laufen\n" + "\n".join(
        f"| {n} | x | {r} |" for n, r in [("–", "bis 124"), ("Z1", "125–142"), ("Z2", "143–152"), ("Z3", "153–160"), ("Z4", "161+")]))
    (tmp_path / "trainings").mkdir()
    (tmp_path / "trainings/week-49-2026.md").write_text(f"# W49\n\n## Tuesday, 2026-12-01\n\n### Schwelle — 29min ⚡\n\n- `{SPEC}`\n- **Vert:** ~190 hm\n")
    con = duckdb.connect(":memory:")
    con.execute("""CREATE TABLE activities (id BIGINT, sport VARCHAR, start_time TIMESTAMPTZ, distance_m DOUBLE, timer_s DOUBLE, total_ascent DOUBLE);
        CREATE TABLE laps (activity_id BIGINT, lap_index INT, start_time TIMESTAMPTZ, timer_s DOUBLE, distance_m DOUBLE);
        CREATE TABLE records (activity_id BIGINT, ts TIMESTAMPTZ, hr INT, speed DOUBLE, altitude DOUBLE)""")
    t = t0 = datetime(2026, 12, 1, 11, tzinfo=timezone.utc)
    con.execute("INSERT INTO activities VALUES (1, 'running', ?, 5000, 1740, 0)", [t0])
    # the two work laps climb 0.1 m/s, every other lap is flat
    for i, (secs, hr, rise) in enumerate([(600, 125, 0), (300, 155, .1), (120, 130, 0), (300, 156, .1), (120, 130, 0), (300, 120, 0)]):
        con.execute("INSERT INTO laps VALUES (1, ?, ?, ?, ?)", [i, t, secs, secs * 3])
        con.execute("INSERT INTO records SELECT 1, ?::TIMESTAMPTZ + to_seconds(k), ?, 3, 200 + ? * k FROM range(?) r(k)",
                    [t, hr, rise, secs])
        t += timedelta(seconds=secs + 60)      # a pause after each lap must not shift the next one
    zones._md.cache_clear()
    s, = session.analyse(con, "2026-12-01", tmp_path)
    assert (s.kind, s.grade, s.in_target, s.start) == ("quality", "A", 100.0, "12:00")
    assert [x.hr_avg for x in s.segments] == [125, 155, 130, 156, 130, 120]
    assert [x.ascent for x in s.segments] == [0, 28, 0, 28, 0, 0]
    assert "| 2 work | 5:00 | 5:33 | 28 |" in "\n".join(session.describe(s))
    assert (s.vert, s.vert_planned) == (0, 190) and "Vert: 0 hm (Soll 190)" in session.describe(s)
    assert "Vert 0 von 190 hm (0 %)" in s.flags
    con.execute("DELETE FROM laps WHERE lap_index > 0")
    s, = session.analyse(con, "2026-12-01", tmp_path)
    assert s.grade is None and "passen nicht" in s.notes[0]
    assert session.describe(s)[-2] == "Notenvorschlag: keiner"
    assert "Feel" not in s.felt and "Energy" not in s.felt      # no grade, no metrics: nothing invented


@pytest.mark.parametrize("vert, planned, flag", [
    (192, 190, None), (171, 190, None), (162, 190, "Vert 162 von 190 hm (85 %)"),
    (None, 190, "Vert nicht messbar: keine Höhendaten in der .fit (Soll 190 hm)"), (0, None, None)])
def test_check_vert(vert, planned, flag):
    s = make([90])
    s.vert, s.vert_planned = vert, planned
    session.check_vert(s, CFG)
    assert s.flags == ([flag] if flag else [])


def ready(verdict, hrv=False, rhr=False, sleep=False, delta=0.0):
    return readiness.Readiness("2026-12-01", verdict, hrv, rhr, sleep, 40, 40, 0, 55 + delta, 55, 400, 400)


@pytest.mark.parametrize("r,fading,want", [
    (ready("GREEN"), False, {"Energy": "High", "Legs": "Fresh"}),
    (ready("GREEN", delta=1), True, {"Energy": "Moderate", "Legs": "Good"}),
    (ready("AMBER", sleep=True), False, {"Energy": "Low", "Legs": "Good"}),
    (ready("AMBER", rhr=True), False, {"Energy": "Moderate", "Legs": "Heavy"}),
    (ready("RED", hrv=True, rhr=True), False, {"Energy": "Low", "Legs": "Dead"}),
    (None, False, {}),
])
def test_estimate(r, fading, want):
    s = make([85])
    s.grade, s.zones = "A", {"Z1": 60.0, "Z3": 38.0, "Z4": 2.0}
    assert session.estimate(s, r, fading, rules.load()["felt"]) == {"Feel": "8", "Effort": "Moderate", **want}
