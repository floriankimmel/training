"""Athlete settings from athlete/config.toml (private athlete repo). Missing file or key = default.

Python reads `get("data.fit_dir")` / the module constants; shell and TS use
`python -m training config <dotted.key>` (prints the value; lists are newline-separated).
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
    "data": {"fit_dir": "~/Library/Mobile Documents/iCloud~com~altifondo~HealthFit/Documents"},
    "schedule": {"backend": "reminders", "reminders_list": "🏅 Trainingsplan", "reminders_tag": "training"},
    "calendar": {"weekend_check": []},
    "dashboard": {"deploy_host": ""},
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
REMINDER_LIST: str = get("schedule.reminders_list")
REMINDER_TAG: str = get("schedule.reminders_tag")


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m training config <dotted.key>   e.g. data.fit_dir", file=sys.stderr)
        return 2
    try:
        v = fit_dir() if argv[0] == "data.fit_dir" else get(argv[0])
    except KeyError as e:
        print(e.args[0], file=sys.stderr)
        return 1
    print("\n".join(map(str, v)) if isinstance(v, list) else v)
    return 0
