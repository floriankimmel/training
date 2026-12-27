"""Abgehakt ≠ trainiert: completed training Tasks without a matching recorded activity.

`python -m training verify [--days N] [--asof YYYY-MM-DD]` lists every run, bike or Kraft task in
the schedule (training.schedule backend) that was ticked off in the last N days but has no activity of that sport in
db/training.duckdb on its due day or its completion day. Footwork is never recorded, so it is skipped.

Output lines (scripts/auto-import.sh logs them, the Paperclip sync reports them):
    GAP:<due date> <title> (completed <date>, no <sport> activity)
    PENDING:<due date> <title> (…)  ticked off on or after the day of the last full .fit import: not judged yet
    OK:<n> completed Einheiten checked, all recorded
    WARN:<reason the check was skipped>
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta
from pathlib import Path

from . import plan, schedule
from .fitimport import STAMP
from .pace import TZ
from .repo import DB
from .schedule import Task

CARDIO = {"run": "running", "bike": "cycling"}
NOT_STRENGTH = {"running", "cycling", "walking", "hiking"}


def _matches(kind: str, sport: str) -> bool:
    return sport == CARDIO[kind] if kind in CARDIO else sport not in NOT_STRENGTH


def gaps(tasks: list[Task], activities: list[tuple[str, str]], since: date, until: date,
         tag: str, imported: date | None = None) -> tuple[int, list[str], list[str]]:
    """(checked, gap lines, pending lines). `activities` = (local ISO date, sport); each activity backs one task only.
    Unmatched tasks due or ticked off on/after `imported` (day of the last import) are pending, not gaps."""
    pool = list(activities)
    checked, out, pending = 0, [], []
    done = [t for t in tasks if t.done and tag in t.tags]
    for t in sorted(done, key=lambda t: t.date or ""):
        kind = plan.kind_from_emoji(t.title)
        due = t.date or ""
        if kind not in ("run", "bike", "strength") or not due or not since.isoformat() <= due <= until.isoformat():
            continue
        checked += 1
        hit = next((a for a in pool if a[0] in {due, t.done_date} and _matches(kind, a[1])), None)
        if hit:
            pool.remove(hit)
            continue
        what = CARDIO.get(kind, "strength")
        late = imported is not None and max(due, t.done_date or "") >= imported.isoformat()
        (pending if late else out).append(f"{due} {t.title} (completed {t.done_date or '?'}, no {what} activity)")
    return checked, out, pending


def last_import(stamp: Path = STAMP) -> date | None:
    """Day of the last complete .fit import; None (= judge everything) without a readable stamp."""
    try:
        return datetime.fromisoformat(stamp.read_text().strip()).date()
    except (OSError, ValueError):
        return None


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m training verify")
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--asof", default=date.today().isoformat())
    a = ap.parse_args(argv)
    until = date.fromisoformat(a.asof)
    since = until - timedelta(days=a.days - 1)

    try:
        tasks = schedule.backend().list(done=True, since=since, until=until)
    except schedule.BackendError as e:
        print(f"WARN:verify skipped — {e}")
        return 0
    try:
        import duckdb
        con = duckdb.connect(str(DB), read_only=True)
        acts = [(d.isoformat(), s) for d, s in con.execute(
            f"SELECT (start_time AT TIME ZONE '{TZ}')::date, sport FROM activities "
            f"WHERE (start_time AT TIME ZONE '{TZ}')::date BETWEEN ? AND ?",
            [since - timedelta(days=1), until + timedelta(days=1)]).fetchall()]
    except Exception as e:  # noqa: BLE001 — locked/missing DB means skip, never crash the sync
        print(f"WARN:verify skipped — {type(e).__name__}: {e}")
        return 0

    checked, found, pending = gaps(tasks, acts, since, until, schedule.tag(), last_import())
    for g in found:
        print(f"GAP:{g}")
    for p in pending:
        print(f"PENDING:{p}")
    if not found:
        print(f"OK:{checked - len(pending)} completed Einheiten checked, all recorded")
    return 0
