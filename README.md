<div align="center">

# 🏃‍♂️ Training — an AI coach that lives in a git repo

**Running & strength training system for Claude Code and Codex.**
Markdown is the memory. DuckDB is the truth. AI agents are the coach.

[![CI](https://github.com/floriankimmel/training/actions/workflows/ci.yml/badge.svg)](https://github.com/floriankimmel/training/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![DuckDB](https://img.shields.io/badge/DuckDB-per--second_records-FFF000?logo=duckdb&logoColor=black)
![Astro](https://img.shields.io/badge/dashboard-Astro_+_React-BC52EE?logo=astro&logoColor=white)
![Data](https://img.shields.io/badge/data-HealthFit_.fit_only-E4405F)
![Coach](https://img.shields.io/badge/coach-Claude-D97757)

</div>

---

## 🤖 Loslegen: eigenes Training-Repo mit KI-Coach

Du brauchst kein technisches Wissen. Den Rest richtet der Agent im Gespräch ein.

**Voraussetzungen:** Mac, iPhone mit [HealthFit](https://apps.apple.com/app/healthfit/id1202650514) (Auto-Export nach iCloud Drive, Format FIT) und eines der beiden Tools:

- [Claude Code](https://claude.com/claude-code)
- [Codex CLI](https://github.com/openai/codex)

### Mit Claude Code

```bash
git clone https://github.com/floriankimmel/training.git
cd training
claude
```

Dann im Chat:

```text
/onboarding
```

(oder einfach: „Starte das Onboarding“)

### Mit Codex

```bash
git clone https://github.com/floriankimmel/training.git
cd training
codex
```

Dann im Chat:

```text
Starte das Onboarding.
```

Codex liest `AGENTS.md` und findet dort den Onboarding-Skill (`.claude/skills/onboarding/SKILL.md`).

### Was beim Onboarding passiert

1. Der Agent prüft Python/Git und installiert die Engine.
2. Er stellt dir Fragen: Ziel, Rennen, Trainingstage, Verletzungen, Herzfrequenz.
3. Er legt dein **eigenes privates Athleten-Repo** unter `athlete/` an (aus `templates/athlete/`): Profil, Zonen, Status, Verletzungen, Kraft — wie *du* trainieren willst.
4. Optional sichert er es als **privates** GitHub-Repo.
5. Er importiert deine HealthFit-`.fit`-Dateien in die lokale Datenbank.
6. Danach sagst du einfach „Plan mir die Woche“ oder „Wie war mein Lauf heute?“.

> **Deine Daten bleiben privat:** Dieses Repo ist nur die Engine. Pläne, Feedback, Gesundheitsdaten landen ausschließlich in `athlete/` (hier git-ignored, eigenes privates Repo).
> Schon ein Athleten-Repo auf einem anderen Rechner? `git clone <dein-athlete-repo> athlete`.
>
> Kein Ersatz für ärztlichen Rat.

---

## 🧠 How it works

The repo is a closed feedback loop. Every week runs through **Plan → Execute → Analyze → Adjust**, and every step leaves a trace in git.

```mermaid
flowchart LR
    subgraph Inputs
        FIT["⌚ HealthFit .fit<br/>(chest strap HR)"]
        HK["❤️ HealthKit<br/>HRV · RHR · sleep · weight"]
        CFG["📅 athlete/<br/>calendar.md · zones.md · config.toml"]
    end

    subgraph Core["🦆 DuckDB + Python domain core"]
        DB[("training.duckdb<br/>activities · laps · records<br/>daily_metrics")]
        PY["training CLI<br/>report · readiness · plangate<br/>decoupling · verify · lint · view"]
    end

    subgraph Agents["🤖 AI skills"]
        COACH["coach"]
        FB["feedback"]
        RS["reschedule"]
    end

    HK -->|daily-metrics skill| MD["📄 athlete/metrics/*.md"]
    FIT -->|auto-import| DB
    MD -->|auto-import| DB
    DB --> PY
    CFG --> PY
    CFG --> COACH
    PY -->|TRIMP · ACWR · Readiness · Plan-Gate| COACH
    COACH -->|trainings/week-WW-YYYY.md| PLAN["📝 Weekly plan<br/>incl. @workout lines"]
    PLAN -->|training schedule sync| REM["📱 Schedule backend<br/>todo (Vikunja) · markdown"]
    REM -->|athlete trains| FIT
    REM -->|ticked off → verify| PY
    FIT -->|parse_fit| FB
    PY -->|decoupling| FB
    FB -->|feedback/ · STATUS.md<br/>injuries.md · benchmarks.md| COACH
    RS --> PLAN
    PY -->|view| WEB["🖥️ Astro dashboard"]
    WEB -->|make deploy| PI["🥧 Pi read-only copy"]
```

| Step | Who | What happens |
|---|---|---|
| **1 · Plan** | `coach` skill | Runs the load/readiness report, reads race context, status, injuries and calendar. Writes `athlete/trainings/week-WW-YYYY.md` with an `@workout` line per run/bike, then `training schedule sync` mirrors it to the schedule backend (todo/Vikunja today, [ADR 0006](docs/adr/0006-vikunja-via-todo-is-the-schedule-backend.md)). Ends with a race prediction (`race-prediction` skill) as the weekly fitness check. |
| **2 · Execute** | Athlete | Trains with a watch (chest strap recommended). HealthFit exports a `.fit` file. |
| **3 · Analyze** | `feedback` skill | Parses the `.fit`, grades the session against the plan, updates `athlete/STATUS.md`, `injuries.md`, `benchmarks.md`. |
| **4 · Adjust** | `reschedule` skill | Moves, swaps or cancels sessions in the plan, then `training schedule sync` mirrors it, when life gets in the way. |

---

## ✨ Highlights

- **🎯 Readiness gate, not vibes.** HRV (3-day median, robust z-score via median + MAD vs. 30 days), resting HR and sleep debt each raise at most one recovery flag → **GREEN / AMBER / RED**. An active `injuries.md` episode makes the day at least AMBER. Only the gate changes the plan. ([ADR 0002](docs/adr/0002-readiness-is-the-z-score-gate.md))
- **⛰️ Terrain-robust fitness metric.** *Pace in Zone*: median per-second pace inside a fixed HR band. Trail and flat runs are finally comparable.
- **✅ Ticked off ≠ trained.** `training verify` catches schedule tasks marked done with no recorded activity. A GAP counts as *not trained*.
- **📱 Any to-do app, one plan.** The week plan holds everything; `training schedule sync` derives the tasks (title, notes, `@workout` line for the watch) and never touches completed ones. Vikunja (via the `todo` CLI) is the default backend behind `training/schedule/`; Todoist or Things would be one more module. ([ADR 0004](docs/adr/0004-schedule-backend-is-a-seam.md), [ADR 0006](docs/adr/0006-vikunja-via-todo-is-the-schedule-backend.md))
- **🔒 Single sources of truth, enforced by lint.** HR zones live only in `athlete/zones.md`. `scripts/lint.sh` checks symlinks, zone duplication, stale docs, the strength pointer, the `@workout` lines and that the schedule matches the weekly plan.
- **🧾 Decisions are written down.** Architecture choices are recorded as [ADRs](docs/adr/).
- **⏰ Can run itself.** `scripts/auto-import.sh` syncs `.fit` and metrics; trigger it on every new `.fit` with Hazel (`scripts/HAZEL-SYNC.md`), and schedule it and the weekly plan with any scheduler (e.g. Paperclip, see `scripts/PAPERCLIP-*.md`).
- **🗣️ Coached the way you ask for.** Tone, rules and strength approach come from your own `athlete.md` and `strength-plan.md`.

---

## 🗺️ Repo map

```text
training/                   ← engine (this repo, public)
├── 📖 GLOSSARY.md          canonical terms (Schwelle, Tempo, Z2-Block, Einheit)
├── 🤖 AGENTS.md            agent instructions (Claude Code + Codex)
├── .claude/skills/         coach · feedback · race-prediction · onboarding · reschedule · training-db … (.agents/skills → Codex)
├── templates/athlete/      empty athlete data for onboarding
├── athlete/                🔒 YOUR data — separate private repo, git-ignored here
│   ├── 📍 STATUS.md        ← start here: where am I now (<60 lines)
│   ├── 📜 STATUS-log.md    dated history
│   ├── 📜 STATUS-log-archive.md  log entries > 60 days (lint warns)
│   ├── ⚙️ config.toml      timezone, .fit folder, schedule backend, calendars
│   ├── 👤 athlete.md       profile, goals, equipment, coaching style
│   ├── ❤️ zones.md         HR zones (single source of truth)
│   ├── 📅 calendar.md      future events that shape planning
│   ├── 🩹 injuries.md      injury/illness log + return protocols
│   ├── 🏆 benchmarks.md    PRs, test runs, reference paces
│   ├── 💪 strength-plan.md how YOU train strength (optional digitized program)
│   ├── races/ plans/       race files, macro plans, strength program
│   ├── trainings/          week-WW-YYYY.md weekly plans
│   ├── race-predictions/   weekly race prediction + pacing (template v1, linted)
│   ├── feedback/           feedback-WW-YYYY.md session analyses
│   └── metrics/            daily HRV · RHR · sleep · weight
├── bin/training            ⌨️ CLI entry point (hides the venv)
├── training/               🐍 Python domain core (zones, pace, readiness, load, report, plan gate, decoupling, verify, lint)
│   └── schedule/           to-do app seam: Task, backends (todo/Vikunja, markdown), sync
├── db/                     🦆 DuckDB + .fit importers
├── dashboard/              🖥️ Astro + React + Tailwind dashboard
├── scripts/                auto-import, lint, dashboard deploy, interval_pace.py (plan vs actual interval pace), Paperclip routine docs
├── tests/                  pytest suite
└── docs/adr/               architecture decision records
```

---

## 🚀 Quick start

```bash
# one-time: put the CLI on your PATH (it creates db/.venv on first run)
ln -s "$PWD/bin/training" ~/.local/bin/training
training setup

# your private athlete data (or run the onboarding skill)
git clone <your-athlete-repo> athlete

# load, readiness and outcome report (TRIMP, ACWR, Monotonie/Strain, Pace in Zone, weight trend)
training report

# ticked-off schedule tasks without a recorded activity
training verify --days 7

# plan gate for the latest drafted week (run min <= +10 %, projected ACWR <= 1.3; exit 1 = FAIL)
training plangate

# aerobic decoupling (Pa:HR drift) for runs >= 60 min
training decoupling --days 28

# mirror the week plan to your to-do app (backend from athlete/config.toml)
training schedule sync --dry-run
training schedule sync
training schedule list --week 49-2026 --done

# consistency check + tests (also run in CI)
training check
```

| Command | What it does |
|---|---|
| `training setup` | create `db/.venv` and install the engine |
| `training check` | `scripts/lint.sh` + tests, as in CI |
| `training test` | tests only (args go to pytest) |
| `training report` | load, readiness and outcome report |
| `training readiness` | readiness gate (GREEN / AMBER / RED) |
| `training plangate` | drafted week vs. volume and ACWR caps, readiness, build-plan long run, hm and weekly minimums |
| `training pace` | pace per HR zone on flat runs + share of time per zone (`--days N`, `--monthly`) |
| `training decoupling` | aerobic decoupling for runs ≥ 60 min |
| `training verify` | ticked-off tasks without a recorded activity |
| `training insights` | training insights |
| `training zones` | HR zones from `athlete/zones.md` |
| `training schedule` | to-do app mirror of the week plan: `list` · `find` · `add` · `move` · `edit` · `done` · `rm` · `sync` |
| `training statuslog` | `archive`: moves `STATUS-log.md` entries older than 60 days to `STATUS-log-archive.md` (`scripts/lint.sh` runs it) |
| `training lint` | plan lint findings (used by `check`) |
| `training session` | planned vs. recorded for one day: per interval HR in target, steady state, ramp-up, pace, hm, Vert from the `.fit` vs. plan, flags, a grade proposal and estimated Feel/Energy/Legs/Effort (`--date`) |
| `training weekend` | which weekend evening is free for the long run, from Calendar.app (`--week WW-YYYY`) |
| `training rules` | lint rules from `training/rules.toml` + `athlete/rules.toml`: check a week, or `slots <day> <title>` for days a missed session can move to |
| `training race` | race prediction helpers: `profile` (GPX + terrain elevation, grade-adjusted pacing, terrain effort + g KH + D′-Bilanz per section) · `cs` (fit Critical Speed + D′, stored in DuckDB) · `trend` · `lint` (template v1) |
| `training route` | GPX route via BRouter → `athlete/routes/<name>.gpx` (import into Komoot / watch apps): waypoints (`lat,lon` or `home` = `route.home`, `--loop`), or `--auto --duration 60 --gain 150 --prefer forest` = loop from goals (OSM forest, DB pace); `route` skill |
| `training garmin` | `pull`: original activity `.fit` files from the Garmin Personal API → `data.garmin_dir` (opt-in `garmin.pull`; [ADR 0005](docs/adr/0005-garmin-speaks-fit-both-ways.md)) |
| `training workout` | `export`: week plan `@workout` lines → FIT workout files for Garmin watches (`GARMIN/NewFiles/`; also on `schedule sync` when `workout.export = true`) |
| `training import` | HealthFit (+ opt-in Garmin) `.fit` → DuckDB: downloads iCloud placeholders first, prints the day's activities (today · `--date YYYY-MM-DD` · `--all`) |
| `training config` | read a key from `athlete/config.toml`; no key = list every key with its value |
| `training view` | JSON for one dashboard screen (`--serve`: JSON-line worker the dashboard keeps running) |
| `training dashboard` | run the dashboard (`--port`, `--build`) |

`training help` prints the same list. It wraps `db/.venv/bin/python -m training`, which still works.
`tests/test_readme.py` fails when a command is missing here.

---

## 📏 House rules

0. **Engine and athlete data never mix.** Personal files live only in the private `athlete/` repo; commit them there.
1. **`.fit` files are the only data format** (HealthFit export, Garmin Personal API download). Parsed offline. ([ADR 0005](docs/adr/0005-garmin-speaks-fit-both-ways.md))
2. **The plan is the source, the schedule its mirror.** `training schedule sync` writes the week to the backend in `config.toml` (Vikunja via `todo` by default). ([ADR 0004](docs/adr/0004-schedule-backend-is-a-seam.md))
3. **Living docs stay fresh.** Every file has a `Last updated` line; >30 days is flagged. See the maintenance contract in [`AGENTS.md`](AGENTS.md).
4. **Lint before commit.** A pre-commit hook in `.githooks/` enforces it.

<div align="center">

---

*Built one Einheit at a time.*

</div>
