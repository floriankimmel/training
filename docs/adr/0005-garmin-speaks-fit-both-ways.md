# Garmin speaks `.fit` both ways: activities in via the Personal API, planned workouts out as FIT workout files

Status: Accepted (2026-12-05). The reference athlete has no Garmin. Everything here is **opt-in for engine consumers** who own one. With the defaults, nothing changes.

House rule 1 says "HealthFit `.fit` is the only data source". The real point of that rule is that **`.fit` files are the only data format**: every number in the DB comes from a file that can be re-parsed offline, and no live API holds the truth. Garmin fits that rule in both directions.

## In: Personal API as a second `.fit` fetcher

Garmin's Connect Developer Program opened a Personal tier on 2026-10-21. It gives a self-generated key, free, read-only, pull-only (28 endpoints, all `GET`), and its download endpoint returns the original activity file:

```
GET https://personal.connectapi.garmin.com/download-service/files/activity/{activityId}
"Download an activity file in its original format."  → application/x-zip-compressed
```

We add Garmin as a second **fetcher** that drops `.fit` files into a local folder. `db/import_fit.py` stays the only importer: it already dedups across sources by start time and sport, and on a match the file with more record rows wins. So the same run from HealthFit and Garmin lands as one row, and the Garmin file wins when it is richer.

- `training garmin pull [--since YYYY-MM-DD]` gets a token (`POST /personalapitoken-service/personal-api/personal-api-key/token`, header `Authorization: ApiKey <key>`, valid 24 h, no refresh). It lists activities via `/activitylist-service/activities/search/activities?startDate=…&endDate=…`, downloads every ID it doesn't already have, and unzips each into `data.garmin_dir`. Idempotent: the file name is the activity ID.
- `athlete/config.toml` holds `[data] garmin_dir` and `[garmin] pull = false`. Activities without a file get an empty `<id>.nofile` marker so they aren't requested again. **The key never goes in a repo.** It lives in the macOS Keychain (`security find-generic-password -s training-garmin-personal-api`), with env `GARMIN_PERSONAL_API_KEY` as an override and Garmin's own client file `~/.config/garmin/connect-personal-api-key` as a fallback. The token endpoint answers with a bearer JWT as plain text, which is sent as `Authorization: Bearer`.
- `scripts/auto-import.sh` runs `garmin pull` before `import_fit.py` when `garmin.pull` is set, and passes both folders. A pull failure is logged and skipped, and the HealthFit import still runs.
- `detect_source()` needs no change: a file not named by HealthFit falls back to the FIT `file_id.manufacturer`, so Garmin downloads land as `activities.source = 'garmin'`.

Health endpoints (HRV, sleep, resting HR, Body Battery) return JSON, not files. They are **out of scope here**. `daily_metrics` keeps coming from `athlete/metrics/*.md`. Pulling them would need its own ADR that decides whether JSON snapshots are an accepted raw format.

## Out: `@workout` lines as FIT workout files

The Personal API cannot write, and the Training API that can (workouts plus calendar) is approval-only for organisations. The offline, official route is the FIT **workout** file type (`file_id.type = workout`), which every Garmin watch reads from `GARMIN/NewFiles/`.

The `@workout` DSL already encodes everything a FIT workout needs. Lint validates it against `zones.md` (see ADR 0004):

| `@workout` | FIT `workout_step` |
|---|---|
| `run` / `bike` | `workout.sport = running / cycling` |
| `warmup=` · `work=` · `rec=` · `cooldown=` | `intensity = warmup / active / recovery / cooldown` |
| `time:12min` | `duration_type = time`, `duration_value = 720000` (ms) |
| `@hr:153-160` | `target_type = heart_rate`, `custom_target_value_low/high = bpm + 100` (FIT offset; 0–100 means a zone) |
| `3x(…;…)` | child steps, then `duration_type = repeat_until_steps_cmplt`, `duration_value = <first child index>`, `target_value = 3` |
| no step keyword (`time:25min@hr:125-138`) | one `active` step |

- `training workout export [--week WW-YYYY] [--out DIR]` parses each run/bike Einheit's `@workout` line and writes `YYYY-MM-DD-<slug>.fit` into `workout.export_dir` (default `athlete/workouts/`, git-ignored in the template). `workout.export = false` is the default. The workout name is `MM-DD <Einheit title>`, because the watch list shows the name, not the file name.
- The `@workout` parser moves out of `training/lint.py` into one module (`training/workout.py`). Lint, the Reminders notes and the FIT export all read the same AST, so a spec lint accepts always exports. Any DSL token the encoder can't map is an export error, never a silent drop.
- Encoding needs a FIT **writer**: `garmin_fit_sdk` (already a dependency) only decodes. Add `fit-tool` (pure Python, workout messages supported) to `pyproject.toml`. A round-trip test encodes with `fit-tool`, decodes with `garmin_fit_sdk`, and compares the steps.
- `training schedule sync` calls the export after syncing the backend when `workout.export` is set. That keeps ADR 0004's rule: **the plan is the source**, and both the to-do backend and the workout folder are mirrors. A moved or cancelled Einheit rewrites or deletes its file.
- Getting the files onto the watch stays manual: copy them to `GARMIN/NewFiles/`. Older watches mount as USB storage; newer ones use MTP (e.g. OpenMTP on macOS). The engine doesn't touch devices.

## Considered Options

- **Keep HealthFit only**: stays the default, and the only path for athletes without a Garmin. Rejected as the only possible path, because HealthFit goes through Apple Health, which can drop Garmin-native fields, and iCloud placeholder files (`dataless`, `EDEADLK`) are the most common reason the daily sync fails.
- **Garmin as the only source**: rejected. It ties the engine to one watch brand, and the key has to be renewed by hand.
- **Unofficial `python-garminconnect`/`garth`** (download, plus workout upload and calendar scheduling): rejected. It breaks Garmin's terms and breaks whenever the login changes. It is the only way to put a workout on a **date** in Garmin's calendar, and this ADR deliberately gives that up.
- **Store the API's JSON activity summaries in the DB**: rejected. That would be a second data model next to `.fit`, so the DB could no longer be rebuilt from files alone.
- **Garmin Training API (Starter tier)** for workout push and calendar: rejected for now, since it is approval-only and needs a public webhook server. If an individual can get it later, it becomes a new `Backend`-style mirror and the export module stays as the encoder.
- **Export TCX/ZWO instead of FIT**: rejected. Garmin watches only load workouts as FIT. ZWO is Zwift-only.

## Consequences

- The DB is still regenerable from files. `data.garmin_dir` is a second folder to keep around.
- The key expires after 30, 90 or 180 days, or after a year at most. A pull that fails because of the key logs a clear message, and `training verify` keeps reporting GAPs for unrecorded sessions, so an expired key shows up within a day. Renewing it is a manual step in Garmin Connect.
- No rate limits are published, and Garmin may throttle without notice. The pull fetches only new activity IDs, so one run normally means a handful of requests.
- Exported workouts show up in the watch's workout list, not on a calendar day. The athlete picks today's workout by its date-prefixed name.
- The `@workout` DSL becomes a format with two consumers (the Reminders text and the FIT encoder). New tokens need an encoder mapping in the same change, which the round-trip test enforces.
- Neither direction can be tested on a real device by the maintainer. The export is covered by FIT round-trip tests only. Device quirks (step limits, HR target display) depend on reports from consumers.
- **Open: stripped fields.** Reports say API-delivered files lose undocumented fields such as VO2max, recovery time and performance condition, and the spec says nothing either way. A consumer should decode one activity downloaded via the API and the same activity copied from the watch over USB (`GARMIN/Activity/*.fit`), and compare them. If fields are missing, the importer's "more record rows wins" rule still holds, but which fields are missing goes into `db/README.md`.
- When this is accepted, house rule 1 (`README.md`), `athlete.md` and the onboarding template change to: "`.fit` files are the only data format (HealthFit export, Garmin Personal API download). Parsed offline." Lint section 3 is unchanged: Tredict, Strava and Runalyze stay banned. Onboarding asks "Garmin watch?" and sets `garmin.pull` and `workout.export`.
