from datetime import date

from training import gatepath

PLAN = """# Build Plan
| Week | Mo | Phase | Long Run | Weekly Vert (hm) | LR Vert | Fokus |
|---|---|---|---|---|---|---|
| W47 | 11-16 | Build | 70min | ~150–200 | 50 | x |
| W48 | 11-23 | Build | 80min | ~250 | 50 | x |
| W49 | 11-30 | Gate | 100min | ~300 | 50 | x |

## Gates

- **Ende (So 2026-12-06)**:
  - LR ≥ 100 min → bleibt.
- **Vorentscheidung 2026-11-28**: **≥ 80 min**
- Ohne Datum: ≥ 50 min

## Actual Log

| Week | LR plan | LR ist | Vert plan | Vert ist | Z3 | Notes |
|---|---|---|---|---|---|---|
| W47 | 70min | 75 | ~150 | 65 | – | |
| W48 | 80min | | ~250 | | | |
"""


def test_parse_gates():
    assert gatepath.parse_gates(PLAN) == [gatepath.Gate(date(2026, 11, 28), 80), gatepath.Gate(date(2026, 12, 6), 100)]
    assert gatepath.parse_gates("# no gates") == []


def test_lines(seed_db, tmp_path):
    (tmp_path / "plans").mkdir()
    (tmp_path / "plans" / "build-plan-x-2026.md").write_text(PLAN, encoding="utf-8")
    seed_db.add_run(1, "2026-11-22 08:00", 75 * 60, 130, 3.0, ascent=65)
    seed_db.add_run(2, "2026-11-23 08:00", 25 * 60, 130, 3.0, ascent=20)
    got = gatepath.lines(seed_db.con, date(2026, 11, 24), tmp_path)
    assert got[0] == "  letzter LR: 75 min am 2026-11-22 (vor 2 T)"
    assert got[1].endswith("fehlen 5 min") and got[2].endswith("fehlen 25 min")
    assert [x.split() for x in got[4:]] == [["W47", "70", "75", "150", "65"], ["W48", "80", "–", "250", "20", "<-", "läuft"],
                                            ["W49", "100", "300"]]
    assert gatepath.lines(seed_db.con, date(2027, 1, 1), tmp_path) == []
