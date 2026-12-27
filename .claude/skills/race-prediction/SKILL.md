---
name: race-prediction
description: Rennprognose + optimales Renn-Pacing in festem Template (lint-geprüft) — zwei Szenarien (konservativ + ambitioniert), Streckenprofil aus GPX, fehlende Höhendaten aus Geländedaten ergänzt. Ersetzt die alten Skills race-prediction und findracepace. Läuft bei jedem coach-Lauf mit (Fitness-Trend). Use when user says "race prediction", "predict race time", "race strategy", "Rennprognose", "Renn-Pacing", "analyze elevation", "race pace", "pacing strategy", "find race pace", "findracepace", or provides a GPX / elevation profile for race planning.
argument-hint: Optional GPX-Pfad, Rennen oder Fokus (z. B. "athlete/races/2027-lindkogel.gpx", "Referenz")
context: current
agent: general-purpose
---

# Race Prediction

One file per week and race: `athlete/race-predictions/race-prediction-<slug>-week-WW-YYYY.md`,
exactly in the shape of [template.md](template.md). `training race lint` enforces the template
(sections, tables, arithmetic). The same fixed rule every week turns the files into a fitness trend.

Paths are relative to the engine repo root. `training` = `bin/training` (or `db/.venv/bin/python -m training`).

## 1. Race + mode

- `date +%Y-%m-%d; date +%V; date +%G` → Erstellt, WW, YYYY (ISO week).
- Glob `athlete/races/current-race-*.md`:
  - **match** → Modus `Zielrennen`. Name, Datum, Distanz, Höhenmeter from the race file.
  - **none** → Modus `Referenz`: Rennen `Referenz 10 km flach`, Renndatum `—`, `--distance 10 --gain 50`.
    Always this reference (never a different course per week) so the Trend stays comparable.
- Slug: lowercase, hyphens, 3–4 key words, no filler words (`am`, `und`, `der`, `the` …), e.g. `lindkogel-trail-34k`, `referenz-10k-flach`.

## 2. Course profile (Streckenprofil)

First refresh Critical Speed / D′ (GLOSSARY.md), fast and idempotent per day:

```bash
training race cs      # best flat efforts 3–20 min, last 180 days → DuckDB critical_speed
```

Exit 1 (< 4 best efforts) → no D′-Bilanz this week, say so in Fitness-Basis. Never compute CS/D′ by hand.

Course file convention: `athlete/races/<race-file-stem>.gpx` (save a GPX the user provides there, commit in the athlete repo).

```bash
training race profile athlete/races/<race>.gpx --auto [--carbs 60]     # GPX (elevation gaps filled from terrain data)
training race profile --distance <km> --gain <hm> --auto [--carbs 60]  # no GPX: values from the race file
```

- **Fehlende Höhendaten**: GPX points without `<ele>` are filled from terrain data (Copernicus DEM via
  Open-Meteo, only course coordinates are sent). `Höhenquelle` in the output says what happened:
  `GPX` · `GPX + Gelände` · `Gelände` (GPX without any elevation) · `Race-Datei (geschätzt)` (no GPX).
- **Only an elevation-profile image** (old findracepace input): read distance, total hm and the
  climbs from the image; use `--distance/--gain` and name the climbs in the Taktik column. Ask for a
  GPX (race website, Strava/Komoot route export) — it gives the real segment split.
- Segments are split at climb/descent turning points (≥ 30 hm), max 5 km each. Do not hand-edit the
  km/hm columns — paste them as printed (lint checks them against Distanz/Höhenmeter).

## 3. Paces (fixed rule — never improvise)

`--auto` reads Pace in Zone (GLOSSARY.md) of the latest 28-day block from DuckDB and picks the zones by predicted duration:

| Renndauer | Konservativ | Ambitioniert |
|---|---|---|
| ≤ 1:15 h | Pace in Zone Z3 | Z4 |
| ≤ 2:30 h | Z2 | Z3 |
| > 2:30 h | Z1 | Z2 |

Zones with < 20 min of flat-run data in the block are estimated (15 s/km per zone step from the
nearest measured zone, marked `geschätzt`); Ambitioniert is at least 10 s/km faster than Konservativ.
The model is grade-adjusted (Minetti energy cost per 25 m, downhill no faster than 85 % of flat pace).
Paste the `## Fitness-Basis (Auszug)` bullets into Fitness-Basis. DB stale (> 2 days) → import first
(`scripts/auto-import.sh`). No Pace-in-Zone data → pass `--conservative M:SS --ambitious M:SS` from
`athlete/benchmarks.md` reference paces and say so in Fitness-Basis.

## 4. Fill the template

Copy [template.md](template.md) to the target file and replace every `<…>`:

- **Eckdaten**: rows from the profile output + Erstellt/Rennen/Renndatum/Tage bis Rennen/Modus.
  Readiness from `training report` (verdict + `Metriken bis DD.MM.`), `—` without metrics.
- **Prognose**: the two rows from the profile output; **HF-Deckel** = zone + upper bpm of the
  scenario's zone from `athlete/zones.md` (`training zones`), e.g. `Z2 (≤<hi>)`. **Empfehlung**: which
  scenario to start and the switch condition (HR, km, how the climbs feel), honest per
  `athlete/athlete.md` → Coaching style.
- **Fitness-Basis**: Pace-in-Zone bullets + longest run and weekly vert (last 4 weeks) vs. race
  demand + ACWR/Form/readiness from `training report`. Taper effect only from data (RHR down, HRV up).
- **Pacing-Plan** (terrain-aware per section): rows from the profile output. **Zone** is pre-filled
  with `--auto` (Flach/Wellig = scenario zones, Anstieg one up, Abstieg one down), else fill it by the
  same rule. **Taktik** starts with the terrain effort from the steepest 200 m of the section
  (`Power-Hike ab 12 %` · `bergauf Effort statt Pace halten` ≥ 6 % · `bergab kontrolliert` ≥ 10 %
  down · `gleichmäßig laufen`) — keep it, append HR-cap rule, aid station, where to push. Synthetic
  profile (no GPX): the effort is a guess from the average, say so. Never change the pace/time cells.
- **D′-Bilanz** (profile output `## D′-Bilanz (Auszug)`, only when a CS fit exists — numbers come
  from code, you only word them; HR zones and the HF-Deckel stay as they are):
  - Fitness-Basis: one bullet with the CS line as printed (CS pace, D′, R², n). R² < 0.9 or CS slower
    than Pace in Zone Z2 → add "CS unterschätzt (keine harten 3–20-min-Efforts im Fenster)".
  - Taktik: `Pace halten zu teuer (x % D′)` is pre-filled on climbs — keep it. Append `D′ knapp` /
    `D′ leer` from the Bewertung column to that section's Taktik (name the scenario).
  - Empfehlung: Ambitioniert with `D′ leer` anywhere → recommend Konservativ (or say where to back off).
  - Do not paste the D′ table itself (no extra H2; the lint allows only the template sections).
- **Verpflegung**: per `athlete/fueling.md`; < 60 min water only, 60–90 min optional 1 gel,
  > 90 min g/h plan. Races > 90 min: the profile output has a `## Verpflegung` table (g KH per
  section, timed on the conservative splits, Σ rounded to 5 g) — paste it under the bullets. Rate =
  `--carbs G` (g KH/h, default 60 = fueling.md long-run rate; 90 only if rehearsed in long runs).
  Bullets: rate, powder per hour (fueling.md dosing), where to refill (aid stations), take carbs on
  climbs/flat, not on steep descents. Race-fuel rehearsal note if not yet trained.
- **Trend**: write the file first, then `training race trend "<Rennen>"` and paste its rows
  (it reads all template files of that race incl. this one; Δ = Ambitioniert vs. previous prediction).
- **Trainingslücken**: the 1–3 biggest limiters (long run, vert, threshold data, fueling) + concrete
  training answer; the coach uses them for the next week.

## 5. Lint (MANDATORY)

```bash
training race lint athlete/race-predictions/race-prediction-<slug>-week-WW-YYYY.md   # exit 0 required
```

Fix every finding (`scripts/lint.sh` runs the same check over all template files). Legacy files
(before the template, no `<!-- race-prediction v1 -->` marker) are skipped — never convert them.
Same week re-run → overwrite the file, don't add a second one.

## 6. Commit + report

Commit in the athlete repo (`git -C athlete add race-predictions && git -C athlete commit …`); from
the coach run it goes into the coach commit. Report to the user in 3–5 lines: both target times,
Δ vs. last week, recommended scenario, biggest Trainingslücke.

$ARGUMENTS
