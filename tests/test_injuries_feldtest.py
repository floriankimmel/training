from datetime import date, timedelta

from training import feldtest, injuries, readiness

INJ = """# Injury log

## 2026 — Toe fracture #2
- **Onset**: **2026-09-30 (W40, Mi)** — broken.
- **Status**: **resolved** (as of 2026-11-22; war active seit 2026-10-18).

## 2026 — Toe fracture
- **Onset**: ~2026-07-31 (W31)
- **Status**: healed. No monitoring.

## 2026 — Knee
- **Onset**: 2026-12-01
- **Status**: active

## Recurring Patterns / Notes
- text
"""


def test_injuries_parse_and_overlap():
    eps = injuries.parse(INJ)
    assert [(i.onset, i.end) for i in eps] == [
        (date(2026, 9, 30), date(2026, 11, 22)),
        (date(2026, 7, 31), date(2026, 7, 31) + timedelta(days=injuries.FALLBACK_DAYS)),
        (date(2026, 12, 1), None),
    ]
    assert [i.title for i in injuries.explaining(eps, date(2026, 10, 5), date(2026, 10, 11))] == ["2026 — Toe fracture #2"]
    assert injuries.explaining(eps, date(2026, 11, 23), date(2026, 11, 29)) == []
    assert injuries.explaining(eps, date(2027, 1, 4), date(2027, 1, 10))[0].title == "2026 — Knee"


def test_hrv_high_is_note_not_flag():
    r = readiness.Readiness("2026-11-27", "GREEN", False, False, False, 70, 44, 2.1, 60, 60, 383, 403)
    assert r.reasons == [] and r.notes[0].startswith("HRV 3d z=+2.1")
    assert readiness.Readiness("d", "GREEN", False, False, False, 50, 44, 1.9, 60, 60, 0, 0).notes == []


ZONES = """# Zones
## Zones — Laufen
| Zone | Name | Bereich (bpm) |
|------|------|---------------|
| Z1 | Ext | 125–142 |
| Z2 | Int | 143–152 |
| Z3 | Schwelle | 153–160 |
| Z5 | HFMax | 180+ |

## Nächster Feldtest (geplant: W50, 07.–13.12.2026)
text
"""

W50 = """# Week 50, 2026 — test

## Monday, 2026-12-07

### Ruhetag 🛌

## Tuesday, 2026-12-08

### Feldtest 30min — 60min 🏃

- test
"""


def test_feldtest_gate(tmp_path, seed_db):
    (tmp_path / "zones.md").write_text(ZONES)
    (tmp_path / "trainings").mkdir()
    con = seed_db.con
    for i in range(35):
        con.execute("INSERT INTO daily_metrics VALUES (?, 420, ?, 55)",
                    [date(2026, 11, 1) + timedelta(days=i), 50 + (i % 2) * 4])
    assert feldtest.planned_week(ZONES) == (2026, 50)
    assert feldtest.gate(con, date(2026, 11, 1), tmp_path) is None  # outside window

    g = feldtest.gate(con, date(2026, 12, 3), tmp_path)
    assert [c.ok for c in g.checks] == [True, None, None]  # W49 not over, no plan

    seed_db.add_run(1, "2026-12-02T07:00:00", 400, 156, 3.5)  # 400 s in Z3 during W49
    (tmp_path / "trainings" / "week-50-2026.md").write_text(W50)
    g = feldtest.gate(con, date(2026, 12, 5), tmp_path)
    assert [c.ok for c in g.checks] == [True, True, True] and g.met == 3
    assert g.describe().startswith("Feldtest-Gate W50: 3/3 erfüllt")


COLD = """# Injury log

## 2026 — Cold
- **Onset**: 2026-11-29
- **Status**: **resolved** (as of 2026-12-01).
"""


def test_feldtest_z3_skips_injury_weeks(tmp_path, seed_db):
    (tmp_path / "zones.md").write_text(ZONES)
    (tmp_path / "injuries.md").write_text(COLD)  # overlaps W48 (So) and W49 (Mo, Di)
    seed_db.add_run(1, "2026-11-18T07:00:00", 400, 156, 3.5)  # 400 s in Z3 during W47
    z3 = feldtest.gate(seed_db.con, date(2026, 12, 6), tmp_path).checks[1]
    assert z3.ok is True and z3.name == "Z3-Reiz W47"
    assert z3.detail.endswith("W49/W48 Verletzung/Krankheit übersprungen")

    (tmp_path / "injuries.md").write_text(COLD.replace("2026-11-29", "2026-11-01"))  # W45-W49: all in reach
    z3 = feldtest.gate(seed_db.con, date(2026, 12, 6), tmp_path).checks[1]
    assert z3.ok is False and z3.name == "Z3-Reiz W49" and "übersprungen" not in z3.detail


def test_feldtest_comeback_runs_after_recent_episode(tmp_path, seed_db):
    (tmp_path / "zones.md").write_text(ZONES)          # test week W50 starts Mo 2026-12-07
    (tmp_path / "injuries.md").write_text(COLD)        # 29.11.-01.12., inside the 14 days before W50
    seed_db.add_run(1, "2026-11-28T07:00:00", 60, 130, 3.0)   # before onset: does not count
    seed_db.add_run(2, "2026-12-02T07:00:00", 60, 130, 3.0)
    seed_db.add_run(3, "2026-12-04T07:00:00", 60, 130, 3.0)
    con = seed_db.con
    c = feldtest.gate(con, date(2026, 12, 5), tmp_path).checks[3]
    assert (c.name, c.ok) == ("Comeback-Läufe", None) and c.detail.startswith("2/3 Läufe seit 2026-11-29")
    assert feldtest.gate(con, date(2026, 12, 6), tmp_path).checks[3].ok is None    # So: a run is still possible
    assert feldtest.gate(con, date(2026, 12, 7), tmp_path).checks[3].ok is False   # test week started

    seed_db.add_run(4, "2026-12-06T07:00:00", 60, 130, 3.0)
    g = feldtest.gate(con, date(2026, 12, 6), tmp_path)
    assert g.checks[3].ok is True and g.describe().startswith("Feldtest-Gate W50: ") and len(g.checks) == 4
    seed_db.add_run(5, "2026-12-08T07:00:00", 60, 130, 3.0)   # the test itself is not a comeback run
    assert feldtest.gate(con, date(2026, 12, 8), tmp_path).checks[3].detail.startswith("3/3")

    (tmp_path / "injuries.md").write_text(COLD.replace("2026-11-29", "2026-11-01").replace("2026-12-01", "2026-11-05"))
    assert len(feldtest.gate(con, date(2026, 12, 6), tmp_path).checks) == 3   # episode too old: no check
