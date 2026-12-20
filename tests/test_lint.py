import re
from pathlib import Path

from training import lint, plan

FIX = Path(__file__).parent / "fixtures"
WEEK = plan.parse_week((FIX / "week-canonical.md").read_text(), 2026, 48)

CAL = """| Dates | Event | Running | Bike | Strength | Notes |
|---|---|---|---|---|---|
| 2026-11-24..2026-11-27 | Göteborg | limited | no | not possible | return flight 27th |
"""


def test_travel_range_drops_flyout_and_return_day():
    assert lint.travel_ranges(CAL) == [("2026-11-25", "2026-11-26")]


def test_kraft_on_travel_day_flagged_and_override_respected():
    assert lint.check_kraft_travel([WEEK], CAL) == ["week-48-2026.md: Kraft on 2026-11-25 (travel 2026-11-25..2026-11-26)"]
    text = (FIX / "week-canonical.md").read_text().replace(
        "### Abends: Kraft Tag 1", "<!-- lint-allow: kraft-travel — test -->\n\n### Abends: Kraft Tag 1")
    assert lint.check_kraft_travel([plan.parse_week(text, 2026, 48)], CAL) == []


SP = "<!-- strength-pointer: program=first-class week=6 calendar=48 -->"
PROG = "# First Class\n\n## Woche 5 und 6\n\nS.109 S.128 S.131\n\n# Master Class\n\n## Woche 1\n\nS.300\n"


def test_strength_pointer_ok_ignores_focus_bullet():
    # "W47" sits in the Fokus bullet, not the 💪 bullet -> no week mismatch
    assert lint.check_strength_pointer(WEEK, SP, PROG) == []


def test_strength_pointer_flags_stale_marker_and_unknown_page():
    prog = PROG.replace("S.128 ", "")
    out = lint.check_strength_pointer(WEEK, SP.replace("calendar=48", "calendar=47"), prog)
    assert any("pointer is for calendar W47" in o for o in out)
    assert any("page refs not in First Class Woche 6 table: S.128" in o for o in out)


SPEC_WEEK = plan.parse_week("""# W48

## Monday, 2026-11-23

### Tempo Z3 — 45min 🏃

- Z3
- `@workout run 1x(time:45min)`

### Kraft Tag 1 — Drücken — 30min 🏋️

- S.109
- @workout run time:1min

## Tuesday, 2026-11-24

### Lauf Z1 — 50min 🏃

- Z1
- @workout run time:30min@hr:125-150

### ~~Rad — 40min~~ 🚴

- abgesagt
""", 2026, 48)


def test_workout_specs():
    out = lint.check_workout_specs(SPEC_WEEK)
    assert out[0] == "2026-11-23: strength \"Kraft Tag 1 — Drücken\" must not have @workout"
    assert "2026-11-24: run @workout spec ~30min vs plan 50min" in out
    assert any("exceeds Z1 ceiling" in o for o in out)
    assert not any("Tempo" in o or "Rad" in o for o in out)   # spec fine · cancelled Einheit skipped
    assert any('has no "@workout run ..." line' in o for o in lint.check_workout_specs(WEEK))


def test_workout_hr_z1_needs_alert():
    from training.lint import check_workout_hr
    assert check_workout_hr("🏃 Lauf Z1 — 45min", "@workout run time:45min", "run")


def test_workout_hr_over_ceiling():
    from training.lint import check_workout_hr
    hits = check_workout_hr("🏃 Lauf Z1 — 45min", "@workout run time:45min@hr:125-145", "run")
    assert any("exceeds Z1 ceiling" in h for h in hits)


def test_workout_hr_short_sprints_allowed():
    from training.lint import check_workout_hr
    spec = "@workout run time:30min@hr:125-138 6x(time:20s@hr:150-170 time:90s@hr:119-138)"
    assert check_workout_hr("⚡ Lauf Z1 + Bergsprints — 45min", spec, "run") == []


def test_workout_hr_no_zone_in_title_skipped():
    from training.lint import check_workout_hr
    assert check_workout_hr("🚴 Rad-Pendeln — 40min", "@workout bike time:40min", "bike") == []


TEMPLATES = Path(__file__).resolve().parents[1] / ".claude/skills/coach/strength-templates.md"


def _week_from_templates() -> plan.Week:
    """Every ```markdown block of the templates as one Einheit of one day."""
    blocks = re.findall(r"```markdown\n(.*?)```", TEMPLATES.read_text(), re.S)
    return plan.parse_week("# W51\n\n## Sunday, 2026-12-20\n\n" + "\n".join(blocks), 2026, 51)


def test_strength_templates_pass_their_own_check():
    week = _week_from_templates()
    assert sum(e.kind == "strength" for d in week.days for e in d.einheiten) == 5
    assert lint.check_strength_format(week) == []


def test_strength_format_flags_joined_pairs_and_missing_satzform():
    week = plan.parse_week("""# W51

## Sunday, 2026-12-20

### Kraft Tag 4 — Core — 25min 🏋️

- 💪 **Kraft Tag 4 — Core** (First Class, **Woche 9**, Wechselblock — **Supersätze**):
  1. Hängendes Beinheben (S.219) + Beintwist (S.217) · 2. V-Up (S.215) + Russischer Twist (S.209).
  3a. Klappmesser (S.210)

### Kraft Tag 3 — Ziehen — 20min 🏋️

- 💪 **Kraft Tag 3 — Ziehen** (First Class, **Woche 9**):
  1. Türziehen (S.141)
""", 2026, 51)
    out = lint.check_strength_format(week)
    assert any("Kraft Tag 4: one exercise per line" in o for o in out)
    assert any("Kraft Tag 3: Satzform missing" in o for o in out)
    assert len(out) == 2
