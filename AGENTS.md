# Training Project Context

## Two repos: engine + athlete data

- **This repo = engine** (public): Python core `training/`, `db/` importers, `dashboard/`, `scripts/`, skills, `templates/athlete/`.
- **`athlete/` = the athlete's data** — a **separate private git repo** cloned into `./athlete/` (git-ignored here),
  override with `TRAINING_ATHLETE=<path>`. All personal files live there: profile, zones, plans, feedback, metrics, races, strength.
- **No `athlete/` dir** → engine falls back to `templates/athlete/` (empty demo). New person → **`onboarding` skill**.
- **Commits**: plans/feedback/STATUS/metrics → commit + push **in the athlete repo** (`git -C athlete …`).
  Code/skills/docs → engine repo. Never mix; never copy personal data into the engine.

## Repo Map (read these first)

- `.claude/skills/` — **Training-Skills (Teil des Repos)**: onboarding, coach, feedback, race-prediction, training-db, reschedule, calendar-event, kraft-plan, import-metrics-db, route. Pfade relativ zum Repo-Root. Hier bearbeiten, nicht in `~/.claude/skills`. `.agents/skills` ist ein Symlink darauf (Codex).
  **Agents without native skill support (e.g. Codex):** when a request matches a skill's `description` (e.g. "Onboarding", "Plan mir die Woche", "Wie war mein Lauf"), read `.claude/skills/<name>/SKILL.md` and follow it.
  **Neu geklontes Repo / kein `athlete/` / "Onboarding starten"** → `onboarding` skill first.
- `athlete/config.toml` — **athlete settings**: timezone, `.fit` folder, schedule backend + list/label (`todo` | `markdown`), weekend-check calendars, dashboard deploy host. Read: `db/.venv/bin/python -m training config <key>` (Python: `training.config`). Never hardcode these in engine or skills.
- `athlete/zones.md` — **HR zones + hrMax (single source of truth)** — Laufen + Rad (provisional) tables. Never duplicate values elsewhere; after a test edit ONLY this file.
- `GLOSSARY.md` — canonical terms (Schwelle = Z3, Tempo = Z3/Z4 only, Z2-Block, Einheit) — use these words in plans/feedback
- `athlete/athlete.md` — athlete profile, goals, equipment, data rules
- `athlete/STATUS.md` — short snapshot (where am I now, <60 lines) · `athlete/STATUS-log.md` — dated history (append on top)
- `athlete/calendar.md` — known future events (travel/work/family) that affect weekly planning
- `athlete/injuries.md` — injury/illness log + return protocols
- `athlete/benchmarks.md` — PRs, test runs, reference paces
- `db/` — **DuckDB (`db/training.duckdb`, local + git-ignored, regenerable from `.fit`)** from HealthFit `.fit`. Query for objective pace/HF/vert trends. See `db/README.md`. Trend-Fragen → **`training-db` skill**.
- `athlete/overrides.toml` — manual corrections of imported activity data (`[ascent]`: `.fit` file name → hm). Wins over the importer, survives re-import. Never `UPDATE` the DB by hand.
- `athlete/strength-plan.md` — **the athlete decides how they train strength** (method, days, rules). Optional digitized program: marker `strength-pointer … file=plans/<program>.md`, coach advances 1 program week/week.
- `athlete/fueling.md` — carb-intake strategy (g/h per session type), optional
- `athlete/races/current-race-*.md` — current target race symlink (absent = no active race; archive files in `athlete/races/`)
- `athlete/plans/build-plan-<race>-<year>.md` — macro plan toward the target race (long-run + weekly vertical progression, weekly minimums); the one matching `current-race-*` is active (`training.context.build_plan`)
- `athlete/trainings/week-XX-YYYY.md` — weekly plans · `athlete/feedback/feedback-XX-YYYY.md` — session feedback
- `athlete/race-predictions/race-prediction-<slug>-week-WW-YYYY.md` — **Race Prediction** (race-prediction skill, every coach run): fixed template `.claude/skills/race-prediction/template.md`, `training race lint` enforces it; `training race profile` = course profile (GPX, missing elevation from terrain data) + grade-adjusted pacing. Course GPX: `athlete/races/<race>.gpx`.
- `dashboard/` — **Training-Dashboard** (Astro + React, Board-Stil): Kalender, Woche, PMC, Erholung, Körper … Start: `make dashboard` (= `db/.venv/bin/python -m training dashboard`, Port 1600, Tailnet `https://<host>.ts.net:1600`). Read-only Kopie auf dem Pi: `make deploy` (`https://withalm.<tailnet>.ts.net:1600`). Jeder Screen = `training/views/<screen>.py` (`python -m training view <screen>`), keine Domain-Logik in TS (ADR 0001). Siehe `dashboard/README.md`.
- **Data source**: `.fit` only — HealthFit export, opt-in Garmin pull (`training garmin pull`, [ADR 0005](docs/adr/0005-garmin-speaks-fit-both-ways.md)). No Tredict / Strava / Runalyze / MCP. DB sync `scripts/auto-import.sh`: on every new `.fit` via Hazel (`scripts/HAZEL-SYNC.md`), daily via Paperclip (`scripts/PAPERCLIP-SYNC.md`).
- **`training` CLI** — `db/.venv/bin/python -m training <cmd> --help`: `report` (load, readiness, Aerobe Effizienz, weight), `plangate` (caps, readiness, build plan), `pace` (pace + time per zone), `decoupling`, `verify` (Abgehakt ≠ trainiert), `schedule`, `workout`, `race`, `lint`, `rules`, `session` (Soll/Ist + Notenvorschlag), `weekend`. When/how to use them → coach + feedback skill.
- **Nutrition**: `nutrition_daily` (Vita Fit) — queries in `db/README.md` → Nutrition. No row = not logged, never 0.
- **Objective analysis**: query `db/training.duckdb`, never guess. Terrain-robust metric = **Pace in Zone** (GLOSSARY.md).

## Maintenance Contract (keep living docs fresh)

These files rot if not updated. Every agent touching training MUST keep them current.
Each carries a `Last updated` line — treat >30 days stale as a flag.

| File | Update trigger | Who/when |
|------|----------------|----------|
| `README.md` (engine) | Any change to CLI commands, skills, data flow, repo layout or house rules | whoever makes the change, same commit — `tests/test_readme.py` enforces the command table |
| `athlete/STATUS.md` + `athlete/STATUS-log.md` | Every plan or feedback run (snapshot overwrite + log entry) | coach skill (tracking step) · feedback skill step 5 (tracking) |
| `athlete/race-predictions/` | Every coach run (one template file per week; legacy files untouched) | coach skill step 12 → race-prediction skill |
| `athlete/injuries.md` | Any pain/illness/injury reported, or comeback/deload week | feedback (on report) · coach (on reaction) |
| `athlete/benchmarks.md` | After a race, time trial, or notable test/PR run | feedback (race/test session) |
| `athlete/benchmarks.md` reference paces | After a training block — refresh with `training pace` | manual/coach |
| `athlete/athlete.md` | Goal / equipment / target-race change | manual or coach when race changes |
| `athlete/zones.md` | New lactate test / zone change | manual — edit ONLY this file |
| **Schedule** (`schedule.backend`, e.g. todo/Vikunja List `Training`, label `training`) | **ANY change to a `athlete/trainings/week-*` plan** (new plan, reschedule, cancel, illness/injury edit) | coach/reschedule skill: `training schedule sync` |

**The week plan is the source; the schedule is its mirror** ([ADR 0004](docs/adr/0004-schedule-backend-is-a-seam.md)).
Whenever a training-plan day is added, changed, moved, or cancelled in `athlete/trainings/`, run
`training schedule sync [--week WW-YYYY]` in the SAME change. Every run/bike Einheit carries its
`@workout run|bike …` line in the plan body (lint checks it). Rest days and ~~cancelled~~ Einheiten = no task.
Never call `todo` (or any to-do app) directly — `training schedule list|find|add|move|edit|done|rm` is the only interface.

Rule: update the relevant file in the SAME change as the plan/feedback, and commit together (in the athlete repo).
When unsure if something changed, re-read `athlete/STATUS.md` first and reconcile.

**Consistency check**: run `scripts/lint.sh` before committing training-doc changes.
**Lint rules are data**: spacing, counts, doc length, staleness, forbidden words → `training/rules.toml` (format documented there), athlete overrides in
`athlete/rules.toml`. New rule = new TOML table, no code. `training rules` checks them, `training rules slots <day> <title>` finds a new day for a missed Einheit. ([ADR 0007](docs/adr/0007-lint-rules-are-data.md))
It verifies the current-race symlink, single zone source, HealthFit-only rule, and staleness, and —
only if the athlete uses a digitized strength program — that the Kraft pointer (`athlete/strength-plan.md` marker
`strength-pointer`) matches the latest `athlete/trainings/week-*.md` (program, week, page refs vs. the `file=` program).
**Coach: marker bei jedem Plan mitziehen.**

**Bewusste Kraft-am-Reisetag-Ausnahme merken**: Lint sperrt Kraft an Kalender-Reisetagen.
Abflug- und Rückflugtag (letzterer, wenn die Kalender-Notes departure/return/Rückflug nennen)
sind automatisch erlaubt. Für jeden anderen bewussten Ausnahme-Tag den Marker
`<!-- lint-allow: kraft-travel — Grund -->` irgendwo in den Tagesabschnitt der
`athlete/trainings/week-*.md` schreiben. Lint überspringt diesen Tag dann dauerhaft & still.
