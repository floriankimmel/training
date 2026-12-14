from pathlib import Path

from training import fitimport


def test_select_by_day_and_all(tmp_path: Path):
    for n in ["2026-12-12-220749-Kraft.fit", "2026-12-11-220257-Core.fit", "notes.txt"]:
        (tmp_path / n).write_bytes(b"x")
    assert [f.name for f in fitimport.select([tmp_path], "2026-12-12")] == ["2026-12-12-220749-Kraft.fit"]
    assert len(fitimport.select([tmp_path, tmp_path / "missing"], None)) == 2


def test_materialize_downloads_then_waits(tmp_path: Path, monkeypatch):
    a, b = tmp_path / "a.fit", tmp_path / "b.fit"
    state = {a: True, b: False}
    calls = []
    monkeypatch.setattr(fitimport, "is_dataless", lambda f: state[f])
    monkeypatch.setattr(fitimport.subprocess, "run", lambda cmd, **_: calls.append(cmd) or state.update({a: False}))
    monkeypatch.setattr(fitimport.time, "sleep", lambda s: None)
    assert fitimport.materialize([a, b], wait_s=10) == []
    assert calls == [["brctl", "download", str(a)]]


def test_materialize_reports_stuck(tmp_path: Path, monkeypatch):
    a = tmp_path / "a.fit"
    monkeypatch.setattr(fitimport, "is_dataless", lambda f: True)
    monkeypatch.setattr(fitimport.subprocess, "run", lambda *a, **k: None)
    monkeypatch.setattr(fitimport.time, "sleep", lambda s: None)
    assert fitimport.materialize([a], wait_s=0) == [a]


def test_no_files_for_day(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setattr(fitimport.config, "fit_dir", lambda: tmp_path)
    monkeypatch.setattr(fitimport.config, "get", lambda k: False)
    assert fitimport.main(["--date", "2026-01-01"]) == 0
    assert "no .fit for 2026-01-01" in capsys.readouterr().out
