# The week plan is the source, the schedule backend a mirror behind one seam

Supersedes [ADR 0003](0003-apple-reminders-holds-the-active-schedule.md). Amended by [ADR 0006](0006-vikunja-via-todo-is-the-schedule-backend.md): the Apple Reminders backend (`remctl.py`) is gone, `todo.py` is the default. The athlete still trains off a to-do app, but `trainings/week-WW-YYYY.md` now holds *everything* a task needs — including the `@workout run|bike …` line the watch reads — and `training schedule sync` derives the tasks from it: title = header emoji + title + duration, notes = Einheit body without markdown, `@workout` line last. Rest days and ~~cancelled~~ Einheiten get no task; completed tasks are never changed. Lint reports the same diff the sync would apply, so "schedule matches plan" is one function, not two hand-kept descriptions.

The app behind it is `schedule.backend` in `athlete/config.toml`. `training/schedule/` defines `Task` and a `Backend` protocol (`list`, `add`, `update`, `complete`, `delete`); `todo.py` is the only module that knows the to-do app exists (originally `remctl.py` for Apple Reminders, deleted per ADR 0006), `markdown.py` means "no app". Skills, lint, verify and the Paperclip sync call `training schedule …` or the Python seam, never the app's CLI directly.

## Considered Options

- **Keep ADR 0003 (coach writes reminders by hand, lint compares)**: rejected, because the reminder notes were a second, hand-condensed copy of the Einheit that drifted, and every skill re-implemented remctl calls.
- **Plan holds no `@workout` line, sync generates it from zones**: rejected for now — the spec encodes coaching choices (warm-up length, recovery HR) that are not derivable from the title.

## Consequences

Notes in the app are longer (the full Einheit body). A new backend is one module: Todoist v1 maps 1:1 (`content`/`description`/`due_date`/`labels`, `POST /tasks/{id}/close`, `DELETE /tasks/{id}`), except that completed tasks come from a separate date-ranged endpoint (`/tasks/completed/by_completion_date`) — hence `Backend.list` takes `since`/`until`. Things can write via its URL scheme but read only via AppleScript. The `@workout` line reached a watch only through Apple Reminders; other backends carry it as text (the `todo` apps read it from the task notes, ADR 0006).
