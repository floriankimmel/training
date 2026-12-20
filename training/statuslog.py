"""STATUS-log.md housekeeping: entries older than MAX_AGE_DAYS move to STATUS-log-archive.md.

An entry is a `- YYYY-MM-DD ...` line plus the non-blank lines right below it. Skills read only the
newest ~10 entries, so old ones only cost context. Both files are newest first; the moved entries
go on top of the archive's entries. `scripts/lint.sh` runs this on every lint, so the log never
needs archiving by hand.
"""
from __future__ import annotations

import argparse
import re
from datetime import date, timedelta
from pathlib import Path

from .repo import ROOT

MAX_AGE_DAYS = 60
_ENTRY = re.compile(r"^- (\d{4}-\d{2}-\d{2})")
_FOOTER = re.compile(r"(Ältere Einträge \(vor )\d{4}-\d{2}-\d{2}(\))")
ARCHIVE_HEADER = ("# Status Log — Archiv (älter als 60 Tage)\n\n"
                  "> Aus `STATUS-log.md` ausgelagert. Neueste zuerst. Skills lesen das nicht.\n\n")


def archive(root: Path = ROOT, today: date | None = None) -> int:
    """Move every entry dated before today - MAX_AGE_DAYS to the archive; return how many moved."""
    log, arc = root / "STATUS-log.md", root / "STATUS-log-archive.md"
    if not log.exists():
        return 0
    cutoff = (today or date.today()) - timedelta(days=MAX_AGE_DAYS)
    keep: list[str] = []
    moved: list[str] = []
    count, moving = 0, False
    for line in log.read_text(encoding="utf-8").split("\n"):
        if m := _ENTRY.match(line):
            moving = date.fromisoformat(m.group(1)) < cutoff
            count += moving
        elif not line.strip():
            moving = False
        (moved if moving else keep).append(line)
    if not count:
        return 0
    old = (arc.read_text(encoding="utf-8") if arc.exists() else ARCHIVE_HEADER).split("\n")
    at = next((i for i, line in enumerate(old) if _ENTRY.match(line)), len(old))
    arc.write_text("\n".join(old[:at] + moved + old[at:]), encoding="utf-8")
    log.write_text(_FOOTER.sub(rf"\g<1>{cutoff.isoformat()}\g<2>", "\n".join(keep)), encoding="utf-8")
    return count


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m training statuslog")
    ap.add_argument("action", choices=["archive"])
    ap.parse_args(argv)
    n = archive()
    print(f"STATUS-log.md: {n} Eintrag/Einträge älter als {MAX_AGE_DAYS} d nach STATUS-log-archive.md verschoben"
          if n else f"STATUS-log.md: nichts älter als {MAX_AGE_DAYS} d")
    return 0
