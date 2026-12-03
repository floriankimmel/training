"""Generate a loop from a goal: start, duration, climb, terrain preference (forest).

Pipeline (network calls are injected, so tests run offline):
  1. forest polygons around the start  (Overpass: landuse=forest | natural=wood)
  2. candidate loops start → P1 → P2 → start, P1/P2 on a ring at 12 bearings,
     snapped to the nearest forest edge when forest is preferred
  3. each candidate routed (BRouter) and scored: time error (grade-adjusted, course.seconds),
     climb error, forest share, overlap (out-and-back)
  4. best 4 by shape (score minus time error) rescaled by target/actual time, up to 2 rounds;
     best overall wins
"""
from __future__ import annotations

import json
import math
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

from . import course

LatLon = tuple[float, float]
Ring = list[LatLon]
Router = Callable[[list[LatLon]], str]          # waypoints → GPX text

CACHE_DIR = Path.home() / ".cache" / "training" / "overpass"   # outside both repos: holds home-area OSM data
OVERPASS = ("https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter",
            "https://maps.mail.ru/osm/tools/overpass/api/interpreter")   # tried in order
BEARINGS = 12
SPREAD_DEG = 45          # P1/P2 = bearing ∓ spread
DETOUR = 1.3             # routed length / straight triangle perimeter (path network)
SNAP_M = 1500            # max distance from ring point to a forest edge
INWARD_M = 250           # via point moved this far into the forest
OVERLAP_M = 25           # track points closer than this to earlier track = repeated
W_TIME, W_GAIN, W_FOREST, W_OVERLAP = 3.0, 1.0, 2.0, 1.5   # forest 2: "as much forest as possible" beats ±8 % time
RESCALE_TOP, RESCALE_ROUNDS = 4, 2
TIME_OK = 0.05         # within ±5 % of target time = no rescale


@dataclass(frozen=True)
class Candidate:
    gpx: str
    km: float
    secs: float
    gain: float
    forest: float        # share of distance inside forest, 0..1
    overlap: float       # share of distance on already-run track, 0..1
    score: float
    vias: list[LatLon]
    bearing: float = 0.0
    radius: float = 0.0


# ------------------------------------------------------------------ geometry

def _m_per_deg(lat: float) -> tuple[float, float]:
    return 111_320.0, 111_320.0 * math.cos(math.radians(lat))


def offset(p: LatLon, bearing_deg: float, dist_m: float) -> LatLon:
    my, mx = _m_per_deg(p[0])
    b = math.radians(bearing_deg)
    return p[0] + dist_m * math.cos(b) / my, p[1] + dist_m * math.sin(b) / mx


def _dist(p: LatLon, q: LatLon) -> float:
    my, mx = _m_per_deg(p[0])
    return math.hypot((q[0] - p[0]) * my, (q[1] - p[1]) * mx)


def inside(p: LatLon, ring: Ring) -> bool:
    """Ray casting; ring as (lat, lon) list, closed or not."""
    y, x = p
    hit = False
    for (y1, x1), (y2, x2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


class Forest:
    """Forest polygons with bbox prefilter."""

    def __init__(self, rings: list[Ring]):
        self.rings = [r for r in rings if len(r) >= 4]
        self.boxes = [(min(a for a, _ in r), max(a for a, _ in r), min(b for _, b in r), max(b for _, b in r))
                      for r in self.rings]

    def contains(self, p: LatLon) -> bool:
        return any(lo_a <= p[0] <= hi_a and lo_b <= p[1] <= hi_b and inside(p, r)
                   for r, (lo_a, hi_a, lo_b, hi_b) in zip(self.rings, self.boxes))

    def snap(self, p: LatLon, max_m: float = SNAP_M, inward_m: float = INWARD_M) -> LatLon | None:
        """Nearest forest edge vertex, moved `inward_m` toward its polygon's centre if that stays inside
        (a via point on the edge only makes the route skirt the forest)."""
        best, best_d, best_r = None, max_m, None
        for r in self.rings:
            for v in r:
                d = _dist(p, v)
                if d < best_d:
                    best, best_d, best_r = v, d, r
        if best is None:
            return None
        c = (sum(a for a, _ in best_r) / len(best_r), sum(b for _, b in best_r) / len(best_r))
        span = _dist(best, c)
        if span > 1:
            k = min(1.0, inward_m / span)
            q = (best[0] + (c[0] - best[0]) * k, best[1] + (c[1] - best[1]) * k)
            if inside(q, best_r):
                return q
        return best


# ------------------------------------------------------------------ OSM forest

def overpass_query(center: LatLon, radius_m: int) -> str:
    a = f"(around:{radius_m},{center[0]:.5f},{center[1]:.5f})"
    return (f'[out:json][timeout:60];(way["landuse"="forest"]{a};way["natural"="wood"]{a};'
            f'relation["landuse"="forest"]{a};relation["natural"="wood"]{a};);out geom;')


def cached_overpass(center: LatLon, radius_m: int, cache_dir: Path = CACHE_DIR, max_age_days: int = 90) -> dict:
    """fetch_overpass, cached on disk: forests rarely change and Overpass is often overloaded.
    Any cached query with the same rounded centre and a radius >= the asked one is reused."""
    key = f"{center[0]:.3f}_{center[1]:.3f}"
    cache_dir.mkdir(parents=True, exist_ok=True)
    fresh = time.time() - max_age_days * 86400
    for f in sorted(cache_dir.glob(f"{key}_*.json")):
        if int(f.stem.rsplit("_", 1)[1]) >= radius_m and f.stat().st_mtime > fresh:
            return json.loads(f.read_text())
    osm = fetch_overpass(center, radius_m)
    (cache_dir / f"{key}_{radius_m}.json").write_text(json.dumps(osm))
    return osm


def fetch_overpass(center: LatLon, radius_m: int) -> dict:
    data = urllib.parse.urlencode({"data": overpass_query(center, radius_m)}).encode()
    err: Exception | None = None
    for url in OVERPASS:
        req = urllib.request.Request(url, data=data, headers={"User-Agent": "training-route/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 — fixed https hosts
                return json.load(r)
        except (OSError, ValueError) as e:   # busy/overloaded mirror, HTML error page
            err = e
    raise OSError(f"all Overpass mirrors failed, last: {err}")


def _join(ways: list[list[LatLon]]) -> list[Ring]:
    """Assemble multipolygon outer member ways into closed rings (end-to-end, reversing as needed)."""
    todo, out = [w for w in ways if len(w) >= 2], []
    while todo:
        ring = list(todo.pop(0))
        grown = True
        while ring[0] != ring[-1] and grown:
            grown = False
            for i, w in enumerate(todo):
                if w[0] == ring[-1]:
                    ring += w[1:]
                elif w[-1] == ring[-1]:
                    ring += w[-2::-1]
                else:
                    continue
                todo.pop(i)
                grown = True
                break
        if ring[0] == ring[-1]:
            out.append(ring)
    return out


def forest_rings(osm: dict) -> list[Ring]:
    rings: list[Ring] = []
    for el in osm.get("elements", []):
        if el["type"] == "way" and el.get("geometry"):
            g = [(p["lat"], p["lon"]) for p in el["geometry"]]
            if g[0] == g[-1]:
                rings.append(g)
        elif el["type"] == "relation":
            outers = [[(p["lat"], p["lon"]) for p in m["geometry"]] for m in el.get("members", [])
                      if m.get("type") == "way" and m.get("role") in ("outer", "") and m.get("geometry")]
            rings += _join(outers)
    return rings


# ------------------------------------------------------------------ scoring

def _track(gpx: str) -> list[LatLon]:
    return [(p.lat, p.lon) for p in course.parse_gpx(gpx)]


def forest_share(track: list[LatLon], forest: Forest) -> float:
    tot = inn = 0.0
    for p, q in zip(track, track[1:]):
        d = _dist(p, q)
        tot += d
        if forest.contains(((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)):
            inn += d
    return inn / tot if tot else 0.0


def overlap_share(track: list[LatLon], near_m: float = OVERLAP_M, skip_m: float = 300) -> float:
    """Share of distance that comes back within `near_m` of track run > `skip_m` earlier."""
    cell = near_m / 111_320.0
    grid: dict[tuple[int, int], list[tuple[LatLon, float]]] = {}
    cum, tot, rep = 0.0, 0.0, 0.0
    prev = None
    for p in track:
        d = _dist(prev, p) if prev else 0.0
        cum += d
        key = (int(p[0] / cell), int(p[1] / cell))
        seen = any(_dist(p, q) < near_m and cum - c > skip_m
                   for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                   for q, c in grid.get((key[0] + dx, key[1] + dy), ()))
        tot += d
        rep += d if seen else 0.0
        grid.setdefault(key, []).append((p, cum))
        prev = p
    return rep / tot if tot else 0.0


def evaluate(gpx: str, vias: list[LatLon], target_s: float, target_gain: float | None,
             pace_s: float, forest: Forest | None) -> Candidate:
    prof = course.from_gpx(gpx)
    secs = course.seconds(prof, 0, len(prof.dists) - 1, pace_s)
    gain, _ = prof.gain_loss()
    track = _track(gpx)
    fs = forest_share(track, forest) if forest else 0.0
    ov = overlap_share(track)
    score = W_TIME * abs(secs - target_s) / target_s + W_OVERLAP * ov
    if target_gain is not None:
        score += W_GAIN * abs(gain - target_gain) / max(target_gain, 50.0)
    if forest:
        score += W_FOREST * (1 - fs)
    return Candidate(gpx, prof.km, secs, gain, fs, ov, score, vias)


# ------------------------------------------------------------------ search

def _vias(start: LatLon, bearing: float, radius: float, forest: Forest | None) -> list[LatLon]:
    pts = [offset(start, bearing - SPREAD_DEG, radius), offset(start, bearing + SPREAD_DEG, radius)]
    if forest:
        pts = [forest.snap(p) or p for p in pts]
    return pts


def radius_for(km: float) -> float:
    """Triangle start→P1→P2→start with P1/P2 at `r`, 2·SPREAD apart: perimeter = r·(2 + 2·sin(spread))."""
    return km * 1000 / DETOUR / (2 + 2 * math.sin(math.radians(SPREAD_DEG)))


def generate(start: LatLon, target_s: float, pace_s: float, router: Router, *,
             target_gain: float | None = None, forest: Forest | None = None,
             log: Callable[[str], None] = lambda _: None, pause_s: float = 1.0) -> Candidate:
    km0 = target_s / pace_s
    r0 = radius_for(km0)
    cands: list[Candidate] = []

    def run(bearing: float, radius: float) -> Candidate | None:
        vias = _vias(start, bearing, radius, forest)
        try:
            gpx = router([start, *vias, start])
        except (OSError, RuntimeError) as e:
            log(f"  bearing {bearing:3.0f}° failed: {e}")
            return None
        finally:
            time.sleep(pause_s)
        c = replace(evaluate(gpx, vias, target_s, target_gain, pace_s, forest), bearing=bearing, radius=radius)
        log(f"  bearing {bearing:3.0f}° r {radius / 1000:.1f} km → {c.km:.1f} km, {c.secs / 60:.0f} min, "
            f"+{c.gain:.0f} Hm, forest {c.forest:.0%}, overlap {c.overlap:.0%}, score {c.score:.2f}")
        return c

    log(f"stage 1: {BEARINGS} bearings, ring {r0 / 1000:.1f} km")
    for i in range(BEARINGS):
        b = i * 360 / BEARINGS
        if c := run(b, r0):
            cands.append(c)
    if not cands:
        raise RuntimeError("no candidate route could be built")
    # Stage 2: time is fixable by scaling the ring, so pick by shape (forest, climb, overlap), not total score.
    log(f"stage 2: rescale best {RESCALE_TOP} by shape")
    for c in sorted(cands, key=lambda c: shape(c, target_s))[:RESCALE_TOP]:
        for _ in range(RESCALE_ROUNDS):
            if abs(c.secs - target_s) / target_s < TIME_OK or not (c2 := run(c.bearing, c.radius * target_s / c.secs)):
                break
            cands.append(c2)
            c = c2
    return min(cands, key=lambda c: c.score)


def shape(c: Candidate, target_s: float) -> float:
    """Score without the time term."""
    return c.score - W_TIME * abs(c.secs - target_s) / target_s
