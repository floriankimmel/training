from datetime import date

from training import verify
from training.schedule import Task

SINCE, UNTIL = date(2026, 11, 16), date(2026, 11, 22)


def r(title: str, due: str, done: str | None = None) -> Task:
    return Task(title=title, date=due, done=done is not None, done_date=done[:10] if done else None,
                tags=["training"])


def test_ticked_bike_without_fit_is_a_gap():
    rem = [r("🏃 Lauf flach Z1 — 35min", "2026-11-16", "2026-11-16T13:26:26"),
           r("🚴 Radtraining aerob — 60min", "2026-11-17", "2026-11-17T14:48:59")]
    checked, out, _ = verify.gaps(rem, [("2026-11-16", "running")], SINCE, UNTIL, "training")
    assert checked == 2
    assert out == ["2026-11-17 🚴 Radtraining aerob — 60min (completed 2026-11-17, no cycling activity)"]


def test_late_activity_matches_completion_day_and_strength_is_generic():
    rem = [r("🏃🏃 Langer Lauf — 40min", "2026-11-15", "2026-11-16T07:00:00"),
           r("💪 Kraft Tag 3: Ziehen", "2026-11-20", "2026-11-20T21:58:25")]
    acts = [("2026-11-16", "running"), ("2026-11-20", "generic")]
    assert verify.gaps(rem, acts, date(2026, 11, 15), UNTIL, "training") == (2, [], [])


def test_one_activity_backs_one_reminder_and_open_or_footwork_ignored():
    rem = [r("🏃 Lauf A — 30min", "2026-11-18", "2026-11-18T12:00:00"),
           r("⚡ Strides — 35min", "2026-11-18", "2026-11-18T13:00:00"),
           r("🦶 Footwork — Fußkräftigung", "2026-11-18", "2026-11-18T20:00:00"),
           r("🏃 Recovery — 25min", "2026-11-19")]
    checked, out, _ = verify.gaps(rem, [("2026-11-18", "running")], SINCE, UNTIL, "training")
    assert checked == 2 and len(out) == 1


def test_unmatched_task_after_last_import_is_pending():
    rem = [r("🏃 Easy — 25min", "2026-11-18", "2026-11-18T21:40:00"),
           r("🏃 Recovery — 25min", "2026-11-17", "2026-11-17T21:40:00")]
    checked, out, pending = verify.gaps(rem, [], SINCE, UNTIL, "training", imported=date(2026, 11, 18))
    assert checked == 2
    assert [x[:10] for x in out] == ["2026-11-17"] and [x[:10] for x in pending] == ["2026-11-18"]
    _, out, pending = verify.gaps(rem, [], SINCE, UNTIL, "training", imported=date(2026, 11, 19))
    assert len(out) == 2 and pending == []


def test_last_import_reads_stamp(tmp_path):
    p = tmp_path / "stamp"
    assert verify.last_import(p) is None
    p.write_text("2026-11-18T10:00:00\n")
    assert verify.last_import(p) == date(2026, 11, 18)
