"""Apple Reminders backend via the remctl CLI. The only module that knows remctl exists."""
from __future__ import annotations

import json
import shutil
import subprocess
from datetime import date

from . import BackendError, Task

TIMEOUT_S = 60


def _run(args: list[str]) -> str:
    if not shutil.which("remctl"):
        raise BackendError("remctl not installed")
    try:
        r = subprocess.run(["remctl", *args], capture_output=True, text=True, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired as e:
        raise BackendError(f"remctl {args[0]} timed out") from e
    if r.returncode != 0:
        raise BackendError(f"remctl {args[0]} failed: {(r.stderr or r.stdout).strip()[:200]}")
    return r.stdout


def to_task(d: dict) -> Task:
    due = d.get("dueDate") or ""
    return Task(
        id=str(d["id"]),
        title=d.get("title", ""),
        date=due[:10] or None,
        time=None if d.get("allDay", True) or len(due) < 16 else due[11:16],
        notes=d.get("notes") or "",
        tags=list(d.get("tags") or []),
        done=bool(d.get("completed")),
        done_date=(d.get("completionDate") or "")[:10] or None,
    )


def _due(day: str | None, time: str | None) -> list[str]:
    return ["-d", f"{day} {time}" if time else day] if day else []


class RemctlBackend:
    name = "reminders"

    def __init__(self, list_name: str, tag: str):
        self.list_name, self.tag = list_name, tag

    def list(self, *, done: bool = False, since: date | None = None, until: date | None = None) -> list[Task]:
        out = _run(["show", self.list_name, "--json", *(["--completed"] if done else [])])
        try:
            return [to_task(d) for d in json.loads(out)]
        except (ValueError, KeyError) as e:
            raise BackendError(f"remctl show: unexpected output ({type(e).__name__})") from e

    def add(self, task: Task) -> Task:
        tags = task.tags or [self.tag]
        args = ["add", task.title, "-l", self.list_name, "-n", task.notes, *_due(task.date, task.time)]
        for t in tags:
            args += ["-t", t]
        out = _run([*args, "--private", "--json"])
        try:
            data = json.loads(out)
            new_id = str((data.get("reminder") or data)["id"]) if isinstance(data, dict) else ""
        except (ValueError, KeyError, TypeError):
            new_id = ""
        return Task(**{**task.__dict__, "id": new_id, "tags": tags})

    def update(self, task_id: str, *, title: str | None = None, notes: str | None = None,
               date: str | None = None, time: str | None = None) -> None:
        args = ["edit", task_id]
        if title is not None:
            args += ["--title", title]
        if notes is not None:
            args += ["-n", notes]
        args += _due(date, time)
        if len(args) > 2:
            _run(args)

    def complete(self, task_id: str) -> None:
        _run(["done", task_id])

    def delete(self, task_id: str) -> None:
        _run(["delete", task_id, "--force"])
