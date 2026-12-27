import importlib.util
import os
import sys
from pathlib import Path

# DuckDB looks for pandas on every parameterized execute. When it is not installed, Python searches the
# disk each time (~1 ms, tens of thousands of times per suite); None makes the import fail at once.
if importlib.util.find_spec("pandas") is None:
    sys.modules["pandas"] = None

# Tests run against a committed fixture athlete, never the private athlete repo or the real DB.
# Must happen before any `training` import (training.repo resolves ROOT/DB at import time).
_FIX = Path(__file__).resolve().parent / "fixtures"
os.environ["TRAINING_ATHLETE"] = str(_FIX / "athlete")
os.environ["TRAINING_DB"] = str(_FIX / "no-such.duckdb")

from datetime import datetime, timezone
from types import SimpleNamespace

import duckdb
import pytest


@pytest.fixture
def seed_db():
    """In-memory DuckDB with the columns the domain modules read, plus a helper to add runs."""
    con = duckdb.connect(":memory:")
    con.execute("""CREATE TABLE activities (id BIGINT, sport VARCHAR, start_time TIMESTAMPTZ, distance_m DOUBLE,
                   timer_s DOUBLE, avg_hr INTEGER, total_ascent DOUBLE)""")
    con.execute("CREATE TABLE records (activity_id BIGINT, ts TIMESTAMPTZ, hr INTEGER, speed DOUBLE)")
    con.execute("""CREATE TABLE daily_metrics (day DATE, sleep_min INTEGER, hrv_night_avg DOUBLE, resting_hr INTEGER)""")

    def add_run(aid: int, start: str, secs: int, hr: int, speed: float, km: float = 8.0, ascent: float | None = 0):
        t0 = datetime.fromisoformat(start).replace(tzinfo=timezone.utc)
        con.execute("INSERT INTO activities VALUES (?, 'running', ?, ?, ?, ?, ?)",
                    [aid, t0, km * 1000, secs, hr, ascent])
        # one statement, not executemany: row-by-row inserts made the suite take 80 s
        con.execute("INSERT INTO records SELECT ?, ?::TIMESTAMPTZ + to_seconds(i), ?, ? FROM range(?) r(i)",
                    [aid, t0, hr, speed, secs])

    return SimpleNamespace(con=con, add_run=add_run)
