# Vikunja via the `todo` CLI is the schedule backend

Amends [ADR 0004](0004-schedule-backend-is-a-seam.md), supersedes [ADR 0003](0003-apple-reminders-holds-the-active-schedule.md). The athlete moved from Apple Reminders to a self-hosted Vikunja (`https://todo.withalm-pi.cc`) with its own Apple apps (todo-apps, which absorbed the training-week watch app). `schedule.backend = "todo"` is the new default. `training/schedule/todo.py` is the only module that calls the `todo` CLI. The List is `schedule.todo_list` (default `Training`, which was "🏅 Trainingsplan" in Reminders), and the label is `schedule.todo_label` (default `training`).

## How the module talks to `todo`

- **Titles** go in with `--literal`. A plan title such as "Mo 10:00 → So 03:00 +x" must never be parsed as todo's magic syntax.
- **Notes** go in on stdin (`--note -`). `todo` returns them byte-exact in `.note`, so the sync diff stays empty for an unchanged plan.
- **Due dates:** a date without a time is stored at 12:00. Reading back, 12:00 means "no time" (the same rule as todo-apps ADR 0003).
- **Done Tasks** come from `todo ls --done --since`. Without `since`, the module reads the last 60 days.
- **Exit codes** become `BackendError`. Readers (lint, verify) skip on a `BackendError`; writers report it.

## Considered Options

- **Call the Vikunja REST API from Python:** rejected. The `todo` CLI already implements the PARA convention, the emoji rule and the JSON contract (todo-cli ADR 0001). A second client in Python would drift from it.
- **Keep Apple Reminders:** rejected. Reminders is Mac-only, and the Pi and the agents could not reach it.

## Consequences

- The `@workout` line now reaches the watch through todo-apps (TrainingKit parses the note) and through Garmin FIT (ADR 0005), not through Apple Reminders.
- `remctl.py` stays as the legacy `reminders` backend until remctl is uninstalled, then it is deleted.
- The first sync after the switch rewrites the notes of migrated Tasks: the Reminders migration had flattened their line breaks.
