# Strength templates (one per Satzform)

The todo-apps Watch/iPhone app parses the strength body into exercises and Rounds
(`StrengthWorkout` in todo-apps). Write every strength Einheit exactly like the
template for its Satzform, so the app sees every exercise and every superset pair.
`scripts/lint.sh` (section "strength body format") checks the latest week plan.

## Rules (all Satzformen)

- Line 1: the `- 💪` bullet: `**Kraft Tag X — <Bezeichnung>** (<Programm>, **Woche N**, <Block> — **<Satzform>**):`.
  The Satzform must be named here (or in the Einheit title), spelled as below.
- Then **one exercise per line**, indented two spaces, numbered.
- The page ref `(S.NNN)` ends the exercise. Only allowed after it: ` — <caveat>`
  (e.g. ` — nur bei schmerzfreiem Zeh`). No trailing `.`, `·`, `+`, `oder`.
- Never two exercises on one line (no ` · `, no ` + `).
- Alternatives (`A *oder* B`): plan one. Name the other in the `Fokus` bullet,
  page without parentheses (`Alternative: Kistensprung S.188`); `(S.188)` there
  would count as an exercise.
- Fixed reps go before the name: `1. 6 Wdh. Umgekehrtes Bankdrücken (S.143)`.
- Remarks go in their own bullet (`- **Fokus:** …`), never on an exercise line.

## Stufenintervalle

```markdown
### Kraft Tag 3 — Ziehen — 20min 🏋️

- 💪 **Kraft Tag 3 — Ziehen** (Mark Lauren – First Class für Trainingserfahrene, **Woche 9**, Wechselblock — **Stufenintervalle**):
  1. Umgekehrtes Bankdrücken (S.143)
  2. Türziehen (S.141)
  3. Umgekehrtes Bankdrücken im Untergriff (S.144)
- **Fokus:** …
```

## Intervallsätze

```markdown
### Kraft Tag 1 — Drücken — 30min 🏋️

- 💪 **Kraft Tag 1 — Drücken** (Mark Lauren – First Class für Trainingserfahrene, **Woche 9**, Wechselblock — **Intervallsätze**):
  1. Liegestütz mit erhöhten Füßen (S.109)
  2. Military Press mit erhöhten Händen (S.131)
  3. Enger Liegestütz mit erhöhten Händen (S.126)
- **Fokus:** …
```

## Hochintensitätssätze

```markdown
### Kraft Tag 2 — Beine/Gesäß — 15min 🏋️

- 💪 **Kraft Tag 2 — Beine/Gesäß** (Mark Lauren – First Class für Trainingserfahrene, **Woche 9**, Wechselblock — **Hochintensitätssätze**):
  1. Iron Mike (S.191)
  2. Seitsprung (S.190)
  3. Tiefe Kniebeuge (Arme in T-Halte) (S.179)
- **Fokus:** …
```

## Supersätze

Each pair gets one number; `a` = first exercise (slow, 1–5 Wdh), `b` = second
(fast, 6–12 Wdh). The program table writes a pair as `1. A · 2. B` in one cell:
that is `1a. A` / `1b. B` here, not two pairs.

```markdown
### Kraft Tag 4 — Core — 25min 🏋️

- 💪 **Kraft Tag 4 — Core** (Mark Lauren – First Class für Trainingserfahrene, **Woche 9**, Wechselblock — **Supersätze**):
  1a. Hängendes Beinheben (S.219)
  1b. Beintwist (S.217)
  2a. Einbeiniger Hüftstrecker im Wechsel (S.177)
  2b. Käfer unilateral (Beine gestreckt) (S.200)
  3a. V-Up (S.215)
  3b. Russischer Twist (S.209)
- **Fokus:** …
```

## Zirkelintervalle

```markdown
### Kraft Tag 5 — Zirkel — 30min 🏋️

- 💪 **Kraft Tag 5 — Zirkel** (Mark Lauren – First Class für Trainingserfahrene, **Woche 9**, Wechselblock — **Zirkelintervalle**):
  1. 6 Wdh. Umgekehrtes Bankdrücken (S.143)
  2. 12 Wdh. Einbeinige Kniebeuge mit Unterstützung im Wechsel (S.183)
- **Fokus:** Alternative zu 2.: 12 Wdh. Kistensprung S.188
```
