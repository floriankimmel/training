"""Athlete settings from athlete/config.toml (private athlete repo). Missing file or key = default.

Python reads `get("data.fit_dir")` / the module constants; shell and TS use
`python -m training config <dotted.key>` (prints the value; lists are newline-separated);
`python -m training config` lists every key with its effective value.
"""
from __future__ import annotations

import os
import sys
import tomllib
from functools import lru_cache
from pathlib import Path

from .repo import ROOT

DEFAULTS: dict = {
    "timezone": "Europe/Vienna",
    "data": {"fit_dir": "~/Library/Mobile Documents/iCloud~com~altifondo~HealthFit/Documents",
             "garmin_dir": "~/Library/Application Support/training/garmin"},
    "garmin": {"pull": False, "keychain_service": "training-garmin-personal-api"},
    "workout": {"export": False, "export_dir": "workouts"},
    "schedule": {"backend": "todo", "todo_list": "Training", "todo_label": "training",
                 "reminders_list": "🏅 Trainingsplan", "reminders_tag": "training"},
    "calendar": {"weekend_check": []},
    "dashboard": {"deploy_host": ""},
    "route": {"brouter_url": "https://brouter.de/brouter", "home": ""},
}


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out


@lru_cache
def load(root: Path = ROOT) -> dict:
    f = root / "config.toml"
    if not f.is_file():
        return DEFAULTS
    with f.open("rb") as fh:
        return _merge(DEFAULTS, tomllib.load(fh))


def get(key: str, root: Path = ROOT):
    cur = load(root)
    for part in key.split("."):
        if not isinstance(cur, dict) or part not in cur:
            raise KeyError(f"config key '{key}' unknown")
        cur = cur[part]
    return cur


def fit_dir(root: Path = ROOT) -> Path:
    return Path(os.path.expanduser(get("data.fit_dir", root)))


TZ: str = get("timezone")


def flat(d: dict, prefix: str = "") -> dict:
    out = {}
    for k, v in d.items():
        key = f"{prefix}{k}"
        out.update(flat(v, key + ".") if isinstance(v, dict) else {key: v})
    return out


def _fmt(key: str, v) -> str:
    if isinstance(v, str) and key.endswith("_dir"):
        return os.path.expanduser(v)
    return "\n".join(map(str, v)) if isinstance(v, list) else str(v).lower() if isinstance(v, bool) else v


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help", "--list"):
        defaults = flat(DEFAULTS)
        for k, v in flat(load()).items():
            print(f"{k} = {v!r}" + ("" if defaults.get(k) == v else "   # athlete/config.toml"))
        return 0
    try:
        print(_fmt(argv[0], get(argv[0])))
    except KeyError as e:
        from difflib import get_close_matches
        near = get_close_matches(argv[0], flat(load()), n=3, cutoff=0.4)
        print(e.args[0] + (f" — did you mean: {', '.join(near)}?" if near else " — `training config` lists all"),
              file=sys.stderr)
        return 1
    return 0
