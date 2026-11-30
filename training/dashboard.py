"""`python -m training dashboard [--build] [--port 1600]`: run the training dashboard (dashboard/).

Default: Astro dev server with hot reload. `--build`: production build, then the node server
(`dashboard/dist/server/entry.mjs`). Installs JS deps on first run. Reach it via tailnet with
`tailscale serve --bg --https=1600 http://localhost:1600`.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
from pathlib import Path

from .repo import ENGINE

DIR = ENGINE / "dashboard"
PORT = 1600


def bun() -> str:
    found = shutil.which("bun") or str(Path.home() / ".bun" / "bin" / "bun")
    if not Path(found).exists():
        raise SystemExit("bun not found — install from https://bun.sh")
    return found


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m training dashboard")
    ap.add_argument("--build", action="store_true", help="production build + node server instead of dev server")
    ap.add_argument("--port", type=int, default=PORT)
    a = ap.parse_args(argv)
    b = bun()
    if not (DIR / "node_modules").is_dir():
        subprocess.run([b, "install"], cwd=DIR, check=True)
    if not a.build:
        return subprocess.call([b, "x", "astro", "dev", "--port", str(a.port)], cwd=DIR)
    subprocess.run([b, "run", "build"], cwd=DIR, check=True)
    env = {**os.environ, "PORT": str(a.port), "HOST": os.environ.get("HOST", "localhost")}
    return subprocess.call(["node", "dist/server/entry.mjs"], cwd=DIR, env=env)
