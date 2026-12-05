"""`training workout export` — week plan `@workout` lines as FIT workout files for Garmin watches (ADR 0005).

    export [--week WW-YYYY] [--out DIR] [--dry-run]   default: latest week, workout.export_dir

One `YYYY-MM-DD-<slug>.fit` per run/bike Einheit (rest/cancelled/strength: none). Files of the same week
that are no longer in the plan are deleted, unchanged files are not rewritten — the folder mirrors the
plan like the schedule backend does. Copy the files to the watch's `GARMIN/NewFiles/`.

Exit codes: 0 ok · 1 --dry-run found differences · 2 usage / unparseable spec (nothing written).
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
import unicodedata
import zlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config, plan, workout
from .repo import ROOT
from .schedule import sync

_INTENSITY = {"warmup": "WARMUP", "active": "ACTIVE", "recovery": "RECOVERY", "cooldown": "COOLDOWN"}
_SPORT = {"run": "RUNNING", "bike": "CYCLING"}
_FILE = re.compile(r"(\d{4}-\d{2}-\d{2})-.+\.fit")


def export_dir(root: Path = ROOT) -> Path:
    p = Path(os.path.expanduser(config.get("workout.export_dir", root)))
    return p if p.is_absolute() else root / p


def _slug(title: str) -> str:
    s = unicodedata.normalize("NFKD", title.replace("×", "x")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40] or "workout"


def _plain(title: str) -> str:
    return re.sub(r"[*`~_]", "", title).strip()


def encode(w: workout.Workout, name: str, day: str) -> bytes:
    """FIT workout file (file_id.type = workout). Deterministic: same plan -> same bytes."""
    from fit_tool.fit_file_builder import FitFileBuilder
    from fit_tool.profile.messages.file_id_message import FileIdMessage
    from fit_tool.profile.messages.workout_message import WorkoutMessage
    from fit_tool.profile.messages.workout_step_message import WorkoutStepMessage
    from fit_tool.profile.profile_type import (FileType, Intensity, Manufacturer, Sport, WorkoutStepDuration,
                                               WorkoutStepTarget)

    steps: list[WorkoutStepMessage] = []

    def add(s: workout.Step) -> None:
        m = WorkoutStepMessage()
        m.message_index = len(steps)
        m.intensity = getattr(Intensity, _INTENSITY[s.intensity])
        if s.goal == "time":
            m.duration_type, m.duration_value = WorkoutStepDuration.TIME, s.amount      # s, fit-tool scales to ms
        elif s.goal == "dist":
            m.duration_type, m.duration_value = WorkoutStepDuration.DISTANCE, s.amount  # m, fit-tool scales to cm
        else:
            m.duration_type = WorkoutStepDuration.OPEN
        if s.alert == "hr":
            lo, hi = sorted((s.low, s.high))
            m.target_type, m.target_value = WorkoutStepTarget.HEART_RATE, 0
            m.custom_target_value_low, m.custom_target_value_high = int(lo) + 100, int(hi) + 100  # +100 = bpm
        elif s.alert == "pace":
            m.target_type, m.target_value = WorkoutStepTarget.SPEED, 0
            # m/s; the slower pace (more sec/km) is the lower speed
            m.custom_target_value_low, m.custom_target_value_high = 1000 / s.high, 1000 / s.low
        else:
            m.target_type = WorkoutStepTarget.OPEN
        steps.append(m)

    for seg in w.segments:
        if isinstance(seg, workout.Repeat):
            first = len(steps)
            for s in seg.steps:
                add(s)
            r = WorkoutStepMessage()
            r.message_index = len(steps)
            r.duration_type, r.duration_value = WorkoutStepDuration.REPEAT_UNTIL_STEPS_CMPLT, first
            r.target_value = seg.count
            steps.append(r)
        else:
            add(seg)

    fid = FileIdMessage()
    fid.type = FileType.WORKOUT
    fid.manufacturer = Manufacturer.DEVELOPMENT.value
    fid.product = 0
    fid.serial_number = zlib.crc32(f"{day} {name}".encode()) or 1
    fid.time_created = int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp() * 1000)
    wm = WorkoutMessage()
    wm.sport = getattr(Sport, _SPORT[w.sport])
    wm.workout_name = name
    wm.num_valid_steps = len(steps)
    b = FitFileBuilder(auto_define=True, min_string_size=50)
    b.add(fid)
    b.add(wm)
    b.add_all(steps)
    with tempfile.TemporaryDirectory() as tmp:   # fit-tool writes files only
        f = Path(tmp) / "w.fit"
        b.build().to_file(str(f))
        return f.read_bytes()


def desired(week: plan.Week) -> tuple[dict[str, bytes], list[str]]:
    """file name -> FIT bytes for every run/bike Einheit; plus one error per unparseable spec."""
    files: dict[str, bytes] = {}
    errors: list[str] = []
    for d in week.days:
        for e in d.einheiten:
            if e.kind not in ("run", "bike") or sync.is_cancelled(e):
                continue
            spec = sync.workout_spec(e.body)
            if not spec:
                errors.append(f'{d.date}: {e.kind} "{e.title}" has no @workout line')
                continue
            try:
                w = workout.parse(spec)
            except workout.WorkoutError as err:
                errors.append(f'{d.date}: "{e.title}" {err}')
                continue
            title = _plain(e.title)
            name = f"{d.date}-{_slug(title)}.fit"
            if name in files:
                name = f"{d.date}-{_slug(title)}-{sum(n.startswith(d.date) for n in files) + 1}.fit"
            files[name] = encode(w, f"{d.date[5:]} {title}", d.date)   # watch list shows "12-07 Lauf Z2"
    return files, errors


@dataclass
class Diff:
    write: dict[str, bytes] = field(default_factory=dict)
    delete: list[str] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.write or self.delete)

    def lines(self, out: Path) -> list[str]:
        return sorted([f"write {out / n}" for n in self.write] + [f"delete {out / n}" for n in self.delete])


def diff(week: plan.Week, out: Path, want: dict[str, bytes]) -> Diff:
    mon = plan.week_monday(week.year, week.week)
    lo, hi = mon.isoformat(), (mon + timedelta(days=6)).isoformat()
    have = {p.name: p for p in out.glob("*.fit") if (m := _FILE.fullmatch(p.name)) and lo <= m.group(1) <= hi}
    return Diff(write={n: b for n, b in want.items() if n not in have or have[n].read_bytes() != b},
                delete=sorted(n for n in have if n not in want))


def apply(d: Diff, out: Path) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    for n, b in d.write.items():
        (out / n).write_bytes(b)
    for n in d.delete:
        (out / n).unlink()
    return d.lines(out)


def export_week(week: plan.Week, out: Path, dry_run: bool = False) -> tuple[Diff, list[str]]:
    """Mirror one week into `out`. Any unparseable spec -> nothing written, errors returned."""
    want, errors = desired(week)
    if errors:
        return Diff(), errors
    d = diff(week, out, want)
    if d and not dry_run:
        apply(d, out)
    return d, []


def main(argv: list[str], root: Path = ROOT) -> int:
    ap = argparse.ArgumentParser(prog="training workout", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("export")
    p.add_argument("--week")
    p.add_argument("--out", type=Path)
    p.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    from .schedule.cli import _week
    week = _week(a.week)
    out = a.out or export_dir(root)
    d, errors = export_week(week, out, a.dry_run)
    label = f"W{week.week:02d} {week.year} workouts"
    for err in errors:
        print(f"training workout: {err}", file=sys.stderr)
    if errors:
        return 2
    if not d:
        print(f"{label}: {out} matches plan")
        return 0
    print(f"{label}: {len(d.lines(out))} change(s){' pending' if a.dry_run else ''}")
    print("\n".join(d.lines(out)))
    return 1 if a.dry_run else 0
