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
