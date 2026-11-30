---
description: Reschedule training sessions across Apple Reminders and local markdown plans. Use when user says "verschiebe", "schieb nach hinten", "tausche", "Ruhetag machen", "reschedule", "move training", "swap days", or wants to move training days.
---

# Skill: reschedule

Verschiebe Trainings konsistent in beiden Systemen: Apple Reminders und lokale Wochenplan-Markdown-Files.

> **Reminders list/tag** come from `athlete/config.toml` → `[schedule]`: `LIST="$(db/.venv/bin/python -m training config schedule.reminders_list)"`, tag `$(db/.venv/bin/python -m training config schedule.reminders_tag)`.

## Wann

User sagt: "verschiebe", "schieb nach hinten", "tausche", "Ruhetag machen", "reschedule", "move training", "swap days", oder will Trainingstage ändern.

## Prozess

### 1. Aktuellen Plan laden

- Reminders Tasks aus Liste `$LIST` (config `schedule.reminders_list`) holen (`reminders` Skill: `remctl show "$LIST" --json`)
- Aktuelle Wochenplan-MD identifizieren via `glob **/*week*` + aktuelle KW

### 2. Änderung mit User klären

- Zeige betroffene Workouts als Tabelle (Workout | Von | Nach)
- Bestätigung holen bevor irgendwas geändert wird

### 3. Beide Systeme updaten (parallel wo möglich)

**Apple Reminders (`reminders` Skill, remctl CLI):**
- Tasks finden: `remctl show "$LIST" --json` oder `remctl upcoming 7 --json`, nach Training-Keywords/Emojis filtern
- Datum ändern: `remctl edit <numericId> -d "YYYY-MM-DD"` (bei Uhrzeit `"YYYY-MM-DD HH:MM"`)
- numerische ID aus `--json` (`id`) oder `#ID` verwenden

**Markdown-File:**
- Tages-Header und Inhalte entsprechend verschieben
- Weekly Summary Tabelle aktualisieren
- Tages-Kommentare anpassen (z.B. "Montag = ..." → "Dienstag = ...")

### 4. Bestätigung

- Finale Tabelle mit neuem Plan zeigen
- Beide Systeme als erledigt markieren

## Regeln

- IMMER beide Systeme updaten. Niemals nur eines.
- Bei Verschiebungen prüfen ob Konflikte entstehen (2 Workouts am selben Tag)
- Long Run oder markierte Ankertage nur verschieben wenn User explizit sagt
- Reminders via `reminders` Skill (remctl CLI), NICHT via Todoist/curl
- MD-Files liegen in `athlete/trainings/week-{KW}-{YEAR}.md`

## Fehlerfälle

- Kein MD-File für aktuelle Woche → User fragen ob erstellt werden soll
- Workout bereits in Vergangenheit → Warnung, nicht verschieben
