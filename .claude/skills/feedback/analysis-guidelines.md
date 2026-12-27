# Feedback Analysis - Guidelines

> Numbers come from `training session` (SKILL.md step 2), HR zones from `athlete/zones.md`, thresholds from `[session]` in
> `training/rules.toml` + `athlete/rules.toml`. This file says how to read them. Never write bpm limits or percentages here (lint checks it).

## Reading the output

- **`im Ziel`** (intervals, tempo) is the primary quality number. Average HR is misleading: the ramp-up pulls it down although the
  athlete reached the zone and stayed there. Mention averages, never grade on them.
- **`Steady`** = HR range after the ramp-up, **`Ramp-up`** = seconds until the target was reached. A slow ramp-up on the first rep only is a warm-up
  topic, on every rep a pace topic.
- **`über dem Deckel`** (easy, long) = zone discipline. The cap is the zone limit, not the tighter watch alert.
- Reps shorter than `min_rep_s` are shown but not graded: HR lags behind. Judge them by pace, form and structure.

## Session types

- **Intervals**: share in target per rep, fading from first to last rep, HR drop in the recoveries, comparison with the last session of this kind.
- **Tempo**: one sustained effort. Even pace, progressive or steady, quality of warm-up and cool-down.
- **Easy/endurance**: zone discipline first, pace second. Too hard = no recovery, say it plainly.
- **Long run**: plus Entkopplung. Drift → name the likely cause (base too short for the duration, heat, fluids, under-fuelling vs `athlete/fueling.md`)
  and one fix. `hügelig` = only a rough signal.
- **Fartlek/mixed**: structure and feel, no zone grade.

## Principles

- Pace always in min/km, bike never by pace. Pace vs HR = efficiency, compare with earlier sessions of the same type.
- Highlight what went well: clean caps, quick ramp-up, even pacing, better pace at the same HR.
- Adaptation shows over weeks, not in one run.

## Grading scale

- **A+** exceptional, exceeded expectations · **A** hit all targets · **B+** very good, minor points · **B** good, some areas to address ·
  **C** significant improvements needed.
- The late-start step down is part of the Notenvorschlag (`late_start`). Off = no malus and no criticism of the start time.
- **HF nur Handgelenk** (Verity Sense empty/not paired, artifacts per the HR-source rule): no malus, but grade zone discipline only on clean
  segments and say which ones.

## Feedback Tone & Style

- **Language**: German
- **Tone**: Constructive, encouraging, specific
- **Format**: Use emojis for visual structure (🎯 ⏱️ 🏆 ⚠️ 📈 💡)
- **Criticism**: Always constructive with specific examples and solutions

## Weekly Feedback File Template

When creating new weekly feedback file:

```markdown
# Week [WeekNumber] 2025 - Personal Training Feedback

*Subjective training experiences for Week [WeekNumber] to complement objective HealthFit data*

## Session Feedback

[Individual session entries go here]

---

## Weekly Summary & Patterns

*To be updated at end of week with observed patterns*
```
