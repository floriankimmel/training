import math

import pytest

from training import route, routegen

HOME = (48.0, 16.0)


def _gpx(points, ele=200.0):
    pts = "".join(f'<trkpt lat="{a}" lon="{b}"><ele>{ele}</ele></trkpt>' for a, b in points)
    return f'<gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>{pts}</trkseg></trk></gpx>'


def _square(c, half_m):
    d = half_m / 111_320
    e = d / math.cos(math.radians(c[0]))
    return [(c[0] - d, c[1] - e), (c[0] - d, c[1] + e), (c[0] + d, c[1] + e), (c[0] + d, c[1] - e), (c[0] - d, c[1] - e)]


def test_inside_and_forest_share():
    ring = _square(HOME, 500)
    assert routegen.inside(HOME, ring)
    assert not routegen.inside(routegen.offset(HOME, 0, 800), ring)
    f = routegen.Forest([ring])
    track = [routegen.offset(HOME, 90, d) for d in range(0, 1001, 50)]   # 0..1000 m east, half inside
    assert routegen.forest_share(track, f) == pytest.approx(0.5, abs=0.06)


def test_join_relation_outers():
    a, b, c = (0.0, 0.0), (0.0, 1.0), (1.0, 1.0)
    rings = routegen._join([[a, b], [c, b], [c, a]])   # middle way reversed
    assert rings == [[a, b, c, a]]
    assert routegen._join([[a, b]]) == []              # open = dropped


def test_forest_rings_from_overpass():
    g = lambda pts: [{"lat": x, "lon": y} for x, y in pts]  # noqa: E731
    osm = {"elements": [
        {"type": "way", "geometry": g([(0, 0), (0, 1), (1, 1), (0, 0)])},
        {"type": "way", "geometry": g([(0, 0), (0, 1)])},
        {"type": "relation", "members": [
            {"type": "way", "role": "outer", "geometry": g([(5, 5), (5, 6)])},
            {"type": "way", "role": "outer", "geometry": g([(5, 6), (6, 6), (5, 5)])},
            {"type": "way", "role": "inner", "geometry": g([(5.1, 5.1), (5.2, 5.2), (5.1, 5.1)])}]}]}
    assert len(routegen.forest_rings(osm)) == 2


def test_overlap_out_and_back():
    out = [routegen.offset(HOME, 0, d) for d in range(0, 1001, 20)]
    # back leg repeats, minus ~150 m at the turn (skip window 300 m) → ~0.43
    assert routegen.overlap_share(out + out[::-1]) == pytest.approx(0.43, abs=0.03)
    loop = [routegen.offset(HOME, b, 500) for b in range(0, 360, 5)]
    assert routegen.overlap_share(loop) == 0.0


def test_snap_moves_into_forest():
    ring = _square(routegen.offset(HOME, 90, 1500), 600)
    f = routegen.Forest([ring])
    q = f.snap(routegen.offset(HOME, 90, 700))
    assert q is not None and routegen.inside(q, ring)
    assert f.snap(routegen.offset(HOME, 270, 5000)) is None


def test_generate_prefers_forest_and_fits_time():
    """Fake router: loop = straight lines through the vias; forest lies east."""
    ring = _square(routegen.offset(HOME, 90, 2000), 900)
    f = routegen.Forest([ring])

    def router(pts):
        line = []
        for p, q in zip(pts, pts[1:]):
            line += [(p[0] + (q[0] - p[0]) * k / 20, p[1] + (q[1] - p[1]) * k / 20) for k in range(20)]
        return _gpx(line + [pts[-1]])

    best = routegen.generate(HOME, 3600, 360, router, forest=f, pause_s=0)
    assert abs(best.secs - 3600) / 3600 < 0.15
    assert best.forest > 0.2
    assert 30 <= best.bearing <= 150


def test_auto_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(route, "fetch", lambda url: _gpx([HOME, routegen.offset(HOME, 90, 3000), HOME]))
    monkeypatch.setattr(routegen.time, "sleep", lambda s: None)
    out = tmp_path / "a.gpx"
    rc = route.main(["--auto", "48,16", "--duration", "60", "--prefer", "none", "--pace", "6:00", "-o", str(out)])
    assert rc == 0 and out.is_file()
    assert "forest 0%" in capsys.readouterr().out


def test_fetch_retries_busy_server(monkeypatch):
    calls = iter([RuntimeError("BRouter error: Please, retry later!"), "<gpx/>"])

    def once(url):
        r = next(calls)
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(route, "_fetch_once", once)
    monkeypatch.setattr(route.time, "sleep", lambda s: None)
    assert route.fetch("u") == "<gpx/>"


def test_home_alias(monkeypatch):
    monkeypatch.setattr(route.config, "get", lambda k: "48.1,16.2" if k == "route.home" else "")
    assert route.resolve("home") == (48.1, 16.2)
    monkeypatch.setattr(route.config, "get", lambda k: "")
    with pytest.raises(ValueError):
        route.resolve("home")


def test_overpass_cache_reuses_larger_radius(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(routegen, "fetch_overpass", lambda c, r: calls.append(r) or {"elements": [], "r": r})
    assert routegen.cached_overpass(HOME, 3000, tmp_path)["r"] == 3000
    assert routegen.cached_overpass(HOME, 2000, tmp_path)["r"] == 3000   # bigger cached query covers it
    routegen.cached_overpass(HOME, 4000, tmp_path)
    assert calls == [3000, 4000]
