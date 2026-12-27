import pytest

from training import intensity, plan


def einheit(spec: str, title="Lauf", kind="run", extra="") -> plan.Einheit:
    return plan.Einheit(kind, title, "45min", 45, f"- `@workout {kind} {spec}`\n{extra}", None, [])


@pytest.mark.parametrize("spec,kind,hard", [
    ("time:45min@hr:125-142", "run", False),
    ("time:15min@hr:125-142 8x(work=time:90s@hr:135-150;rec=time:2min@hr:119-142)", "run", False),   # aerobic hills
    ("time:15min@hr:125-142 3x(work=time:6min@hr:153-160;rec=time:2min@hr:119-142)", "run", True),
    ("time:35min@hr:125-142 6x(work=time:20s@hr:150-170;rec=time:60s@hr:119-142)", "run", False),    # strides
    ("time:20min@hr:145-152", "bike", True),                                                         # Z3 on the bike only
    ("time:20min@hr:145-152", "run", False),
    ("time:20min", "run", False),
    ("nonsense", "run", False),
])
def test_reaches_z3(spec, kind, hard):
    assert intensity.reaches(einheit(spec, kind=kind), "Z3") is hard


def test_minutes_and_vert():
    e = einheit("warmup=time:15min@hr:119-129 3x(work=time:6min@hr:153-160;rec=time:2min@hr:119-142)", extra="- **Vert:** ~140 hm")
    assert intensity.minutes_from(e, "Z3") == 18 and intensity.vert(e) == 140
    assert intensity.vert(einheit("time:45min@hr:125-142")) == 0
