from datetime import date

import pytest

from training import plan, rules

TODAY = date(2026, 12, 27)


def week(*days: str, no: int = 52) -> plan.Week:
    """days = "Mon Title — 30min 🏃 | Title 2 …" """
    mon = plan.week_monday(2026, no)
    md = f"# W{no}\n"
    for spec in days:
        wd, _, rest = spec.partition(" ")
        n = [w[:3] for w in plan.WEEKDAYS].index(wd)
        md += f"\n## {plan.WEEKDAYS[n]}, {date.fromordinal(mon.toordinal() + n)}\n"
        for head in rest.split(" | "):
            md += f"\n### {head}\n\n- **Intensity:** x\n"
    return plan.parse_week(md, 2026, no)


def ids(*weeks: plan.Week, cfg=None) -> list[str]:
    return [h.rule for h in rules.check_plan(list(weeks), cfg or rules.load())]


def test_defaults_are_valid_and_clean_week_passes():
    w = week("Tue Schwelle Z3 — 45min ⚡", "Thu Hügel — 45min 🏃", "Fri Kraft Tag 1 — 30min 🏋️",
             "Sun Langer Lauf Z1 — 80min 🏃 | Kraft Tag 2 — 15min 🏋️")
    assert ids(w) == []


@pytest.mark.parametrize("days,rule", [
    (("Tue Schwelle Z3 — 45min ⚡", "Wed Hügel — 45min 🏃"), "hard-spacing"),
    (("Sat Schwelle Z3 — 45min ⚡", "Sun Langer Lauf Z1 — 80min 🏃"), "quality-near-long"),
    (("Sat Kraft Tag 2 — 15min 🏋️", "Sun Langer Lauf Z1 — 80min 🏃"), "legs-before-key"),
    (("Mon Recovery Run Z1 — 25min 🏃", "Tue Feldtest — 45min ⚡"), "rest-before-feldtest"),
    (("Wed Easy Z1 — 25min 🏃 | Rad — 30min 🚴",), "one-cardio-per-day"),
])
def test_violation_reported_once(days, rule):
    assert ids(week(*days)) == [rule]


def test_sunday_to_monday_crosses_the_week_and_old_weeks_stay_quiet():
    old = week("Fri Schwelle Z3 — 45min ⚡", "Sat Hügel — 45min 🏃", no=51)
    assert ids(old, week("Mon Easy Z1 — 25min 🏃")) == []
    assert ids(week("Sun Langer Lauf Z1 — 80min 🏃", no=51), week("Mon Schwelle — 45min ⚡")) == ["quality-near-long"]


def test_cancelled_einheit_and_marker_are_ignored():
    assert ids(week("Tue Schwelle Z3 — 45min ⚡", "Wed ~~Hügel — 45min~~ 🏃")) == []
    w = week("Tue Schwelle Z3 — 45min ⚡", "Wed Hügel — 45min 🏃")
    w.days[1].body += "\n<!-- lint-allow: hard-spacing — Urlaub -->"
    assert ids(w) == []


def test_athlete_file_overrides_adds_and_disables(tmp_path):
    (tmp_path / "rules.toml").write_text("""
[rule.hard-spacing]
level = "off"
[rule.short]
level = "warn"
type = "einheit"
of = "cardio"
minutes = [30, 60]
msg = "Dauer"
""")
    cfg = rules.load(tmp_path)
    hits = rules.check_plan([week("Tue Schwelle Z3 — 45min ⚡", "Wed Hügel — 20min 🏃")], cfg)
    assert [(h.rule, h.level) for h in hits] == [("short", "warn")]
    assert rules.line(hits[0], cfg).endswith("20 min, erlaubt 30–60 — Dauer")


@pytest.mark.parametrize("body", [
    'level = "warn"\ntype = "gap"\na = "legs"\nb = "typo"\noffsets = [1]',
    'level = "warn"\ntype = "count"\nof = "legs"\nmaxx = 2',
    'level = "maybe"\ntype = "count"\nof = "legs"\nmax = 2',
    'level = "warn"\ntype = "einheit"\nof = "legs"\nbody = "("',
    "not toml",
])
def test_broken_rule_fails_loudly(tmp_path, body):
    (tmp_path / "rules.toml").write_text("[rule.x]\n" + body)
    with pytest.raises(rules.RuleError):
        rules.load(tmp_path)


def test_text_rules(tmp_path):
    (tmp_path / "STATUS.md").write_text("# S\n**Last updated: 2026-11-01** " + "x" * 120 + "\nStrava\n" + "a\n" * 80)
    hits = {h.rule: h.text for h in rules.check_text(rules.load(), tmp_path, TODAY)}
    assert set(hits) == {"data-sources", "status-length", "status-updated-short", "docs-fresh"}
    assert hits["data-sources"] == 'STATUS.md: Zeile 3: "Strava"'
    assert hits["docs-fresh"] == "STATUS.md: 56 Tage alt, max. 30"


def test_slots_rank_days_without_new_findings_first():
    w = week("Tue ~~Schwelle Z3 — 45min~~ ⚡", "Wed Recovery Run — 25min 🏃", "Thu Kraft Tag 1 — 30min 🏋️",
             "Fri Ruhetag — - 🛌", "Sun Langer Lauf Z1 — 80min 🏃")
    got = rules.slots([w], rules.load(), "2026-12-22", "schwelle", date(2026, 12, 23))
    # Fri: strength on Thu before (warn) · Wed: second run (warn) · Sat/Sun: next to the long run (error)
    assert [(d[-2:], [h.rule for h in hits]) for d, hits in got] == [
        ("23", ["one-cardio-per-day"]), ("24", ["strength-on-quality"]), ("25", ["strength-before-quality"]),
        ("26", ["quality-near-long"]), ("27", ["quality-near-long", "one-cardio-per-day"])]
    with pytest.raises(rules.RuleError):
        rules.slots([w], rules.load(), "2026-12-22", "Rad", TODAY)


def test_quality_is_found_by_hr_target_when_the_title_is_unknown():
    w = week("Tue Schwelle Z3 — 45min ⚡", "Wed Spaßrunde — 45min 🏃")
    assert ids(w) == []
    w.days[1].einheiten[0].body += "\n- `@workout run time:15min@hr:125-142 5x(work=time:3min@hr:161-174;rec=time:3min@hr:119-142)`"
    assert ids(w) == ["hard-spacing"]


@pytest.mark.parametrize("title", ["Fahrtspiel", "VO2max 5×3", "Bergläufe 6×", "Wettkampf 10 km"])
def test_quality_titles(title):
    assert ids(week("Tue Schwelle Z3 — 45min ⚡", f"Wed {title} — 45min 🏃")) == ["hard-spacing"]


def test_text_rule_glob(tmp_path):
    (tmp_path / "a/b").mkdir(parents=True)
    (tmp_path / "a/b/x.md").write_text("ok\nbad")
    (tmp_path / "a/y.md").write_text("ok")
    cfg = {"rule": {"g": {"level": "error", "type": "text", "files": ["a/**/*.md"], "must_not": "bad"}}}
    assert [h.text for h in rules.check_text(cfg, tmp_path, TODAY)] == ['a/b/x.md: Zeile 2: "bad"']


@pytest.mark.parametrize("text,bad", [
    ("r.hr BETWEEN 140 AND 150", True), ("WHEN hr<131", True), ("hr:125-138", True), ("Z2 (≤152)", True), ("avg_hr > 165", True),
    ("HF 140–150", True), ("161-174 bpm", True), ("week-49-2026, 2026-12-27, S.108, 120 g KH", False), ("hr > 90", False),
])
def test_zone_values_in_skills_are_found(text, bad):
    import re
    assert bool(re.search(rules.load()["rule"]["zones-not-in-skills"]["must_not"], text)) is bad
