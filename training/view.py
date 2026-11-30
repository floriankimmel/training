"""`python -m training view <name> [--key value ...]`: one JSON payload per webview screen (ADR 0001).

Each screen has a module `training/views/<name>.py` exposing `view(ctx: ViewCtx, **params) -> dict`.
The dispatcher parses `--key value` pairs into str params, opens the DB read-only once and prints JSON.
A missing or locked DB never fails the call: `ctx.con` is then None and views return what they can.
"""
from __future__ import annotations

import contextlib
import importlib
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .repo import DB, ROOT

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


def connect(root: Path = ROOT, db: Path = DB):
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


def _tree_stamp(base: Path, suffix: str = "") -> int:
    """Hash of (path, mtime_ns, size) under `base` (dirs included: catches adds/deletes), skipping
    .git and __pycache__; only files ending in `suffix` when given. 0 if missing."""
    acc = []
    for d, dirs, files in os.walk(base, followlinks=True):
        dirs[:] = [x for x in dirs if x not in (".git", "__pycache__")]
        for name in [".", *(f for f in files if f.endswith(suffix))]:
            try:
                st = os.stat(os.path.join(d, name))
            except OSError:
                continue
            acc.append((d, name, st.st_mtime_ns, st.st_size))
    return hash(tuple(acc))


def data_stamp(root: Path = ROOT, db: Path = DB) -> tuple:
    """Changes whenever a view's inputs can change: athlete files, DB (+ WAL), local day."""
    dbs = tuple((p.stat().st_mtime_ns, p.stat().st_size) if p.exists() else None
                for p in (db, db.with_name(db.name + ".wal")))
    return (_tree_stamp(root), dbs, date.today())


def code_stamp() -> int:
    return _tree_stamp(Path(__file__).resolve().parent, ".py")


CACHE_MAX = 64


def serve(stdin=sys.stdin, stdout=sys.stdout) -> int:
    """Worker for the dashboard: one JSON request per line {"name", "params"} → one JSON line {"ok", "data"|"error"}.

    Keeps Python + duckdb imported between page loads (saves ~0.2 s per call). The DB is still opened
    read-only per request, so importers can take the write lock in between. Payloads are cached until
    data_stamp() changes. When the engine's Python code changes, replies {"restart": true} and exits:
    the caller respawns the worker and resends (fresh code in dev).
    """
    code = code_stamp()
    cache: dict[tuple, dict] = {}
    for line in stdin:
        if not line.strip():
            continue
        if code_stamp() != code:
            stdout.write('{"restart": true}\n')
            stdout.flush()
            return 0
        try:
            req = json.loads(line)
            name, params = req["name"], {k: str(v) for k, v in (req.get("params") or {}).items()}
            key = (name, tuple(sorted(params.items())), data_stamp())
            if key not in cache:
                if len(cache) >= CACHE_MAX:
                    cache.clear()
                with contextlib.redirect_stdout(sys.stderr):   # stray prints must not corrupt the protocol
                    cache[key] = run(name, params)
            resp = {"ok": True, "data": cache[key]}
        except (Exception, SystemExit) as e:  # noqa: BLE001 — one bad request must not kill the worker
            resp = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        stdout.write(json.dumps(resp, ensure_ascii=False, default=_default) + "\n")
        stdout.flush()
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["--serve"]:
        return serve()
    if not argv:
        print("usage: python -m training view <name> [--key value ...] | --serve", file=sys.stderr)
        return 2
    print(json.dumps(run(argv[0], parse_params(argv[1:])), ensure_ascii=False, default=_default))
    return 0
