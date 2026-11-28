from datetime import datetime
from threading import Event
import pytest

from zivra.agents.checkpoints import Checkpoints
from zivra.ai.orchestration import Objective, Request, Source
from zivra.productivity.routines import Routines
from zivra.tools.local import Context


def test_startup_recovery_consumes_claim_without_replay(tmp_path):
    store = Routines(tmp_path)
    store.save("brief", ["Local date"])
    store.schedule("brief", "Once", "2026-01-01 09:00")
    now = datetime(2026,1,2)
    occurrence = store.claim_due(now)
    assert store.recover_interrupted() == 1
    assert store.history()[0][-1] == "Interrupted"
    assert store.recover_interrupted() == 0 and store.claim_due(now) is None
    with pytest.raises(ValueError, match="consumed"):
        store.run(list(occurrence.steps), None, Event(), occurrence=occurrence)
    assert store.run(["Local date"], None, Event())


def test_snapshot_resume_spends_only_fresh_read_grants(tmp_path):
    saved = Checkpoints(tmp_path)
    request = Request("Inspect docs and system", frozenset({Source.KNOWLEDGE, Source.SYSTEM}), temporary=False)
    task = Objective(request)
    task.read(task.next_step, Context(tmp_path, None))
    saved.save(task, None)
    fresh = Objective(request)
    saved.resume(task.id, fresh, None)
    assert fresh.id != task.id and fresh.cursor == 1 and fresh.next_step.name == "system.status"
    with pytest.raises(PermissionError):
        saved.resume(task.id, Objective(Request("other", model="tag")), None)
    with pytest.raises(PermissionError):
        saved.save(Objective(Request("create task: title", temporary=False)), None)
    saved.remove(task.id)
    assert not saved.entries()


def test_review_quotes_and_unsupported_claims(tmp_path):
    task = Objective(Request("test", frozenset({Source.SYSTEM}), "fixture"))
    task.read(task.next_step, Context(tmp_path, lambda _: "Memory pressure low"))
    step = task.next_step
    task.model_input(step)
    task.complete(step, 'Observed "Memory pressure low" [E1]\n"Machines melted" [E1]\nOrchids flourish [E1]\nUncited')
    for label in ("Direct quote in E1", "Quote missing", "Potentially unsupported", "Missing citation"):
        assert label in task.citation_review


def test_schedule_review_must_match_at_commit(tmp_path):
    store = Routines(tmp_path)
    store.save("brief", ["Open tasks"])
    store.save("brief", ["System report"], replace=True)
    with pytest.raises(ValueError, match="changed"):
        store.schedule("brief", "Once", "2026-01-01 09:00", reviewed=["Open tasks"])
    assert not store.schedules()


def test_restore_saved_read_prefix_under_fresh_grants(tmp_path):
    store = Checkpoints(tmp_path)
    request = Request("review",frozenset({Source.KNOWLEDGE,Source.SYSTEM}),temporary=False)
    old = Objective(request)
    old.read(old.next_step, Context(tmp_path,None))
    store.save(old,None)
    new = Objective(request)
    store.resume(old.id, new, None)
    assert new.id != old.id and new.cursor == 1 and new.next_step.name == "system.status"
    new.read(new.next_step,Context(tmp_path,lambda _: "RAM 48%"))
    assert new.status == "completed"
