"""GPX route from waypoints via BRouter (routes along real paths, OSM data).

    training route <lat,lon|home> <lat,lon> [...] [--loop] [--profile P] [--name N] [-o FILE] [--server URL]
    training route --auto [start] --duration 60 --gain 150 --prefer forest   (loop from goals, see routegen.py)

Waypoints are `lat,lon` (Google/Apple Maps copy order). Default output:
<athlete>/routes/<name>.gpx — import that file into Komoot, WorkOutDoors, Footpath …
Server: `route.brouter_url` in athlete/config.toml (default public brouter.de).
`home` = `route.home` in athlete/config.toml.
"""
from __future__ import annotations

import argparse
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

from . import config, course
from .repo import ROOT

DEFAULT_PROFILE = "hiking-mountain"   # foot routing on brouter.de; "shortest" = pure distance


def parse_waypoint(s: str) -> tuple[float, float]:
    """`lat,lon` → (lat, lon), range-checked."""
    m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*", s)
    if not m:
        raise ValueError(f"waypoint '{s}' is not lat,lon")
    lat, lon = float(m[1]), float(m[2])
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError(f"waypoint '{s}' out of range")
    return lat, lon


def brouter_url(server: str, points: list[tuple[float, float]], profile: str, name: str) -> str:
    """BRouter wants lon,lat pairs joined by `|`."""
    q = {
        "lonlats": "|".join(f"{lon:.6f},{lat:.6f}" for lat, lon in points),
        "profile": profile,
        "alternativeidx": "0",
        "format": "gpx",
        "trackname": name,
    }
    return server.rstrip("/") + "?" + urllib.parse.urlencode(q, safe=",|")


def fetch(url: str, retries: int = 3, wait_s: float = 5.0) -> str:
    """GPX from BRouter; the public server answers "Please, retry later!" when busy → back off and retry."""
    for i in range(retries + 1):
        try:
            return _fetch_once(url)
        except RuntimeError as e:
            if "retry later" not in str(e).lower() or i == retries:
                raise
            time.sleep(wait_s * (i + 1))
    raise AssertionError("unreachable")


def _fetch_once(url: str) -> str:
    try:
        with urllib.request.urlopen(url, timeout=60) as r:  # noqa: S310 — server from config/flag
            body = r.read().decode("utf-8")
    except urllib.error.HTTPError as e:   # BRouter puts the reason (bad profile, no route) in the body
        body = e.read().decode("utf-8", "replace").strip() or f"HTTP {e.code} (unknown profile or no route?)"
    if "<gpx" not in body:
        raise RuntimeError(f"BRouter error: {body.strip()[:200]}")
    return body


def resolve(s: str) -> tuple[float, float]:
    """`home` → config route.home, else `lat,lon`."""
    if s == "home":
        home = config.get("route.home")
        if not home:
            raise ValueError("route.home not set in athlete/config.toml")
        return parse_waypoint(home)
    return parse_waypoint(s)


def easy_pace_s(zone: str = "Z1") -> float | None:
    """Latest 28-day Pace in Zone (flat runs) in s/km, None without data."""
    import duckdb

    from . import pace
    from .repo import DB
    if not Path(DB).is_file():
        return None
    con = duckdb.connect(str(DB), read_only=True)
    try:
        pts = pace.pace_in_zone(con, zone, bucket="block28", asof=date.today(),
                                since=date.today() - timedelta(days=84))
    finally:
        con.close()
    return pts[-1].pace * 60 if pts else None


def _save(gpx: str, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(gpx, encoding="utf-8")
    return out


def auto(a: argparse.Namespace, server: str) -> int:
    from . import routegen
    try:
        start = resolve(a.waypoints[0] if a.waypoints else "home")
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    pace_s = course.parse_pace(a.pace) if a.pace else easy_pace_s(a.zone)
    if not pace_s:
        print(f"no {a.zone} pace in the DB (last 84 days): pass --pace M:SS", file=sys.stderr)
        return 2
    log = lambda m: print(m, file=sys.stderr)  # noqa: E731
    target_s = a.duration * 60
    forest = None
    if a.prefer == "forest":
        radius = int(routegen.radius_for(target_s / pace_s) * 1.6)
        log(f"forest polygons within {radius / 1000:.1f} km (Overpass)")
        try:
            forest = routegen.Forest(routegen.forest_rings(routegen.cached_overpass(start, radius)))
        except OSError as e:
            print(f"Overpass failed: {e}", file=sys.stderr)
            return 1
        log(f"  {len(forest.rings)} forest areas")
    log(f"target {a.duration} min at {course.fmt_pace(pace_s)} flat ({a.zone if not a.pace else 'given'})"
        + (f", +{a.gain} Hm" if a.gain is not None else ""))

    def router(pts):
        return fetch(brouter_url(server, pts, a.profile, a.name))
    try:
        best = routegen.generate(start, target_s, pace_s, router, target_gain=a.gain, forest=forest, log=log)
    except RuntimeError as e:
        print(e, file=sys.stderr)
        return 1
    out = _save(best.gpx, a.out or ROOT / "routes" / f"{a.name}.gpx")
    m, s = divmod(round(best.secs), 60)
    print(f"{out}\n{best.km:.2f} km · +{best.gain:.0f} Hm · ~{m // 60}:{m % 60:02d}:{s:02d} at "
          f"{course.fmt_pace(pace_s)} flat · forest {best.forest:.0%} · overlap {best.overlap:.0%}")
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="training route", description="GPX route from waypoints via BRouter")
    ap.add_argument("waypoints", nargs="*", help="lat,lon or `home` (2+; with --auto: optional start)")
    ap.add_argument("--loop", action="store_true", help="return to the first waypoint")
    ap.add_argument("--auto", action="store_true", help="generate a loop from goals (--duration, --gain, --prefer)")
    ap.add_argument("--duration", type=int, default=60, help="--auto: target minutes (default 60)")
    ap.add_argument("--gain", type=int, help="--auto: target climb in m")
    ap.add_argument("--prefer", choices=["forest", "none"], default="forest", help="--auto: terrain (default forest)")
    ap.add_argument("--pace", help="--auto: flat pace M:SS (default: latest Pace in Zone from the DB)")
    ap.add_argument("--zone", default="Z1", help="--auto: zone for the DB pace (default Z1)")
    ap.add_argument("--profile", default=DEFAULT_PROFILE, help=f"BRouter profile (default {DEFAULT_PROFILE})")
    ap.add_argument("--name", default=f"route-{date.today():%Y-%m-%d}", help="track name + file stem")
    ap.add_argument("-o", "--out", type=Path, help="output file (default <athlete>/routes/<name>.gpx)")
    ap.add_argument("--server", help="BRouter endpoint (default config route.brouter_url)")
    a = ap.parse_args(argv)
    server = a.server or config.get("route.brouter_url")
    if a.auto:
        return auto(a, server)

    try:
        points = [resolve(w) for w in a.waypoints]
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    if a.loop and points:
        points.append(points[0])
    if len(points) < 2:
        print("need at least 2 waypoints", file=sys.stderr)
        return 2

    try:
        gpx = fetch(brouter_url(server, points, a.profile, a.name))
    except (OSError, RuntimeError) as e:
        print(e, file=sys.stderr)
        return 1

    out = _save(gpx, a.out or ROOT / "routes" / f"{a.name}.gpx")
    prof = course.from_gpx(gpx)
    gain, loss = prof.gain_loss()
    print(f"{out}\n{prof.km:.2f} km · +{gain:.0f} / -{loss:.0f} Hm · profile {a.profile}")
    return 0
