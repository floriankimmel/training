"""Week plan -> schedule tasks. One pure function decides what the schedule should hold (`desired`),
one compares it with the backend (`diff`); `sync` applies, lint reports the same diff.

Task per non-rest, non-cancelled Einheit:
    title = header emoji + title [+ " — " + duration]     e.g. "🏃 Recovery Run Z1 — 25min"
    notes = Einheit body without markdown; an `@workout …` line in the body moves to the end
Completed tasks are never changed or deleted.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import timedelta

from .. import plan
from . import Backend, Task

_COMMENT = re.compile(r"<!--.*?-->", re.S)
_STRENGTH = re.compile(r"Kraft Tag (\d)")


def is_cancelled(e: plan.Einheit) -> bool:
    return e.title.startswith("~~")


def workout_spec(body: str) -> str | None:
    """The `@workout run|bike …` line of an Einheit body (bullet and backticks allowed), else None."""
    for ln in body.splitlines():
        s = ln.strip().lstrip("-* ").strip("`").strip()
        if s.startswith("@workout "):
            return s
    return None


def notes(body: str) -> str:
    lines, spec = [], workout_spec(body)
    for ln in _COMMENT.sub("", body).splitlines():
        s = ln.strip()
        if not s or s == "---":
            continue
        s = re.sub(r"^[-*]\s+", "", s).replace("**", "").replace("`", "")
        if s.startswith("@workout "):
            continue
        lines.append(s)
    return "\n".join(lines + ([spec] if spec else []))


def title(e: plan.Einheit) -> str:
    head = f"{e.icon} {e.title}".strip()
    return f"{head} — {e.duration}" if e.duration else head


def desired(week: plan.Week, tag: str) -> list[Task]:
    return [Task(title=title(e), date=d.date, notes=notes(e.body), tags=[tag])
            for d in week.days for e in d.einheiten
            if e.kind and e.kind != "rest" and not is_cancelled(e)]


@dataclass
class Diff:
    add: list[Task] = field(default_factory=list)
    update: list[tuple[Task, dict]] = field(default_factory=list)   # (existing, changed fields)
    delete: list[Task] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.add or self.update or self.delete)

    def lines(self) -> list[str]:
        out = [f'{t.date}: add "{t.title}"' for t in self.add]
        out += [f'{t.date}: update "{t.title}" ({", ".join(ch)})' for t, ch in self.update]
        out += [f'{t.date}: delete "{t.title}" (not in plan)' for t in self.delete]
        return sorted(out)


def _kind_key(t: Task) -> tuple:
    s = _STRENGTH.search(t.title)
    return t.date, plan.kind_from_emoji(t.title), s.group(1) if s else None


def diff(week: plan.Week, actual: list[Task], tag: str) -> Diff:
    """Match plan tasks to existing ones: same title anywhere in the week (a moved day), then same
    day + Einheit-Art (+ Kraft Tag). Unmatched plan tasks are added, unmatched open tasks deleted."""
    mon = plan.week_monday(week.year, week.week)
    lo, hi = mon.isoformat(), (mon + timedelta(days=6)).isoformat()
    want = desired(week, tag)
    have = [t for t in actual if tag in t.tags and t.date and lo <= t.date <= hi]
    pairs: list[tuple[Task, Task]] = []
    for match in (lambda w, h: w.title == h.title, lambda w, h: _kind_key(w) == _kind_key(h)):
        for w in list(want):
            same = [h for h in have if match(w, h)]
            h = next((h for h in same if h.date == w.date), same[0] if same else None)   # same day first
            if h:
                pairs.append((w, h))
                want.remove(w)
                have.remove(h)
    out = Diff(add=want, delete=[h for h in have if not h.done])
    for w, h in pairs:
        if h.done:
            continue
        changed = {k: getattr(w, k) for k in ("title", "notes", "date")
                   if (getattr(w, k) or "").strip() != (getattr(h, k) or "").strip()}
        if changed:
            out.update.append((h, changed))
    return out


def apply(d: Diff, be: Backend) -> list[str]:
    """Write the diff; returns one line per write. Deletes last, so a failed add never loses a task."""
    done = []
    for t in d.add:
        be.add(t)
        done.append(f'{t.date}: added "{t.title}"')
    for t, ch in d.update:
        be.update(t.id, title=ch.get("title"), notes=ch.get("notes"), date=ch.get("date"),
                  time=t.time if "date" in ch else None)
        done.append(f'{ch.get("date", t.date)}: updated "{ch.get("title", t.title)}" ({", ".join(ch)})')
    for t in d.delete:
        be.delete(t.id)
        done.append(f'{t.date}: deleted "{t.title}"')
    return done
