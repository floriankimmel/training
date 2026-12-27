# Weekly training plan (Paperclip)

Paperclip routine **Weekly Training Plan (Mon 06:30)** (id `6c5cad21-66eb-4737-87df-9eec311acd99`): cron `30 6 * * 1`, Europe/Vienna.
Runs Monday early so the week plan is in todo by 08:00. It runs the DB sync itself (late Sunday runs
included). Today's metrics arrive only at 10:00 (iOS Daily Metrics) → readiness uses data up to Sunday night's file. Replaced the Sunday 21:00 run (2026-11-24): it planned on missing `.fit` data twice.

Source of truth for the prompt is this file. After editing:
`paperclipai routine update 6c5cad21-66eb-4737-87df-9eec311acd99 --payload-json '{"description": ...}'`.

## Prompt

```
On each fire (Monday 06:30, plan must be done by 08:00): build THIS week's training plan (week starting today) via the coach skill in /Users/fkimmel/Documents/workspace/training (engine). All athlete data (plans, STATUS, zones, …) lives in the private athlete repo `athlete/` inside it.

0. Data first: run `bash scripts/auto-import.sh` (pulls athlete/metrics/*.md, imports .fit incl. Sunday-evening runs, runs verify). Last week is complete only after this. A missing .fit after the import = not trained; never assume a session happened.
   Today's HealthKit metrics are not in yet (they come at 10:00): judge readiness on data up to yesterday and say so.
1. Read athlete/STATUS.md, athlete/calendar.md (binding: no-run weeks, no-bike days, no-strength days), athlete/injuries.md, athlete/zones.md ("Nächster Feldtest": schedule it when its week and preconditions are met). Run `db/.venv/bin/python -m training report` (readiness: RED = no quality, AMBER = no new hard stimulus; Aerobe Effizienz = Pace in Zone Z1; weight warning) and `db/.venv/bin/python -m training verify --days 7` (every GAP = not trained).
2. Injury/pause note = running paused, NOT training paused. Plan what is allowed (bike + strength, per athlete/calendar.md). Only write a 0-min pause doc if ALL training is blocked. Do NOT invent running load while running is paused; running comes back only via a pain-free flat Z1 test (go/no-go date in the doc).
3. Races: if athlete/races/current-race-*.md exists, periodize toward it (build plan, vertical gap). If none exists, no race is active: base mode, volume before intensity, no build-plan targets.
4. HR targets in absolute bpm: running from athlete/zones.md "Laufen", bike from athlete/zones.md "Rad"; buffers from its "Workout Target Rules". `training rules` and `training plangate` must pass as the coach skill says; WARN = fix it or give the reason in the plan header.
5. Strength as the athlete chose in athlete/strength-plan.md (digitized program via pointer marker, else the Approach section), respecting calendar constraints.
6. Run scripts/lint.sh, then commit the week doc + athlete/STATUS.md (snapshot) + athlete/STATUS-log.md (new dated entry on top, max ~3 lines / 400 chars) together IN THE ATHLETE REPO (`git -C athlete add … && git -C athlete commit … && git -C athlete push`). Never commit plan data to the engine repo.
7. `training schedule sync` (todo/Vikunja List Training, label training, @workout line on run/bike tasks), refresh the webview. Finish everything (commit + schedule) by 08:00.
8. Mark the existing todo Task 👟 Training Planen done: `training schedule find "Training Planen" --json` → `training schedule done <id>`.
9. Report the week plan + the one thing to fix, no sugarcoating.
```
