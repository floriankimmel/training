import pytest
from garmin_fit_sdk import Decoder, Stream

from training import plan, workout, workout_fit
from training.workout import Repeat, Step, WorkoutError

INTERVALS = ("@workout run warmup=time:12min@hr:119-129 "
             "3x(work=time:6min@hr:153-160;rec=time:2min@hr:125-142) cooldown=time:11min@hr:119-129")


def test_parse_intervals():
    w = workout.parse(INTERVALS)
    assert w.sport == "run"
    assert w.segments[0] == Step("warmup", "time", 720, "hr", 119, 129)
    assert w.segments[1] == Repeat(3, (Step("active", "time", 360, "hr", 153, 160),
                                       Step("recovery", "time", 120, "hr", 125, 142)))
    assert w.segments[2].intensity == "cooldown"
    assert w.minutes() == 12 + 3 * 8 + 11


@pytest.mark.parametrize("spec,minutes", [
    ("@workout run time:25min@hr:125-138", 25),
    ("@workout run time:4:30", 4.5),
    ("@workout run 1x(time:45min)", 45),
    ("@workout run time:30min@hr:125-138 6x(time:20s@hr:150-170 time:90s@hr:119-138)", 41),  # legacy spaces
    ("@workout bike time:20min@hr:100-125 time:20min@hr:100-125", 40),
    ("@workout run dist:1km@pace:6:30-7:00 open", 0),
])
def test_parse_variants(spec, minutes):
    assert workout.parse(spec).minutes() == minutes


def test_pace_and_dist():
    s = workout.parse("@workout run dist:400m@pace:4:10-3:55").segments[0]
    assert (s.goal, s.amount, s.alert, s.low, s.high) == ("dist", 400, "pace", 235, 250)


@pytest.mark.parametrize("spec", [
    "@workout run 55min@hr:125-142",          # goal without time:/dist:
    "@workout swim time:30min",
    "@workout run time:30min@power:200-250",
    "@workout run tempo=time:10min",
    "@workout run time:30",
    "@workout run",
])
def test_parse_rejects(spec):
    with pytest.raises(WorkoutError):
        workout.parse(spec)


def _decode(blob: bytes, tmp_path) -> dict:
    f = tmp_path / "w.fit"
    f.write_bytes(blob)
    msgs, errors = Decoder(Stream.from_file(str(f))).read()
    assert errors == []
    return msgs


def test_encode_round_trip(tmp_path):
    msgs = _decode(workout_fit.encode(workout.parse(INTERVALS), "12-07 Intervalle Z4", "2026-12-07"), tmp_path)
    assert msgs["file_id_mesgs"][0]["type"] == "workout"
    wk = msgs["workout_mesgs"][0]
    assert (wk["sport"], wk["wkt_name"], wk["num_valid_steps"]) == ("running", "12-07 Intervalle Z4", 5)
    st = msgs["workout_step_mesgs"]
    assert [s["intensity"] for s in st[:3]] == ["warmup", "active", "recovery"]
    assert st[0]["duration_time"] == 720
    assert (st[0]["custom_target_heart_rate_low"], st[0]["custom_target_heart_rate_high"]) == (219, 229)  # bpm+100
    assert (st[3]["duration_type"], st[3]["duration_step"], st[3]["repeat_steps"]) == ("repeat_until_steps_cmplt", 1, 3)
    assert st[4]["intensity"] == "cooldown"


def test_encode_pace_dist_open(tmp_path):
    w = workout.parse("@workout run dist:1km@pace:4:00-5:00 open")
    st = _decode(workout_fit.encode(w, "x", "2026-12-07"), tmp_path)["workout_step_mesgs"]
    assert st[0]["duration_distance"] == 1000
    assert (st[0]["custom_target_speed_low"], st[0]["custom_target_speed_high"]) == (3.333, 4.167)  # 5:00 / 4:00
    assert (st[1]["duration_type"], st[1]["target_type"]) == ("open", "open")


def test_encode_is_deterministic():
    w = workout.parse(INTERVALS)
    assert workout_fit.encode(w, "a", "2026-12-07") == workout_fit.encode(w, "a", "2026-12-07")


WEEK = plan.parse_week("""# W50

## Monday, 2026-12-07

### Recovery Run Z1 — 25min 🏃

- `@workout run time:25min@hr:125-138`

### Kraft Tag 1 — Drücken — 30min 🏋️

- S.109

## Tuesday, 2026-12-08

### ~~Rad — 40min~~ 🚴

- `@workout bike time:40min`

## Wednesday, 2026-12-09

### Intervalle Z4 — 49min ⚡

- `@workout run warmup=time:12min@hr:119-129 3x(work=time:6min@hr:153-160;rec=time:2min@hr:125-142) cooldown=time:11min@hr:119-129`
""", 2026, 50)


def test_export_week_mirrors_plan(tmp_path):
    (tmp_path / "2026-12-08-rad.fit").write_bytes(b"old")          # cancelled since -> deleted
    (tmp_path / "2026-12-14-next-week.fit").write_bytes(b"keep")   # other week -> untouched
    d, errors = workout_fit.export_week(WEEK, tmp_path)
    assert errors == []
    assert sorted(d.write) == ["2026-12-07-recovery-run-z1.fit", "2026-12-09-intervalle-z4.fit"]
    assert d.delete == ["2026-12-08-rad.fit"]
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "2026-12-07-recovery-run-z1.fit", "2026-12-09-intervalle-z4.fit", "2026-12-14-next-week.fit"]
    again, _ = workout_fit.export_week(WEEK, tmp_path)
    assert not again                                                 # unchanged -> nothing rewritten


def test_export_week_dry_run_writes_nothing(tmp_path):
    d, _ = workout_fit.export_week(WEEK, tmp_path, dry_run=True)
    assert d and list(tmp_path.iterdir()) == []


def test_export_week_unparseable_writes_nothing(tmp_path):
    bad = plan.parse_week("""# W50

## Monday, 2026-12-07

### Lauf Z2 — 45min 🏃

- `@workout run 45min@hr:125-142`
""", 2026, 50)
    d, errors = workout_fit.export_week(bad, tmp_path)
    assert not d and "time:/dist:" in errors[0]
    assert list(tmp_path.iterdir()) == []
