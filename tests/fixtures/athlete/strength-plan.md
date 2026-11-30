# Strength Plan

> **Der Athlet entscheidet, wie (und ob) er Kraft trainiert.** Diese Datei beschreibt es; der Coach plant danach.

**Last updated**: 2026-11-29

<!-- strength-pointer: program=first-class week=6 calendar=48 file=plans/strength-program.md -->

## Approach

- **Methode**: (z. B. keine · freies Krafttraining 2×/Woche · Studio-Plan · Buch-Programm · Physio-Übungen)
- **Tage / Woche**:
- **Dauer**:
- **Regeln**: (z. B. nicht am Tag vor dem langen Lauf, nicht nach intensiven Einheiten)

## Optional: digitalisiertes Programm

Wer einem festen Programm Woche für Woche folgt, legt es unter `plans/` ab und setzt diesen Marker
(Coach zieht ihn bei jedem Wochenplan mit, `scripts/lint.sh` prüft Plan vs. Programm):

`<!-- strength-pointer: program=<id> week=<programmwoche> calendar=<KW> file=plans/<programm>.md -->`

Ohne Marker: Kraft frei nach „Approach“ oben, keine Programm-Prüfung.
