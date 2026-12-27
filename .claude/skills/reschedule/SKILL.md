---
description: Reschedule training sessions in the week plan and mirror them to the schedule backend (todo/Vikunja). Use when user says "verschiebe", "schieb nach hinten", "tausche", "Ruhetag machen", "reschedule", "move training", "swap days", or wants to move training days.
---

# Skill: reschedule

Verschiebe Trainings im Wochenplan; `training schedule sync` spiegelt die Änderung ins Schedule-Backend (ADR 0004).
**Nie `todo` direkt aufrufen.**

## Wann

User sagt: "verschiebe", "schieb nach hinten", "tausche", "Ruhetag machen", "reschedule", "move training", "swap days", oder will Trainingstage ändern.

## Prozess

### 1. Aktuellen Plan laden

- Wochenplan `athlete/trainings/week-{KW}-{YEAR}.md` der aktuellen KW
- Ist-Stand Schedule: `training schedule list --week KW-YEAR --done` (`[x]` = erledigt, wird nie verändert)

### 2. Änderung mit User klären

- Zieltag offen oder Einheit verpasst → `training rules slots <YYYY-MM-DD bisheriger Tag> "<Titelteil>"`: listet die restlichen Tage der Woche,
  beste zuerst. `OK` = kein neuer Regelverstoß → ersten `OK`-Tag vorschlagen und nur begründen, nicht selbst rechnen.
  Kein `OK`-Tag → streichen vorschlagen statt eine Regel zu brechen. Kalender (`athlete/calendar.md`) prüft der Befehl nicht.
- Zeige betroffene Workouts als Tabelle (Workout | Von | Nach)
- Bestätigung holen bevor irgendwas geändert wird

### 3. Plan ändern, dann sync

**Markdown-File (Quelle):**
- Einheit (`### …` samt Body inkl. `@workout`-Zeile) unter den neuen Tages-Header verschieben
- Abgesagt: Header durchstreichen `### ~~Titel — 45min~~ 🏃` → Task wird gelöscht
- Weekly Summary Tabelle + Tages-Kommentare anpassen (z.B. "Montag = ..." → "Dienstag = ...")
- Verschieben entlang der Block-Grenzen des Plans: ein Block = `### …`-Header bis zum nächsten `###` oder `## <Weekday>, YYYY-MM-DD`. Mit dem Edit-Tool: Block als `old_string` beim alten Tag entfernen, dann unter dem neuen `## …`-Tages-Header einfügen. Kein Inline-`python3 - <<EOF` mit `s.index(...)`/`assert` (bricht bei kleinsten Textabweichungen).
- Nach **jedem** Edit am Plan: `training schedule sync --week KW-YEAR --dry-run` laufen lassen und prüfen, dass nur die erwarteten `update`s kommen. Erst danach der nächste Edit.

**Schedule:**
```bash
training schedule sync --week KW-YEAR --dry-run   # erwartet: update "…" (date) pro verschobener Einheit
training schedule sync --week KW-YEAR
```
Einzelne Uhrzeit setzen (Sync kennt nur Tage): `training schedule move <id> YYYY-MM-DD --time HH:MM`.

### 4. Bestätigung

- Finale Tabelle mit neuem Plan zeigen; `training lint` → Abschnitt "schedule vs. latest week plan" OK

## Regeln

- Plan zuerst, dann sync. Niemals nur den Schedule ändern — der nächste sync würde es zurückdrehen.
- Nach dem Edit `training rules --week KW-YEAR`: kein neuer `ERROR`
- Long Run oder markierte Ankertage nur verschieben wenn User explizit sagt

## Fehlerfälle

- Kein MD-File für aktuelle Woche → User fragen ob erstellt werden soll
- Workout bereits in Vergangenheit → Warnung, nicht verschieben
- `training schedule` exit 3 (Backend nicht erreichbar) → Plan trotzdem committen, User sagen, sync später nachholen
