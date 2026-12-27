from datetime import date

import duckdb
import pytest

from training import body, lint, rules, weekend

CFG, DAY, SAT = rules.load()["body"], date(2026, 12, 20), date(2026, 12, 19)
EVENING = ["17:00", "22:00"]


@pytest.fixture
def con():
    c = duckdb.connect(":memory:")
    c.execute("""CREATE TABLE daily_metrics (day DATE, body_mass_kg DOUBLE); INSERT INTO daily_metrics VALUES ('2026-12-10', 80);
        CREATE TABLE activities (sport VARCHAR, start_time TIMESTAMPTZ, timer_s DOUBLE, calories DOUBLE);
        CREATE TABLE nutrition_daily (date DATE, kcal DOUBLE, protein_g DOUBLE, carbs_g DOUBLE)""")
    return c


def test_nothing_logged_prints_nothing(con):
    assert body.lines(con, DAY, CFG) == []
    con.execute("DROP TABLE nutrition_daily")
    assert body.lines(con, DAY, CFG) == []


def test_few_days_give_no_verdict(con):
    con.execute("INSERT INTO nutrition_daily VALUES ('2026-12-19', 500, 10, 50)")
    out = body.lines(con, DAY, CFG)
    assert len(out) == 1 and "zu wenig" in out[0]


def test_deficit_protein_and_long_run_carbs(con):
    con.execute("INSERT INTO nutrition_daily SELECT DATE '2026-12-16' + CAST(i AS INTEGER), 1760, 80, 240 FROM range(4) t(i)")
    con.execute("INSERT INTO activities VALUES ('running', '2026-12-19 10:00:00+01', 6000, 2000)")
    text = "\n".join(body.lines(con, DAY, CFG))
    assert "Bilanz -500" in text and "⚠ Defizit" in text and "⚠ Protein" in text
    assert "⚠ Carbs am Tag vor dem langen Lauf 2026-12-19: 3.0 g/kg" in text


def ev(start, end, all_day=False):
    return {"calendar": "c", "title": "t", "allDay": all_day, "start": start, "end": end}


SA, SU = ev("2026-12-19T18:00", "2026-12-19T20:00"), ev("2026-12-20T16:00", "2026-12-20T17:30")


@pytest.mark.parametrize("events,level,word", [
    ([], "OK", "Sonntag"), ([SA], "OK", "Sonntag"), ([SU], "OK", "Samstag"), ([SA, SU], "WARN", "beide"),
    ([ev("2026-12-20T10:00", "2026-12-20T17:00"), ev("2026-12-20T00:00", "2026-12-20T23:59", True)], "OK", "Sonntag"),
])
def test_weekend(events, level, word):
    v = weekend.decide(events, SAT, EVENING)
    assert v.level == level and word in v.text


def test_calendar_table():
    head = "## Upcoming Events\n\n| Dates | T | L | R | S | N |\n|--|--|--|--|--|--|\n"
    row = "| {} | a | b | c | d | e |\n"
    assert lint.check_calendar(head + row.format("_(none scheduled yet)_")) == []
    assert lint.check_calendar(head + row.format("2026-12-24 – 2026-12-26 (W52)") + row.format("2027-01-03") + "\n## Next\n| x | y |") == []
    bad = lint.check_calendar(head + row.format("2027-01-03") + row.format("2026-12-26 – 2026-12-24") + row.format("KW38") + "| 2027-02-30 | a |\n")
    assert [w in b for w, b in zip(("ends before", "sort by", "KW38", "2027-02-30"), bad)] == [True] * 4 and len(bad) == 4


def test_unknown_threshold_in_athlete_file_fails(tmp_path):
    (tmp_path / "rules.toml").write_text("[session]\nlate_strat = ''\n")
    with pytest.raises(rules.RuleError):
        rules.load(tmp_path)
