"""The `@workout` line of a run/bike Einheit, parsed once (ADR 0005).

    @workout run  <seg> <seg> ...
    @workout bike <seg> ...

    seg   = [label=]<goal>[@<alert>]  |  <N>x(<step>;<step>...)     (steps inside may also be space-separated)
    label = warmup | cooldown | work | rec                             (none = active)
    goal  = time:35min | time:4:30 | time:90s | dist:1km | dist:400m | open
    alert = hr:125-142 | pace:6:30-7:00                                (min/km)

Lint (length, HR vs. zones.md), the schedule notes and the FIT workout export (`training workout`)
all read this AST, so a spec lint accepts is a spec the export can encode.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

SPORTS = ("run", "bike")
LABELS = {"warmup": "warmup", "cooldown": "cooldown", "work": "active", "rec": "recovery"}

_TOKEN = re.compile(r"\d+x\([^)]*\)|\S+")
_REPEAT = re.compile(r"(\d+)x\((.*)\)")


class WorkoutError(ValueError):
    """A `@workout` spec the grammar above does not cover."""


@dataclass(frozen=True)
class Step:
    intensity: str                 # warmup | active | recovery | cooldown
    goal: str                      # time | dist | open
    amount: float | None = None    # seconds (time) · meters (dist) · None (open)
    alert: str | None = None       # hr | pace | None
    low: float | None = None       # hr: bpm · pace: sec/km (the faster, smaller number)
    high: float | None = None      # hr: bpm · pace: sec/km (the slower, larger number)


@dataclass(frozen=True)
class Repeat:
    count: int
    steps: tuple[Step, ...]


@dataclass(frozen=True)
class Workout:
    sport: str
    segments: tuple[Step | Repeat, ...]

    def flat(self) -> list[Step]:
        """Every step as performed (repeats expanded)."""
        out: list[Step] = []
        for s in self.segments:
            out += list(s.steps) * s.count if isinstance(s, Repeat) else [s]
        return out

    def minutes(self) -> float:
        """Planned length from time goals (dist/open steps count 0)."""
        return sum(s.amount for s in self.flat() if s.goal == "time") / 60


def _seconds(x: str) -> int:
    m = re.fullmatch(r"(\d+)(min|s)", x)
    if m:
        return int(m.group(1)) * (60 if m.group(2) == "min" else 1)
    m = re.fullmatch(r"(\d+):([0-5]\d)", x)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))
    raise WorkoutError(f"time '{x}' is not Nmin, Ns or m:ss")


def _meters(x: str) -> float:
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(km|m)", x)
    if not m:
        raise WorkoutError(f"dist '{x}' is not Nkm or Nm")
    return float(m.group(1)) * (1000 if m.group(2) == "km" else 1)


def _step(tok: str, default: str = "active") -> Step:
    label, sep, rest = tok.partition("=")
    if not sep:
        label, rest = "", tok
    elif label not in LABELS:
        raise WorkoutError(f"unknown step label '{label}=' in '{tok}'")
    goal, _, alert = rest.partition("@")
    kind, _, val = goal.partition(":")
    if kind == "time":
        g, amount = "time", float(_seconds(val))
    elif kind == "dist":
        g, amount = "dist", _meters(val)
    elif goal == "open":
        g, amount = "open", None
    else:
        raise WorkoutError(f"goal '{goal}' needs a time:/dist: prefix or 'open'")
    a = lo = hi = None
    if alert:
        a, _, rng = alert.partition(":")
        m = re.fullmatch(r"(\d+)-(\d+)", rng) if a == "hr" else re.fullmatch(r"(\d+:\d\d)-(\d+:\d\d)", rng)
        if a not in ("hr", "pace") or not m:
            raise WorkoutError(f"alert '{alert}' is not hr:a-b or pace:m:ss-m:ss")
        lo, hi = (float(m.group(1)), float(m.group(2))) if a == "hr" else \
            sorted((float(_seconds(m.group(1))), float(_seconds(m.group(2)))))
    return Step(LABELS.get(label, default), g, amount, a, lo, hi)


def parse(spec: str) -> Workout:
    """`@workout run …` (backticks/bullet already stripped) -> Workout; WorkoutError if malformed."""
    parts = spec.split(None, 2)
    if len(parts) < 3 or parts[0] != "@workout" or parts[1] not in SPORTS:
        raise WorkoutError(f"'{spec}' is not '@workout run|bike <segments>'")
    segs: list[Step | Repeat] = []
    for tok in _TOKEN.findall(parts[2]):
        m = _REPEAT.fullmatch(tok)
        if m:
            steps = tuple(_step(t) for t in re.split(r"[;\s]+", m.group(2).strip()) if t)
            if not steps or int(m.group(1)) < 1:
                raise WorkoutError(f"empty repeat '{tok}'")
            segs.append(Repeat(int(m.group(1)), steps))
        else:
            segs.append(_step(tok))
    return Workout(parts[1], tuple(segs))
