"""How hard an Einheit is, read from its `@workout` HR targets and zones.md. The title is not needed.

Steps under MIN_STEP_S (strides, Bergsprints) do not count: HR never settles there, lint lets them go above the zone.
No readable `@workout` line, no HR target or no zone table → no finding (lint reports those on their own).
"""
from __future__ import annotations

import re

from . import plan, workout, zones
from .schedule import sync

MIN_STEP_S = 60
_VERT = re.compile(r"\*\*Vert:\*\*\s*[~≥]*\s*(\d+)")


def _steps(e: plan.Einheit) -> list[workout.Step]:
    try:
        steps = workout.parse(sync.workout_spec(e.body) or "").flat()
    except workout.WorkoutError:
        return []
    return [s for s in steps if s.intensity == "active" and s.alert == "hr"
            and not (s.goal == "time" and s.amount < MIN_STEP_S)]


def _floor(e: plan.Einheit, zone: str) -> int | None:
    try:
        return zones.band(zone, e.kind)[0]
    except (KeyError, ValueError, OSError):
        return None


def reaches(e: plan.Einheit, zone: str) -> bool:
    """A work step's HR target goes up into `zone` or higher."""
    lo = _floor(e, zone)
    return lo is not None and any(s.high >= lo for s in _steps(e))


def minutes_from(e: plan.Einheit, zone: str) -> float:
    """Planned minutes whose whole HR target lies in `zone` or higher (time goals only)."""
    lo = _floor(e, zone)
    return 0.0 if lo is None else sum(s.amount for s in _steps(e) if s.goal == "time" and s.low >= lo) / 60


def vert(e: plan.Einheit) -> int:
    """Planned climb of the Einheit from its `**Vert:** 140 hm` line, 0 without one."""
    m = _VERT.search(e.body)
    return int(m.group(1)) if m else 0
