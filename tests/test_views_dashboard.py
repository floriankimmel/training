from datetime import date

from training.repo import ROOT
from training.view import ViewCtx, range_days, run
from training.views import dashboard


def test_range_days():
    assert range_days("7d") == 7 and range_days("1y") == 365 and range_days(None) == 90 and range_days("bogus") == 90


def test_view_without_db():
    out = dashboard.view(ViewCtx(root=ROOT, con=None, today=date(2026, 11, 29)), range="30d")
    assert out["pmc"] == [] and out["series"] == [] and out["fitness"]["ctl"] is None
    assert out["range"]["days"] == 30 and len(out["days"]) == 7
    assert all("compliance" in d for d in out["days"])


def test_real_repo_smoke():
    out = run("dashboard", {"range": "30d"})
    assert out["range"]["days"] == 30
    if (ROOT / "db" / "training.duckdb").exists():   # CI has no DB
        assert len(out["series"]) == 30
        assert not out["pmc"] or len(out["pmc"]) == 30
