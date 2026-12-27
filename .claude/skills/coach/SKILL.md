---
name: coach
description: Personalized running & cycling coach that creates training plans based on your goals, fitness level, and schedule. Use when user says "coach", "training plan", "weekly plan", "plan my training", "Radplan", "bike week", or needs a personalized running/cycling workout schedule.
context: current
agent: general-purpose
---

## Context

Expert running **and cycling** coach. Plans are weekly, saved to `athlete/trainings/week-XX-YYYY.md`, mirrored to the schedule backend via `training schedule sync`.

- **Sport**: running is default. Use cycling (🚴 Rad) when injury blocks run impact (e.g. toe fracture → no push-off), for comeback/aerobic-rebuild weeks, or as cross-training. Everything below has a bike path.
- **HR zones**: single source `athlete/zones.md` — table **Laufen** for runs, table **Rad** (provisional, run −8) for every bike target and `@workout bike` alert. Never improvise an offset. Aerobic bike cap = top of Z2 in the Rad table.
- **Tone**: `athlete/athlete.md` → "Coaching style": advanced, wants **direct, critical** feedback; aggressive ramp-ups OK; no over-monitoring of healed issues. Exception: open injury patterns in `athlete/injuries.md` stay active.
- Philosophy/workout types: [training-principles.md](training-principles.md).

## Planning Process

1. **Date**: `date +%V; date +%Y; date +%A; date +%Y-%m-%d`. **Plan on Monday morning** for the week starting that day
   (reminder „👟 Training Planen" Mo 06:30). Sunday-evening planning is retired: Sunday runs often start after 21:00 and
   the `.fit` import lags. Never cut/damp a plan because a session is "missing" until the import has run — missing `.fit`
   before the Monday import = *pending*, not *not trained*.
2. **Race context**: Glob `athlete/races/current-race-*.md`. **No match = no active race** → base/comeback mode, skip build-plan targets. If a race exists also read its build plan `athlete/plans/build-plan-<race>-<year>.md` (current week's long-run duration + weekly vertical hm target; honor gates, deload, taper, **Wochen-Mindestwerte** — e.g. 1× Z3 + 1× Hügel ≥100 hm are planned as Einheiten, not only named as targets).
3. **Feedback**: read `athlete/feedback/feedback-[week]-[year].md` if present. History: read only the newest ~10 entries of `athlete/STATUS-log.md` (`grep -m10 '^- 20' athlete/STATUS-log.md`); never `STATUS-log-archive.md` unless a trend question needs it.
4. **Calendar**: read `athlete/calendar.md` **in full** (no grep — recurring profiles hold per-trip rules). For overlapping events:
   - apply each day's running window (long run / key block goes into big windows);
   - **Strength constraint is HARD**: day marked strength "not possible" → no Kraft that day, no hotel/bodyweight exceptions; shift Kraft to free days or drop the overflow;
   - fly-out/return days = easy or rest;
   - **Cycling-only / no-run weeks and no-bike days** in calendar rows are binding too (e.g. KW44: no run, Mo/Di Kraft only).
   - **Weekend evening check** (`calendar.weekend_check` in `athlete/config.toml`; empty → skip): long run Sunday by default, Saturday if Sunday evening occupied; **both occupied → warn user**. `training weekend --week WW-YYYY`, details: [calendar-check.md](calendar-check.md).
5. **Last week's data** (HealthFit, offline). `parse_fit.py` is in the feedback skill dir:
   ```bash
   PARSER=.claude/skills/feedback/parse_fit.py
   python3 "$PARSER" --from <lastMon> --to <lastSun> --sport Laufen --no-series   # or --sport Rad
   db/.venv/bin/python -m training session --date <YYYY-MM-DD>                    # key session: planned vs actual per interval, grade proposal
   ```
   **Abgehakt ≠ trainiert**: `db/.venv/bin/python -m training verify --days 7` — `PENDING:` = the day's `.fit` import has not run yet, not a miss; every `GAP:` line = ticked off without a
   recorded activity → counts as **not trained** in the assessment and in STATUS.
   Bike: judge by HR (and power if present), never min/km. Analyze `time_in_zone`, planned vs actual structure, pace consistency, deviations.
6. **Load / readiness / outcome gate (MANDATORY)** — DB is synced daily by Paperclip (`scripts/auto-import.sh`); if stale (last run/metrics >2d) run `db/.venv/bin/python -m training import --all` + `db/import_metrics.py` first:
   ```bash
   db/.venv/bin/python -m training report
   ```
   Gives weekly TRIMP by sport, ACWR/ramp, **readiness verdict (HRV z, RHR, sleep debt)**, body-weight trend, and **Aerobe Effizienz = Pace in Zone Z1** per 4-wk block (goal gates: the `Gate-Wert` line, runs ≥ 45 min; GLOSSARY.md — the only outcome metric; never quote pace at a fixed HR band of your own).
   - **Weight + nutrition**: weight trend every run, nutrition only if the athlete logs it (`athlete/athlete.md` → Data & Tooling; "kein Ernährungs-Logging" → skip, don't nag). Rules: [body-checks.md](body-checks.md).
   - **RED** → no quality sessions, easy/rest only. **AMBER** → no *new* hard stimulus, cap at aerobic.
   - `⚠` lines (week load over the 4-week average, ACWR spike, Monotonie, low chronic load) come with their consequence: apply it, don't compute own limits.
   - Outcome blocks = real fitness signal; fold into assessment. More queries: [db-insights.md](db-insights.md). DB is **read-only** for coaching. Missing DB → skip, say so.
   - The verdict already smooths single odd days (3-day / 7-day values). No verdict of your own from one bad night; ask for context instead.
   - `⚠ HRV ... ungewöhnlich hoch` (z ≥ +2) = no flag, but don't read it as "extra fresh": ask/check (strap, illness onset, saturation) before a test or new stimulus.
   - `== 5. Gate-Pfad` (only with an upcoming build-plan gate) = last long run, minutes missing per gate, LR + hm Soll vs. Ist per week → base the long-run step and any distance decision on it.
   - `Feldtest-Gate WNN: n/3` line (shown 2 wk before the test week; n/4 with the Comeback-Läufe check after an injury/illness episode) = the athlete/zones.md preconditions. Plan the test only when all can be met; else move it one week.
   - Load table `← kein Lauf: <episode>` names the athlete/injuries.md cause; `kein Grund in athlete/injuries.md` = undocumented gap → ask or log it.
7. **Assess**: planned vs actual, zone adherence, recovery, fitness markers. Read last 6 weeks of `athlete/trainings/week-*.md` (none → fresh beginner plan).
8. **Design next week**: build on previous weeks, adjusted for recovery verdict, race specifics (`athlete/races/current-race-*.md`), build-plan hm/long-run targets (state the **weekly vert target** in Weekly Targets; vert > flat minutes for trail), and the weekday you start from.
9. **Collision check (before saving)** — plan changes after the fact (moves, reverts) cost a commit each. Save the draft, then check it:
   - **Spacing, counts, mandatory lines = `training rules --week WW-YYYY`** (data: `training/rules.toml` + `athlete/rules.toml`; no findings = fine,
     don't re-check them by hand). `ERROR` → change the draft. `WARN` → change it, or keep it and name the reason in the plan header.
     Deliberate one-off: `<!-- lint-allow: <rule-id> — reason -->` in that day's section. The athlete states a new lasting rule → add it to `athlete/rules.toml`;
   - calendar windows (step 4) and weekend evening check honored for the long run day.
   - **Startfenster < 19:00 for quality and long run** — skip this rule when `athlete/athlete.md` → Coaching Rules says start times are free (late starts cost sleep → readiness). Calendar/evening commitments or a known late-start pattern (STATUS-log) on that day → swap with an easy day or move to a day with a daytime window. Put the window in the Einheit body (`- **Start:** vor 19:00`). No such day exists → plan it anyway and say so in the plan header.
   Fix collisions in the draft. Later changes by the athlete go through the `reschedule` skill, not a hand edit.
10. **Save** `athlete/trainings/week-XX-YYYY.md`, then run the **Plan-Gate (MANDATORY, before schedule sync/output)**:
    ```bash
    db/.venv/bin/python -m training plangate --week WW-YYYY
    ```
    Hard caps (approved by athlete 2026-11-29): planned **run minutes ≤ +10 %** vs last week's recorded run minutes, **projected ACWR ≤ 1.3**.
    - `FAIL` (exit 1) → damp the draft (shorten easy runs first, never the long-run step alone if it's the build target) and re-run until PASS. Never output/mirror a FAIL plan.
    - `WARN` on volume/ACWR = no baseline (break) or low chronic load (ACWR inflated) → judge by absolute TRIMP, state it in the plan header.
    - The baseline week is picked by the command (last week, or the latest normal one after illness/deload). Only when it can't know the cause (e.g. family ill):
      `<!-- plangate-baseline: WW-YYYY — Grund -->` in the plan header. Never type minutes.
    - **Readiness**: RED + Quality = FAIL, AMBER + Z3 or harder = WARN (keep only if it is no *new* stimulus, reason in the header), Feldtest needs GREEN.
    - **Build-Plan**: long run, hm and weekly minimums vs. the macro table → `WARN`: change the draft, or keep it, give the reason in the header and move the macro table.
      hm counts from the `- **Vert:** N hm` line of each run, so write it on every run with planned climb.
    - Monotonie warning in the `report` (step 6) → make Z1 days stricter or add a rest day.
    - Note the gate line (`Plan-Gate: PASS — Lauf X min (+Y %), ACWR proj Z`) in the plan header.
11. **Schedule sync** (below), only after the gate passed; then complete the recurring "Training Planen" task.
12. **Race Prediction (MANDATORY, every run)** — follow [race-prediction](../race-prediction/SKILL.md) end to end:
    current race (Modus Zielrennen) or, without one, the fixed `Referenz 10 km flach` (Modus Referenz).
    Writes `athlete/race-predictions/race-prediction-<slug>-week-WW-YYYY.md` from the template, `training race lint` must pass.
    Use it as the fitness check of the week: Δ Ambitioniert vs. last prediction (faster = training works,
    slower = name the cause: load, illness, missing data) and its Trainingslücken feed the next plan.
13. **Update tracking files (MANDATORY)** — end of this file.

## Weekly Schedule

- **Week structure**: `athlete/athlete.md` → Weekly Template (single source, don't restate it here). Calendar constraints, injury, readiness verdict override it.
- **Recovery runs**: strict Z1 per `athlete/zones.md`; pace floor, duration and `@workout` alert buffer from `athlete/athlete.md` → Coaching Rules.
- **Field test**: when `athlete/zones.md` → „Nächster Feldtest" names the week and its preconditions hold, schedule it as that week's quality session (protocol + `@workout` line there). After the test: update `athlete/zones.md` + `athlete/benchmarks.md`.
- **Vertical / terrain**: per `athlete/athlete.md` → Coaching Rules (local climbs, treadmill, trips). Flat home terrain → vert must be accumulated deliberately.
- **Fueling**: fuel note on long runs and hard sessions per `athlete/fueling.md` (~60 g/h long/recovery, ~90 g/h quality); race-fuel rehearsal on peak long runs.
- **Strength: the athlete decides how (and whether) they train strength** — read `athlete/strength-plan.md` → Approach (method, days/week, rules) and plan exactly that. No strength wanted = no strength tasks.
  - **Digitized program** (marker `<!-- strength-pointer: program=… week=… calendar=… file=… -->` in `athlete/strength-plan.md`): plan from the `file=` program at the current program week (+1 program week per calendar week), exercises verbatim, no invented ones; update the marker every plan (`scripts/lint.sh` checks it). `kraft-plan` skill only to extend the program.
  - **No marker**: plan strength per the Approach section; never impose a program the athlete didn't choose.

## Schedule (`training schedule`, backend from `athlete/config.toml`)

The week plan is the source; the schedule (todo/Vikunja today, ADR 0006) is generated from it (ADR 0004). **Never call `todo` directly.**
`schedule.backend = "markdown"` → sync is a no-op, still write `@workout` lines only if the athlete wants them.

- **Task = one non-rest Einheit**: title = header emoji + title + duration (`### Schwelle Z3 3×6min — 45min ⚡` → `⚡ Schwelle Z3 3×6min — 45min`), notes = Einheit body without markdown. So the **header emoji is the task emoji**: 🏃 run · 🏃🏃 long run · ⚡ strides/intervals · 🚴 bike · 🏋️/💪 strength · 🦶 footwork · 🛌 rest (no task). ~~Struck~~ header = cancelled = no task.
- **Strength Einheit**: `### Kraft Tag X — <Bezeichnung> — <Dauer> 🏋️`, Dauer from the Satzform table in `athlete/strength-plan.md` (`## Dauer pro Satzform`; none → 30min); body line 1 = program + week if a digitized program is used, then exercises verbatim (page refs if the program has them), **exactly as the Satzform's template in [strength-templates.md](strength-templates.md)** (one exercise per line; Supersätze `1a.`/`1b.` per pair) — the app parses it; `scripts/lint.sh` checks it. Skip days colliding with intensive runs (next free day, keep Tag order); skip entirely during illness/injury. No `@workout`. Digitized program: update the pointer marker in `athlete/strength-plan.md` afterwards.
- **Extra routines** (footwork, mobility, physio …): only if `athlete/athlete.md` → Coaching Rules lists them. No `@workout`.
- **`@workout` spec** (own bullet in the body of every **running and cycling** Einheit in the week plan — sync moves it to the last line of the task note; parsed by the TrainingWeek watchOS app → WorkoutKit; never on strength/footwork/rest):
  ```
  @workout run  <seg>...
  @workout bike <seg>...
  ```
  - Segments, space-separated: `warmup=<goal>[@<alert>]` · `cooldown=<goal>[@<alert>]` · `<goal>[@<alert>]` · `<N>x(work=<goal>[@<alert>];rec=<goal>[@<alert>])` (no spaces inside `Nx(...)`, steps separated by `;`).
  - `goal`: `time:35min` | `time:4:30` | `time:90s` | `dist:1km` | `dist:400m` | `open`. ⚠️ **Every goal needs the `time:`/`dist:` prefix (or `open`)** — a bare `55min@...` makes the watch reject the whole line and the day silently drops out of "N Trainings geplant".
  - `alert`: `hr:<lo>-<hi>` | `pace:6:30-7:00`. HR is primary. **Bike: HR alerts only** (no pace), bands from the `athlete/zones.md` Rad table.
  - Derive the spec from the day's segment/Intensity/Pace fields so the Apple Workout matches the plan.
  - Examples. `<Z1>` stands for the absolute range of that zone (`lo-hi`), from `training zones` (bike: `--sport bike`) + the buffers in Coaching Rules / Workout Target Rules: recovery, easy, long `@workout run time:30min@hr:<Z1>` · intervals `@workout run warmup=time:12min@hr:<warmup> 5x(work=time:4min@hr:<Z4>;rec=time:3min@hr:<warmup>) cooldown=time:10min@hr:<warmup>` · strides `@workout run time:55min@hr:<Z1> 6x(work=time:15s;rec=time:60s@hr:<Z1>) cooldown=time:10min@hr:<Z1>`
  - Bike: aerobic `@workout bike time:55min@hr:<Z1 lo>-<Z2 hi>` · recovery commute `@workout bike time:20min@hr:<recovery> time:20min@hr:<recovery>`
  - ⚠️ **MANDATORY on every running AND cycling Einheit, no exceptions** (user decision 2026-11-09, W46). Never omit the line on bike tasks — a bike spec the watch app ignores is harmless, a missing one is a bug.
- **Sync (MANDATORY, after writing/editing the plan)**:
  ```bash
  training lint | grep -A20 "@workout specs"      # every run/bike Einheit has a fitting @workout line
  training schedule sync --week WW-YYYY --dry-run  # review: add / update / delete per task
  training schedule sync --week WW-YYYY
  ```
  Completed tasks are never touched. Lint section "schedule vs. latest week plan" must be OK afterwards.
- **Complete recurring "Training Planen"**:
  ```bash
  ID=$(training schedule find "Training planen" --json | jq -r '.[0].id // empty')
  [ -n "$ID" ] && training schedule done "$ID"
  ```
  (not found → skip silently.)

## Plan File Format (webview parser — follow exactly)

- Day header: `## Dayname, YYYY-MM-DD` (ISO, no translations). Session: `### Workout Name — Duration emoji` (em-dash; 🏃 🚴 🛌 🏋️). Details as bullets below. Strength/evening info = bullet inside the day, never a separate h3.
- Rest: `### Ruhetag — - 🛌` (+ "Komplett frei."). Unscheduled: `### Unscheduled — - 🛌`. Do NOT use `- **Lunch**: **Title**` bullets.
- `<lo>-<hi>` below = absolute bpm from `athlete/zones.md`; the plan file always holds real numbers. Runs with planned climb also get `- **Vert:** N hm`.
- **Every non-rest workout**: `**Intensity:**` (zone + HR range + warning if strict cap) · `**Pace:**` (runs only; not for bike) · `**Fokus:**` · `**⌚ BRUSTGURT!**`.
- **Structured workouts** (intervals/tempo): segment lines BEFORE the meta fields (parsed to colored zone bars), and **no `**Dauer:**`** line:
  - `- 12min Warmup @ Z1 (<lo>-<hi> bpm)` · `- 5x 4min @ Z4 (<lo>-<hi> bpm) mit 3min Z1 Trabpause` · `- 10min Cooldown @ Z1 (<lo>-<hi> bpm)`
  - Simple runs/rides (Recovery, Easy, Long, aerobic bike) need no segment lines — single zone block from **Intensity**, plus `**Dauer:**`. Bike uses the Rad band, no `Pace:`.

```markdown
## Monday, YYYY-MM-DD

### Intervalle 5x4min Z4 — 50min 🏃

- 12min Warmup @ Z1 (<lo>-<hi> bpm)
- 5x 4min @ Z4 (<lo>-<hi> bpm) mit 3min Z1 Trabpause
- 10min Cooldown @ Z1 (<lo>-<hi> bpm)
- **Intensity:** Z4 Intervalle (<lo>-<hi> bpm)
- **Pace:** 4:40-5:00/km (Intervalle)
- **Fokus:** VO2max Entwicklung
- **⌚ BRUSTGURT!**

## Tuesday, YYYY-MM-DD

### Radtraining aerob — 55min 🚴

- **Intensity:** Z1–Z2 aerob (<lo>–<hi> bpm am Rad, Deckel <hi>)
- **Dauer:** 55min
- **Fokus:** Aerober Umfang, locker-stetig. Kein harter Reiz.
- **⌚ BRUSTGURT!**

## Friday, YYYY-MM-DD

### Ruhetag — - 🛌

Komplett frei.
```

## Update Tracking Files (MANDATORY, same commit as the plan)

- **`athlete/STATUS.md`** — `Last updated` line = date + max ~10 words (lint ≤ 120 chars), detail goes to the log. **Target ≤ 35 lines, no copied numbers**: readiness, Aerobe Effizienz, Gate-Wert and Gate-Pfad come live from `training report`; standing rules live in `athlete/athlete.md` → link, don't repeat. **Delete resolved Watch-Items** (fixed, superseded, past date) — never mark them "gelöst" and keep them. Overwrite the short snapshot (target, phase, this week, next, watch-items, last 4 weeks) incl. one line `Race Prediction WNN: <Konservativ> / <Ambitioniert> (Δ <±M:SS>)` from step 12. Readiness (`report` run date + `latest metrics day`) goes into the week-plan header, not into STATUS; **append a dated entry on top of `athlete/STATUS-log.md`** — **max ~3 lines / 400 chars** (what, result, consequence; lint warns). Detail lives in the week file, never in the snapshot or log.
- **`athlete/plans/build-plan-*.md`** — if a race is active: fill current week's actual-log (actual LR + vert from HealthFit ascent, Wochen-Mindestwerte ✅/❌; missed → plan it next week); adjust macro table on shifts.
- **`athlete/injuries.md`** — new injury/illness/comeback/deload → add/append entry.
- **`athlete/benchmarks.md`** — race/notable test result → add.
- **`athlete/athlete.md`** — only if goals/equipment/target race changed.
- **`athlete/race-predictions/`** — this week's prediction (step 12), same commit.
- Run `scripts/lint.sh`, then commit **in the athlete repo** (`git -C athlete add -A && git -C athlete commit …` + push). Plans/STATUS/etc. never go into the engine repo.

$ARGUMENTS
