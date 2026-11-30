"""Locate the engine (this repo) and the athlete data dir (a separate private repo).

ENGINE  = repo root holding the code (training/, db/, dashboard/, scripts/).
ROOT    = athlete data dir holding zones.md, trainings/, feedback/, metrics/ ...
          Resolution: $TRAINING_ATHLETE, else ENGINE/athlete, else nearest ancestor of
          the cwd holding zones.md, else ENGINE/templates/athlete (empty demo athlete).
DB      = DuckDB file; local and regenerable, so it stays in the engine (git-ignored).
"""
import os
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1]
TEMPLATE = ENGINE / "templates" / "athlete"


def find_root(start: Path | None = None) -> Path:
    """Nearest ancestor of `start` (default: cwd) holding zones.md."""
    here = (start or Path.cwd()).resolve()
    for d in [here, *here.parents]:
        if (d / "zones.md").is_file():
            return d
    raise FileNotFoundError(f"no zones.md above {here}")


def athlete_root() -> Path:
    env = os.environ.get("TRAINING_ATHLETE")
    if env:
        return Path(env).expanduser().resolve()
    if (ENGINE / "athlete" / "zones.md").is_file():
        return ENGINE / "athlete"
    try:
        return find_root()
    except FileNotFoundError:
        return TEMPLATE


ROOT = athlete_root()
DB = Path(os.environ.get("TRAINING_DB", ENGINE / "db" / "training.duckdb"))
