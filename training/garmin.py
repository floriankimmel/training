"""`training garmin pull` — original activity `.fit` files from the Garmin Connect Personal API (ADR 0005).

    pull [--since YYYY-MM-DD] [--until YYYY-MM-DD] [--out DIR]   default: last 14 days -> data.garmin_dir

A fetcher only: files land in `data.garmin_dir` as `<activityId>.fit`, `db/import_fit.py` imports them
(dedup with HealthFit by start time + sport, the richer file wins). Already downloaded IDs are skipped,
activities without a file get an empty `<activityId>.nofile` marker so they are not asked for again.

API key (Garmin Connect -> Personal API key; expires after 30/90/180/365 days), first hit wins:
    $GARMIN_PERSONAL_API_KEY
    macOS Keychain, service `garmin.keychain_service`:
        security add-generic-password -a "$USER" -s training-garmin-personal-api -w '<key>'
    ~/.config/garmin/connect-personal-api-key   (Garmin's own client uses this file)

Exit codes: 0 ok · 1 API/key error · 2 usage.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

from . import config
from .repo import ROOT

BASE = os.environ.get("GARMIN_PERSONAL_API_BASE_URL", "https://personal.connectapi.garmin.com").rstrip("/")
TOKEN_PATH = "/personalapitoken-service/personal-api/personal-api-key/token"
SEARCH_PATH = "/activitylist-service/activities/search/activities"
DOWNLOAD_PATH = "/download-service/files/activity/{id}"
KEY_FILE = Path("~/.config/garmin/connect-personal-api-key").expanduser()
PAGE = 100

# (method, url, headers) -> body bytes; raises urllib.error.HTTPError. Swapped in tests.
Fetch = Callable[[str, str, dict], bytes]


class GarminError(RuntimeError):
    pass


def _urlopen(method: str, url: str, headers: dict) -> bytes:
    req = urllib.request.Request(url, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def api_key(root: Path = ROOT) -> str:
    if k := os.environ.get("GARMIN_PERSONAL_API_KEY", "").strip():
        return k
    service = config.get("garmin.keychain_service", root)
    try:
        r = subprocess.run(["security", "find-generic-password", "-s", service, "-w"],
                           capture_output=True, text=True, timeout=10)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    if KEY_FILE.is_file() and (k := KEY_FILE.read_text(encoding="utf-8").strip()):
        return k
    raise GarminError(f"no Personal API key: set GARMIN_PERSONAL_API_KEY, Keychain service '{service}' "
                      f"or {KEY_FILE} (create the key in Garmin Connect -> Personal API)")


def _call(fetch: Fetch, method: str, path: str, headers: dict) -> bytes:
    try:
        return fetch(method, BASE + path, headers)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise GarminError(f"{method} {path.split('?')[0]}: HTTP {e.code} — key invalid or expired, "
                              "create a new one in Garmin Connect (Personal API)") from e
        raise


def token(key: str, fetch: Fetch = _urlopen) -> str:
    """The token endpoint answers with the bearer JWT as plain text (valid 24 h, no refresh token)."""
    tok = _call(fetch, "POST", TOKEN_PATH, {"Accept": "*/*", "Authorization": f"ApiKey {key}"}).decode().strip()
    if not tok:
        raise GarminError("token endpoint returned an empty body")
    return tok


def activity_ids(tok: str, since: date, until: date, fetch: Fetch = _urlopen) -> list[int]:
    auth = {"Accept": "application/json", "Authorization": f"Bearer {tok}"}
    ids: list[int] = []
    start = 0
    while True:
        q = urllib.parse.urlencode({"start": start, "limit": PAGE, "startDate": since.isoformat(),
                                    "endDate": until.isoformat(), "sortOrder": "asc"})
        page = json.loads(_call(fetch, "GET", f"{SEARCH_PATH}?{q}", auth) or b"[]")
        ids += [int(a["activityId"]) for a in page if a.get("activityId")]
        if len(page) < PAGE:
            return ids
        start += PAGE


def _fit_members(blob: bytes) -> list[bytes]:
    """`.fit` files inside the download ZIP (read into memory; member paths are never used)."""
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        return [z.read(i) for i in z.infolist() if i.filename.lower().endswith(".fit") and not i.is_dir()]


def pull(out: Path, since: date, until: date, key: str, fetch: Fetch = _urlopen) -> list[str]:
    """Download every activity in [since, until] not yet in `out`; returns one line per new file."""
    out.mkdir(parents=True, exist_ok=True)
    tok = token(key, fetch)
    auth = {"Accept": "application/zip, application/x-zip-compressed, application/octet-stream",
            "Authorization": f"Bearer {tok}"}
    done = []
    for aid in activity_ids(tok, since, until, fetch):
        if any(out.glob(f"{aid}.*")) or any(out.glob(f"{aid}-*.fit")):
            continue
        try:
            blob = _call(fetch, "GET", DOWNLOAD_PATH.format(id=aid), auth)
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            blob = b""
        fits = _fit_members(blob) if blob[:2] == b"PK" else ([blob] if blob[8:12] == b".FIT" else [])
        if not fits:
            (out / f"{aid}.nofile").touch()
            done.append(f"{aid}: no .fit file (manual entry?) — skipped")
            continue
        for i, data in enumerate(fits):
            name = f"{aid}.fit" if len(fits) == 1 else f"{aid}-{i + 1}.fit"
            tmp = out / f".{name}.part"
            tmp.write_bytes(data)
            tmp.replace(out / name)
            done.append(f"{aid}: {name}")
    return done


def garmin_dir(root: Path = ROOT) -> Path:
    return Path(os.path.expanduser(config.get("data.garmin_dir", root)))


def main(argv: list[str], root: Path = ROOT) -> int:
    ap = argparse.ArgumentParser(prog="training garmin", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pull")
    p.add_argument("--since", type=date.fromisoformat, default=date.today() - timedelta(days=14))
    p.add_argument("--until", type=date.fromisoformat, default=date.today())
    p.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    out = a.out or garmin_dir(root)
    try:
        lines = pull(out, a.since, a.until, api_key(root))
    except (GarminError, urllib.error.URLError, json.JSONDecodeError, zipfile.BadZipFile) as e:
        print(f"training garmin: {e}", file=sys.stderr)
        return 1
    print(f"garmin pull {a.since}..{a.until}: {sum(ln.endswith('.fit') for ln in lines)} new file(s) -> {out}")
    if lines:
        print("\n".join(lines))
    return 0
