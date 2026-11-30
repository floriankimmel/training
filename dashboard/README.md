# Training dashboard

Astro 6 (SSR, node adapter) + React 19 islands + Tailwind 4. Monitoring-board look (rows of flat panels,
global time range + sport variables, synced crosshair) with a training-calendar core (compliance colours, PMC,
annual plan, workout analysis).

```sh
make dashboard                                    # dev server, http://localhost:1600 (= python -m training dashboard)
make dashboard-prod                               # production build + node server
make deploy                                       # read-only mirror on withalm (Pi), https://withalm.<tailnet>.ts.net:1600
db/.venv/bin/python -m training dashboard --build  # production build + node server
tailscale serve --bg --https=1600 http://localhost:1600   # tailnet: https://<host>.<tailnet>.ts.net:1600
```

## Screens

| Route | Screen | Python view |
|-------|--------|-------------|
| `/` | Dashboard — today's call, readiness, PMC, ACWR, week plan vs. done, HRV/sleep/weight/kcal, status | `training/views/dashboard.py` (+ `today.py`) |
| `/calendar?month=` | Kalender — month grid, compliance per Einheit, week summary column, day drawer | `calendar.py` |
| `/plan?year=&week=` | Woche — day strip, day detail (zone bar, Ist, feedback, recovery), plan gate | `plan.py` |
| `/season` | Saison — annual training plan (weekly bars, phases, races, injuries), PMC, repo status, lint | `season.py` |
| `/workouts` · `/workouts/<id>` | Einheiten — heatmap, weekly volume, sortable table · analysis (HR/pace/alt/power, laps, zones, decoupling, compliance) | `workouts.py`, `workout.py` |
| `/load` | Fitness & Belastung — PMC, ACWR, monotony, week vs. usual, time in zone, polarisation | `load.py` |
| `/progress` | Fortschritt — pace in zone, EF/RHR/HRV, Schwelle, Feldtest, decoupling, benchmarks | `progress.py` |
| `/recovery?day=` | Erholung — gate inputs, nightly metrics, charts, correlations | `recovery.py` |
| `/body` | Körper & Ernährung — weight trend, nutrition, fueling | `body.py` |
| `/strength` | Kraft — program position, week template, planned vs. done | `strength.py` |

Global URL variables (toolbar): `?range=7d|30d|90d|6m|1y|2y` (default 90d) and `?sport=all|run|bike|strength|other`
(`src/lib/range.ts`, Python `training/view.py` `range_days`).

## Architecture (ADR 0001)

Each page calls `coreView('<name>', params)` (`src/lib/core.ts`) → `python -m training view <name> --key value`
(`training/view.py`) → one JSON payload. All rules and DB queries live in Python; TS only renders.
Calls go to one long-lived worker (`python -m training view --serve`, JSON lines over stdin/stdout): no Python/duckdb
start per page, payloads cached until athlete files, DB or day change; engine code edits restart it. Fallback: one-shot CLI.
Payload types live next to the component that renders them (`src/components/<screen>/`).

- Board kit: `src/components/kit/` — `Panel.tsx` (Board, Row, Panel, Stat, Gauge, BarGauge), `TimeSeries.tsx` (TimeChart, synced crosshair via `crosshair.ts`), `compliance.tsx`. Helpers in `src/components/ui.tsx` (`fmt`, `sportStyle`, Sparkline, Md).
- Tokens: `src/styles/global.css` (dark default, `html[data-theme=light]`). Use token utilities (`bg-s1`, `text-tx2`, `text-g`…), no raw colours.
  Note: theme colour `r` means `border-r` is a red border — use `border-e` for a right border.
- Coach drawer: `CoachRail.tsx`, streams `pi --print` via `/api/chat`. Ask from anywhere:
  `document.dispatchEvent(new CustomEvent('coach-ask', { detail: { message, autoSend: true } }))`.
- Mirror (`make deploy`, `scripts/deploy-dashboard.sh`): rsync repo files + DuckDB + `dist` (no `.git`), bun + duckdb venv on the Pi, systemd user service `training-dashboard`, `DASHBOARD_MIRROR=1` = no sync, no coach. Data = snapshot; re-run to refresh.
- `/api/sync` (AutoSync): git pull/push + import, only on branch `main`; one run at a time, never stashes (dirty tree = ff-only pull).

Keys (vim, `src/lib/vim.ts`, `?` shows all): `j/k` panel row down/up · `h/l` panel left/right (no selection: period) · `gg/G` · `g<letter>` screen · `H/L` prev/next screen · `[ ]` period · `v` kiosk · `i` `⌘K` coach · `1`–`0` screens; screens add their own (calendar/week/workouts).
