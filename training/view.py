"""`python -m training view <name> [--key value ...]`: one JSON payload per webview screen (ADR 0001).

Each screen has a module `training/views/<name>.py` exposing `view(ctx: ViewCtx, **params) -> dict`.
The dispatcher parses `--key value` pairs into str params, opens the DB read-only once and prints JSON.
A missing or locked DB never fails the call: `ctx.con` is then None and views return what they can.
"""
from __future__ import annotations

import importlib
import json
import re
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .repo import ROOT

_NAME = re.compile(r"^[a-z_]+$")

# Global time range of the webview (?range=, webview/src/lib/range.ts) → days.
RANGE_DAYS = {"7d": 7, "30d": 30, "90d": 90, "6m": 182, "1y": 365, "2y": 730}
DEFAULT_RANGE = "90d"


def range_days(value: str | None, default: str = DEFAULT_RANGE) -> int:
    """Days for a ?range= key; unknown/empty → default."""
    return RANGE_DAYS.get(value or "", RANGE_DAYS[default])


@dataclass
class ViewCtx:
    root: Path
    con: "object | None"     # duckdb connection, read-only; None when the DB is missing/locked
    today: date

    def read(self, rel: str) -> str:
        """Repo file as text; '' if missing."""
        p = self.root / rel
        return p.read_text(encoding="utf-8") if p.is_file() else ""

    def rows(self, sql: str, params: list | None = None) -> list[dict]:
        """Query → list of dicts; [] without DB or on error (a screen must render without the DB)."""
        if self.con is None:
            return []
        try:
            cur = self.con.execute(sql, params or [])
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]
        except Exception as e:  # noqa: BLE001
            print(f"[view] query failed: {e}", file=sys.stderr)
            return []


def connect(root: Path = ROOT):
    db = root / "db" / "training.duckdb"
    if not db.exists():
        return None
    try:
        import duckdb
        return duckdb.connect(str(db), read_only=True)
    except Exception as e:  # noqa: BLE001 — locked by a writer, etc.
        print(f"[view] db unavailable: {e}", file=sys.stderr)
        return None


def parse_params(argv: list[str]) -> dict[str, str]:
    params: dict[str, str] = {}
    it = iter(argv)
    for tok in it:
        if not tok.startswith("--"):
            raise SystemExit(f"unexpected argument: {tok}")
        key = tok[2:].replace("-", "_")
        if key == "json":
            continue
        params[key] = next(it, "")
    return params


def _default(o):
    if hasattr(o, "isoformat"):
        return o.isoformat()
    if hasattr(o, "to_dict"):
        return o.to_dict()
    try:  # Decimal etc.
        return float(o)
    except (TypeError, ValueError):
        return str(o)


def run(name: str, params: dict[str, str], root: Path = ROOT, today: date | None = None) -> dict:
    if not _NAME.match(name):
        raise SystemExit(f"bad view name: {name}")
    mod = importlib.import_module(f"training.views.{name}")
    ctx = ViewCtx(root=root, con=connect(root), today=today or date.today())
    try:
        return mod.view(ctx, **params)
    finally:
        if ctx.con is not None:
            ctx.con.close()


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: python -m training view <name> [--key value ...]", file=sys.stderr)
        return 2
    print(json.dumps(run(argv[0], parse_params(argv[1:])), ensure_ascii=False, default=_default))
    return 0
