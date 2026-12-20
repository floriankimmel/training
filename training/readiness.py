"""Readiness (GLOSSARY.md, ADR 0002): the daily GREEN / AMBER / RED gate from Recovery-Flags.

Per day d, using only data up to d:
  HRV flag    3-day median HRV, robust z vs. the 30 days before d   <= HRV_Z
              robust z = (median 3d - median 30d) / (MAD_SCALE * MAD 30d)
  RHR flag    7-day mean resting HR minus the 30-day mean           >= RHR_DELTA bpm
  sleep flag  7-day mean sleep minus the 30-day mean                <= SLEEP_DEBT min
Verdict = number of flags: 0 GREEN, 1 AMBER, 2+ RED. Sleep entries <= 60 min are missing data.
HRV z >= HRV_Z_HIGH is no flag, only a note to check (measurement error / parasympathetic saturation).
Median + MAD (v3, ADR 0002): the nightly HRV scatters widely and mixes two measurement sources, so
single nights from the other source must not move the baseline or the 3-day value.

Injury override: a day inside an active injuries.md episode (onset..end, open end = still active) is
at least AMBER, whatever the signals say. HRV, resting HR and sleep often stay normal through a cold
or a broken toe. `gate` judges the signals only (this is what gets frozen); `judge` and `for_days`
apply the override at read time, so editing injuries.md never leaves stale frozen rows.

Missing days count as missing, never as 0: every mean/median runs over the days present. The RHR
7-day mean needs RHR_MIN_DAYS present days, else the signal has no data; the days of the window
without a value (e.g. today, not yet synced) are listed in `rhr_missing`.

Past days are frozen into `daily_readiness` (`python -m training readiness --freeze`, run by the
import pipeline); today is judged live. A frozen day is re-judged only when its own inputs changed.
"""
from __future__ import annotations

import argparse
import statistics
from dataclasses import asdict, dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import duckdb

from . import injuries
from .repo import DB, ROOT

ALGO_VERSION = 3
HRV_Z = -1.0
HRV_Z_HIGH = 2.0
MAD_SCALE = 1.4826   # MAD * 1.4826 = SD for normal data, so HRV_Z keeps its v2 meaning
RHR_DELTA = 4
RHR_DAYS = 7
RHR_MIN_DAYS = 4     # present days needed in the 7-day window
SLEEP_DEBT = -45
BASE_DAYS = 30
VERDICTS = ("GREEN", "AMBER", "RED")

SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_readiness (
  day           DATE PRIMARY KEY,
  verdict       VARCHAR,          -- GREEN | AMBER | RED | NULL (no data)
  hrv_flag      BOOLEAN,          -- NULL = not enough data for this signal
  rhr_flag      BOOLEAN,
  sleep_flag    BOOLEAN,
  hrv_3d        DOUBLE, hrv_base DOUBLE, hrv_z DOUBLE,   -- v3: hrv_3d / hrv_base are medians
  rhr_7d        DOUBLE, rhr_base DOUBLE,
  sleep_7d      DOUBLE, sleep_30d DOUBLE,
  sleep_min     INTEGER,          -- the day's own inputs, to detect late corrections
  hrv_night_avg DOUBLE,
  resting_hr    INTEGER,
  algo_version  INTEGER,
  judged_at     TIMESTAMPTZ,
  hrv_mad       DOUBLE,           -- v3: scaled MAD of the 30-day HRV baseline
  rhr_missing   DATE[]            -- v3: days of the RHR 7-day window without a value
)"""
COLUMNS = ("day, verdict, hrv_flag, rhr_flag, sleep_flag, hrv_3d, hrv_base, hrv_z, rhr_7d, rhr_base, "
           "sleep_7d, sleep_30d, sleep_min, hrv_night_avg, resting_hr, algo_version, judged_at, hrv_mad, rhr_missing")


def median_mad(values: list[float]) -> tuple[float | None, float | None]:
    """(median, MAD_SCALE * median absolute deviation); (None, None) without values."""
    if not values:
        return None, None
    med = statistics.median(values)
    return med, MAD_SCALE * statistics.median(abs(v - med) for v in values)


@dataclass
class Readiness:
    day: str
    verdict: str | None
    hrv_flag: bool | None
    rhr_flag: bool | None
    sleep_flag: bool | None
    hrv_3d: float | None
    hrv_base: float | None
    hrv_z: float | None
    rhr_7d: float | None
    rhr_base: float | None
    sleep_7d: float | None
    sleep_30d: float | None
    hrv_mad: float | None = None
    rhr_missing: list[str] = field(default_factory=list)   # ISO days of the RHR window without a value
    frozen: bool = False
    injury: str | None = None   # active injuries.md episode(s) on this day; set by with_injuries, never frozen

    @property
    def reasons(self) -> list[str]:
        out = [f"{self.injury} aktiv (injuries.md)"] if self.injury else []
        if self.hrv_flag:
            out.append(f"HRV 3d z={self.hrv_z:.1f}")
        if self.rhr_flag:
            out.append(f"RHR 7d +{self.rhr_7d - self.rhr_base:.0f}")
        if self.sleep_flag:
            out.append(f"sleep debt {self.sleep_7d - self.sleep_30d:.0f} min/night")
        return out

    @property
    def signals(self) -> list[str]:
        """One line per signal: value vs. baseline, distance to its threshold, flag state."""
        def state(flag):
            return "keine Daten" if flag is None else ("FLAG" if flag else "ok")
        mad = f" ± {self.hrv_mad:.1f}" if self.hrv_mad is not None else ""
        hrv = (f"HRV    3d-Median {self.hrv_3d:.1f} vs 30d-Median {self.hrv_base:.1f}{mad} (MAD) → "
               f"z {self.hrv_z:+.1f} (Flag ≤ {HRV_Z:+.1f})" if self.hrv_z is not None else "HRV    –")
        present = f" ({RHR_DAYS - len(self.rhr_missing)}/{RHR_DAYS} T)" if self.rhr_missing else ""
        rhr = (f"RHR    7d {self.rhr_7d:.1f}{present} vs 30d {self.rhr_base:.1f} → {self.rhr_7d - self.rhr_base:+.1f} bpm "
               f"(Flag ≥ +{RHR_DELTA})" if self.rhr_flag is not None else
               f"RHR    7d nur {RHR_DAYS - len(self.rhr_missing)}/{RHR_DAYS} T (min {RHR_MIN_DAYS})"
               if len(self.rhr_missing) > RHR_DAYS - RHR_MIN_DAYS else "RHR    –")
        sleep = (f"Schlaf 7d {self.sleep_7d:.0f} vs 30d {self.sleep_30d:.0f} min → "
                 f"{self.sleep_7d - self.sleep_30d:+.0f} min/Nacht (Flag ≤ {SLEEP_DEBT})"
                 if self.sleep_flag is not None else "Schlaf –")
        return [f"{line}: {state(f)}" for line, f in
                ((hrv, self.hrv_flag), (rhr, self.rhr_flag), (sleep, self.sleep_flag))]

    @property
    def notes(self) -> list[str]:
        """Not flags, do not change the verdict: unusual values and missing data worth a check."""
        out = []
        if self.hrv_z is not None and self.hrv_z >= HRV_Z_HIGH:
            out.append(f"HRV 3d z=+{self.hrv_z:.1f} ungewöhnlich hoch → prüfen (Messfehler/Sättigung), kein Flag")
        if self.rhr_missing:
            days = ", ".join(f"{d[8:10]}.{d[5:7]}." for d in self.rhr_missing)
            use = ("Ø 7d nur über vorhandene Tage" if len(self.rhr_missing) <= RHR_DAYS - RHR_MIN_DAYS
                   else f"weniger als {RHR_MIN_DAYS} Tage, kein Ruhepuls-Urteil")
            out.append(f"Ruhepuls fehlt {days} → {use} (Sync prüfen)")
        return out

    def to_dict(self) -> dict:
        return {**asdict(self), "reasons": self.reasons, "notes": self.notes}


def with_injuries(r: Readiness, episodes: list[injuries.Injury]) -> Readiness:
    """Raise the verdict to at least AMBER when an injuries.md episode is active on the day."""
    day = date.fromisoformat(r.day)
    active = injuries.explaining(episodes, day, day)
    if not active:
        return r
    verdict = "RED" if r.verdict == "RED" else "AMBER"
    return replace(r, verdict=verdict, injury=" + ".join(i.title for i in active))


def judge(con: duckdb.DuckDBPyConnection, day: date, root: Path = ROOT) -> Readiness:
    """The Readiness of `day`: the signal gate plus the injury override."""
    return with_injuries(gate(con, day), injuries.load(root))


def gate(con: duckdb.DuckDBPyConnection, day: date) -> Readiness:
    """Judge `day` from daily_metrics rows on or before it. Signals only, no injury override."""
    rb, sb, r, rn, s = con.execute("""
        WITH m AS (SELECT day, resting_hr AS rhr, CASE WHEN sleep_min > 60 THEN sleep_min END AS sleep
                   FROM daily_metrics WHERE day <= ?),
             base AS (SELECT avg(rhr) rb, avg(sleep) sb FROM m WHERE day BETWEEN ?::DATE - ? AND ?::DATE - 1)
        SELECT base.*, (SELECT avg(rhr) FROM m WHERE day > ?::DATE - ?),
               (SELECT count(rhr) FROM m WHERE day > ?::DATE - ?),
               (SELECT avg(sleep) FROM m WHERE day > ?::DATE - 7)
        FROM base""", [day, day, BASE_DAYS, day, day, RHR_DAYS, day, RHR_DAYS, day]).fetchone()
    hrv = con.execute("""SELECT day, hrv_night_avg FROM daily_metrics
                         WHERE hrv_night_avg IS NOT NULL AND day BETWEEN ?::DATE - ? AND ?""",
                      [day, BASE_DAYS, day]).fetchall()
    rhr_days = {d for (d,) in con.execute("""SELECT day FROM daily_metrics WHERE resting_hr IS NOT NULL
                                              AND day > ?::DATE - ? AND day <= ?""", [day, RHR_DAYS, day]).fetchall()}
    missing = [(day - timedelta(days=i)).isoformat() for i in range(RHR_DAYS - 1, -1, -1)
               if day - timedelta(days=i) not in rhr_days]
    hb, hmad = median_mad([v for d, v in hrv if d < day])
    h = median_mad([v for d, v in hrv if d > day - timedelta(days=3)])[0]
    z = (h - hb) / hmad if None not in (h, hb, hmad) and hmad else None
    hrv_flag = None if z is None else z <= HRV_Z
    if rn < RHR_MIN_DAYS:
        r = None
    rhr_flag = None if None in (r, rb) else (r - rb) >= RHR_DELTA
    sleep_flag = None if None in (s, sb) else (s - sb) <= SLEEP_DEBT
    flags = [f for f in (hrv_flag, rhr_flag, sleep_flag) if f is not None]
    verdict = VERDICTS[min(sum(flags), 2)] if flags else None
    return Readiness(day.isoformat(), verdict, hrv_flag, rhr_flag, sleep_flag,
                     h, hb, z, r, rb, s, sb, hrv_mad=hmad, rhr_missing=missing)


def ensure_schema(con: duckdb.DuckDBPyConnection) -> None:
    """Create the table; a v1 (tercile) table is dropped so the backfill re-judges every day, a v2 table
    gains the v3 columns (its rows are re-judged anyway: algo_version differs)."""
    cols = {c[0] for c in con.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'daily_readiness'").fetchall()}
    if cols and "verdict" not in cols:
        con.execute("DROP TABLE daily_readiness")
        cols = set()
    con.execute(SCHEMA)
    if cols and "hrv_mad" not in cols:
        con.execute("ALTER TABLE daily_readiness ADD COLUMN hrv_mad DOUBLE")
    if cols and "rhr_missing" not in cols:
        con.execute("ALTER TABLE daily_readiness ADD COLUMN rhr_missing DATE[]")


def freeze(con: duckdb.DuckDBPyConnection, today: date | None = None) -> tuple[int, int]:
    """Judge every past day not yet frozen (or frozen by an older algorithm); re-judge changed inputs."""
    ensure_schema(con)
    today = today or date.today()
    rows = con.execute("""
        SELECT m.day, m.sleep_min, m.hrv_night_avg, m.resting_hr,
               r.day IS NOT NULL AND r.algo_version = ?, r.sleep_min, r.hrv_night_avg, r.resting_hr
        FROM daily_metrics m LEFT JOIN daily_readiness r USING (day)
        WHERE m.day < ? ORDER BY m.day""", [ALGO_VERSION, today]).fetchall()
    new = rejudged = 0
    now = datetime.now(timezone.utc)
    for day, s, h, rh, frozen, fs, fh, frh in rows:
        if frozen and (s, h, rh) == (fs, fh, frh):
            continue
        if frozen:
            rejudged += 1
        else:
            new += 1
        g = gate(con, day)
        con.execute("DELETE FROM daily_readiness WHERE day = ?", [day])
        con.execute(f"INSERT INTO daily_readiness ({COLUMNS}) VALUES ({', '.join('?' * 19)})",
                    [day, g.verdict, g.hrv_flag, g.rhr_flag, g.sleep_flag, g.hrv_3d, g.hrv_base, g.hrv_z,
                     g.rhr_7d, g.rhr_base, g.sleep_7d, g.sleep_30d, s, h, rh, ALGO_VERSION, now,
                     g.hrv_mad, [date.fromisoformat(m) for m in g.rhr_missing]])
    return new, rejudged


def for_days(con: duckdb.DuckDBPyConnection, days: list[date], root: Path = ROOT) -> list[Readiness]:
    """Frozen row when present, else judged live (today, or not yet frozen). Injury override applied."""
    have = {c[0] for c in con.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'daily_readiness'").fetchall()}
    frozen: dict[date, Readiness] = {}
    if {"verdict", "hrv_mad", "rhr_missing"} <= have:
        for row in con.execute("""
                SELECT day, verdict, hrv_flag, rhr_flag, sleep_flag, hrv_3d, hrv_base, hrv_z,
                       rhr_7d, rhr_base, sleep_7d, sleep_30d, hrv_mad, rhr_missing
                FROM daily_readiness WHERE algo_version = ? AND day BETWEEN ? AND ?""",
                [ALGO_VERSION, min(days), max(days)]).fetchall():
            frozen[row[0]] = Readiness(row[0].isoformat(), *row[1:12], hrv_mad=row[12],
                                       rhr_missing=[m.isoformat() for m in row[13] or []], frozen=True)
    has_metrics = {r[0] for r in con.execute(
        "SELECT day FROM daily_metrics WHERE day BETWEEN ? AND ?", [min(days), max(days)]).fetchall()}
    episodes = injuries.load(root)
    return [with_injuries(frozen.get(d) or gate(con, d), episodes) for d in days if d in frozen or d in has_metrics]


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m training readiness")
    ap.add_argument("--freeze", action="store_true", help="freeze all unfrozen past days (writes the DB)")
    ap.add_argument("--day", help="judge one day live (YYYY-MM-DD), default today")
    a = ap.parse_args(argv)
    if a.freeze:
        con = duckdb.connect(str(DB))
        new, rejudged = freeze(con)
        con.close()
        print(f"Readiness: {new} day(s) frozen, {rejudged} re-judged (algo v{ALGO_VERSION})")
        return 0
    con = duckdb.connect(str(DB), read_only=True)
    g = judge(con, date.fromisoformat(a.day) if a.day else date.today())
    print(f"{g.day}: {g.verdict}" + (f" — {'; '.join(g.reasons)}" if g.reasons else ""))
    for line in g.signals + [f"⚠ {n}" for n in g.notes]:
        print(f"  {line}")
    return 0

