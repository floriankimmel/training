"""Session feedback files: feedback/feedback-WW-YYYY.md -> one FeedbackSession per analysed Einheit.

Layout written by the feedback skill:
    ## 2026-11-23 - Tempo Z2 3×8min - Monday Analyse
    ...
    ### 🎯 **Bewertung: B+**
    Fazit paragraph ...
A session runs until the next dated "## " header, a "## Wochen…/## Weekly…" section or the end.
Rating = text after "Bewertung:"; Fazit = first paragraph below the rating header.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Callable

_SESSION = re.compile(r"^## (\d{4}-\d{2}-\d{2})\s*-\s*(.+?)(?:\s*-\s*\w+ Analyse)?\s*$", re.M)
_END = re.compile(r"^## (?:\d{4}-\d{2}-\d{2}|Wochen|Weekly)", re.M)
_RATING = re.compile(r"^### 🎯\s*\*{0,2}Bewertung:\s*(.+?)\*{0,2}\s*$", re.M)
_TRAILING_RULE = re.compile(r"\n-{3,}\s*$")


@dataclass
class FeedbackSession:
    date: str
    title: str
    content: str
    rating: str | None
    summary: str | None   # Fazit paragraph after the rating header

    def to_dict(self) -> dict:
        return asdict(self)


def _summary(body: str) -> str | None:
    m = _RATING.search(body)
    if not m:
        return None
    para: list[str] = []
    for line in body[m.end():].splitlines()[1:]:
        t = line.strip()
        if not t:
            if para:
                break
            continue
        if t.startswith("#"):
            break
        para.append(t)
    return " ".join(para).replace("**", "").strip() or None


def parse_feedback(text: str) -> list[FeedbackSession]:
    out = []
    heads = list(_SESSION.finditer(text))
    for m in heads:
        nxt = _END.search(text, m.end())
        body = text[m.end(): nxt.start() if nxt else len(text)]
        body = _TRAILING_RULE.sub("", body.rstrip()).strip()
        rating = _RATING.search(body)
        out.append(FeedbackSession(
            date=m.group(1),
            title=m.group(2).strip(),
            content=body,
            rating=rating.group(1).strip() if rating else None,
            summary=_summary(body),
        ))
    return out


def feedback_path(year: int, week: int) -> str:
    return f"feedback/feedback-{week:02d}-{year}.md"


def load_feedback(year: int, week: int, read: Callable[[str], str]) -> list[FeedbackSession]:
    """`read(rel_path) -> text ('' if missing)`, e.g. ViewCtx.read."""
    text = read(feedback_path(year, week))
    return parse_feedback(text) if text else []
