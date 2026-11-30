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
        PY["python -m training<br/>report · readiness · plangate<br/>decoupling · verify · lint · view"]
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
    COACH -->|trainings/week-WW-YYYY.md| PLAN["📝 Weekly plan"]
    COACH -->|remctl, backend = reminders| REM["📱 Apple Reminders<br/>list from config.toml"]
    REM -->|athlete trains| FIT
    REM -->|ticked off → verify| PY
    FIT -->|parse_fit| FB
    PY -->|decoupling| FB
    FB -->|feedback/ · STATUS.md<br/>injuries.md · benchmarks.md| COACH
    RS --> PLAN & REM
    PY -->|view| WEB["🖥️ Astro dashboard"]
    WEB -->|make deploy| PI["🥧 Pi read-only copy"]
```

| Step | Who | What happens |
|---|---|---|
| **1 · Plan** | `coach` skill | Runs the load/readiness report, reads race context, status, injuries and calendar. Writes `athlete/trainings/week-WW-YYYY.md` and (optionally) mirrors every session to Apple Reminders with an `@workout` spec. |
| **2 · Execute** | Athlete | Trains with a watch (chest strap recommended). HealthFit exports a `.fit` file. |
| **3 · Analyze** | `feedback` skill | Parses the `.fit`, grades the session against the plan, updates `athlete/STATUS.md`, `injuries.md`, `benchmarks.md`. |
| **4 · Adjust** | `reschedule` skill | Moves, swaps or cancels sessions across the plan *and* Reminders in one change when life gets in the way. |

---

## ✨ Highlights

- **🎯 Readiness gate, not vibes.** HRV (3-day z-score vs. 30 days), resting HR and sleep debt each raise at most one recovery flag → **GREEN / AMBER / RED**. Only the gate changes the plan. ([ADR 0002](docs/adr/0002-readiness-is-the-z-score-gate.md))
- **⛰️ Terrain-robust fitness metric.** *Pace in Zone*: median per-second pace inside a fixed HR band. Trail and flat runs are finally comparable.
- **✅ Ticked off ≠ trained.** `python -m training verify` catches reminders marked done with no recorded activity. A GAP counts as *not trained*.
- **🔒 Single sources of truth, enforced by lint.** HR zones live only in `athlete/zones.md`. `scripts/lint.sh` checks symlinks, zone duplication, stale docs, the strength pointer and that Reminders match the weekly plan.
- **🧾 Decisions are written down.** Architecture choices are recorded as [ADRs](docs/adr/).
- **⏰ Can run itself.** `scripts/auto-import.sh` syncs `.fit` and metrics; schedule it and the weekly plan with any scheduler (e.g. Paperclip, see `scripts/PAPERCLIP-*.md`).
- **🗣️ Coached the way you ask for.** Tone, rules and strength approach come from your own `athlete.md` and `strength-plan.md`.

---

## 🗺️ Repo map

```text
training/                   ← engine (this repo, public)
├── 📖 GLOSSARY.md          canonical terms (Schwelle, Tempo, Z2-Block, Einheit)
├── 🤖 AGENTS.md            agent instructions (Claude Code + Codex)
├── .claude/skills/         coach · feedback · onboarding · reschedule · training-db … (.agents/skills → Codex)
├── templates/athlete/      empty athlete data for onboarding
├── athlete/                🔒 YOUR data — separate private repo, git-ignored here
│   ├── 📍 STATUS.md        ← start here: where am I now (<60 lines)
│   ├── 📜 STATUS-log.md    dated history
│   ├── ⚙️ config.toml      timezone, .fit folder, Reminders list, calendars
│   ├── 👤 athlete.md       profile, goals, equipment, coaching style
│   ├── ❤️ zones.md         HR zones (single source of truth)
│   ├── 📅 calendar.md      future events that shape planning
│   ├── 🩹 injuries.md      injury/illness log + return protocols
│   ├── 🏆 benchmarks.md    PRs, test runs, reference paces
│   ├── 💪 strength-plan.md how YOU train strength (optional digitized program)
│   ├── races/ plans/       race files, macro plans, strength program
│   ├── trainings/          week-WW-YYYY.md weekly plans
│   ├── feedback/           feedback-WW-YYYY.md session analyses
│   └── metrics/            daily HRV · RHR · sleep · weight
├── training/               🐍 Python domain core (zones, pace, readiness, load, report, plan gate, decoupling, verify, lint)
├── db/                     🦆 DuckDB + .fit importers
├── dashboard/              🖥️ Astro + React + Tailwind dashboard
├── scripts/                auto-import, lint, dashboard deploy, Paperclip routine docs
├── tests/                  pytest suite
└── docs/adr/               architecture decision records
```

---

## 🚀 Quick start

```bash
# install the domain core
python -m venv db/.venv
db/.venv/bin/pip install -e '.[dev]'

# your private athlete data (or run the onboarding skill)
git clone <your-athlete-repo> athlete

# load, readiness and outcome report (TRIMP, ACWR, Monotonie/Strain, Pace in Zone, weight trend)
db/.venv/bin/python -m training report

# ticked-off reminders without a recorded activity
db/.venv/bin/python -m training verify --days 7

# plan gate for the latest drafted week (run min <= +10 %, projected ACWR <= 1.3; exit 1 = FAIL)
db/.venv/bin/python -m training plangate

# aerobic decoupling (Pa:HR drift) for runs >= 60 min
db/.venv/bin/python -m training decoupling --days 28

# consistency check + tests (also run in CI)
bash scripts/lint.sh
db/.venv/bin/python -m pytest -q
```

Other subcommands: `config`, `dashboard`, `insights`, `readiness`, `view`, `zones`.

---

## 📏 House rules

0. **Engine and athlete data never mix.** Personal files live only in the private `athlete/` repo; commit them there.
1. **HealthFit `.fit` is the only data source.** Parsed offline. No Strava, Tredict or Runalyze.
2. **Apple Reminders holds the schedule** (when `schedule.backend = "reminders"` in `config.toml`). Any plan change is mirrored in the same commit. ([ADR 0003](docs/adr/0003-apple-reminders-holds-the-active-schedule.md))
3. **Living docs stay fresh.** Every file has a `Last updated` line; >30 days is flagged. See the maintenance contract in [`AGENTS.md`](AGENTS.md).
4. **Plan on Monday morning, never Sunday night.** Late Sunday runs need time to import.
5. **Lint before commit.** A pre-commit hook in `.githooks/` enforces it.

<div align="center">

---

*Built one Einheit at a time.*

</div>
