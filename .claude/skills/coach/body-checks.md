# Body checks (coach step 6): weight + nutrition

- **Weight** (Körpergewicht-Trend, `training/weight.py`): 7d Ø vs prev 7d (kg/Wo) + vs prev 28d; ⚠ at ±1.5 kg/Wo. Judge direction vs goal (race weight in `athlete/athlete.md`/race file; none set = hold stable). Give 1–2 lines feedback when it moves the wrong way, even below the ⚠ threshold if the 28d delta keeps drifting:
  - Loss during high load / build (ACWR >1.3, TRIMP ramp) and not intended → under-fueling risk (RED-S): raise carbs/fueling (`athlete/fueling.md`), no volume jump that week.
  - Gain not intended (esp. taper/low load, injury break) → check intake vs reduced load; rule out illness/water retention.
  - Intended race-weight loss: max ~0.5 kg/Wo, never in peak/taper week or with RED/AMBER readiness.
  - Single weigh-ins = noise (±1 kg); only averages count. No weigh-ins → skip, don't nag.
- **Nutrition** — only if `athlete/athlete.md` → Data & Tooling does not say "kein Ernährungs-Logging" (`nutrition_daily`, e.g. Vita Fit; queries in training `db/README.md` → Nutrition). Only when rows exist for the last 7d; no row = not logged (never 0), sparse logging → say so, don't conclude. 1–3 lines, tied to load + weight:
  - **Energy balance** (intake − workout kcal − est. basal, 7d Ø): persistent deficit in build/high load, esp. with weight loss or AMBER/RED → under-fueling (RED-S) flag, no volume jump. Trend only, ±300 kcal is noise.
  - **Protein** g/kg (weight from `daily_metrics`): target ~1.6–2.0 g/kg; flag 7d Ø < 1.4.
  - **Carbs around long runs**: day before + run day carbs g/kg vs `athlete/fueling.md`; low (< ~5 g/kg day before) → concrete fueling note for next long run.
