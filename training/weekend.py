"""`training weekend [--week WW-YYYY]`: which weekend evening is free for the long run (coach step 4).

Reads the Calendar.app calendars in config `calendar.weekend_check` through EventKit, so recurring events count.
Busy = a timed event overlaps `calendar.evening`; all-day events are listed but do not block.
Sunday is the default, Saturday when only Sunday is busy, both busy = WARN.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from dataclasses import dataclass
from datetime import date, timedelta

from . import config, plan

JXA = """
ObjC.import('EventKit');
function run(argv) {
  const [from, to, names] = JSON.parse(argv[0]);
  const status = Number($.EKEventStore.authorizationStatusForEntityType(0));
  if (status !== 3) return JSON.stringify({error: 'no calendar access (status ' + status + ')'});
  const store = $.EKEventStore.alloc.init, fmt = $.NSDateFormatter.alloc.init;
  fmt.locale = $.NSLocale.localeWithLocaleIdentifier('en_US_POSIX');
  fmt.dateFormat = "yyyy-MM-dd'T'HH:mm";
  const all = ObjC.unwrap(store.calendarsForEntityType(0));
  const cals = all.filter(c => names.includes(ObjC.unwrap(c.title)));
  const missing = names.filter(n => !cals.some(c => ObjC.unwrap(c.title) === n));
  if (!cals.length) return JSON.stringify({events: [], missing});
  const pred = store.predicateForEventsWithStartDateEndDateCalendars(
    fmt.dateFromString(from), fmt.dateFromString(to), $(cals));
  const events = ObjC.unwrap(store.eventsMatchingPredicate(pred)).map(e => ({
    calendar: ObjC.unwrap(e.calendar.title), title: ObjC.unwrap(e.title), allDay: Boolean(e.allDay),
    start: ObjC.unwrap(fmt.stringFromDate(e.startDate)), end: ObjC.unwrap(fmt.stringFromDate(e.endDate))}));
  return JSON.stringify({events, missing});
}
"""


@dataclass(frozen=True)
class Verdict:
    level: str     # OK | WARN
    text: str


def busy(events: list[dict], day: date, evening: list[str]) -> list[dict]:
    lo, hi = (f"{day.isoformat()}T{t}" for t in evening)
    return [e for e in events if not e["allDay"] and e["start"] < hi and e["end"] > lo]


def decide(events: list[dict], saturday: date, evening: list[str]) -> Verdict:
    sunday = saturday + timedelta(days=1)
    if not busy(events, sunday, evening):
        return Verdict("OK", f"langer Lauf Sonntag {sunday}")
    if not busy(events, saturday, evening):
        return Verdict("OK", f"langer Lauf Samstag {saturday} (Sonntagabend belegt)")
    return Verdict("WARN", "beide Abende belegt: mit dem Athleten klären, nicht still festlegen")


def fetch(saturday: date, names: list[str]) -> dict:
    arg = json.dumps([f"{saturday}T00:00", f"{saturday + timedelta(days=2)}T00:00", names])
    try:
        r = subprocess.run(["osascript", "-l", "JavaScript", "-e", JXA, arg], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"error": f"osascript: {type(e).__name__}"}
    return json.loads(r.stdout) if r.returncode == 0 else {"error": r.stderr.strip()[:200]}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="training weekend", description="Free weekend evening for the long run")
    ap.add_argument("--week", help="WW-YYYY (default: this week)")
    a = ap.parse_args(argv)
    names, evening = config.get("calendar.weekend_check"), config.get("calendar.evening")
    if not names:
        print("SKIP: calendar.weekend_check is empty")
        return 0
    if a.week:
        week, year = (int(x) for x in a.week.split("-"))
        saturday = plan.week_monday(year, week) + timedelta(days=5)
    else:
        saturday = plan.monday_of(date.today()) + timedelta(days=5)
    got = fetch(saturday, names)
    if "error" in got:
        print(f"SKIP: calendar not readable: {got['error']}")
        return 0
    if len(got["missing"]) == len(names):
        print(f"SKIP: no such calendar: {', '.join(got['missing'])}")
        return 0
    for n in got["missing"]:
        print(f"WARN: calendar '{n}' not found")
    v = decide(got["events"], saturday, evening)
    print(f"{v.level}: {v.text}")
    for e in sorted(got["events"], key=lambda e: e["start"]):
        blocks = any(e in busy(got["events"], saturday + timedelta(days=n), evening) for n in (0, 1))
        when = "ganztägig" if e["allDay"] else f"{e['start'][11:]}–{e['end'][11:]}"
        print(f"  {e['start'][:10]} {when} {e['title']} [{e['calendar']}]" + (" ← belegt Abend" if blocks else ""))
    return 0
