"""Training schedule: the athlete's to-do app mirror of the week plan, behind one seam (ADR 0004).

`trainings/week-*.md` says *what*; the schedule backend holds the tasks the athlete ticks off.
Callers (lint, verify, the `training schedule` CLI, skills) only see `Task` and `Backend`.
Which app sits behind it is `schedule.backend` in athlete/config.toml:

    todo       Vikunja via the todo CLI (training.schedule.todo), the default (ADR 0006)
    reminders  Apple Reminders via the remctl CLI (training.schedule.remctl), legacy
    markdown   no app; the week plan is the schedule (training.schedule.markdown)

A new backend (Todoist, Things …) is one module implementing `Backend` plus one line in `backend()`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Protocol

from .. import config
from ..repo import ROOT


@dataclass
class Task:
    title: str
    date: str | None = None        # due day, YYYY-MM-DD (local)
    notes: str = ""
    tags: list[str] = field(default_factory=list)
    id: str = ""                   # backend-specific, opaque
    time: str | None = None        # HH:MM for timed tasks, None = all-day
    done: bool = False
    done_date: str | None = None   # YYYY-MM-DD


class Backend(Protocol):
    name: str

    def list(self, *, done: bool = False, since: date | None = None, until: date | None = None) -> list[Task]:
        """Tasks in the configured list/project. done=True also returns completed ones.
        since/until bound the due day (inclusive) — a hint; backends may return more."""

    def add(self, task: Task) -> Task: ...

    def update(self, task_id: str, *, title: str | None = None, notes: str | None = None,
               date: str | None = None, time: str | None = None) -> None: ...

    def complete(self, task_id: str) -> None: ...

    def delete(self, task_id: str) -> None: ...


class BackendError(RuntimeError):
    """Backend unreachable or a write failed. Readers (lint, verify) treat it as 'skip'."""


def backend(root: Path = ROOT) -> Backend:
    name = config.get("schedule.backend", root)
    if name == "todo":
        from .todo import TodoBackend
        return TodoBackend(config.get("schedule.todo_list", root), config.get("schedule.todo_label", root))
    if name == "reminders":
        from .remctl import RemctlBackend
        return RemctlBackend(config.get("schedule.reminders_list", root), config.get("schedule.reminders_tag", root))
    if name == "markdown":
        from .markdown import MarkdownBackend
        return MarkdownBackend()
    raise BackendError(f"unknown schedule.backend '{name}' (todo | reminders | markdown)")


def tag(root: Path = ROOT) -> str:
    if config.get("schedule.backend", root) == "todo":
        return config.get("schedule.todo_label", root)
    return config.get("schedule.reminders_tag", root)
