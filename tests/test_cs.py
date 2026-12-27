from datetime import UTC, date, datetime, timedelta

import duckdb
import pytest

from training import course, cs, race

DAY = date(2026, 12, 13)


# ------------------------------------------------------------------ fit

def _efforts(speed: float, dprime: float) -> list[tuple[int, float]]:
    return [(t, speed * t + dprime) for t in cs.DURATIONS_S]


def test_fit_recovers_cs_and_dprime():
    f = cs.fit(_efforts(3.5, 200))
    assert f.cs == pytest.approx(3.5) and f.dprime == pytest.approx(200) and f.r2 == pytest.approx(1.0)
    assert f.n == len(cs.DURATIONS_S) and f.cs_pace == "4:46/km"


def test_fit_robust_to_one_submaximal_effort():
    efforts = _efforts(3.5, 200)
    efforts[-1] = (1200, 3.0 * 1200 + 200)          # 20 min only jogged
    f = cs.fit(efforts)
    assert f.cs == pytest.approx(3.5, abs=0.02) and f.dprime == pytest.approx(200, abs=10)
    assert f.r2 < 1.0


def test_fit_needs_min_points():
    assert cs.fit(_efforts(3.5, 200)[:cs.MIN_POINTS - 1]) is None


# ------------------------------------------------------------------ best efforts + storage

@pytest.fixture
def con():
    c = duckdb.connect(":memory:")
    c.execute("""CREATE TABLE activities (id BIGINT, sport VARCHAR, sub_sport VARCHAR, start_time TIMESTAMPTZ,
                 distance_m DOUBLE, total_ascent DOUBLE)""")
    c.execute("CREATE TABLE records (activity_id BIGINT, ts TIMESTAMPTZ, distance_m DOUBLE, altitude DOUBLE)")
    return c


def _run(con, aid, speeds, sub_sport=None, days_ago=5, climb=0.0):
    """speeds = [(secs, m/s)]; `climb` = metres of altitude gained per metre run."""
    t0 = datetime(2026, 12, 13, 8, tzinfo=UTC) - timedelta(days=days_ago)
    dists, d = [], 0.0          # one record per second
    for secs, v in speeds:
        for _ in range(secs):
            dists.append(d)
            d += v
    con.execute("INSERT INTO activities VALUES (?, 'running', ?, ?, ?, 0)", [aid, sub_sport, t0, d])
    con.execute("""INSERT INTO records SELECT ?, ?::TIMESTAMPTZ + to_seconds(i), d, 200 + d * ?
                   FROM (SELECT unnest(l) AS d, unnest(range(len(l))) AS i FROM (SELECT ?::DOUBLE[] AS l))""",
                [aid, t0, climb, dists])


def test_best_efforts_envelope_flat_outdoor_only(con):
    _run(con, 1, [(600, 3.0), (300, 4.0), (600, 3.0)])
    _run(con, 2, [(1500, 5.0)], sub_sport="treadmill")        # indoor: ignored
    _run(con, 3, [(1500, 5.0)], climb=-0.05)                  # downhill windows: ignored
    _run(con, 4, [(1500, 5.0)], days_ago=400)                 # outside lookback
    best = dict(cs.best_efforts(con, DAY))
    assert best[300] == pytest.approx(1200, abs=5)
    assert best[1200] == pytest.approx(300 * 4 + 900 * 3, abs=5)


def test_store_is_idempotent_per_day(con):
    efforts = _efforts(3.5, 200)
    assert cs.latest(con) is None                             # no table yet
    cs.store(con, cs.fit(efforts), efforts, DAY)
    cs.store(con, cs.fit(efforts), efforts, DAY)
    assert con.execute("SELECT count(*), max(n_points) FROM critical_speed").fetchone() == (1, 9)
    f, day = cs.latest(con)
    assert day == DAY and f.cs == pytest.approx(3.5)


# ------------------------------------------------------------------ D′ balance

def _profile(grades: list[tuple[float, float]]) -> course.Profile:
    """[(metres, grade)] -> 25 m step profile."""
    d, e = [0.0], [0.0]
    for metres, g in grades:
        for _ in range(round(metres / course.STEP_M)):
            d.append(d[-1] + course.STEP_M)
            e.append(e[-1] + course.STEP_M * g)
    return course.Profile(d, e, "GPX")


def test_balance_drains_above_cs_and_refills_below():
    p = _profile([(1000, 0.0)])
    seg = [course.Segment(0, len(p.dists) - 1, "Flach")]
    (low, end), = cs.balance(p, seg, 250, cs=3.5, dprime=200)     # 4 m/s for 250 s: 0.5 * 250 = 125 m
    assert end == pytest.approx(75) and low == end
    (_, end), = cs.balance(p, seg, 400, cs=3.5, dprime=200)       # below CS from full: stays full
    assert end == pytest.approx(200)


def test_climb_costs_more_and_descent_refills():
    p = _profile([(500, 0.0), (500, 0.10), (500, -0.10)])
    n = round(500 / course.STEP_M)
    segs = [course.Segment(0, n, "Flach"), course.Segment(n, 2 * n, "Anstieg"), course.Segment(2 * n, 3 * n, "Abstieg")]
    flat, climb, descent = cs.balance(p, segs, 270, cs=3.6, dprime=200)   # flat 3.7 m/s, just above CS
    assert climb[1] < flat[1] and descent[1] > climb[1]
    hold = cs.hold_pace_cost(p, segs[1], 270, cs=3.6)
    assert hold > 100                                           # 10 % at flat pace = far above CS
    assert cs.hold_flag("Anstieg", hold, 200).startswith("Pace halten zu teuer")
    assert cs.hold_flag("Flach", hold, 200) == ""


@pytest.mark.parametrize("low,flag", [(-1, "D′ leer: Plan zu schnell"), (40, "D′ knapp"), (150, "")])
def test_balance_flag(low, flag):
    assert cs.balance_flag(low, 200) == flag


def test_render_adds_dprime_section_and_climb_flag():
    p = _profile([(1000, 0.0), (1000, 0.10), (1000, -0.10)])
    out = race.render(p, 300, 280, dfit=cs.Fit(cs=3.4, dprime=150, r2=0.99, n=9))
    assert "## D′-Bilanz (Auszug)" in out and "CS 4:54/km" in out
    climb = next(line for line in out.splitlines() if "Anstieg" in line and "/km ·" in line)
    assert "Pace halten zu teuer" in climb
    assert "## D′-Bilanz" not in race.render(p, 300, 280)
