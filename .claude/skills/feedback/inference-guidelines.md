# Personal Feedback Inference Guidelines

## When Personal Feedback is Missing

**ALWAYS fill in missing personal feedback using objective data correlations.**

> **Two objective inputs now exist**: (1) the **workout metrics** (HR/pace/power/
> cadence from the FIT parse) and (2) the **Readiness gate**
> (`python -m training readiness --day <day>`, see SKILL.md step 1c). Blend both:
> workout metrics show how the session was executed, readiness shows the
> physiological state going in. Where they conflict, name the conflict (e.g.
> "clean Z1 execution but HRV flag z=-1.4 → aerobically fine, systemically under-recovered").

### Feel Rating (1-10 Scale)

Based on execution quality:
- **9-10**: A+ sessions with perfect zone execution, no HR drift, excellent pace control
- **7-8**: A/B+ sessions with good execution, minor deviations from plan
- **5-6**: B/C sessions with significant execution issues or missed targets
- **3-4**: Poor sessions with major zone violations or incomplete workouts
- **1-2**: Failed sessions or injury/illness indicators

### Energy Level Assessment

Based on pacing/power **and** Readiness:
- **High**: Consistent pace throughout, no negative splits, stable power output. Readiness GREEN.
- **Good**: Mostly consistent with minor fade in final third. GREEN, or AMBER without sleep flag.
- **Moderate**: Noticeable pace/power decline in second half, **or** AMBER.
- **Low**: Significant fade, irregular pacing, early termination, **or** sleep flag / RED. A late-session fade with a sleep flag = genuine recovery gap, not just day-form.

### Legs Feel Assessment

Based on cadence/power **and** Readiness:
- **Fresh**: Excellent cadence (85+ rpm), stable power, smooth pace. RHR delta ≤ 0, deep sleep normal.
- **Good**: Solid cadence (80-85 rpm), minor power fluctuations. No RHR flag.
- **Heavy**: Reduced cadence (<80 rpm), irregular power, pace struggles, **or** RHR flag / low deep sleep. RHR flag + poor deep sleep = "heavy legs" confirmed, not guessed.
- **Dead**: Very low cadence, erratic metrics, **or** RHR flag + HRV flag (RED).

### Effort Perception

Based on HR zone execution:
- **Easy**: Perfect Z1-Z2 execution, HR well below target zones
- **Moderate**: Z3 execution, some HR drift but controlled
- **Hard**: Z4+ execution, significant HR drift or zone violations
- **Very Hard**: Z5+ spikes, inability to control intensity

## When Personal Feedback IS Provided

### Enhance Objective Analysis
- Correlate HR zones with how the effort actually felt
- Understand if pace felt easier/harder than data suggests
- Identify external factors affecting performance (sleep, stress, weather)

### Address Discrepancies
- **Data good, felt terrible**: Check Readiness first — any Recovery-Flag (HRV, RHR, sleep) explains it directly (no more guessing "investigate recovery").
- **Data poor, felt strong**: Consider equipment, environmental factors, pacing strategy; confirm recovery was green so it's not masked fatigue.

### Readiness Thresholds (reference)

Single source of truth: `training/readiness.py` (ADR 0002, GLOSSARY "Readiness"). The CLI prints every
threshold next to the value (`Flag ≤ …` / `Flag ≥ …`) — read them from there, never restate own numbers.
- **Verdict**: 0 flags GREEN · 1 AMBER · 2+ RED.
- **HRV**: robust z (3-day median vs. 30-day median ± MAD). Flag = suppressed. High z = only a `⚠` note (check measurement / source), not "extra fresh".
- **RHR / sleep**: 7-day mean vs. 30-day mean; flag = elevated RHR / sleep debt.
- **Missing data**: `keine Daten` = signal not judged; `⚠ Ruhepuls fehlt …` = averaged over present days only. Mention it, never invent a value.

### Provide Personalized Recommendations
- Adjust future training intensities based on feel vs. data alignment
- Suggest modifications to training approach based on subjective responses
- Build training confidence by highlighting positive subjective experiences

### Example Integration
**User input**: "Felt sluggish, legs heavy, effort felt harder than usual"

**Analysis**: "Despite 159 bpm avg HR (perfect Z3), your feeling of heavy legs suggests incomplete recovery from last session. The higher perceived effort indicates we should extend easy running this week."

## Detailed Metrics Always Include

When writing to weekly feedback file:

```markdown
**Detailed Metrics**:
- HR Range: [min-max bpm with primary working range]
- Pace Stability: [consistency analysis and average pace]
- Elevation: [terrain analysis and total gain]
- Cadence: [average with efficiency assessment]
- Power: [average with economy assessment if available]
- Calories: [total burned over session duration]
- Recovery: [Readiness verdict + HRV z, RHR delta, sleep debt, missing days — from `training readiness`; "n/a" if metrics missing]
```

## Standard Entry Format

```markdown
## YYYY-MM-DD - [Activity Name / Sport from HealthFit]
**Feel**: [8-10 for A+ sessions, 6-8 for A/B+ sessions, 4-6 for B/C sessions]
**Energy**: [High/Good/Moderate/Low]
**Legs**: [Fresh/Good/Heavy/Dead]
**Effort**: [Easy/Moderate/Hard/Very Hard]
**Notes**: [User's raw feedback OR session summary with key metrics]

**Detailed Metrics**: [Comprehensive objective analysis]
- HR Range: ...
- Pace Stability: ...
- Elevation: ...
- Cadence: ...
- Power: ...
- Calories: ...
```
