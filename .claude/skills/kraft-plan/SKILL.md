---
name: kraft-plan
description: Create strength schedule tasks (todo/Vikunja via `training schedule`) from a photo of a strength training plan (book page). Extracts exercises, maps to days starting from a given date, adds to the schedule List (default "Training") with label "training". Use when user shares a training plan image, says "trag ein", "Krafttraining eintragen", "plan eintragen", or sends a workout page photo.
allowed-tools: Bash(training schedule:*), Bash(bin/training schedule:*), Bash(jq:*), Bash(echo:*), Bash(cat:*), Read
user-invocable: true
---

# Kraft-Plan → Schedule

> Schedule (todo/Vikunja or other backend from `athlete/config.toml`) **only via `training schedule …`**, never `todo` directly (ADR 0004, 0006).

## Objective

Bild eines Trainingsplans lesen, Übungen extrahieren, als Schedule-Tasks eintragen.

**Wohin:**
- Gibt es für das Datum schon `athlete/trainings/week-KW-YYYY.md` → Kraft-Einheit dort eintragen (`### Kraft Tag X — BEZEICHNUNG — 30min 🏋️` + Übungen als Body), dann `training schedule sync --week KW-YYYY`. Sonst löscht der nächste Sync den Task (nicht im Plan).
- Noch kein Wochenplan → `training schedule add` (unten). Der Coach übernimmt die Einheit beim Planen der Woche in den Plan; der Sync erkennt sie am gleichen Tag + `Kraft Tag X` wieder.

## ⚠️ Pflicht: Emoji-Prefix

Jeder Kraft-Task **MUSS** mit `💪 ` (Emoji + Leerzeichen) im `title` beginnen. Vor dem Absenden jedes Tasks prüfen, dass `title` mit `💪` startet. Kein Task ohne Prefix.

## Defaults

- **Liste**: `$LIST` = `schedule.todo_list` aus `athlete/config.toml` (Default "Training")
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
4. **Harte Lauftage** – `training rules` prüfen lassen (siehe unten)
5. **Tasks erstellen** – Pro Trainingstag ein Schedule-Task:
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

Notes-Format je Satzform (eine Übung pro Zeile, Supersätze als `1a.`/`1b.` pro Paar): [../coach/strength-templates.md](../coach/strength-templates.md). Die App parst genau dieses Format.

## Command Template

```bash
training schedule add --date YYYY-MM-DD \
  --title "💪 Kraft Tag X: BEZEICHNUNG" \
  --notes "PROGRAMM_INFO
1. Übung (S.XX)
2. ..."
```

## After Creating Tasks

Nach erfolgreichem Eintragen aller Tasks: den wiederkehrenden Task "Plan Strength for next week" abschließen:

```bash
# Task finden (any tag) und abschließen (recurring → done rückt zur nächsten Woche vor)
ID=$(training schedule find "Plan Strength for next week" --json | jq -r '.[0].id // empty')
[ -n "$ID" ] && training schedule done "$ID"
```

## Konfliktvermeidung: harte Lauftage

Nicht selbst nach Titeln suchen, die Regeln kennt `training rules` (`quality` in `training/rules.toml`, auch über das HF-Ziel der `@workout`-Zeile):

1. Wochenplan existiert → Kraft-Einheiten eintragen, dann `training rules --week KW-YYYY`.
2. `strength-on-quality`, `strength-before-quality`, `legs-…` → Einheit auf den nächsten Tag ohne Meldung legen und nochmal prüfen.
   Die **Reihenfolge Tag 1 → 2 → 3 → 4 bleibt** immer erhalten. Kein freier Tag → Rest-Einheiten streichen und dem User sagen.
3. Kein Wochenplan → es ist noch kein Lauf geplant, nichts zu prüfen. Der Coach prüft beim Übernehmen in den Plan.
4. Am Ende zeigen, welche Tage übersprungen wurden und welche Regel der Grund war.

## Source of Truth

Completed schedule tasks are what was actually trained. When repeating or referencing previous weeks:
- Fetch completed tasks: `training schedule list --done --json | jq '.[] | select(.done and (.title | test("Kraft")))'`
- Use the notes from those completed tasks (contain program, week, exercises with page refs)

## Guidelines

- Falls Bild mehrere Wochen zeigt: nur die vom User genannte Woche eintragen
- Falls User keinen Starttag nennt: nachfragen
- Falls Übungen abgeschnitten/unleserlich: erwähnen, best effort
- Immer 💪 Emoji-Prefix im Task-Content verwenden
- Immer Seitenverweise (S.XXX) mitnehmen wenn vorhanden
- Bestätigung am Ende mit Tabelle: Datum | Task | ggf. übersprungene Tage
- Kraft nie auf denselben Tag wie intensive Laufeinheit legen
