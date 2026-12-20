# Readiness is the z-score gate, not 90-day terciles

Readiness is the GREEN/AMBER/RED gate: smoothed HRV (3 days, robust z-score against 30 days), resting heart rate (7 days vs. 30) and sleep debt (7 days vs. 30). Each raises at most one Recovery-Flag, and the verdict is the flag count. The dashboard had shown 90-day tercile tiers per metric, while the coach planned from this gate. The two could disagree on the same day, and only the gate changes the plan.

## Considered Options

- **90-day terciles per metric** (former `db/readiness.py`, dashboard recovery cards): rejected, because terciles rank a value against history without saying whether it is abnormal. They also showed three colours per metric that no planning rule used.
- **HRV as mean / standard deviation** (v2): replaced in v3, see below.

## Consequences

`daily_readiness` is recomputed for all past days as-of each day (`ALGO_VERSION`). The recovery cards show flag / no flag per signal, not three tiers.

## v3 (2026-11-30): HRV with median + MAD, missing resting-HR days

**HRV.** The nightly HRV scatters widely and comes from two measurement sources that read at different levels (in the 30 days to 2026-11-30: most nights around 38-45 ms, a few around 68-75 ms). Mean and standard deviation are pulled by those nights: the 30-day mean sat at 44 ms while the typical night was 39 ms, and the SD (12.6 ms) was three times the typical spread, so a real dip barely moved the z-score. v3 uses robust statistics: the 3-day value is the median of the last 3 nights, the baseline is the median of the 30 nights before, and the spread is the median absolute deviation scaled by 1.4826 (equals the SD for normally distributed data). `robust z = (median 3d - median 30d) / (1.4826 * MAD)`. The thresholds keep their meaning: flag at z <= -1.0, z >= +2.0 only a note to check. A single night from the other source neither moves the baseline nor masks a dip in the 3-day value. Re-judging the history (2025-10 to 2026-11, 419 days) moves the HRV flag on 21 days, mostly to a flag: the inflated SD had hidden them.

**Resting HR.** Days without a value (e.g. today's, not yet synced) are missing, not 0: the 7-day mean runs over the days present, needs at least 4 of 7, else the signal has no data. The missing days are listed in the output (`rhr_missing`, CLI note, dashboard "n/7 T").

`daily_readiness` gains `hrv_mad` and `rhr_missing`; `hrv_3d` / `hrv_base` now hold medians. v2 rows are re-judged on the next `--freeze`.

## Injury override (2026-12-20)

A day inside an active `injuries.md` episode (onset to the resolved date, open end = still active) is at least AMBER. Reason: in the cold of 2026-12-13 to 12-16 the signals stayed normal (HRV z = -0.4, resting HR at baseline) and the verdict read GREEN while the athlete was ill. The rule "illness beats GREEN" lived only in plan text and had to be applied by hand.

- AMBER, not RED: an episode covers a cold as well as a weeks-long comeback after a fracture, where easy running is right. RED still needs two Recovery-Flags.
- `daily_readiness` keeps the signal verdict only. `readiness.judge` and `readiness.for_days` apply the override at read time, so a later edit of `injuries.md` changes every past day without a re-freeze. `ALGO_VERSION` stays 3.
- The Feldtest-Gate reads the overridden verdict: no test during an active episode.

