from datetime import date

from training.view import ViewCtx, parse_params, run
from training.repo import ROOT
from training.views import today


def test_decide_maps_readiness_and_plan():
    assert today.decide("GREEN", ["run"], False) == "TRAINIEREN"
    assert today.decide("AMBER", ["run"], False) == "ANPASSEN"
    assert today.decide("RED", ["run"], False) == "ERHOLEN"
    assert today.decide(None, ["run"], False) == "TRAINIEREN"
    assert today.decide("RED", ["rest"], False) == "RUHETAG"
    assert today.decide("GREEN", [], False) == "RUHETAG"
    assert today.decide("RED", ["run"], True) == "ERLEDIGT"


def test_watch_items_joins_continuation_lines():
    md = "# S\n\n## Open Watch-Items\n\n- **A**: one\n  two\n- **B**: three\n\n## Next\n- not me\n"
    assert today.watch_items(md) == ["**A**: one two", "**B**: three"]


def test_last_updated():
    assert today.last_updated("**Last updated: 2026-11-26 (x)**") == "2026-11-26"
    assert today.last_updated("**Last updated**: 2026-11-29") == "2026-11-29"
    assert today.last_updated("nothing") is None


def test_view_without_db():
    out = today.view(ViewCtx(root=ROOT, con=None, today=date(2026, 11, 29)))
    assert out["call"] in today.CALL_TEXT
    assert len(out["days"]) == 7
    assert out["readiness"] is None and out["load"] is None


def test_parse_params():
    assert parse_params(["--year", "2026", "--json", "--week", "48"]) == {"year": "2026", "week": "48"}


def test_real_repo_smoke():
    out = run("today", {})
    assert {"call", "days", "waiting", "watch"} <= out.keys()
