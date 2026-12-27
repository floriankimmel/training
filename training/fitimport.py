"""`training import`: HealthFit (+ opt-in Garmin) .fit files → db/training.duckdb, in one step.

Wraps db/import_fit.py (idempotent, dedups by start time) and the iCloud gotcha: new files
arrive as "dataless" placeholders that processes spawned by Claude Code / Paperclip cannot
read (EDEADLK), so they are downloaded with `brctl download` first and awaited.

  training import                   today's files (HealthFit names start with YYYY-MM-DD)
  training import --date 2026-12-12 one day
  training import --all             whole folder(s); used by scripts/auto-import.sh
"""
from __future__ import annotations

import argparse
import os
import stat
import subprocess
import sys
import time
from datetime import date, datetime
from pathlib import Path

from . import config
from .repo import DB, ENGINE

IMPORTER = ENGINE / "db" / "import_fit.py"
STAMP = DB.parent / ".last-fit-import"   # local time of the last complete --all import (read by training.verify)


def is_dataless(p: Path) -> bool:
    return bool(os.stat(p).st_flags & stat.SF_DATALESS)


def materialize(files: list[Path], wait_s: float, poll_s: float = 5) -> list[Path]:
    """Ask iCloud to download placeholders; return those still dataless after `wait_s`."""
    pending = [f for f in files if is_dataless(f)]
    if not pending:
        return []
    print(f"iCloud: downloading {len(pending)} dataless file(s)", file=sys.stderr)
    for f in pending:
        subprocess.run(["brctl", "download", str(f)], capture_output=True)
    deadline = time.monotonic() + wait_s
    while pending and time.monotonic() < deadline:
        time.sleep(poll_s)
        pending = [f for f in pending if is_dataless(f)]
    return pending


def select(folders: list[Path], day: str | None) -> list[Path]:
    pat = f"{day}*.fit*" if day else "*.fit*"
    return sorted(f for d in folders if d.is_dir() for f in d.glob(pat))


def show_day(day: str) -> None:
    import duckdb
    con = duckdb.connect(str(DB), read_only=True)
    con.execute(f"SET TimeZone = '{config.TZ}'")
    rows = con.execute(
        "SELECT strftime(start_time, '%H:%M'), sport, sub_sport, round(timer_s / 60, 1), avg_hr, max_hr, calories "
        "FROM activities WHERE CAST(start_time AS DATE) = ? ORDER BY start_time", [day]).fetchall()
    print(f"\nDB {day}:" if rows else f"\nDB {day}: no activity")
    for r in rows:
        print(f"  {r[0]}  {r[1]}/{r[2]}  {r[3]} min  HF Ø{r[4]} max {r[5]}  {r[6]} kcal")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="training import", description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--date", help="YYYY-MM-DD (default: today)")
    g.add_argument("--all", action="store_true", help="every file in the folder(s)")
    ap.add_argument("--wait", type=float, default=120, help="max seconds to wait for iCloud downloads")
    a = ap.parse_args(argv)

    day = None if a.all else (a.date or date.today().isoformat())
    folders = [config.fit_dir()]
    if config.get("garmin.pull"):
        folders.append(Path(os.path.expanduser(config.get("data.garmin_dir"))))
    if not folders[0].is_dir():
        print(f"HealthFit folder missing: {folders[0]} (config data.fit_dir)", file=sys.stderr)
        return 1

    files = select(folders, day)
    if not files:
        print(f"no .fit for {day} in {folders[0]} — open HealthFit on the iPhone to export, then rerun")
        return 0
    started = datetime.now()
    if still := materialize(files, a.wait):
        print("iCloud: still dataless: " + ", ".join(f.name for f in still), file=sys.stderr)

    rc = 0
    for i, d in enumerate(folders):   # fit_dir = HealthFit → source tag; garmin_dir keeps the file's manufacturer
        targets = ([str(d)] if d.is_dir() else []) if a.all else [str(f) for f in files if f.parent == d]
        if targets:
            tag = ["--source", "healthfit"] if i == 0 else []
            rc |= subprocess.run([sys.executable, str(IMPORTER), *targets, "--db", str(DB), *tag]).returncode
    if a.all and rc == 0 and not still:
        STAMP.write_text(started.isoformat(timespec="seconds") + "\n")
    if day and rc == 0:
        show_day(day)
    return rc
