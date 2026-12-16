from training import plan
from training.schedule import Task, sync
from training.schedule.markdown import MarkdownBackend
from training.schedule.remctl import to_task

WEEK = plan.parse_week("""# W48

## Monday, 2026-11-23

### Recovery Run Z1 — 25min 🏃

- **Intensity:** strikt Z1
<!-- lint-allow: kraft-travel — x -->
- `@workout run time:25min@hr:125-138`
- ⌚ BRUSTGURT!

### Abends: Kraft Tag 1 — Drücken — 30min 🏋️

- 💪 **Kraft Tag 1** (S.130)

## Tuesday, 2026-11-24

### Schwelle Z3 — 45min ⚡

- 3×6min Z3
- @workout run time:45min

### ~~Rad — 40min~~ 🚴

## Wednesday, 2026-11-25

### Ruhetag — - 🛌
""", 2026, 48)


class FakeBackend:
    name = "fake"

    def __init__(self, tasks):
        self.tasks, self.calls = tasks, []

    def list(self, **_):
        return self.tasks

    def add(self, t):
        self.calls.append(("add", t.title))
        return t

    def update(self, task_id, **kw):
        self.calls.append(("update", task_id, {k: v for k, v in kw.items() if v is not None}))

    def complete(self, task_id):
        self.calls.append(("done", task_id))

    def delete(self, task_id):
        self.calls.append(("delete", task_id))


def test_desired_tasks_from_plan():
    want = sync.desired(WEEK, "training")
    assert [(t.date, t.title) for t in want] == [
        ("2026-11-23", "🏃 Recovery Run Z1 — 25min"),
        ("2026-11-23", "🏋️ Abends: Kraft Tag 1 — Drücken — 30min"),
        ("2026-11-24", "⚡ Schwelle Z3 — 45min"),
    ]   # cancelled 🚴 and 🛌 rest day: no task
    assert want[0].notes == "Intensity: strikt Z1\n⌚ BRUSTGURT!\n@workout run time:25min@hr:125-138"
    assert want[0].tags == ["training"]


def test_diff_in_sync_is_empty():
    have = [Task(**{**t.__dict__, "id": str(i)}) for i, t in enumerate(sync.desired(WEEK, "training"))]
    assert not sync.diff(WEEK, have, "training")


def test_diff_moves_renames_adds_and_deletes_but_never_touches_done():
    have = [
        Task(id="1", title="⚡ Schwelle Z3 — 45min", date="2026-11-25", tags=["training"],
             notes="3×6min Z3\n@workout run time:45min"),                       # moved day -> date update
        Task(id="2", title="💪 Kraft Tag 1: Drücken", date="2026-11-23", tags=["training"]),  # same day+Tag -> rename
        Task(id="3", title="🏃 Recovery Run Z1 — 25min", date="2026-11-23", tags=["training"], done=True),
        Task(id="4", title="🚴 Rad — 40min", date="2026-11-24", tags=["training"]),          # cancelled -> delete
        Task(id="5", title="👟 Training Planen", date="2026-11-23", tags=["chore"]),          # other tag: ignored
        Task(id="6", title="🏃 Alt", date="2026-11-16", tags=["training"]),                  # other week: ignored
    ]
    d = sync.diff(WEEK, have, "training")
    assert d.add == []
    assert [(t.id, sorted(ch)) for t, ch in d.update] == [("1", ["date"]), ("2", ["notes", "title"])]
    assert [t.id for t in d.delete] == ["4"]

    be = FakeBackend(have)
    sync.apply(d, be)
    assert be.calls == [("update", "1", {"date": "2026-11-24"}),
                        ("update", "2", {"title": "🏋️ Abends: Kraft Tag 1 — Drücken — 30min",
                                         "notes": "💪 Kraft Tag 1 (S.130)"}),
                        ("delete", "4")]


def test_remctl_json_to_task():
    t = to_task({"id": 1837, "title": "⚡ X", "dueDate": "2026-12-01T00:00:00", "allDay": True, "tags": ["training"],
                 "completed": True, "completionDate": "2026-12-01T18:02:11.1"})
    assert (t.id, t.date, t.time, t.done, t.done_date) == ("1837", "2026-12-01", None, True, "2026-12-01")
    assert to_task({"id": 1, "title": "x", "dueDate": "2026-12-07T06:30:00", "allDay": False}).time == "06:30"


def test_diff_title_match_prefers_same_day():
    # Footwork Di (done) + Fr (open): the open Fr task must not be moved onto Di
    want = [t for t in sync.desired(WEEK, "training")]
    tue = next(t for t in want if t.date == "2026-11-24")
    other = Task(id="9", title=tue.title, date="2026-11-25", notes=tue.notes, tags=["training"])
    done = Task(id="8", title=tue.title, date="2026-11-24", notes=tue.notes, tags=["training"], done=True)
    d = sync.diff(WEEK, [other, done] + [Task(**{**t.__dict__, "id": str(i)}) for i, t in enumerate(want) if t is not tue],
                  "training")
    assert all(h.id != "9" or "date" not in ch for h, ch in d.update)


def test_todo_json_to_task():
    from training.schedule.todo import to_task as todo_task
    t = todo_task({"id": 42, "title": "⚡ X", "due": "2026-12-01T12:00:00+01:00", "labels": ["training"],
                   "note": "a\n@workout run time:45min", "done": True, "done_at": "2026-12-01T18:02:11+01:00"})
    assert (t.id, t.date, t.time, t.done, t.done_date, t.tags) == ("42", "2026-12-01", None, True, "2026-12-01", ["training"])
    assert t.notes.endswith("@workout run time:45min")
    assert todo_task({"id": 1, "title": "x", "due": "2026-12-07T06:30:00+01:00"}).time == "06:30"
    assert todo_task({"id": 2, "title": "x", "due": None}).date is None


def test_todo_backend_passes_title_literally_and_note_on_stdin(monkeypatch):
    from training.schedule import todo
    calls = []

    def fake_run(args, stdin=None):
        calls.append((args, stdin))
        return '{"id": 7}'
    monkeypatch.setattr(todo, "_run", fake_run)
    be = todo.TodoBackend("Training", "training")
    t = be.add(Task(title="🏃 Lauf So 03:00 +x — 30min", date="2026-12-20", time="07:00", notes="n1\nn2"))
    args, stdin = calls[0]
    assert args[:3] == ["add", "--literal", "🏃 Lauf So 03:00 +x — 30min"]
    assert ["--due", "2026-12-20 07:00"] == args[args.index("--due"):args.index("--due") + 2]
    assert stdin == "n1\nn2" and t.id == "7" and t.tags == ["training"]
    be.update("7", notes="")
    assert calls[-1] == (["edit", "7", "--no-note"], None)
    be.update("7", title="T", date="2026-12-21")
    assert calls[-1] == (["edit", "7", "--literal", "T", "--due", "2026-12-21"], None)


def test_markdown_backend_is_empty():
    assert MarkdownBackend().list(done=True) == []
