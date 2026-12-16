---
name: onboarding
description: Richtet das Training-Repo für eine neue Athletin / einen neuen Athleten ein, komplett im Gespräch, ohne technisches Vorwissen. Prüft die Umgebung, installiert die Python-Engine, fragt Ziele/Zonen/Verfügbarkeit/Kraft ab, legt das private Athleten-Repo (athlete/) an und importiert die HealthFit-.fit-Dateien. Use when user says "onboarding", "einrichten", "setup", "loslegen", "ich bin neu", "starte das onboarding", "set me up", or opens the repo for the first time.
---

# Onboarding

Ziel: Nach dem Onboarding hat die Person ein eigenes privates Athleten-Repo unter `athlete/` und kann „Plan mir die Woche“ sagen.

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
db/.venv/bin/pip install -e '.[dev]'
db/.venv/bin/python -m pytest -q
```

Tests grün = Engine ok. Rot: Fehler zeigen, nicht weitermachen.

### 3. Gibt es schon Athleten-Daten?

Persönliche Daten liegen **nie** in diesem (öffentlichen) Engine-Repo, sondern in einem eigenen privaten Repo unter `athlete/`.

```bash
ls athlete/zones.md 2>/dev/null && git -C athlete remote -v
```

- **`athlete/` existiert** → Onboarding beenden („Du bist schon eingerichtet“), auf `coach` verweisen.
- **Person hat schon ein Athleten-Repo** (anderer Rechner) → `git clone <url> athlete`, dann Schritt 6.
- **Neu** → weiter mit Schritt 4.

### 4. Interview

Fragen (deutsch, locker):

1. Name, Alter, Laufhintergrund (seit wann, Wochenumfang, längster Lauf)
2. Ziel: konkretes Rennen (Name, Datum, Distanz, Höhenmeter) oder allgemein fitter werden?
3. Trainingstage pro Woche, welche Tage, wie viel Zeit pro Tag, bevorzugter Tag für den langen Lauf
4. Gelände zu Hause (flach / hügelig), Laufband vorhanden?
5. Verletzungen/Beschwerden aktuell oder in den letzten 12 Monaten
6. Uhr + Brustgurt? Nutzt die Person **HealthFit** (iPhone)? **Garmin-Uhr?** → `garmin.pull = true` (Aktivitäten über die Garmin Personal API) und `workout.export = true` (Wochenplan als FIT-Workouts für die Uhr), siehe Schritt 6.
7. Herzfrequenz: Laktattest vorhanden? Sonst max. HF (gemessen, nicht 220-Alter) oder Schwellen-HF aus einem 30-min-Test
8. **Krafttraining: wie willst du es machen?** Gar nicht · frei (z. B. 2×/Woche 30 min) · Studio-Plan · ein Programm aus Buch/App · Physio-Übungen. Die Person entscheidet — nichts vorgeben.
9. Coaching-Stil: direkt/kritisch oder eher motivierend?

### 5. Athleten-Repo anlegen

```bash
cp -R templates/athlete athlete
git -C athlete init -b main
```

Dateien in `athlete/` mit den Antworten füllen (Struktur/Überschriften beibehalten, `YYYY-MM-DD` → heute):

| Datei | Inhalt |
|---|---|
| `config.toml` | `data.fit_dir` (HealthFit-Ordner, Default passt meist), `schedule.backend` (`todo` wenn Vikunja + `todo`-CLI vorhanden, sonst `markdown`; `reminders` nur noch legacy), `calendar.weekend_check` (Kalendernamen oder leer), `timezone`, Garmin: `garmin.pull` + `workout.export` (sonst `false` lassen) |
| `athlete.md` | Profil, Ziel, Verfügbarkeit, Equipment, Coaching-Stil, Coaching Rules |
| `zones.md` | HF-Zonen. Ohne Laktattest aus Schwellen-HF bzw. max. HF schätzen, **„provisorisch – Laktattest empfohlen“** stehen lassen. Tabellenformat nicht ändern (`training/zones.py` liest es). |
| `STATUS.md` + `STATUS-log.md` | Startpunkt „Einstieg“ + erster Log-Eintrag |
| `injuries.md` | Aus Frage 5, sonst „keine“ |
| `strength-plan.md` | Abschnitt „Approach“ aus Frage 8. Marker nur, wenn die Person einem festen Programm Woche für Woche folgt (Programm dann als `plans/<name>.md` digitalisieren, z. B. mit `kraft-plan` aus Fotos). |
| `calendar.md`, `benchmarks.md` | Vorlagen lassen, Datum setzen |
| `races/<rennen>.md` | Nur bei Zielrennen; dazu Symlink `races/current-race-<rennen>.md` |

Dann committen und — **nur nach Zustimmung** — als **privates** Repo auf GitHub sichern:

```bash
git -C athlete add -A && git -C athlete commit -m "feat: Onboarding"
gh repo create <user>/training-athlete --private --source athlete --push   # braucht gh + Login
```

Ohne GitHub: lokal lassen, Hinweis auf Backup geben. **Nie öffentlich** (Gesundheitsdaten).

### 6. Daten importieren

```bash
HF="$(db/.venv/bin/python -m training config data.fit_dir)"   # athlete/config.toml
ls "$HF" | head
db/.venv/bin/python -m training import --all
db/.venv/bin/python -m training report
```

Ordner fehlt → Person anleiten: HealthFit-App → Einstellungen → Auto-Export → iCloud Drive, Format FIT. Danach erneut prüfen.

**Garmin-Uhr** (nur wenn `garmin.pull = true`): Person erstellt in Garmin Connect einen *Personal API Key* (Ablauf wählen, Key wird nur einmal angezeigt). Key **nie** in ein Repo oder in den Chat-Verlauf einer Datei — die Person speichert ihn selbst:

```bash
security add-generic-password -a "$USER" -s training-garmin-personal-api -w   # fragt den Key ab
db/.venv/bin/python -m training garmin pull --since 2025-01-01                  # Historie einmalig
db/.venv/bin/python db/import_fit.py "$(db/.venv/bin/python -m training config data.garmin_dir)"
```

Läuft der Key ab (30–365 Tage), schlägt `garmin pull` mit „key invalid or expired“ fehl → neuen Key anlegen, Keychain-Eintrag ersetzen (`-U`). Mit `workout.export = true` legt jeder `training schedule sync` FIT-Workouts in `athlete/workouts/` ab → per USB (neuere Uhren: OpenMTP) nach `GARMIN/NewFiles/` kopieren.

### 7. Prüfen und abschließen

```bash
bash scripts/lint.sh
```

Fehler beheben, Warnungen erklären.

Zum Schluss diese Karte zeigen:

> **So benutzt du dein Training-Repo:**
> - „Plan mir die Woche“ → Wochenplan
> - „Wie war mein Lauf heute?“ → Feedback zur Einheit
> - „Ich bin krank / verschieb den langen Lauf auf Samstag“ → Plan anpassen
> - „Bin ich schneller geworden?“ → Auswertung aus deinen Daten
> - „Ich bin nächste Woche auf Reise“ → Kalender-Eintrag

Dann anbieten, den ersten Wochenplan zu erstellen (`coach`-Skill).

## Bekannte Grenzen (ehrlich sagen, wenn relevant)

- Datenquellen: HealthFit (iPhone) und Garmin Personal API. Andere `.fit`-Quellen folgen.
- Garmin-Workouts landen in der Workout-Liste der Uhr, nicht im Garmin-Kalender; Kopieren auf die Uhr ist manuell.
- Wochenplan → todo/Vikunja braucht das `todo`-CLI (`todo login`). Ohne: Plan nur als Markdown in `trainings/`.
- Automatischer Tagesimport (Paperclip) ist optional und nicht Teil des Onboardings.
