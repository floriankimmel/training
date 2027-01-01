"""Ascent from a per-second altitude track: the one algorithm for the importer (total_ascent
of an activity, db/import_fit.py) and `training session` (hm per step).

The track is smoothed with a centered moving average (+/- WIN samples) to reject barometric
noise, then every rise of the smoothed track counts.
"""
from __future__ import annotations

WIN = 15


def smooth(alts: list[float], win: int = WIN) -> list[float]:
    n = len(alts)
    out = []
    for i in range(n):
        lo, hi = max(0, i - win), min(n, i + win + 1)
        out.append(sum(alts[lo:hi]) / (hi - lo))
    return out


def climb(smoothed: list[float]) -> float:
    """Sum of the rises of an already smoothed track."""
    return sum(b - a for a, b in zip(smoothed, smoothed[1:]) if b > a)


def enough(alts: list[float], win: int = WIN) -> bool:
    return len(alts) >= 2 * win + 2
