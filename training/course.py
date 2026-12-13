"""Race course profile and grade-adjusted pacing (race-prediction skill).

Course = GPX track (`races/<race>.gpx`) or, without GPX, distance + gain from the race file.
Points without elevation are filled from terrain data (DEM via the Open-Meteo elevation API,
Copernicus GLO-90); only the course coordinates leave the machine, never athlete data.

Pacing model: flat pace x Minetti energy-cost ratio per 25 m step (grade from the smoothed
profile). Downhill gain is capped (DOWNHILL_FLOOR): trail descents are never run at the
metabolic optimum. Two scenarios = two flat paces, same model. Effort per section
(power-hike / hold effort / brake) from its steepest sustained 200 m.
"""
from __future__ import annotations

import json
import math
import re
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass

STEP_M = 25.0            # resample step of the profile
SMOOTH_STEPS = 5         # moving average over 5 steps (~125 m): kills GPS/DEM noise
DEM_SPACING_M = 50.0     # one DEM lookup per 50 m of missing track, rest interpolated
DOWNHILL_FLOOR = 0.85    # never faster than 85 % of flat pace downhill
CLIMB_MIN_HM = 30.0      # hysteresis for turning points (segment borders)
MAX_SEGMENT_KM = 5.0     # longer segments are split evenly
MIN_SEGMENT_M = 300.0    # shorter segments merge into their neighbour
GRADE_CLIMB = 0.03       # net grade >= 3 % = Anstieg, <= -3 % = Abstieg
FLAT_HM_PER_KM = 15      # GLOSSARY "Flacher Lauf"
GRADE_WINDOW_M = 200.0   # steepest grade = sustained over 200 m (not a single GPS spike)
HIKE_GRADE = 0.12        # sustained climb >= 12 % = power-hike (race-prediction skill rule)
EFFORT_GRADE = 0.06      # climb >= 6 % = hold effort (HR), not pace
STEEP_DESCENT = 0.10     # descent >= 10 % = brake, save the quads
SYNTHETIC = "Race-Datei (geschätzt)"

ElevationLookup = Callable[[list[tuple[float, float]]], list[float]]


@dataclass
class Point:
    lat: float
    lon: float
    ele: float | None
    dist: float = 0.0    # cumulative metres


@dataclass(frozen=True)
class Profile:
    dists: list[float]   # metres, step STEP_M
    eles: list[float]    # smoothed metres
    source: str          # "GPX" | "GPX + Gelände" | "Gelände" | "Race-Datei (geschätzt)"

    @property
    def km(self) -> float:
        return self.dists[-1] / 1000

    def gain_loss(self, a: int = 0, b: int | None = None) -> tuple[float, float]:
        e = self.eles[a:(b if b is not None else len(self.eles) - 1) + 1]
        d = [y - x for x, y in zip(e, e[1:])]
        return sum(x for x in d if x > 0), -sum(x for x in d if x < 0)


@dataclass(frozen=True)
class Segment:
    a: int               # profile index start
    b: int               # profile index end (inclusive)
    kind: str            # Anstieg | Abstieg | Wellig | Flach


# ------------------------------------------------------------------ GPX + terrain

def _haversine(p: Point, q: Point) -> float:
    r = 6371000.0
    la1, la2 = math.radians(p.lat), math.radians(q.lat)
    dla, dlo = la2 - la1, math.radians(q.lon - p.lon)
    h = math.sin(dla / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(dlo / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def parse_gpx(xml: str) -> list[Point]:
    """Track points (trkpt), else route points (rtept), with cumulative distance. Missing <ele> = None."""
    root = ET.fromstring(xml)
    local = lambda el: el.tag.rsplit("}", 1)[-1]  # noqa: E731 — namespace-agnostic (GPX 1.0/1.1)
    pts = [el for el in root.iter() if local(el) == "trkpt"] or [el for el in root.iter() if local(el) == "rtept"]
    out: list[Point] = []
    for el in pts:
        ele = next((c.text for c in el if local(c) == "ele" and (c.text or "").strip()), None)
        p = Point(float(el.get("lat")), float(el.get("lon")), float(ele) if ele is not None else None)
        if out:
            p.dist = out[-1].dist + _haversine(out[-1], p)
        out.append(p)
    if len(out) < 2:
        raise ValueError("GPX has fewer than 2 track/route points")
    return out


def open_meteo(coords: list[tuple[float, float]]) -> list[float]:
    """Terrain elevation (Copernicus DEM GLO-90) for (lat, lon) pairs, 100 per request."""
    out: list[float] = []
    for i in range(0, len(coords), 100):
        chunk = coords[i:i + 100]
        url = ("https://api.open-meteo.com/v1/elevation?latitude=" + ",".join(f"{a:.5f}" for a, _ in chunk)
               + "&longitude=" + ",".join(f"{b:.5f}" for _, b in chunk))
        with urllib.request.urlopen(url, timeout=30) as r:  # noqa: S310 — fixed https host
            out.extend(float(x) for x in json.load(r)["elevation"])
    return out


def fill_elevation(points: list[Point], lookup: ElevationLookup = open_meteo,
                   spacing: float = DEM_SPACING_M) -> int:
    """Fill missing elevations in place: DEM lookup every `spacing` m of missing track, interpolate the rest.

    Returns the number of DEM lookups (0 = GPX was complete).
    """
    missing = [i for i, p in enumerate(points) if p.ele is None]
    if not missing:
        return 0
    pick, last = [], -math.inf
    for i in missing:
        edge = i == 0 or i == len(points) - 1 or points[i - 1].ele is not None or points[i + 1].ele is not None
        if edge or points[i].dist - last >= spacing:
            pick.append(i)
            last = points[i].dist
    for i, e in zip(pick, lookup([(points[i].lat, points[i].lon) for i in pick])):
        points[i].ele = e
    known = [i for i, p in enumerate(points) if p.ele is not None]
    for i in (i for i, p in enumerate(points) if p.ele is None):
        lo = max((k for k in known if k < i), default=None)
        hi = min((k for k in known if k > i), default=None)
        if lo is None or hi is None:
            points[i].ele = points[hi if lo is None else lo].ele
        else:
            span = points[hi].dist - points[lo].dist or 1.0
            t = (points[i].dist - points[lo].dist) / span
            points[i].ele = points[lo].ele + t * (points[hi].ele - points[lo].ele)
    return len(pick)


def _resample(dists: list[float], eles: list[float]) -> tuple[list[float], list[float]]:
    total = dists[-1]
    n = max(1, round(total / STEP_M))
    grid = [total * k / n for k in range(n + 1)]
    out, j = [], 0
    for x in grid:
        while j < len(dists) - 2 and dists[j + 1] < x:
            j += 1
        x0, x1 = dists[j], dists[j + 1]
        t = 0.0 if x1 == x0 else min(1.0, max(0.0, (x - x0) / (x1 - x0)))
        out.append(eles[j] + t * (eles[j + 1] - eles[j]))
    half = SMOOTH_STEPS // 2
    smooth = [sum(out[max(0, k - half):k + half + 1]) / len(out[max(0, k - half):k + half + 1]) for k in range(len(out))]
    return grid, smooth


def from_gpx(xml: str, lookup: ElevationLookup = open_meteo) -> Profile:
    pts = parse_gpx(xml)
    had = sum(p.ele is not None for p in pts)
    filled = fill_elevation(pts, lookup)
    source = "GPX" if not filled else ("Gelände" if had == 0 else "GPX + Gelände")
    d, e = _resample([p.dist for p in pts], [p.ele for p in pts])
    return Profile(d, e, source)


def synthetic(distance_km: float, gain_m: float) -> Profile:
    """No GPX: gain spread as a 1-km sawtooth (up half, down half) — loop course, gain = loss."""
    n = max(1, round(distance_km * 1000 / STEP_M))
    dists = [distance_km * 1000 * k / n for k in range(n + 1)]
    amp = gain_m / max(distance_km, 1e-9)        # metres up per km
    eles = [amp * (1 - abs((x % 1000) / 500 - 1)) for x in dists]
    return Profile(dists, eles, SYNTHETIC)


# ------------------------------------------------------------------ segments

def _kind(p: Profile, a: int, b: int) -> str:
    length = p.dists[b] - p.dists[a]
    net = (p.eles[b] - p.eles[a]) / length if length else 0.0
    if net >= GRADE_CLIMB:
        return "Anstieg"
    if net <= -GRADE_CLIMB:
        return "Abstieg"
    g, lo = p.gain_loss(a, b)
    return "Wellig" if (g + lo) / max(length / 1000, 1e-9) >= 2 * FLAT_HM_PER_KM else "Flach"


def segments(p: Profile, min_climb: float = CLIMB_MIN_HM, max_km: float = MAX_SEGMENT_KM) -> list[Segment]:
    """Split at climb/descent turning points (hysteresis `min_climb`), merge same kinds, cap length.

    Synthetic profiles have no real shape: only even splits of at most `max_km`.
    """
    if p.source == SYNTHETIC:
        min_climb = math.inf
    turns, direction = [0], 0
    hi = lo = 0                                   # running max/min index since the last turn
    for i, e in enumerate(p.eles):
        if e > p.eles[hi]:
            hi = i
        if e < p.eles[lo]:
            lo = i
        if direction >= 0 and p.eles[hi] - e >= min_climb:     # top reached
            if hi != turns[-1]:
                turns.append(hi)
            direction, lo = -1, i
        elif direction <= 0 and e - p.eles[lo] >= min_climb:   # bottom reached
            if lo != turns[-1]:
                turns.append(lo)
            direction, hi = 1, i
    last = len(p.eles) - 1
    if turns[-1] != last:
        turns.append(last)
    raw = [(a, b) for a, b in zip(turns, turns[1:])]
    # merge tiny pieces into the previous one
    merged: list[list[int]] = []
    for a, b in raw:
        if merged and p.dists[b] - p.dists[a] < MIN_SEGMENT_M:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    if len(merged) > 1 and p.dists[merged[0][1]] - p.dists[merged[0][0]] < MIN_SEGMENT_M:
        merged[1][0] = merged[0][0]
        merged.pop(0)
    segs: list[Segment] = []
    for a, b in merged:
        k = _kind(p, a, b)
        if segs and segs[-1].kind == k:
            segs[-1] = Segment(segs[-1].a, b, k)
        else:
            segs.append(Segment(a, b, k))
    out: list[Segment] = []
    for s in segs:
        parts = max(1, math.ceil((p.dists[s.b] - p.dists[s.a]) / 1000 / max_km - 1e-9))
        idx = [s.a + round((s.b - s.a) * k / parts) for k in range(parts + 1)]
        out.extend(Segment(x, y, _kind(p, x, y)) for x, y in zip(idx, idx[1:]))
    return out


# ------------------------------------------------------------------ pacing

def minetti(grade: float) -> float:
    """Minetti (2002) energy cost of running at `grade` relative to flat (no floor)."""
    i = max(-0.45, min(0.45, grade))
    return (155.4 * i**5 - 30.4 * i**4 - 43.3 * i**3 + 46.3 * i**2 + 19.5 * i + 3.6) / 3.6


def gap_factor(grade: float) -> float:
    """Pacing factor vs. flat: Minetti cost, downhill floored (DOWNHILL_FLOOR)."""
    return max(DOWNHILL_FLOOR, minetti(grade))


def seconds(p: Profile, a: int, b: int, flat_pace_s: float) -> float:
    """Time for profile steps a..b at `flat_pace_s` (s/km on flat ground)."""
    t = 0.0
    for k in range(a, b):
        dx = p.dists[k + 1] - p.dists[k]
        t += dx / 1000 * flat_pace_s * gap_factor((p.eles[k + 1] - p.eles[k]) / dx if dx else 0.0)
    return t


def steepest(p: Profile, a: int, b: int, window_m: float = GRADE_WINDOW_M) -> tuple[float, float]:
    """(steepest climb, steepest descent) grade sustained over `window_m` within steps a..b."""
    w = max(1, min(round(window_m / STEP_M), b - a))
    grades = [(p.eles[k + w] - p.eles[k]) / (p.dists[k + w] - p.dists[k]) for k in range(a, b - w + 1)] or [0.0]
    return max(0.0, max(grades)), min(0.0, min(grades))


def effort(up: float, down: float) -> str:
    """Terrain effort per section from its steepest sustained grades (pre-fills the Taktik cell)."""
    parts = []
    if up >= HIKE_GRADE:
        parts.append(f"Power-Hike ab {HIKE_GRADE * 100:.0f} % (max {up * 100:.0f} %)")
    elif up >= EFFORT_GRADE:
        parts.append(f"bergauf Effort statt Pace halten (max {up * 100:.0f} %)")
    if down <= -STEEP_DESCENT:
        parts.append(f"bergab kontrolliert, Quads schonen (max {-down * 100:.0f} %)")
    return " · ".join(parts) or "gleichmäßig laufen"


def parse_pace(s: str) -> float:
    m = re.fullmatch(r"(\d+):([0-5]\d)(?:/km)?", s.strip())
    if not m:
        raise ValueError(f"pace '{s}' is not M:SS")
    return int(m.group(1)) * 60 + int(m.group(2))


def fmt_pace(sec_per_km: float) -> str:
    s = round(sec_per_km)
    return f"{s // 60}:{s % 60:02d}/km"


def fmt_time(secs: float) -> str:
    s = round(secs)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"
