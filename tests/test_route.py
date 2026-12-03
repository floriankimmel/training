from pathlib import Path

import pytest

from training import route

GPX = """<?xml version="1.0"?><gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>
<trkpt lat="47.0000" lon="11.0000"><ele>600</ele></trkpt>
<trkpt lat="47.0050" lon="11.0000"><ele>650</ele></trkpt>
<trkpt lat="47.0100" lon="11.0000"><ele>620</ele></trkpt>
</trkseg></trk></gpx>"""


def test_parse_waypoint():
    assert route.parse_waypoint(" 47.26, 11.39 ") == (47.26, 11.39)
    with pytest.raises(ValueError):
        route.parse_waypoint("11.39")
    with pytest.raises(ValueError):
        route.parse_waypoint("147,11")


def test_url_uses_lon_lat_order():
    url = route.brouter_url("https://brouter.de/brouter/", [(47.1, 11.2), (47.3, 11.4)], "trekking", "x")
    assert url.startswith("https://brouter.de/brouter?")
    assert "lonlats=11.200000,47.100000|11.400000,47.300000" in url
    assert "profile=trekking" in url and "format=gpx" in url


def test_main_writes_gpx_and_loops(tmp_path: Path, monkeypatch, capsys):
    seen = {}
    monkeypatch.setattr(route, "fetch", lambda url: seen.setdefault("url", url) and GPX)
    out = tmp_path / "r.gpx"
    assert route.main(["47,11", "47.01,11", "--loop", "-o", str(out), "--server", "http://x/brouter"]) == 0
    assert out.read_text() == GPX
    assert "11.000000,47.000000|11.000000,47.010000|11.000000,47.000000" in seen["url"]
    assert "km" in capsys.readouterr().out


def test_main_rejects_single_point():
    assert route.main(["47,11"]) == 2


def test_fetch_error_text(monkeypatch):
    class R:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b"operation killed by thread-priority-watchdog"
    monkeypatch.setattr(route.urllib.request, "urlopen", lambda *a, **k: R())
    with pytest.raises(RuntimeError, match="BRouter error"):
        route.fetch("http://x")
