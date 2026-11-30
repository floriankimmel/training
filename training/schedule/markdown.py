"""`schedule.backend = "markdown"`: no to-do app. The week plan is the schedule, so there is nothing to mirror."""
from __future__ import annotations

from datetime import date

from . import Task


class MarkdownBackend:
    name = "markdown"

    def list(self, *, done: bool = False, since: date | None = None, until: date | None = None) -> list[Task]:
        return []

    def add(self, task: Task) -> Task:
        return task

    def update(self, task_id: str, **_: str | None) -> None:
        pass

    def complete(self, task_id: str) -> None:
        pass

    def delete(self, task_id: str) -> None:
        pass
