"""`training schedule <command>` — the athlete's to-do app, whichever backend config.toml names.

    list   [--week WW-YYYY] [--done] [--all] [--json]   training-tagged tasks (--all: every tag)
    find   <text> [--done] [--json]                     title/notes contain text (any tag)
    add    --date YYYY-MM-DD [--time HH:MM] --title T [--notes N] [--tag X]
    move   <id> <YYYY-MM-DD> [--time HH:MM]
    edit   <id> [--title T] [--notes N]
    done   <id>
    rm     <id>
    sync   [--week WW-YYYY] [--dry-run]                 mirror the week plan (default: latest week);
                                                       workout.export = true also mirrors FIT workouts (ADR 0005)

Exit codes: 0 ok · 1 sync --dry-run found differences · 2 usage · 3 backend error.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta

from .. import config, plan, workout_fit
from . import BackendError, Task, backend, tag
from . import sync as sync_mod


def _week(arg: str | None) -> plan.Week:
    if arg:
        ww, yyyy = arg.split("-")
        y, w = int(yyyy), int(ww)
    else:
        latest = plan.latest_week()
        if latest is None:
            raise SystemExit("training schedule: no trainings/week-*.md")
        y, w = latest
    week = plan.load_week(y, w)
    if week is None:
        raise SystemExit(f"training schedule: trainings/week-{w:02d}-{y}.md not found")
    return week


def _export_workouts(week: plan.Week, dry_run: bool) -> int:
    """workout.export = true: mirror the week's @workout lines as FIT files too. 0 ok / in sync,
    1 dry-run differences, 2 unparseable spec (nothing written; the task sync still runs)."""
    if not config.get("workout.export"):
        return 0
    out = workout_fit.export_dir()
    d, errors = workout_fit.export_week(week, out, dry_run)
    for err in errors:
        print(f"workout export: {err}", file=sys.stderr)
    if errors:
        return 2
    if d:
        print(f"W{week.week:02d} {week.year} workouts{' (pending)' if dry_run else ''}:")
        print("\n".join(d.lines(out)))
    return 1 if d and dry_run else 0


def _print(tasks: list[Task], as_json: bool) -> None:
    if as_json:
        print(json.dumps([t.__dict__ for t in tasks], ensure_ascii=False, indent=1))
        return
    for t in sorted(tasks, key=lambda t: (t.date or "9999", t.time or "")):
        mark = "x" if t.done else " "
        when = f"{t.date or '—':10} {t.time or '':5}"
        print(f"[{mark}] {when} {t.title}  #{t.id}")


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="training schedule", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list")
    p.add_argument("--week")
    p.add_argument("--done", action="store_true")
    p.add_argument("--all", action="store_true")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("find")
    p.add_argument("text")
    p.add_argument("--done", action="store_true")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("add")
    p.add_argument("--date", required=True)
    p.add_argument("--time")
    p.add_argument("--title", required=True)
    p.add_argument("--notes", default="")
    p.add_argument("--tag", action="append")
    p = sub.add_parser("move")
    p.add_argument("id")
    p.add_argument("date")
    p.add_argument("--time")
    p = sub.add_parser("edit")
    p.add_argument("id")
    p.add_argument("--title")
    p.add_argument("--notes")
    for name in ("done", "rm"):
        sub.add_parser(name).add_argument("id")
    p = sub.add_parser("sync")
    p.add_argument("--week")
    p.add_argument("--dry-run", action="store_true")
    return ap


def main(argv: list[str]) -> int:
    a = _parser().parse_args(argv)
    try:
        be = backend()
        if a.cmd == "list":
            since = until = None
            if a.week:
                wk = _week(a.week)
                mon = plan.week_monday(wk.year, wk.week)
                since, until = mon, mon + timedelta(days=6)
            tasks = be.list(done=a.done, since=since, until=until)
            tasks = [t for t in tasks if (a.all or tag() in t.tags)
                     and (since is None or (t.date and since.isoformat() <= t.date <= until.isoformat()))]
            _print(tasks, a.json)
        elif a.cmd == "find":
            q = a.text.casefold()
            _print([t for t in be.list(done=a.done) if q in t.title.casefold() or q in t.notes.casefold()], a.json)
        elif a.cmd == "add":
            date.fromisoformat(a.date)
            t = be.add(Task(title=a.title, date=a.date, time=a.time, notes=a.notes, tags=a.tag or [tag()]))
            print(f"added #{t.id} {t.date} {t.title}")
        elif a.cmd == "move":
            date.fromisoformat(a.date)
            be.update(a.id, date=a.date, time=a.time)
            print(f"moved #{a.id} -> {a.date}")
        elif a.cmd == "edit":
            be.update(a.id, title=a.title, notes=a.notes)
            print(f"edited #{a.id}")
        elif a.cmd == "done":
            be.complete(a.id)
            print(f"done #{a.id}")
        elif a.cmd == "rm":
            be.delete(a.id)
            print(f"deleted #{a.id}")
        elif a.cmd == "sync":
            week = _week(a.week)
            rc = _export_workouts(week, a.dry_run)
            if be.name == "markdown":
                print("schedule.backend = markdown: the week plan is the schedule, nothing to sync")
                return rc
            if week.legacy:
                print(f"week-{week.week:02d}-{week.year}.md is a Legacy-Plan — not synced", file=sys.stderr)
                return 2
            mon = plan.week_monday(week.year, week.week)
            d = sync_mod.diff(week, be.list(done=True, since=mon, until=mon + timedelta(days=6)), tag())
            label = f"W{week.week:02d} {week.year} ({be.name})"
            if not d:
                print(f"{label}: schedule matches plan")
                return rc
            if a.dry_run:
                print(f"{label}: {len(d.lines())} change(s) pending")
                print("\n".join(d.lines()))
                return 1
            print(f"{label}:")
            print("\n".join(sync_mod.apply(d, be)))
            return rc
    except BackendError as e:
        print(f"training schedule: {e}", file=sys.stderr)
        return 3
    except ValueError as e:
        print(f"training schedule: {e}", file=sys.stderr)
        return 2
    return 0
