# Training

Shared vocabulary for plans, feedback, benchmarks and the dashboard. Zone boundaries live only in `athlete/zones.md`; terms here refer to zones by name.

## Intensity

**Schwelle**:
Laktatschwelle, the intensity of Z3. Never Z4.
_Avoid_: Tempo (as a synonym), Schwelle for HF 160–170

**Schwellen-Pace**:
Pace in Zone for Z3.
_Avoid_: Threshold pace @ HF 160–170, Tempo pace

**Tempo**:
Sustained hard work in Z3 or Z4. Never Z2.
_Avoid_: Tempo Z2, Tempoblock for Z2 work

**Z2-Block**:
A sustained repetition held in Z2 with Z1 recovery between repetitions.
_Avoid_: Tempo, Tempoblock

**Flacher Lauf**:
A run with less than 15 hm per km; only flat runs count for pace-at-zone metrics.
_Avoid_: easy terrain, road run

**Pace in Zone**:
Median running pace on flat runs while heart rate is inside one named zone, counting only runs with at least 5 minutes in that zone.
_Avoid_: pace @ HF x–y (raw bpm bands)

**Aerobe Effizienz**:
Pace in Zone for Z1. The one outcome metric for aerobic fitness in plans, STATUS and reports (`python -m training report`, section 3), compared per 28-day block. Z1 because easy runs reach it every week; Z2 has only 1–2 qualifying runs per block. Running easy runs near the Z1 cap flatters it, so judge it together with the share of time above the cap. Goal gates use the **Gate-Wert**: the same metric from runs of at least 45 minutes only, because short recovery runs have a deliberate pace floor.
_Avoid_: efficiency @140–150, Pace @ HF 140–150, Aerobe Effizienz for Z2

**Efficiency Factor**:
Speed per heartbeat on a single flat run, averaged over the runs of a month. A second, coarser fitness signal than Aerobe Effizienz: it judges a run by its average heart rate instead of by the time actually spent in a zone.
_Avoid_: Effizienz, Aerobe Effizienz (they are a different metric), EF-Pace

## Load

**TRIMP**:
Heart-rate-weighted training load of an Einheit, a day or a week: every second counts for more the closer heart rate sits to hrMax.
_Avoid_: Belastungspunkte, load (unqualified), Trainingsumfang

**ACWR**:
The last 7 days of TRIMP divided by the average TRIMP week of the last 28. Sweet spot 0.8–1.3; above 1.5 is a load spike.
_Avoid_: Belastungsquotient, acute load (for the ratio itself)

**Fitness / Ermüdung / Form (PMC)**:
Performance Management Chart from daily TRIMP (`training/load.py` `pmc`): Fitness = 42-day exponentially weighted load (CTL), Ermüdung = 7-day (ATL), Form = Fitness − Ermüdung of the day before (TSB). Positive Form = fresh, strongly negative = deep fatigue. Same TRIMP as ACWR, smoothed instead of windowed.
_Avoid_: CTL/ATL/TSB in German text (use in charts only), Fitnesslevel

**Monotonie**:
Foster: mean daily TRIMP divided by its standard deviation over 7 days, rest days counting as 0 (`training/load.py`, report section 1). Above 2.0 every day is equally hard: easy days too fast or no real rest day.
_Avoid_: Abwechslung, variety score

**Strain**:
Foster: weekly TRIMP times Monotonie. High load with high Monotonie = illness/overreach risk.
_Avoid_: Belastung (unqualified), stress

**Aerobe Entkopplung**:
Pa:HR drift of one run of at least 60 min: Efficiency (speed per heartbeat) of the second half vs. the first, warm-up (10 min) and standing excluded (`python -m training decoupling`). Under 5 % = aerobic base holds that duration; 8 % or more = drift (base too short, heat, fluids or fuelling). Only flat runs give a clean value.
_Avoid_: cardiac drift (for the %), HR drift

**Plan-Gate**:
Hard caps a drafted weekly plan must pass before the coach outputs it (`python -m training plangate`): planned run minutes at most +10 % over the recorded run minutes of the Basiswoche, projected ACWR at most 1.3, no Quality on RED Readiness. FAIL = damp the plan. It also compares the draft with the build plan (long run, hm, weekly minimums); a gap there is a WARN.
_Avoid_: plan check, sanity check

**Basiswoche**:
The week whose recorded run minutes the Plan-Gate compares with: last week, or the latest normal week when an injury/illness episode or a Deload/Comeback phase lies in between.
_Avoid_: baseline (in minutes typed by hand)

## Readiness

**Readiness**:
The daily go/no-go verdict GREEN, AMBER or RED, from how many Recovery-Flags are raised (0, 1, 2+). A day has no verdict at all when none of the three signals has enough history behind it. A day inside an active `injuries.md` episode is at least AMBER, whatever the signals say.
_Avoid_: Recovery-Ampel, tier, readiness score

**Recovery-Flag**:
One recovery signal clearly worse than the athlete's recent normal: HRV, resting heart rate, or sleep debt.
_Avoid_: bad tier, red metric

**Körpergewicht-Trend**:
The 7-day mean of the morning weigh-ins compared with the 7 days before (kg/week) and the 28 days before. Single weigh-ins are noise (±1 kg water/glycogen); only the averages count. A move of 1.5 kg/week or more either way raises a weight warning (`training/weight.py`, `WEEKLY_LIMIT_KG`). Not a Recovery-Flag: it does not change the Readiness verdict; the coach judges it against the goal.
_Avoid_: Gewicht (for the trend), weight score

## Schedule

**Einheit**:
One planned or completed training activity. A plan day can hold several Einheiten.
_Avoid_: Session (in German docs), Training (for a single activity)

**Einheit-Art**:
The kind of an Einheit: run, bike, strength, footwork or rest. Every Einheit has exactly one.
_Avoid_: type, sport

**Abgehakt ≠ trainiert**:
A ticked-off run, bike or Kraft reminder only counts as trained when a recorded activity of that sport exists on its due day or completion day; otherwise it is a GAP (`python -m training verify`). Footwork is never recorded and is exempt.
_Avoid_: done (for a ticked reminder), completed (for a GAP)

**Deload**:
A planned week with training volume cut by roughly 30% so the following peak weeks land fresh.
_Avoid_: Recovery week (clashes with **Readiness**), easy week

**Wochenplan**:
The plan for one ISO week: a dated day per weekday, each holding its Einheiten.
_Avoid_: Weekly plan file, Trainingsplan (for a single week), week

**Legacy-Plan**:
A Wochenplan written before the canonical day/Einheit layout; readable but not linted.
_Avoid_: old format, v1 plan

**Kraft Tag**:
One of the numbered strength Einheiten of the current Strength-Pointer week.
_Avoid_: Krafttag, strength day, Tag N (on its own)

**Satzform**:
The set structure of a Kraft Tag (e.g. straight sets or Supersätze `1a.`/`1b.`). Each Satzform has one note template in `.claude/skills/coach/strength-templates.md` and a duration in `athlete/strength-plan.md`; `scripts/lint.sh` checks the Kraft Tag body against its template because the app parses it.
_Avoid_: Format, Methode (the athlete's method is in `strength-plan.md`)

**Strength-Pointer**:
The record of where the athlete currently stands in the strength program: which program, which program week, and the calendar week it is being trained in.
_Avoid_: Kraft-Pointer, Kraft marker, strength marker

**Reisetag**:
A calendar day on which strength training is not possible. The flying-out day still allows Kraft, and so does the return day when the calendar entry says so.
_Avoid_: travel day (in German docs), away day

## Plan & prediction

**Workout-Spec**:
The `@workout run|bike …` line in an Einheit's body that describes its structure (warm-up, intervals, targets). Every run/bike Einheit carries one (lint checks it). `training schedule sync` mirrors it into the schedule backend task; with `workout.export` it is also written as a FIT workout file.
_Avoid_: workout line, Workout-Notiz

**Schedule-Backend**:
The to-do app that mirrors the Wochenplan as tasks (`schedule.backend` in `athlete/config.toml`: `todo` (Vikunja, default) or `markdown`). The Wochenplan is the source, the backend a mirror; only `training schedule …` talks to it.
_Avoid_: Reminders / Apple Reminders (retired backend), task list, calendar

**Race Prediction**:
The weekly, template-bound forecast for a target or reference race: conservative and ambitious finish time, pacing plan per course section, trend against earlier weeks. One file per week in `athlete/race-predictions/`; `training race lint` checks structure and arithmetic. Files without the template marker are legacy and skipped.
_Avoid_: Rennprognose file, forecast, race plan

**Terrain-Effort**:
The effort instruction pre-filled in a Race Prediction's Taktik cell per course section, derived from the steepest sustained 200 m grades (`training/course.py` `effort`): Power-Hike from 12 %, uphill effort instead of holding pace from 6 %, controlled descent from 10 % downhill, otherwise even running. Never changes the pace or time cells.
_Avoid_: Terrain-Tipp, Gelände-Pace

**Critical Speed (CS)**:
The highest running speed that is sustainable without drawing on D′, fitted as the slope of distance = CS · t + D′ through the best flat efforts of 3–20 min of the last 180 days (`training race cs`, Theil–Sen, stored in `critical_speed`). Only as good as the efforts behind it: without hard 3–20 min efforts in the window CS comes out too slow. Never sets or replaces HR zones.
_Avoid_: Schwellen-Pace (that is Pace in Zone Z3), threshold pace, FTP

**D′**:
The fixed distance an athlete can run above CS before exhaustion (metres), the intercept of the CS fit. Drained by every second above CS, refilled below it.
_Avoid_: W′ (that is cycling power), anaerobic capacity, Reserve

**D′-Bilanz**:
The remaining D′ per course section of a Race Prediction scenario (`training race profile`): the planned grade-adjusted (Minetti) speed drains D′ above CS and refills it below (Skiba differential model). Flags: `D′ knapp` under 25 % left, `D′ leer` = the scenario is too fast as planned; a climb is `Pace halten zu teuer` when running it at the flat pace would burn at least half of D′.
_Avoid_: W′bal, Akku, Körner

**Feldtest**:
The planned field test that re-measures the threshold. It only runs when the Feldtest-Gate holds: Readiness GREEN, a first Z3 stimulus the week before, and a rest day right before. After an injury or illness episode in the 14 days before the test week it also needs 3 runs in the DB since the onset. A week that an injury or illness episode overlaps does not count as the week before: the gate judges the latest week without one, at most 4 weeks back.
_Avoid_: lactate test (that is the lab test that sets `athlete/zones.md`), time trial
