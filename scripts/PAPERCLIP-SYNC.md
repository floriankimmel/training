# Daily DB sync (Paperclip)

Safety net for the Hazel trigger ([HAZEL-SYNC.md](HAZEL-SYNC.md)), which imports new `.fit` files within minutes.
Still needed for `athlete/metrics/*.md` (arrives via git, Hazel cannot see it) and the gap/lint checks below.

`scripts/auto-import.sh` runs once per day via Paperclip (launchd was dropped: TCC blocks
`~/Documents` + iCloud for launchd jobs). It does `git pull --rebase --autostash` (new `athlete/metrics/*.md`),
imports HealthFit `.fit` + metrics into `db/training.duckdb`, checks ticked-off schedule Tasks against recorded
activities (`python -m training verify`), makes the daily backup, and refreshes the read-only dashboard
mirror on withalm (`scripts/deploy-dashboard.sh` = `make deploy`; `AUTO_DEPLOY=0` skips, failure logs
`deploy FAILED`). Log: `db/auto-import.log`.

## Setup

- Routine **Daily Metrics** (`0 10 * * *` Europe/Vienna), project/folder Running.
- Agent **Running Data Runner** uses the `process` adapter (no LLM, no tokens):
  `command: /bin/bash`, `args: [scripts/paperclip-daily-metrics.sh]`, `cwd: <repo>`, `timeoutSec: 900`.
- `scripts/paperclip-daily-metrics.sh` runs `auto-import.sh`, then reports new activities, newest
  activity, newest metrics day, `verify GAP:` lines and resting-HR gaps (last 7 days) as a comment on the run issue.
  - OK: issue -> `done`, exit 0.
  - Problem (`FAILED`, import errors, activity older than 3 days, metrics older than 2 days,
    resting HR missing on ≥ 2 of the last 7 days):
    issue -> `blocked`, exit 1, so it shows up in the Paperclip inbox.
- Schedule check: runs `python -m training lint` (sections "@workout specs" — duration, HR targets vs.
  `athlete/zones.md` via `check_workout_hr` — and "schedule vs. latest week plan"). Mismatches -> new issue
  "Reminder/@workout korrigieren" assigned to **Running Coach**, who fixes the plan and runs `training schedule sync`. Needs `canAssignTasks` on the agent.
- The `process` adapter sets no `PAPERCLIP_TASK_ID`; the script resolves the issue from
  `PAPERCLIP_RUN_ID` and falls back to the agent's oldest open issue.

## Local test

```
AUTO_IMPORT_DEBOUNCE=0 bash scripts/paperclip-daily-metrics.sh
```

Without Paperclip env vars it only prints the report.
