# Garmin Personal API is a second `.fit` source, not a second data model

Status: Proposed (2026-12-02)

House rule 1 says "HealthFit `.fit` is the only data source". The real point of that rule is that **`.fit` files are the only data format**: every number in the DB comes from a file that can be re-parsed offline, and no live API holds the truth. Garmin's Connect Developer Program opened a Personal tier on 2026-10-21. It gives a self-generated key, free, read-only, pull-only, and its download endpoint returns the original activity file:

```
GET https://personal.connectapi.garmin.com/download-service/files/activity/{activityId}
"Download an activity file in its original format."  → application/x-zip-compressed
```

That fits the rule's intent. We add Garmin as a second **fetcher** that drops `.fit` files into a local folder. `db/import_fit.py` stays the only importer: it already dedups across sources by start time and sport, and on a match the file with more record rows wins. So the same run from HealthFit and Garmin lands as one row, and the Garmin file wins when it is richer.

- `training garmin pull [--since YYYY-MM-DD]` gets a token (`POST /personalapitoken-service/personal-api/personal-api-key/token`, header `Authorization: ApiKey <key>`, valid 24 h, no refresh). It lists activities via `/activitylist-service/activities/search/activities?startDate=…&endDate=…`, downloads every ID it doesn't already have, and unzips each into `data.garmin_dir`. Idempotent: the file name is the activity ID.
- `athlete/config.toml` holds `[data] garmin_dir` and `[garmin] enabled = false`. **The key never goes in a repo.** It lives in the macOS Keychain (`security find-generic-password -s training-garmin-personal-api`), with env `GARMIN_PERSONAL_API_KEY` as an override.
- `scripts/auto-import.sh` runs `garmin pull` before `import_fit.py` when the integration is enabled, and passes both folders. A pull failure is logged and skipped, and the HealthFit import still runs.
- `detect_source()` gets a `garmin` branch (FIT `manufacturer == "garmin"` or the `garmin_dir` path), so `activities.source` tells the two apart.
- House rule 1 and `athlete.md` become: "`.fit` files are the only data format (HealthFit export, Garmin Personal API download). Parsed offline." Lint section 3 is unchanged: Tredict, Strava and Runalyze stay banned.

Health endpoints (HRV, sleep, resting HR, Body Battery) return JSON, not files. They are **out of scope here**. `daily_metrics` keeps coming from `athlete/metrics/*.md`. Pulling them would need its own ADR that decides whether JSON snapshots are an accepted raw format.

## Considered Options

- **Keep HealthFit only**: still the default for athletes without a Garmin. Rejected as the only path, because HealthFit goes through Apple Health, which can drop Garmin-native fields, and the iCloud placeholder files (`dataless`, `EDEADLK`) are the most common reason the daily sync fails.
- **Garmin as the only source**: rejected. It ties the engine to one watch brand, and the key has to be renewed by hand.
- **Unofficial `python-garminconnect`/`garth`**: rejected. It breaks Garmin's terms and breaks whenever the login changes, and the official Personal API now covers the same activity data.
- **Store the API's JSON activity summaries in the DB**: rejected. That would be a second data model next to `.fit`, so the DB could no longer be rebuilt from files alone.

## Consequences

- The DB is still regenerable from files. `data.garmin_dir` is a second folder to keep around.
- The key expires after 30, 90 or 180 days, or after a year at most. A pull that fails because of the key logs a clear message, and `training verify` keeps reporting GAPs for unrecorded sessions, so an expired key shows up within a day. Renewing it is a manual step in Garmin Connect.
- No rate limits are published, and Garmin may throttle without notice. The pull fetches only new activity IDs, so one run normally means a handful of requests.
- **Open: stripped fields.** Reports say API-delivered files lose undocumented fields such as VO2max, recovery time and performance condition, and the spec says nothing either way. Before the integration is set to `enabled = true`, decode one activity downloaded via the API and the same activity copied from the watch over USB (`GARMIN/Activity/*.fit`), and compare them. If fields are missing, the importer's "more record rows wins" rule still holds, but we have to note which fields are missing.
- The athlete still has to own a Garmin watch. Without one, nothing changes.
