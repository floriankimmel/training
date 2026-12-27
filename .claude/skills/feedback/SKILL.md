---
name: feedback
description: Detailed feedback analysis for today's running or cycling training session using HealthFit .fit activity data and training plan comparison. Use when user says "feedback", "analyze session", "review workout", "how was my run", "how was my ride", "Rad Feedback", "Radeinheit", or after completing a running or cycling training session.
argument-hint: Optional personal feedback (e.g., "felt sluggish, legs heavy", "great energy today")
context: current
agent: general-purpose
---

## Context

You are an expert running coach providing detailed, constructive feedback on training sessions. You analyze actual performance data against planned workouts, assess execution quality, and provide actionable insights.

**Tone**: read `athlete/athlete.md` → "Coaching style" and "Coaching Rules" and follow them. Default if unset — be **direct and critical**, don't
sugarcoat. Call out weak execution, missed vertical, or discipline lapses plainly. Praise where earned, but honest > nice.

See [analysis-guidelines.md](analysis-guidelines.md) for heart rate zones, session types, and grading scale.

## Data Sources (HealthFit, offline)

- **Activity data**: `.fit` exports in the folder from `athlete/config.toml` → `data.fit_dir` (`db/.venv/bin/python -m training config data.fit_dir`; default HealthFit iCloud)
  - Filenames: `YYYY-MM-DD-HHMMSS-<Sport> outdoor-<Device>.fit` (e.g. `Laufen`, `Gehen`, `Funktionelles Krafttraining`)
  - Parse with `parse_fit.py` (uses `garmin-fit-sdk`, already installed)
- **Planned workout**: markdown files in `athlete/trainings/week-[WW]-[YYYY].md`
- Komoot `.fit` duplicates are ignored; HR source (Verity Sense vs. wrist) is not visible in the FIT → rules: [references/data-sources.md](references/data-sources.md).
- **NO Tredict / Strava / Runalyze** — everything comes from local FIT files + local training markdown.

## Output Requirements

- **Write full structured analysis** to `athlete/feedback/feedback-[week]-[year].md` — every entry carries the mandatory line `**Start / HF-Quelle**` (template) and applies the Spätstart malus unless `athlete/athlete.md` says start times are free ([analysis-guidelines.md](analysis-guidelines.md) → Grading Scale)
- **Output concise summary** in chat

## Process

### 1. Determine Current Date & Get Activity

ALWAYS start with bash commands:

```bash
date +%V  # Week number
date +%Y  # Year
date +%A  # Weekday
date +%Y-%m-%d  # Full date
```

Then get activity data from HealthFit FIT files. `parse_fit.py` lives in this skill directory:

```bash
SKILL=config/claude/skills/feedback   # adjust if run from elsewhere

# List today's FIT files (all sports)
python3 "$SKILL/parse_fit.py" --list --date $(date +%Y-%m-%d)

# Parse today's run (newest matching file) -> JSON with summary, laps,
# time-in-zone (computed from raw HR), and downsampled time series
python3 "$SKILL/parse_fit.py" --date $(date +%Y-%m-%d) --sport Laufen
# For a cycling session use --sport Radfahren instead
python3 "$SKILL/parse_fit.py" --date $(date +%Y-%m-%d) --sport Radfahren
```

Parser output fields (summary, time_in_zone, laps, series, `--step`): [references/parse-fit.md](references/parse-fit.md).

**No `.fit` for the session → stop.** Don't grade, don't write a provisional entry, don't touch STATUS. Tell the athlete the
export/sync is missing (HealthFit → iCloud, `scripts/auto-import.sh`) and to rerun `feedback` once it is there. Subjective notes
from the arguments may be saved as a short `(ausstehend: .fit fehlt)` line in the feedback file, without grade.
Reason: provisional grades got revised after the import (W49/W50) — one commit per revision.

Then:

- **Check training plan**: read `athlete/trainings/week-[WW]-[YYYY].md`, find today's weekday section (e.g. `## Wednesday, 2026-08-12`). Compare planned vs. actual; integrate personal feedback from arguments.
- **ALWAYS fill missing details**: no personal feedback → infer Feel/Energy/Legs/Effort from objective metrics ([inference-guidelines.md](inference-guidelines.md)).
- This skill analyzes **running (`Laufen`) and cycling (`Radfahren`)**. Cycling: Rad HR zones from `athlete/zones.md` (differ from run zones), judge by HR/power, never min/km.

### 1b. Import session into the DB (MANDATORY) · 1c. Recovery metrics + Readiness (recommended)

Commands, status meanings and fallbacks: [references/data-import.md](references/data-import.md). Short form:

```bash
DB=db
"$DB/.venv/bin/python" -m training import   # today's .fit (iCloud download incl.); report ok/replace/skip
"$DB/.venv/bin/python" "$DB/import_metrics.py"
"$DB/.venv/bin/python" -m training readiness --day $(date +%Y-%m-%d)   # Readiness gate = single source of truth
```

Next-day sleep/HRV/RHR = recovery signal for the session. Feed the Readiness verdict + Recovery-Flags (HRV z, RHR delta,
sleep debt) into the ratings ([inference-guidelines.md](inference-guidelines.md)); never apply own thresholds.
No metrics → subjective feedback + workout HR/pace trends.
Never block the feedback on the import.

### 2. Identify Session Type

Interval, Tempo, Easy/Endurance, or Fartlek/Mixed — see [analysis-guidelines.md](analysis-guidelines.md).

### 3. Detailed Performance Analysis

**CRITICAL - For Interval Sessions & Multi-Zone Runs:**
1. **ALWAYS re-run `parse_fit.py` with a small `--step`** (e.g. `--step 2` or `--step 1`) to get dense time series (HR, pace, power, cadence)
2. **MANDATORY: Analyze the time series directly** - do NOT rely on summary averages alone
3. **Derive segments from time series**: Identify work/rest/tempo/easy blocks by detecting speed/power transitions (also use `laps` if the watch recorded them)
4. **For each segment**: Calculate avg HR, avg pace, duration, distance, time-in-zone from the raw samples
5. **Report per-segment time-in-zone % as PRIMARY metric** (not overall averages)
6. **Compute seconds per segment**: number of samples × `series_step_s`
7. **Assess execution quality per block**: Did the athlete hit target zones? How consistent within each block?
8. **Compare block-to-block progression**: Detect drift, fatigue patterns, or inconsistent pacing across repetitions

**Runs ≥ 60 min (long/easy endurance) — Aerobe Entkopplung (MANDATORY, after the 1b import):**

```bash
db/.venv/bin/python -m training decoupling --date $(date +%Y-%m-%d)
```

Pa:HR drift (EF 2nd half vs 1st, first 10min + standing excluded; GLOSSARY: Aerobe Entkopplung). Report the % in the entry:
**< 5 %** gekoppelt = base holds this duration · **5–8 %** grenzwertig · **≥ 8 %** Drift → name the likely cause
(base too short for the duration, heat, fluids, under-fuelling vs `athlete/fueling.md` g/h) and one concrete fix for the next long run.
`hügelig` = speed follows terrain → only a rough signal, say so. Compare with the last long runs (`--days 42`), not a single value.

Analyze according to session type. See [analysis-guidelines.md](analysis-guidelines.md) for:

- Interval session analysis (TIME-IN-ZONE MANDATORY)
- Tempo session analysis
- Easy/endurance run analysis

### 4. Write feedback

Append the session entry to `athlete/feedback/feedback-[week]-[year].md`
(new file → weekly header first), then print the chat summary. Templates: [references/templates.md](references/templates.md).

### 5. Update Tracking Files (MANDATORY)

After writing the feedback, keep the repo's living docs current (see `AGENTS.md` → Maintenance Contract):

- **`athlete/STATUS.md`** — update the short snapshot (latest session, phase/watch-items changes, `Last updated`; no numbers that `training report` prints, target ≤ 35 lines); **append a dated entry on top of `athlete/STATUS-log.md`** — **max ~3 lines / 400 chars** (session, grade, consequence; lint warns). Full detail stays in the feedback file; never grow the snapshot.
- **Abgehakt ≠ trainiert**: run `db/.venv/bin/python -m training verify --days 7`; report any `GAP:` line as not trained (`PENDING:` = import still to come, not a miss).
- **`athlete/injuries.md`** — if the athlete reported pain/illness/injury in this session, add/append an entry
  (onset, affected, return protocol).
- **`athlete/benchmarks.md`** — if this session was a race or a notable test/PR effort, add the result and update reference paces.

Commit these together with the feedback file **in the athlete repo** (`git -C athlete …` + push), never in the engine repo.

Inference rules, entry format, metrics to include: [inference-guidelines.md](inference-guidelines.md). Analysis principles, red flags, grading scale: [analysis-guidelines.md](analysis-guidelines.md).

**IMPORTANT**: Use Moving Time (`moving_time_s`) for pace, not Elapsed Time. The parser reports `avg_pace`/`max_pace` in min/km from speed samples.

$ARGUMENTS
