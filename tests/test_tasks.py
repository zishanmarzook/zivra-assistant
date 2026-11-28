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
