# Personal Feedback Inference Guidelines

## When Personal Feedback is Missing

**ALWAYS fill in missing personal feedback using objective data correlations.**

> **Two objective inputs now exist**: (1) the **workout metrics** (HR/pace/power/
> cadence from the FIT parse) and (2) the **recovery baselines** from
> `daily_metrics` (run `recovery_baseline.py`, see SKILL.md step 1c). Blend both:
> workout metrics show how the session was executed, recovery baselines show the
> physiological state going in. Where they conflict, name the conflict (e.g.
> "clean Z1 execution but HRV z=-1.4 → aerobically fine, systemically under-recovered").

### Feel Rating (1-10 Scale)

Based on execution quality:
- **9-10**: A+ sessions with perfect zone execution, no HR drift, excellent pace control
- **7-8**: A/B+ sessions with good execution, minor deviations from plan
- **5-6**: B/C sessions with significant execution issues or missed targets
- **3-4**: Poor sessions with major zone violations or incomplete workouts
- **1-2**: Failed sessions or injury/illness indicators

### Energy Level Assessment

Based on pacing/power **and** recovery baselines:
- **High**: Consistent pace throughout, no negative splits, stable power output. Recovery green (sleep debt > -20min, HRV z ≥ 0).
- **Good**: Mostly consistent with minor fade in final third. Recovery neutral.
- **Moderate**: Noticeable pace/power decline in second half, **or** sleep debt -20 to -45min/night.
- **Low**: Significant fade, irregular pacing, early termination, **or** sleep debt < -45min/night. A late-session fade with a real sleep deficit = genuine recovery gap, not just day-form.

### Legs Feel Assessment

Based on cadence/power **and** recovery baselines:
- **Fresh**: Excellent cadence (85+ rpm), stable power, smooth pace. RHR at/below baseline, deep sleep normal.
- **Good**: Solid cadence (80-85 rpm), minor power fluctuations. RHR within +3 of baseline.
- **Heavy**: Reduced cadence (<80 rpm), irregular power, pace struggles, **or** RHR +5 over baseline / low deep sleep. Elevated RHR + poor deep sleep = "heavy legs" confirmed, not guessed.
- **Dead**: Very low cadence, erratic metrics, **or** RHR +8 over baseline with HRV z ≤ -1.5.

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
- **Data good, felt terrible**: Check recovery baselines first — HRV z ≤ -1.0, RHR +5 over baseline, or sleep debt < -30min/night explains it directly (no more guessing "investigate recovery").
- **Data poor, felt strong**: Consider equipment, environmental factors, pacing strategy; confirm recovery was green so it's not masked fatigue.

### Recovery Baseline Thresholds (reference)

From `recovery_baseline.py` (30-day rolling baseline):
- **HRV z-score**: `≥ +1.0` well recovered · `-1.0 to +1.0` normal · `≤ -1.0` suppressed · `≤ -1.5` strongly suppressed.
- **RHR delta**: `≤ +3` normal · `+5` elevated (fatigue/heat/illness onset) · `+8` strong flag.
- **Sleep debt (7d vs 30d)**: `> -20min` fine · `-20 to -45min` moderate deficit · `< -45min` significant deficit.
- **Partial/missing day**: if today's HRV/RHR is `None`, use sleep + the surrounding days; never invent a value.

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
- Recovery: [HRV z-score vs 30d, RHR delta, sleep debt — from recovery_baseline.py; "n/a" if metrics missing]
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
