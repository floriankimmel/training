---
name: calendar-event
description: Add or update events in the training athlete/calendar.md from loose natural-language input. Resolves dates (week numbers, relative dates, ranges), applies recurring travel profiles (e.g. Göteborg), fills running/strength constraints, and writes a clean row the coach skill can rely on. Use when the user says "trag ein Event ein", "calendar event", "Göteborg KW38", "ich bin ... unterwegs", "Urlaub am ...", "merk dir für die Planung", or mentions future travel/work/family that affects training.
allowed-tools: Bash(python3:*), Bash(date:*), Bash(cat:*), Bash(grep:*), Read, Edit, Write
user-invocable: true
---

# Calendar Event → athlete/calendar.md

## Objective

Turn loose spoken/written input about a future event into a clean, structured row in
`athlete/calendar.md` so the **coach** skill reliably
plans around it.

## File

- Target: `athlete/calendar.md`
- Table: **## Upcoming Events** with columns:
  `Dates | Type | Location | Running | Strength | Notes`
- Recurring patterns live under **## Recurring Travel Profiles** — reuse them.

## Process

1. **Resolve dates** with python3 (BSD `date` can't parse ISO weeks). Handle:
   - Week numbers: "KW38" / "Woche 38" → Mon–Sun of that ISO week.
     ```bash
     python3 -c "import datetime as d; print(d.date.fromisocalendar(2026,38,1), d.date.fromisocalendar(2026,38,7))"
     # → 2026-09-14 (Mon)  2026-09-20 (Sun)
     ```
   - Current week / today for relative input:
     ```bash
     python3 -c "import datetime as d; t=d.date.today(); print(t, t.isocalendar())"
     ```
   - Relative: "nächste Woche", "übernächsten Mittwoch" → compute from today with `datetime.timedelta`.
   - Explicit ranges: "10.–17. Oktober", "Di–Do" (map to the resolved week; Mon=1 … Sun=7).
   - If the year is ambiguous, assume the next occurrence; if still unclear, ask.
2. **Match a recurring profile.** If the location/type matches one under *Recurring Travel Profiles*
   (e.g. **Göteborg**), copy its Running/Strength/Notes defaults, then adjust to the concrete dates.
3. **Derive constraints** if no profile:
   - **Running window**: when and how long can they run? (e.g. "~2h AM before 09:00").
   - **Strength**: possible or not on those days? Default for travel = not possible → note to shift Kraft.
   - **Notes**: fly-out/return timing, family, anything affecting load.
   - Ask ONLY for what you cannot infer (keep it to 1–2 questions max).
4. **Write the row.** Insert into the *Upcoming Events* table, keep rows **sorted by start date**.
   Remove the placeholder `_(none scheduled yet)_` row once a real event is added.
   Merge/replace if an event for the same dates+location already exists.
5. **Bump** the `Last updated:` line to today (`date +%Y-%m-%d`).
6. **Check**: `training lint | grep -A3 "calendar.md events"` (columns, ISO dates, sorting). Fix every finding.
7. **Confirm** back with a one-line summary of the row written.

## Row format

```
| 2026-09-15 – 2026-09-17 | Work trip | Göteborg | Tue–Thu: up to 2h @ 06:00 (work starts ~09:00) | Not possible on trip days → shift Kraft to Mon/Fri/weekend | Fly out Mon PM, back Thu PM |
```

- Keep **Dates** ISO (`YYYY-MM-DD – YYYY-MM-DD`), single day = one date.
- Be explicit and machine-friendly in Running/Strength so the coach can act without guessing.
- Prefer concrete day names + times over vague text.

## Guidelines

- Don't invent constraints the user didn't imply — infer sensibly, ask if load-relevant and unknown.
- If input describes a NEW recurring pattern (not just a one-off), offer to add it under
  *Recurring Travel Profiles* too.
- Never touch other sections of `athlete/calendar.md`. Only the events table + `Last updated`.
- After writing, the user can run the **coach** skill for the affected week and it will adapt.
