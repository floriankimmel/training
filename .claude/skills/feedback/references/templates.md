# Feedback templates

## Session entry (`athlete/feedback/feedback-[week]-[year].md`)

```markdown
## YYYY-MM-DD - [Session Type] - [Weekday] Analyse

**Geplant**: [From training/trainings/week-[WW]-[YYYY].md]
**Tatsächliche Ausführung**: [Activity breakdown from HealthFit FIT parse]
**Persönliches Empfinden**: [If provided via arguments]
**Start / HF-Quelle**: [HH:MM lokal (aus Dateiname)] · [Verity Sense | nur Handgelenk — Artefakte: …]  ← Pflichtzeile

### 🎯 **Herzfrequenz-Analyse**

[Target zone vs actual, zone discipline, correlation with feeling]

### ⏱️ **Pace-Analyse (min/km)**

[Pace consistency, comparison to previous sessions]

### 🏆 **Was war hervorragend**

[Specific strengths, positive execution, alignment between data and feeling]

### ⚠️ **Verbesserungsbereiche**

[Constructive criticism, tactical adjustments]

### 📈 **Progression vs. Previous Sessions**

[Compare to recent similar workouts, fitness indicators]

### 🎯 **Bewertung: [A+/A/B+/B/C]**

[Overall assessment]

### 💡 **Empfehlungen für nächstes Mal**

[Actionable advice, tactical adjustments]
```

## Chat summary

```markdown
✅ Feedback written to `athlete/feedback/feedback-[week]-[year].md`

**Quick Summary:**

- Session: [Type] - [Grade]
- Target: [Planned workout]
- Execution: [1-2 sentence assessment]
- Key Strength: [Top positive]
- Main Improvement: [Top recommendation]
```

## New weekly file header

```markdown
# Week [WeekNumber] [Year] - Personal Training Feedback

_Subjective training experiences for Week [WeekNumber] to complement objective HealthFit data_

## Session Feedback

[Session entries]

---

## Weekly Summary & Patterns

_To be updated at end of week_
```

File exists → append the new session entry.
