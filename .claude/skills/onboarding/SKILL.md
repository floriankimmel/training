---
name: onboarding
description: Richtet das Training-Repo für eine neue Athletin / einen neuen Athleten ein, komplett im Gespräch, ohne technisches Vorwissen. Prüft die Umgebung, installiert die Python-Engine, fragt Ziele/Zonen/Verfügbarkeit ab, legt die persönlichen Dateien an und importiert die HealthFit-.fit-Dateien. Use when user says "onboarding", "einrichten", "setup", "loslegen", "ich bin neu", "starte das onboarding", "set me up", or opens the repo for the first time.
---

# Onboarding

Ziel: Nach dem Onboarding kann die Person „Plan mir die Woche“ sagen und der `coach`-Skill funktioniert.

## Haltung

- **Sprache: Deutsch.** Kurze Sätze, kein Fachjargon ohne Erklärung. Die Person ist evtl. nicht technisch.
- **Du machst die Technik, die Person beantwortet Fragen.** Befehle selbst ausführen, vorher in einem Satz sagen, was passiert.
- **Eine Frage nach der anderen** (max. 2–3 zusammen). Nichts erfinden: unbekannt bleibt unbekannt.
- Bei Schmerzen/Krankheit: Hinweis, dass das System keine ärztliche Abklärung ersetzt.

## Ablauf

### 1. Umgebung prüfen

```bash
python3 --version   # braucht >= 3.12
git --version
```

Fehlt Python 3.12+: auf macOS `brew install python@3.12` vorschlagen (fehlt Homebrew: Installationsbefehl von brew.sh zeigen, Person führt ihn selbst aus, weil er ein Passwort braucht).

### 2. Engine installieren

```bash
python3 -m venv db/.venv
db/.venv/bin/pip install -e '.[dev]' garmin-fit-sdk
db/.venv/bin/python -m pytest -q
```

Tests grün = Engine ok. Rot: Fehler zeigen, nicht weitermachen.

### 3. Wem gehören die Daten im Repo?

Das Repo enthält aktuell noch die Daten des Autors (`athlete.md`, `zones.md`, `STATUS.md`, `trainings/`, `feedback/`, `metrics/` …). Frage: „Ist das dein eigenes Repo, oder hast du es gerade neu geklont?“

- **Eigenes Repo** → Onboarding beenden, auf `coach` verweisen.
- **Neu geklont** → Schritt 4. Vorher sagen: „Ich ersetze jetzt die Beispieldaten des Autors durch deine.“

### 4. Interview

Fragen (deutsch, locker):

1. Name, Alter, Laufhintergrund (seit wann, Wochenumfang, längster Lauf)
2. Ziel: konkretes Rennen (Name, Datum, Distanz, Höhenmeter) oder allgemein fitter werden?
3. Trainingstage pro Woche, welche Tage, wie viel Zeit pro Tag, bevorzugter Tag für den langen Lauf
4. Gelände zu Hause (flach / hügelig), Laufband vorhanden?
5. Verletzungen/Beschwerden aktuell oder in den letzten 12 Monaten
6. Uhr + Brustgurt? Nutzt die Person **HealthFit** (iPhone)? (Aktuell einzige Datenquelle)
7. Herzfrequenz: Laktattest vorhanden? Sonst max. HF (gemessen, nicht 220-Alter) oder Schwellen-HF aus einem 30-min-Test
8. Krafttraining gewünscht?
9. Coaching-Stil: direkt/kritisch oder eher motivierend?

### 5. Persönliche Dateien anlegen

Bestehende Dateien des Autors als **Strukturvorlage** lesen, dann mit den Antworten neu schreiben (überschreiben). Jede Datei bekommt `Last updated: <heute>`.

| Datei | Inhalt |
|---|---|
| `athlete.md` | Profil, Ziel, Equipment, Coaching-Stil |
| `zones.md` | HF-Zonen. Ohne Laktattest: aus Schwellen-HF bzw. max. HF schätzen und oben **„provisorisch – Laktattest empfohlen“** vermerken. Struktur/Spaltennamen beibehalten (`training/zones.py` liest sie). |
| `STATUS.md` | Startpunkt: Phase „Einstieg“, aktueller Umfang, Ziel |
| `injuries.md` | Aus Frage 5, sonst „keine“ |
| `calendar.md` | Leer mit Kopfzeile |
| `benchmarks.md` | Leer mit Kopfzeile |

Löschen (Daten des Autors): Inhalte von `trainings/`, `feedback/`, `metrics/`, `race-predictions/`, `STATUS-log.md` (neu mit einem Eintrag anlegen), `races/`, `plans/build-plan-*.md`. Rennziel vorhanden → `races/<name>.md` anlegen und `races/current-race-<name>.md` als Symlink darauf.

Kein Krafttraining gewünscht → in `strength-plan.md` vermerken; Krafttraining gewünscht → generischen Plan vorschlagen (das Mark-Lauren-Programm des Autors ist urheberrechtlich geschützt, nicht übernehmen).

### 6. Daten importieren

```bash
HF="$HOME/Library/Mobile Documents/iCloud~com~altifondo~HealthFit/Documents"
ls "$HF" | head
rm -f db/training.duckdb
db/.venv/bin/python db/import_fit.py "$HF"
db/.venv/bin/python -m training report
```

Ordner fehlt → Person anleiten: HealthFit-App → Einstellungen → Auto-Export → iCloud Drive, Format FIT. Danach erneut prüfen.

### 7. Prüfen und abschließen

```bash
bash scripts/lint.sh
```

Fehler beheben (Lint erwartet manche Dateien des Autors, z. B. Reminders/Kraft-Pointer: Warnungen erklären, nicht ignorieren).

Zum Schluss diese Karte zeigen:

> **So benutzt du dein Training-Repo:**
> - „Plan mir die Woche“ → Wochenplan
> - „Wie war mein Lauf heute?“ → Feedback zur Einheit
> - „Ich bin krank / verschieb den langen Lauf auf Samstag“ → Plan anpassen
> - „Bin ich schneller geworden?“ → Auswertung aus deinen Daten
> - „Ich bin nächste Woche auf Reise“ → Kalender-Eintrag

Dann anbieten, den ersten Wochenplan zu erstellen (`coach`-Skill).

## Bekannte Grenzen (ehrlich sagen, wenn relevant)

- Nur HealthFit/iPhone als Datenquelle; andere `.fit`-Quellen folgen.
- Wochenplan → Apple Reminders braucht das `remctl`-CLI (nur macOS). Ohne: Plan nur als Markdown in `trainings/`.
- Automatischer Tagesimport (Paperclip) ist optional und nicht Teil des Onboardings.
