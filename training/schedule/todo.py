"""Vikunja backend via the `todo` CLI (ADR 0006). The only module that knows `todo` exists.

`todo` speaks JSON (`--json`) with stable exit codes; titles go in with `--literal` so the
week plan's text is never parsed as todo's magic syntax, and notes go in on stdin.
A due date at 12:00 means "no time" (todo stores date-only due dates at noon).
"""
from __future__ import annotations

import json
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from . import BackendError, Task

TIMEOUT_S = 60
NOON = "12:00"
DONE_LOOKBACK_DAYS = 60  # done Tasks without `since`: how far back to read


def _run(args: list[str], stdin: str | None = None) -> str:
    exe = shutil.which("todo")
    if not exe:
        raise BackendError("todo CLI not installed")
    try:
        r = subprocess.run([exe, *args], input=stdin, capture_output=True, text=True, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired as e:
        raise BackendError(f"todo {args[0]} timed out") from e
    if r.returncode != 0:
        raise BackendError(f"todo {args[0]} failed (exit {r.returncode}): {(r.stderr or r.stdout).strip()[:200]}")
    return r.stdout


def _json(args: list[str], stdin: str | None = None):
    out = _run([*args, "--json"], stdin)
    try:
        return json.loads(out)
    except ValueError as e:
        raise BackendError(f"todo {args[0]}: unexpected output") from e


def to_task(d: dict) -> Task:
    due = d.get("due") or ""
    hhmm = due[11:16] if len(due) >= 16 else ""
    return Task(
        id=str(d["id"]),
        title=d.get("title", ""),
        date=due[:10] or None,
        time=None if not hhmm or hhmm == NOON else hhmm,
        notes=d.get("note") or "",
        tags=list(d.get("labels") or []),
        done=bool(d.get("done")),
        done_date=(d.get("done_at") or "")[:10] or None,
    )


def _due(day: str | None, time: str | None) -> list[str]:
    return ["--due", f"{day} {time}" if time else day] if day else []


class TodoBackend:
    name = "todo"

    def __init__(self, list_name: str, label: str):
        self.list_name, self.label = list_name, label

    def list(self, *, done: bool = False, since: date | None = None, until: date | None = None) -> list[Task]:
        try:
            calls = [["ls", "-l", self.list_name]]
            if done:
                start = since or (date.today() - timedelta(days=DONE_LOOKBACK_DAYS))
                calls.append(["ls", "--done", "--since", start.isoformat(), "-l", self.list_name])
            with ThreadPoolExecutor(len(calls)) as pool:    # each call waits on the network
                rows = [d for part in pool.map(_json, calls) for d in part]
            return [to_task(d) for d in rows]
        except (KeyError, TypeError) as e:
            raise BackendError(f"todo ls: unexpected output ({type(e).__name__})") from e

    def add(self, task: Task) -> Task:
        labels = task.tags or [self.label]
        args = ["add", "--literal", task.title, "-l", self.list_name, "--note", "-", *_due(task.date, task.time)]
        for lb in labels:
            args += ["--label", lb]
        data = _json(args, stdin=task.notes)
        new_id = str(data.get("id", "")) if isinstance(data, dict) else ""
        return Task(**{**task.__dict__, "id": new_id, "tags": labels})

    def update(self, task_id: str, *, title: str | None = None, notes: str | None = None,
               date: str | None = None, time: str | None = None) -> None:
        args, stdin = ["edit", task_id], None
        if title is not None:
            args += ["--literal", title]
        if notes is not None:
            args += ["--note", "-"] if notes else ["--no-note"]
            stdin = notes or None
        args += _due(date, time)
        if len(args) > 2:
            _run(args, stdin)

    def complete(self, task_id: str) -> None:
        _run(["done", task_id])

    def delete(self, task_id: str) -> None:
        _run(["rm", task_id])
