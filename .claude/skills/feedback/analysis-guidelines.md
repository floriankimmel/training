# Feedback Analysis - Detailed Guidelines

## Heart Rate Zones Reference

> **Single source of truth: `athlete/zones.md`.**
> Read that file for zone values. Do NOT hardcode zones here.

## CRITICAL: Interval HR Analysis Method

**NEVER use average HR as primary metric for interval quality assessment.**

Average HR is misleading because:
- Ramp-up phases (first 30-60s) pull down the mean
- An athlete can reach target zone quickly and stay there, but avg will still be "below target"
- Does not show actual execution quality

### For ALL Interval Sessions - ALWAYS Use Time-in-Zone Analysis

**MANDATORY for interval sessions:**

1. **Get full activity streams** by re-running `parse_fit.py` with a small `--step` (e.g. `--step 1`):
   - Dense `series` gives per-record `hr`, `pace`, `cad`, `pwr`
   - `time_in_zone` gives seconds + % per HR zone computed from every HR record
2. **Analyze each work interval second-by-second:**
   - Count seconds spent in target zone
   - Calculate % of interval time in zone
   - Identify steady-state HR (after ramp-up)
   - Track ramp-up speed (time to reach zone)

3. **Report these metrics for EACH interval:**
   - Time in zone (minutes:seconds)
   - % of interval time in target zone
   - Steady-state HR range (excluding first 30-60s)
   - Peak HR reached
   - Ramp-up time (seconds to reach zone)

4. **Overall interval quality grading:**
   - **Excellent**: >80% time in zone
   - **Very Good**: 70-80% time in zone
   - **Good**: 60-70% time in zone
   - **Needs improvement**: <60% time in zone

### Example Analysis Output

```markdown
### 🎯 Herzfrequenz-Analyse (Time-in-Zone)

**Intervall #1** (3:00min @ Ziel Z4 160-170 bpm):
- Zeit in Z4: 2:30min (83% der Intervallzeit) ✅ EXZELLENT
- Steady-state HR: 162-168 bpm (nach 30s Ramp-up)
- Peak HR: 168 bpm
- Ramp-up: 30s bis Z4

**Intervall #2** (3:00min @ Ziel Z4 160-170 bpm):
- Zeit in Z4: 2:00min (67% der Intervallzeit) ✓ GUT
- Steady-state HR: 160-166 bpm
- Peak HR: 166 bpm
- Ramp-up: 45s bis Z4

**Gesamt**: 8:45min in Z4 von 12min Intervallzeit = **73% Zeit in Zielzone** ✅

**Fazit**: Exzellente Zonenausführung. Durchschnittswerte (157-162 bpm) sind irreführend - tatsächlich wurde die Zielzone sehr gut gehalten.
```

### Secondary Metrics (Report but don't grade on)

- Average HR per interval (with caveat that it's misleading)
- Overall average HR
- Max HR reached

## Session Type Analysis

### Interval Sessions
- **Structure**: Multiple short high-intensity laps with recoveries
- **CRITICAL**: Use time-in-zone analysis, NOT average HR (see "CRITICAL: Interval HR Analysis Method" above)
- **ALWAYS get full HR streams**: Re-run `parse_fit.py --step 1` for second-by-second data
- **Analyze each work interval**: Time in zone %, steady-state HR, ramp-up speed
- **Evaluate recovery laps**: Adequate HR drop, timing consistency
- **Assess progression**: Fatigue patterns across intervals, mental execution
- **Compare to previous**: Fitness trends over time

### Tempo Sessions
- **Structure**: Single sustained effort at moderate-high intensity
- **Target zone execution**: Sustained HR in Z3 (153-160 bpm)
- **Pace control**: Consistent min/km throughout effort
- **Approach**: Progressive build vs. steady state
- **Bookends**: Warm-up and cool-down quality

### Easy/Endurance Runs
- **Structure**: Single sustained effort at low intensity
- **Zone discipline**: Staying in Z1-Z2 (120-154 bpm)
- **Pace appropriateness**: For training purpose
- **Recovery indicators**: From previous sessions

### Fartlek/Mixed
- **Structure**: Varied intensity throughout
- **Flexibility**: Unstructured speed play
- **Zones**: Mixed Z2-Z4 efforts

## Analysis Principles

### Heart Rate Focus - INTERVAL-SPECIFIC METHOD

**For Interval Sessions (MANDATORY):**
1. **Retrieve full activity streams** by re-running `parse_fit.py --step 1`
2. **Perform time-in-zone analysis** for each work interval (see "CRITICAL: Interval HR Analysis Method")
3. **Calculate % time in target zone** as primary quality metric
4. **Report steady-state HR** (excluding ramp-up phase)
5. **Document ramp-up speed** (time to reach target zone)
6. **NEVER rely on average HR alone** - always supplement with time-in-zone

**For Other Session Types:**
- Compare actual HR zones to intended training zones
- Identify drift patterns within tempo efforts
- Assess recovery HR between efforts (should drop to Z1-Z2)
- Flag inappropriate intensities for session type

### Pace Analysis (Always min/km)
- Evaluate pace consistency within efforts
- Compare pace to heart rate for efficiency assessment
- Identify pacing strategy (even, negative split, positive split)
- Compare to previous sessions of same type

### Workout Structure
- Assess adherence to planned lap timing
- Evaluate warm-up and cool-down execution
- Check recovery periods for appropriate duration/intensity

### Progression Assessment
- Compare current session to recent similar workouts
- Identify fitness improvements or concerning patterns
- Note adaptation indicators (HR at same pace, pace at same HR)

## Red Flags to Address

- **Easy runs above 145 bpm**: Too intense for recovery
- **Tempo efforts above 170 bpm**: Too intense, should be Z3
- **Intervals with poor time-in-zone**: <60% of interval time in target zone
- **Inadequate recovery between intervals**: HR not dropping below 150 bpm
- **Poor pacing discipline**: >15 sec/km variation within tempo efforts
- **Interval execution declining**: Time-in-zone % dropping significantly across reps (>20% decline)

## Positive Indicators to Highlight

- **Interval time-in-zone >75%**: Excellent zone discipline
- Consistent pacing within ±5 sec/km
- Appropriate warm-up progression
- Good HR zone discipline (non-interval sessions)
- Strong finish/negative fade patterns
- Improvement vs. previous sessions
- Quick ramp-up to target zone (<30s for intervals)

## Grading Scale

- **A+**: Exceptional execution, exceeded expectations
- **A**: Excellent execution, hit all targets
- **B+**: Very good with minor improvements needed
- **B**: Good execution with some areas to address
- **C**: Adequate but significant improvements needed

**Malus (apply after grading, name it in the Bewertung):**
- **Spätstart**: quality session or long run started **≥ 19:00 local** (time from the `.fit` file name `YYYY-MM-DD-HHMMSS`, not UTC `start_time`) → **one notch down** (A → A−, B+ → B). Reason: sleep debt hits readiness (coach plans these with a start window < 19:00). Easy/recovery runs: name it, no malus. **No malus and no criticism at all** when `athlete/athlete.md` → Coaching Rules says start times are free.
- **HF nur Handgelenk** (Verity Sense empty/not paired, artifacts per the HR-source rule): no malus, but grade zone discipline only on clean segments and say which ones.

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
