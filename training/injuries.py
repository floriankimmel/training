"""injuries.md reader: which injury/illness explains a training gap.

Each `## YEAR — Name` section is one episode. Onset = first ISO date on the `**Onset**` line.
End = the `as of YYYY-MM-DD` date on a resolved `**Status**` line; resolved/healed without a date
falls back to onset + FALLBACK_DAYS; no resolved/healed word = still active (open end).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from .repo import ROOT

FALLBACK_DAYS = 28
_ISO = re.compile(r"(\d{4}-\d{2}-\d{2})")
_ONSET = re.compile(r"^- \*\*Onset\*\*:(.*)$", re.M)
_STATUS = re.compile(r"^- \*\*Status\*\*:(.*)$", re.M)


@dataclass(frozen=True)
class Injury:
    title: str
    onset: date
    end: date | None  # None = still active

    def overlaps(self, start: date, end: date) -> bool:
        return self.onset <= end and (self.end is None or self.end >= start)


def parse(md: str) -> list[Injury]:
    out = []
    for sec in re.split(r"^## ", md, flags=re.M)[1:]:
        title = sec.splitlines()[0].strip()
        onset_line = _ONSET.search(sec)
        onset_date = onset_line and _ISO.search(onset_line.group(1))
        if not onset_date:
            continue
        onset = date.fromisoformat(onset_date.group(1))
        status = _STATUS.search(sec)
        text = status.group(1).lower() if status else ""
        if "resolved" in text or "healed" in text:
            as_of = re.search(r"as of (\d{4}-\d{2}-\d{2})", text)
            end = date.fromisoformat(as_of.group(1)) if as_of else onset + timedelta(days=FALLBACK_DAYS)
        else:
            end = None
        out.append(Injury(title, onset, end))
    return out


def load(root: Path = ROOT) -> list[Injury]:
    p = root / "injuries.md"
    return parse(p.read_text()) if p.exists() else []


def explaining(injuries: list[Injury], start: date, end: date) -> list[Injury]:
    return [i for i in injuries if i.overlaps(start, end)]
