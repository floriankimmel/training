from datetime import date

from training import pace


def test_all_bucket_and_zone_share(seed_db):
    seed_db.add_run(1, "2026-11-03 08:00", 1800, 130, 2.5)
    seed_db.add_run(2, "2026-12-03 08:00", 600, 155, 3.3)
    since, asof = date(2026, 11, 1), date(2026, 12, 27)
    p, = pace.pace_in_zone(seed_db.con, "Z1", since=since, asof=asof, bucket="all")
    assert (p.period, p.secs, p.runs, pace.fmt(p.pace)) == ("gesamt", 1800, 1, "6:40")
    share = pace.zone_share(seed_db.con, since, asof)
    assert (share["Z1"], share["Z3"], share["Z4"]) == (75.0, 25.0, 0.0)
    assert pace.zone_share(seed_db.con, date(2027, 1, 1), date(2027, 1, 2)) == {}
