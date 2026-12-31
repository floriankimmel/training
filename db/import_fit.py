#!/usr/bin/env python3
"""Import .fit(.gz) activity files into a DuckDB training database.

Multi-source aware (HealthFit + TrainingPeaks). Timestamps are normalized to
UTC. Deduplication is source-independent:

  * activity id = surrogate BIGINT from seq_activities
  * an incoming file matches an existing activity when their start_time is
    within START_TOLERANCE_S and the sport matches (id is not used for dedup)
  * on a match, the higher-fidelity file (more record rows) wins and reuses the
    existing numeric id; ties keep the existing row unless --force

So the same workout exported from both HealthFit and TrainingPeaks lands as a
single row.

Usage:
  db/.venv/bin/python db/import_fit.py <folder-or-file> [<more> ...] \
      [--db db/training.duckdb] [--force]
  db/.venv/bin/python db/import_fit.py --backfill-ascent [--since YYYY-MM-DD] [--dry-run]

Manual corrections live in <athlete>/overrides.toml and win over every computed
value, so they survive a re-import and a rebuild of the database:

  [ascent]                      # .fit file name -> total ascent in m
  "2026-12-31-122452-Laufen outdoor-UTMB.fit" = 192
"""
import argparse
import gzip
import os
import sys
import tomllib
from datetime import date, datetime, timezone, timedelta
from pathlib import Path

import duckdb
from garmin_fit_sdk import Decoder, Stream

SCHEMA = Path(__file__).with_name("schema.sql")
START_TOLERANCE_S = 90  # same activity from two sources may differ a bit


def read_fit_bytes(path: Path) -> bytes:
    raw = path.read_bytes()
    if path.suffix == ".gz" or raw[:2] == b"\x1f\x8b":
        return gzip.decompress(raw)
    return raw


def detect_source(path: Path, manufacturer) -> str:
    # normalize separators (nbsp, hyphens) so 'Apple-Watch'/'Apple\xa0Watch' match
    name = path.name.lower().replace("\xa0", " ").replace("-", " ")
    if "tpapplehealth" in name or "trainingpeaks" in name or manufacturer == "peaksware":
        return "trainingpeaks"
    if "healthfit" in name or "apple watch" in name or "workoutdoors" in name or "komoot" in name:
        return "healthfit"
    return manufacturer or "unknown"


def to_utc(dt):
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def g(d: dict, *keys):
    for k in keys:
        v = d.get(k)
        if v is None:
            continue
        if isinstance(v, (list, tuple)):  # some FIT fields are arrays; take first scalar
            v = next((x for x in v if x is not None), None)
        if v is not None:
            return v
    return None


def decode(path: Path):
    data = read_fit_bytes(path)
    stream = Stream.from_byte_array(bytearray(data))
    return Decoder(stream).read()


def next_activity_id(con) -> int:
    # The sequence can fall behind max(id) (e.g. after restoring a backup); a failed
    # insert rolls the sequence back, so it would hit the same duplicate id forever.
    return con.execute(
        "SELECT greatest(nextval('seq_activities'), "
        "(SELECT coalesce(max(id), 0) + 1 FROM activities))"
    ).fetchone()[0]


def ascent_from_records(records, win=15):
    """Cumulative ascent from per-second altitude, smoothed with a centered
    moving average (+/- win samples) to reject barometric noise. Returns None
    when there is not enough altitude data."""
    alts = [r["altitude"] for r in records if r.get("altitude") is not None]
    if len(alts) < 2 * win + 2:
        return None
    n = len(alts)
    prev = None
    total = 0.0
    for i in range(n):
        lo = max(0, i - win)
        hi = min(n, i + win + 1)
        sm = sum(alts[lo:hi]) / (hi - lo)
        if prev is not None and sm > prev:
            total += sm - prev
        prev = sm
    return round(total)


def reconcile_ascent(summary_ascent, records):
    """Trust the FIT session total_ascent unless it clearly disagrees with the
    per-second altitude track (some HealthFit summaries report ~0 while the
    Watch barometer recorded a real climb). Fall back to the records-derived
    value when the summary is missing or off by >30% and >20 m."""
    rec = ascent_from_records(records)
    if rec is None:
        return summary_ascent, False
    if summary_ascent is None:
        return rec, True
    diff = abs(summary_ascent - rec)
    if diff > 20 and diff > 0.3 * max(rec, 1):
        return rec, True
    return summary_ascent, False


def overrides_file() -> Path:
    from training.repo import ROOT  # athlete data dir
    return ROOT / "overrides.toml"


_ASCENT_OVERRIDES = None


def ascent_overrides(path=None) -> dict:
    """Manual total_ascent per .fit file name, from the [ascent] table of
    <athlete>/overrides.toml. Missing file = no overrides. Without `path` the
    athlete's file is read once per process."""
    global _ASCENT_OVERRIDES
    if path is None and _ASCENT_OVERRIDES is not None:
        return _ASCENT_OVERRIDES
    f = Path(path) if path else overrides_file()
    table = {}
    if f.is_file():
        with f.open("rb") as fh:
            table = tomllib.load(fh).get("ascent", {})
        for name, hm in table.items():
            if isinstance(hm, bool) or not isinstance(hm, (int, float)) or hm < 0:
                raise ValueError(f"{f}: [ascent] \"{name}\" must be a number >= 0, got {hm!r}")
    table = {name: round(hm) for name, hm in table.items()}
    if path is None:
        _ASCENT_OVERRIDES = table
    return table


def apply_ascent_overrides(con, overrides, dry_run=False):
    """Write the overrides onto activities already in the database, so a new
    override needs no re-import. Idempotent. Returns ([(source_file, old, new)]
    of the changed rows, [file names without an activity])."""
    changed, unknown = [], []
    for name, hm in overrides.items():
        rows = con.execute("SELECT id, total_ascent FROM activities WHERE source_file = ?", [name]).fetchall()
        if not rows:
            unknown.append(name)
        changed += [(name, old, hm) for _, old in rows if old != hm]
        if not dry_run:
            con.execute("UPDATE activities SET total_ascent = ? WHERE source_file = ? "
                        "AND total_ascent IS DISTINCT FROM ?", [hm, name, hm])
    return changed, unknown


def report_ascent_overrides(con, dry_run=False):
    changed, unknown = apply_ascent_overrides(con, ascent_overrides(), dry_run)
    for name, old, new in changed:
        print(f"  ~ ascent override {name}: {old} -> {new} hm")
    for name in unknown:
        print(f"  ! ascent override without activity: {name} ({overrides_file()})", file=sys.stderr)


def backfill_ascent(con, since="2000-01-01", dry_run=False, overrides=None):
    """Apply reconcile_ascent to runs already in the database, from their stored
    records. Runs imported before the reconciliation existed keep a missing or
    ~0 total_ascent, so hill runs pass the flat-run filter. Idempotent.
    Runs with a manual override (`overrides`: .fit file name -> hm) are left alone.
    Returns [(id, start_time, old, new)] of the changed runs."""
    changed = []
    runs = con.execute("""SELECT id, start_time, total_ascent, source_file FROM activities
                          WHERE sport = 'running' AND start_time >= CAST(? AS TIMESTAMPTZ)
                          ORDER BY start_time""", [str(since)]).fetchall()
    for aid, start, old, source_file in runs:
        if source_file in (overrides or {}):
            continue
        records = [{"altitude": a} for (a,) in con.execute(
            "SELECT altitude FROM records WHERE activity_id = ? AND altitude IS NOT NULL ORDER BY ts", [aid]).fetchall()]
        new, fixed = reconcile_ascent(old, records)
        if fixed:
            changed.append((aid, start, old, new))
    if changed and not dry_run:
        con.execute("BEGIN")
        con.executemany("UPDATE activities SET total_ascent = ? WHERE id = ?", [[new, aid] for aid, _, _, new in changed])
        con.execute("COMMIT")
    return changed


def parse_activity(msgs, path, source, aid, start_utc, rec_count, records=None):
    sess = (msgs.get("session_mesgs") or [{}])[0]
    sport = (msgs.get("sport_mesgs") or [{}])[0]
    fid = (msgs.get("file_id_mesgs") or [{}])[0]
    total_ascent, ascent_fixed = reconcile_ascent(g(sess, "total_ascent"), records or [])
    override = ascent_overrides().get(path.name)
    if override is not None:
        total_ascent = override
    elif ascent_fixed:
        print(f"  ~ ascent from records for {path.name}: "
              f"summary={g(sess, 'total_ascent')} -> {total_ascent}", file=sys.stderr)
    return {
        "id": aid,
        "start_time": start_utc,
        "timestamp": to_utc(g(sess, "timestamp")),
        "sport": g(sess, "sport") or g(sport, "sport"),
        "sub_sport": g(sess, "sub_sport") or g(sport, "sub_sport"),
        "distance_m": g(sess, "total_distance"),
        "elapsed_s": g(sess, "total_elapsed_time"),
        "timer_s": g(sess, "total_timer_time"),
        "avg_hr": g(sess, "avg_heart_rate"),
        "max_hr": g(sess, "max_heart_rate"),
        "avg_power": g(sess, "avg_power"),
        "max_power": g(sess, "max_power"),
        "avg_speed": g(sess, "enhanced_avg_speed", "avg_speed"),
        "max_speed": g(sess, "enhanced_max_speed", "max_speed"),
        "avg_cadence": g(sess, "avg_cadence", "avg_running_cadence"),
        "total_ascent": total_ascent,
        "total_descent": g(sess, "total_descent"),
        "calories": g(sess, "total_calories"),
        "num_laps": g(sess, "num_laps"),
        "manufacturer": g(fid, "manufacturer"),
        "source": source,
        "record_count": rec_count,
        "source_file": path.name,
        "imported_at": datetime.now(timezone.utc),
    }


def parse_laps(msgs, aid):
    out = []
    for i, lap in enumerate(msgs.get("lap_mesgs") or []):
        idx = g(lap, "message_index")
        out.append({
            "activity_id": aid,
            "lap_index": idx if idx is not None else i,
            "start_time": to_utc(g(lap, "start_time")),
            "timestamp": to_utc(g(lap, "timestamp")),
            "distance_m": g(lap, "total_distance"),
            "timer_s": g(lap, "total_timer_time"),
            "elapsed_s": g(lap, "total_elapsed_time"),
            "avg_hr": g(lap, "avg_heart_rate"),
            "max_hr": g(lap, "max_heart_rate"),
            "avg_speed": g(lap, "enhanced_avg_speed", "avg_speed"),
            "max_speed": g(lap, "enhanced_max_speed", "max_speed"),
            "avg_cadence": g(lap, "avg_cadence", "avg_running_cadence"),
            "avg_power": g(lap, "avg_power"),
            "max_power": g(lap, "max_power"),
            "calories": g(lap, "total_calories"),
        })
    # collapse duplicate lap_index (keep first) to satisfy PK
    seen = set()
    uniq = []
    for r in out:
        if r["lap_index"] in seen:
            continue
        seen.add(r["lap_index"])
        uniq.append(r)
    return uniq


def parse_records(msgs, aid):
    out = []
    for r in msgs.get("record_mesgs") or []:
        out.append({
            "activity_id": aid,
            "ts": to_utc(g(r, "timestamp")),
            "distance_m": g(r, "distance"),
            "hr": g(r, "heart_rate"),
            "cadence": g(r, "cadence"),
            "power": g(r, "power"),
            "speed": g(r, "enhanced_speed", "speed"),
            "altitude": g(r, "enhanced_altitude", "altitude"),
        })
    return out


def ensure_schema(con):
    con.execute(SCHEMA.read_text())


def find_match(con, start_utc, sport):
    """Return (id, record_count) of an existing activity for the same workout."""
    lo = start_utc - timedelta(seconds=START_TOLERANCE_S)
    hi = start_utc + timedelta(seconds=START_TOLERANCE_S)
    row = con.execute(
        """SELECT id, record_count FROM activities
           WHERE start_time BETWEEN ? AND ?
             AND (sport IS NOT DISTINCT FROM ?)
           ORDER BY abs(epoch(start_time) - epoch(?::TIMESTAMPTZ)) LIMIT 1""",
        [lo, hi, sport, start_utc],
    ).fetchone()
    return row  # None or (id, record_count)


def delete_activity(con, aid):
    con.execute("DELETE FROM records WHERE activity_id=?", [aid])
    con.execute("DELETE FROM laps WHERE activity_id=?", [aid])
    con.execute("DELETE FROM activities WHERE id=?", [aid])


def insert_rows(con, table, rows):
    if not rows:
        return
    cols = list(rows[0].keys())
    con.executemany(
        f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join(['?']*len(cols))})",
        [[r[c] for c in cols] for r in rows],
    )


def import_file(con, path: Path, force: bool, force_source=None):
    try:
        msgs, _ = decode(path)
    except Exception as e:  # noqa: BLE001
        print(f"  ! decode failed {path.name}: {e}", file=sys.stderr)
        return "error"

    sess = (msgs.get("session_mesgs") or [{}])[0]
    start_utc = to_utc(g(sess, "start_time"))
    if start_utc is None:
        return "no-session"

    fid = (msgs.get("file_id_mesgs") or [{}])[0]
    source = detect_source(path, g(fid, "manufacturer"))
    if force_source:
        source = force_source
    rec_count = len(msgs.get("record_mesgs") or [])
    sport = g(sess, "sport") or g((msgs.get("sport_mesgs") or [{}])[0], "sport")

    match = find_match(con, start_utc, sport)
    if match is not None:
        existing_id, existing_recs = match
        if not force and rec_count <= (existing_recs or 0):
            return "skip"          # existing is equal/better fidelity
        delete_activity(con, existing_id)  # replace with richer file
        aid = existing_id                  # keep the stable numeric id
        status = "replace"
    else:
        aid = next_activity_id(con)
        status = "ok"

    records = parse_records(msgs, aid)
    insert_rows(con, "activities",
                [parse_activity(msgs, path, source, aid, start_utc, rec_count, records)])
    insert_rows(con, "laps", parse_laps(msgs, aid))
    insert_rows(con, "records", records)
    return status


def iter_files(target: Path):
    if target.is_file():
        yield target
        return
    for p in sorted(target.iterdir()):
        if p.name.endswith(".fit") or p.name.endswith(".fit.gz"):
            yield p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("targets", nargs="*", help="folders and/or .fit/.fit.gz files")
    ap.add_argument("--db", default=str(Path(__file__).with_name("training.duckdb")))
    ap.add_argument("--force", action="store_true", help="reimport/replace even if not richer")
    ap.add_argument("--source", default=None, help="override provenance tag, e.g. tredict")
    ap.add_argument("--backfill-ascent", action="store_true",
                    help="reconcile total_ascent of runs already in the database, no import")
    ap.add_argument("--since", type=date.fromisoformat, default=date(2000, 1, 1), metavar="YYYY-MM-DD",
                    help="with --backfill-ascent: only runs from this day on")
    ap.add_argument("--dry-run", action="store_true", help="with --backfill-ascent: only list the changes")
    args = ap.parse_args()
    if not args.targets and not args.backfill_ascent:
        ap.error("targets required (or --backfill-ascent)")
    if args.targets and args.backfill_ascent:
        ap.error("--backfill-ascent takes no targets")
    if args.dry_run and not args.backfill_ascent:
        ap.error("--dry-run needs --backfill-ascent")

    if args.backfill_ascent:
        con = duckdb.connect(args.db, read_only=args.dry_run)
        changed = backfill_ascent(con, args.since, args.dry_run, ascent_overrides())
        report_ascent_overrides(con, args.dry_run)
        con.close()
        for _, start, old, new in changed:
            print(f"{start:%Y-%m-%d}  {old} -> {new} hm")
        print(f"\n{len(changed)} run(s) {'would change' if args.dry_run else 'changed'}")
        return

    con = duckdb.connect(args.db)
    ensure_schema(con)

    counts = {}
    for t in args.targets:
        for p in iter_files(Path(t)):
            status = import_file(con, p, args.force, args.source)
            counts[status] = counts.get(status, 0) + 1
            if status not in ("skip",):
                print(f"[{status:8}] {p.name}")
    report_ascent_overrides(con)
    con.close()
    print("\nSummary:", ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))


if __name__ == "__main__":
    main()
