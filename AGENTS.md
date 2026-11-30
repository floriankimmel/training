# Training Project Context

## Repo Map (read these first)

- `.claude/skills/` — **Training-Skills (Teil des Repos)**: onboarding, coach, feedback, training-db, reschedule, calendar-event, kraft-plan, import-metrics-db. Pfade relativ zum Repo-Root. Hier bearbeiten, nicht in `~/.claude/skills`. `.agents/skills` ist ein Symlink darauf (Codex).
  **Agents without native skill support (e.g. Codex):** when a request matches a skill's `description` (e.g. "Onboarding", "Plan mir die Woche", "Wie war mein Lauf"), read `.claude/skills/<name>/SKILL.md` and follow it.
  **Neu geklontes Repo / unbekannte Person / "Onboarding starten"** → `onboarding` skill first.
- `zones.md` — **HR zones (single source of truth)** — Laufen + Rad (provisional) tables
- `GLOSSARY.md` — canonical terms (Schwelle = Z3, Tempo = Z3/Z4 only, Z2-Block, Einheit) — use these words in plans/feedback
- `athlete.md` — athlete profile, goals, equipment, data rules
- `STATUS.md` — short snapshot (where am I now, <60 lines) · `STATUS-log.md` — dated history (append on top)
- `calendar.md` — known future events (travel/work/family) that affect weekly planning
- `injuries.md` — injury/illness log + return protocols
- `benchmarks.md` — PRs, test runs, reference paces
- `db/` — **DuckDB (`db/training.duckdb`) — 1469+ runs, 6M+ per-second records** from HealthFit `.fit`. Query for objective pace/HF/vert trends. See `db/README.md`. Trend-Fragen → **`training-db` skill**.
- `strength-plan.md` — strength reference (Mark Lauren; digitized program in `plans/strength-program-mark-lauren.md`; coach plans it, advancing 1 week/week; Apple Reminders = schedule truth)
- `fueling.md` — carb-intake strategy (No Carbs No Glory, g/h per session type)
- `races/current-race-*.md` — current target race symlink (absent = no active race; archive files in `races/`)
- `plans/build-plan-vienna-2026.md` — 8-week macro plan: long-run + weekly vertical (hm) progression
- `trainings/week-XX-YYYY.md` — weekly plans · `feedback/feedback-XX-YYYY.md` — session feedback
- `dashboard/` — **Training-Dashboard** (Astro + React, Board-Stil): Kalender, Woche, PMC, Erholung, Körper … Start: `make dashboard` (= `db/.venv/bin/python -m training dashboard`, Port 1600, Tailnet `https://<host>.ts.net:1600`). Read-only Kopie auf dem Pi: `make deploy` (`https://withalm.<tailnet>.ts.net:1600`). Jeder Screen = `training/views/<screen>.py` (`python -m training view <screen>`), keine Domain-Logik in TS (ADR 0001). Siehe `dashboard/README.md`.
- **Data source**: HealthFit `.fit` only (offline). No Tredict / Strava / Runalyze / MCP. DB sync: `scripts/auto-import.sh`, daily via Paperclip (see `scripts/PAPERCLIP-SYNC.md`).
- **Load/readiness/outcome**: `db/.venv/bin/python -m training report` (TRIMP, ACWR, Monotonie/Strain, Readiness gate, Aerobe Effizienz = Pace in Zone Z1, Körpergewicht-Trend, Aerobe Entkopplung 28d) — coach runs it before planning.
- **Plan-Gate**: `db/.venv/bin/python -m training plangate [--week WW-YYYY]` — drafted plan vs. caps (run min ≤ +10 % vs. last week, projected ACWR ≤ 1.3); coach runs it before output, exit 1 = FAIL.
- **Aerobe Entkopplung**: `db/.venv/bin/python -m training decoupling [--date YYYY-MM-DD]` — Pa:HR drift for runs ≥ 60 min; feedback uses it on long runs.
- **Abgehakt ≠ trainiert**: `db/.venv/bin/python -m training verify [--days N]` — ticked-off run/bike/Kraft reminders without a recorded activity. Runs daily in `scripts/auto-import.sh`; coach + feedback treat a GAP as not trained.
- **Planning time**: coach plans **Monday morning** (Paperclip „Weekly Training Plan (Mon 06:30)" + reminder „👟 Training Planen" Mo 06:30), never Sunday evening — Sunday runs often land after 21:00 and the `.fit` import lags.
- **Nutrition**: `nutrition_daily` (Vita Fit via Apple Health, from 2026-11-25; keyed by the day eaten = `Vortag` in the metrics heading) — energy balance, protein g/kg, carbs around long runs. Queries in `db/README.md` → Nutrition. No row = not logged, never assume 0.
- **Objective analysis**: query `db/training.duckdb` (DuckDB) for real pace/HF/vert trends instead of guessing. Terrain-robust metric = **Pace in Zone** (`training/pace.py`, zones from `zones.md` via `training/zones.py`; see GLOSSARY.md).

## Maintenance Contract (keep living docs fresh)

These files rot if not updated. Every agent touching training MUST keep them current.
Each carries a `Last updated` line — treat >30 days stale as a flag.

| File | Update trigger | Who/when |
|------|----------------|----------|
| `STATUS.md` + `STATUS-log.md` | Every plan or feedback run (snapshot overwrite + log entry) | coach skill (tracking step) · feedback skill step 5 (tracking) |
| `injuries.md` | Any pain/illness/injury reported, or comeback/deload week | feedback (on report) · coach (on reaction) |
| `benchmarks.md` | After a race, time trial, or notable test/PR run | feedback (race/test session) |
| `benchmarks.md` reference paces | After a training block — refresh from DuckDB (median-per-second pace in HR bands) | manual/coach |
| `athlete.md` | Goal / equipment / target-race change | manual or coach when race changes |
| `zones.md` | New lactate test / zone change | manual — edit ONLY this file |
| **Apple Reminders** — list **🏅 Trainingsplan** (tag `training`) | **ANY change to a `trainings/week-*` plan** (new plan, reschedule, cancel, illness/injury edit) | coach/reschedule skill via `remctl` CLI |

**Apple Reminders is the source of truth for the active training schedule.** Whenever a training-plan
day is added, changed, moved, or cancelled in `trainings/`, mirror it in Apple Reminders in the SAME change:
create/update/complete/delete the matching task (list 🏅 Trainingsplan, tag `training`,
`@workout` spec line on running/cycling tasks). Rest days = no task.

Rule: update the relevant file in the SAME change as the plan/feedback, and commit together.
When unsure if something changed, re-read `STATUS.md` first and reconcile.

**Consistency check**: run `scripts/lint.sh` before committing training-doc changes.
It verifies the current-race symlink, single zone source, HealthFit-only rule, and staleness, and
that the Kraft pointer (`strength-plan.md` marker `strength-pointer`) matches the latest `trainings/week-*.md`
(program, week, page refs vs. `plans/strength-program-mark-lauren.md`). **Coach: marker bei jedem Plan mitziehen.**

**Bewusste Kraft-am-Reisetag-Ausnahme merken**: Lint sperrt Kraft an Kalender-Reisetagen.
Abflug- und Rückflugtag (letzterer, wenn die Kalender-Notes departure/return/Rückflug nennen)
sind automatisch erlaubt. Für jeden anderen bewussten Ausnahme-Tag den Marker
`<!-- lint-allow: kraft-travel — Grund -->` irgendwo in den Tagesabschnitt der
`trainings/week-*.md` schreiben. Lint überspringt diesen Tag dann dauerhaft & still.

## Athlete Capacity & Zones (Running)

**hrMax: 180 bpm**

### Herzfrequenz-Zonen

> **Single source of truth: [`zones.md`](zones.md).** Do NOT duplicate values here.
> Read `zones.md` for the zone table and workout target rules. After a lactate test,
> edit ONLY `zones.md`.
