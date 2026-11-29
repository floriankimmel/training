"""Plan compliance per Einheit/day (calendar colours): recorded minutes vs planned minutes.

  done ≥ 80 % and ≤ 120 % of planned          → "green"
  done 50–79 % or 121–150 %                   → "yellow"
  done < 50 % or > 150 %                      → "orange"
  planned, day over, nothing recorded         → "red"
  planned, day still ahead (or today, open)   → "planned"
  recorded without a plan                     → "unplanned"
  no plan, nothing recorded                   → "rest"
Planned minutes unknown (e.g. "Kraft" without duration) but something recorded → "green".
"""
from __future__ import annotations

GREEN = (0.8, 1.2)
YELLOW = (0.5, 1.5)


def compliance(planned_min: float | None, done_min: float | None, *, planned: bool, past: bool) -> str:
    done = done_min or 0
    if not planned:
        return "unplanned" if done > 0 else "rest"
    if done <= 0:
        return "red" if past else "planned"
    if not planned_min:
        return "green"
    ratio = done / planned_min
    if GREEN[0] <= ratio <= GREEN[1]:
        return "green"
    if YELLOW[0] <= ratio <= YELLOW[1]:
        return "yellow"
    return "orange"


def percent(planned_min: float | None, done_min: float | None) -> int | None:
    return round(100 * (done_min or 0) / planned_min) if planned_min else None
