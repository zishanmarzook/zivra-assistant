from datetime import datetime
import pytest
from zivra.productivity.tasks import Tasks


def test_subtasks_completion_search_and_due(tmp_path):
    store = Tasks(tmp_path)
    root = store.add("Study trees", "CS", "High", "2026-11-28 12:00", remind=True)
    sub = store.add("Review traversal", parent=root)
    assert store.rows("CS")[0][0] == root
    with pytest.raises(ValueError):
        store.add("nested", parent=sub)
    assert not store.due(datetime(2026,11,28,11))
    assert store.due(datetime(2026,11,28,12)) == ["Study trees"]
    assert not store.due(datetime(2026,11,29))
    store.complete(sub, True)
    assert store.rows("traversal")[0][-1]
    store.remove(root)
    assert not store.rows()


def test_manual_workflow_validation_and_cancellation(tmp_path):
    from threading import Event
    from zivra.productivity.routines import Routines
    store = Routines(tmp_path)
    steps = ["System report", "Open tasks"]
    store.save("Morning", steps)
    assert store.all() == [("Morning", steps)]
    with pytest.raises(ValueError):
        store.save("bad", ["shell"])
    cancel = Event()
    def dispatch(intent):
        cancel.set()
        return "metrics"
    result = store.run(steps, dispatch, cancel)
    assert "metrics" in result and "Stopped before Open tasks" in result


def test_schedule_claim_coalesces_offline_period_and_prevents_replay(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from zivra.productivity.routines import Routines
    store = Routines(tmp_path)
    store.save("Morning", ["Open tasks"])
    store.schedule("Morning","Daily","2026-11-01 09:30")
    now = datetime(2026,11,28,11)
    with ThreadPoolExecutor(max_workers=2) as pool:
        claims = list(pool.map(store.claim_due, [now, now]))
    assert sum(x is not None for x in claims) == 1
    assert store.schedules()[0][3] == "2026-11-29 09:30"
    store.save("Morning", ["System report"], replace=True)
    assert store.schedules()[0][-1] == 0
    store.schedule("Morning","Once","2026-11-27 10:00")
    claim = store.claim_due(now)
    with pytest.raises(ValueError):
        store.set_enabled(claim.schedule, True)
    assert store.claim_due(now) is None
    store.remove("Morning")
    assert store.schedules() == []


def test_recurring_reminder_survives_restart_and_coalesces_missed_days(tmp_path):
    store = Tasks(tmp_path)
    store.add("Study", due="2026-11-01 09:00", remind=True, repeat_days=7)
    now = datetime(2026,11,28,12)
    assert store.due(now) == ["Study"]
    reopened = Tasks(tmp_path)
    assert not reopened.due(now)
    assert reopened.rows()[0][5] == "2026-11-29 09:00"


def test_parameterized_workflow_conditions_and_registry_validation(tmp_path):
    from threading import Event
    from zivra.productivity.routines import Routines
    store = Routines(tmp_path)
    step = {"label":"Search knowledge", "query":"trees", "when":"If open tasks"}
    store.save("Study", [step])
    assert "condition unmet" in store.run([step], None, Event())
    Tasks(tmp_path).add("Read")
    assert "No matching passages" in store.run([step], None, Event())
    with pytest.raises(ValueError):
        store.save("unsafe", [dict(step, path="../private")])
