---
name: kraft-plan
description: Create Apple Reminders tasks from a photo of a strength training plan (book page). Extracts exercises, maps to days starting from a given date, adds to the "🏅 Trainingsplan" list with tag "training". Use when user shares a training plan image, says "trag ein", "Krafttraining eintragen", "plan eintragen", or sends a workout page photo.
allowed-tools: Bash(remctl:*), Bash(~/.local/bin/remctl:*), Bash(jq:*), Bash(echo:*), Bash(cat:*), Read
user-invocable: true
---

# Kraft-Plan → Apple Reminders

> **Reminders list/tag** come from `athlete/config.toml` → `[schedule]`: `LIST="$(db/.venv/bin/python -m training config schedule.reminders_list)"`, tag `$(db/.venv/bin/python -m training config schedule.reminders_tag)`.

## Objective

Bild eines Trainingsplans lesen, Übungen extrahieren, als Apple-Reminders-Tasks eintragen.

**Task-Erstellung immer über die `reminders` Skill** (remctl CLI, `remctl add`). Siehe `config/claude/skills/reminders/SKILL.md`.

## ⚠️ Pflicht: Emoji-Prefix

Jeder Kraft-Task **MUSS** mit `💪 ` (Emoji + Leerzeichen) im `title` beginnen. Vor dem Absenden jedes Tasks prüfen, dass `title` mit `💪` startet. Kein Task ohne Prefix.

## Defaults

- **Liste**: `$LIST` = `schedule.reminders_list` aus `athlete/config.toml` (Default "🏅 Trainingsplan")
- **Tag**: `training` (immer mit `--private` schreiben)
- **Startag**: User fragen falls nicht angegeben (z.B. "ab Donnerstag")
- **Tage**: Aufeinanderfolgende Tage ab Starttag, ein Task pro Trainingstag

## Process

1. **Bild lesen** – Trainingsplan-Foto analysieren
2. **Extrahieren**:
   - Programmname (z.B. "Mark Lauren – First Class für Trainingserfahrene")
   - Woche/Phase (z.B. "Woche 1, Muskuläre Ausdauer/Stufenintervalle")
   - Pro Tag: Bezeichnung (z.B. "Drücken/Ziehen") + Übungen mit Seitenverweisen
3. **Startdatum berechnen** – "nächsten Donnerstag" → konkretes Datum
4. **Intensive Lauftage ermitteln** – Bestehende Tasks in der Liste `$LIST` für den geplanten Zeitraum abrufen und harte Lauftage identifizieren (siehe unten)
5. **Tasks erstellen** – Pro Trainingstag ein Reminders-Task, intensive Lauftage überspringen:
   - `title`: "💪 Kraft Tag X: [Bezeichnung]" (immer mit 💪 Prefix)
   - `-n` notes: Erste Zeile = Quelle/Programm + Woche. Dann Übungsliste nummeriert mit Seitenverweisen
   - `-d`: YYYY-MM-DD
   - `-l`: `$LIST`
   - `-t training --private`

## Task Format

```
title: "💪 Kraft Tag 1: Drücken/Ziehen"
notes: |
  Mark Lauren – First Class für Trainingserfahrene, Woche 1
  Muskuläre Ausdauer/Stufenintervalle

  1. Klassischer Liegestütz (S.108)
  2. Umgekehrtes Bankdrücken (S.143)
  3. Military Press (S.130)
  4. Türziehen (S.141)
```

## Command Template

```bash
remctl add "💪 Kraft Tag X: BEZEICHNUNG" \
  -l "$LIST" \
  -n "PROGRAMM_INFO

1. Übung (S.XX)
2. ..." \
  -d "YYYY-MM-DD" \
  -t training --private \
  --json
```

## After Creating Tasks

Nach erfolgreichem Eintragen aller Tasks: den wiederkehrenden Task "Plan Strength for next week" abschließen:

```bash
# Task finden (numerische ID aus #ID / --json)
remctl search "Plan Strength for next week" --json | jq '.[] | {id, title}'

# Task abschließen (recurring → done rückt zur nächsten Woche vor)
remctl done TASK_ID
```

## Konfliktvermeidung: Intensive Lauftage

### Ablauf

Vor dem Erstellen der Kraft-Tasks: bestehende Trainings-Tasks für den geplanten Zeitraum laden:

```bash
# Aktive Tasks in Liste Trainingsplan (nach Fälligkeit filtern client-seitig)
remctl show "$LIST" --json \
  | jq '.[] | {id, title, due: .dueDate, notes}'
```

### Intensive Workouts erkennen

Ein Tag gilt als **intensiv** wenn der Task-Content oder die Description eines dieser Muster enthält (case-insensitive):

- Intervall / Intervalle / intervals
- Tempo / Tempodauerlauf / tempo run
- Schwellenbereich / threshold
- Bergläufe / Bergsprints / hill repeats / hill sprints
- Fahrtspiel / fartlek
- Wettkampf / race / Rennen
- VO2max / VO2
- Steigerungsläufe (wenn als Haupteinheit, nicht als Zusatz)

Easy runs, Dauerlauf, recovery, long run (langer Lauf) gelten als **kompatibel** mit Kraft.

### Logik

1. Für jeden geplanten Kraft-Tag: prüfe ob an dem Datum bereits ein intensiver Lauf-Task existiert
2. Falls ja → diesen Tag überspringen, nächsten verfügbaren Tag nehmen
3. **Reihenfolge immer beibehalten**: Tag 1 → Tag 2 → Tag 3 → Tag 4 chronologisch. Nie die Reihenfolge tauschen beim Verschieben.
4. Am Ende dem User zeigen welche Tage übersprungen wurden und warum

### Beispiel-Output

```
⚠️ Übersprungen:
- Mo 24.06: "Intervalle 5x1000m" (intensiv)
- Mi 26.06: "Tempodauerlauf 40min" (intensiv)

✅ Eingeplant:
- Di 25.06: 💪 Kraft Tag 1: Drücken/Ziehen
- Do 27.06: 💪 Kraft Tag 2: Beine
- Fr 28.06: 💪 Kraft Tag 3: Ganzkörper
```

## Source of Truth

Apple Reminders is always the source of truth for strength sessions. When repeating or referencing previous weeks:
- Fetch completed tasks: `remctl show "$LIST" --completed --json` and filter by "Kraft" content
- Use the notes from those completed tasks (contain program, week, exercises with page refs)
- Do NOT rely on markdown files or memory — Reminders has the authoritative data

## Guidelines

- Falls Bild mehrere Wochen zeigt: nur die vom User genannte Woche eintragen
- Falls User keinen Starttag nennt: nachfragen
- Falls Übungen abgeschnitten/unleserlich: erwähnen, best effort
- Immer 💪 Emoji-Prefix im Task-Content verwenden
- Immer Seitenverweise (S.XXX) mitnehmen wenn vorhanden
- Bestätigung am Ende mit Tabelle: Datum | Task | ggf. übersprungene Tage
- Kraft nie auf denselben Tag wie intensive Laufeinheit legen
