"""`python -m training view --serve`: JSON-line worker for the dashboard (training/view.py serve)."""
import io
import json

from training import view


def _serve(lines: list[str]) -> list[dict]:
    out = io.StringIO()
    view.serve(io.StringIO("".join(line + "\n" for line in lines)), out)
    return [json.loads(x) for x in out.getvalue().splitlines()]


def test_serve_answers_in_order_and_survives_errors():
    res = _serve([json.dumps({"name": "shell"}), "", json.dumps({"name": "nope"}),
                  json.dumps({"name": "../x"}), "not json", json.dumps({"name": "shell"})])
    assert [r["ok"] for r in res] == [True, False, False, False, True]
    assert "lastActivity" in res[0]["data"] and res[0]["data"] == res[4]["data"]


def test_serve_caches_until_data_changes(monkeypatch):
    calls = []
    monkeypatch.setattr(view, "run", lambda name, params: calls.append((name, params)) or {"n": len(calls)})
    stamp = iter([1, 1, 2])
    monkeypatch.setattr(view, "data_stamp", lambda: next(stamp))
    req = json.dumps({"name": "shell", "params": {"range": "30d"}})
    res = _serve([req, req, req])
    assert [r["data"]["n"] for r in res] == [1, 1, 2]
    assert calls[0] == ("shell", {"range": "30d"})


def test_serve_requests_restart_on_code_change(monkeypatch):
    stamp = iter([1, 1, 2])   # start, 1st request (same code), 2nd request (code edited)
    monkeypatch.setattr(view, "code_stamp", lambda: next(stamp))
    res = _serve([json.dumps({"name": "shell"}), json.dumps({"name": "shell"}), json.dumps({"name": "shell"})])
    assert res[0]["ok"] and res[1:] == [{"restart": True}]


def test_serve_keeps_stray_prints_off_the_protocol(monkeypatch, capsys):
    def noisy(name, params):
        print("debug noise")
        return {"ok": 1}
    monkeypatch.setattr(view, "run", noisy)
    out = io.StringIO()
    view.serve(io.StringIO(json.dumps({"name": "shell"}) + "\n"), out)
    assert json.loads(out.getvalue()) == {"ok": True, "data": {"ok": 1}}
    assert "debug noise" in capsys.readouterr().err
