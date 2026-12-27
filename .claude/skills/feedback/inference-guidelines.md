# Personal Feedback Inference Guidelines

## When Personal Feedback is Missing

`training session` prints the line `Geschätzt …` (Feel, Energy, Legs, Effort) from the grade, the time in zone and the
Readiness of the day (settings: `[felt]` in `training/rules.toml`). Take the values as printed and mark them `(geschätzt)`.
A value that is missing there has no data behind it: write `n/a`, never guess. What the athlete says always wins.

Your part is the reading: where execution and Readiness disagree, name the conflict (e.g. "clean Z1 execution but an HRV
flag → aerobically fine, systemically under-recovered").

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

**Analysis**: "Despite an average HR in the middle of Z3, your feeling of heavy legs suggests incomplete recovery from last session. The higher perceived effort indicates we should extend easy running this week."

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
**Feel**: [athlete, else the estimate from `training session` + "(geschätzt)"]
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
