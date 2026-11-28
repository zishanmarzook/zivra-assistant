import pytest
from zivra.ai.orchestration import Objective, Request, Source
from zivra.tools.local import Context


def test_sequential_plan_sources_and_model_budget(tmp_path):
    task = Objective(Request("Compare project and documents", frozenset({Source.PROJECT,Source.KNOWLEDGE}), "fixture"))
    (tmp_path/"sample.js").write_text("function overview(){}")
    ctx = Context(tmp_path, None, tmp_path)
    for _ in range(2):
        task.read(task.next_step, ctx)
    step = task.next_step
    prompt = task.model_input(step)
    assert "sample.js" in prompt[-1]["content"]
    assert "Research · knowledge.search" in prompt[-1]["content"]
    task.complete(step, "answer")
    assert task.status == "completed" and len(task.events) == 6
    with pytest.raises(RuntimeError):
        task.model_input(step)


def test_permission_replay_cancel_and_partial_failure(tmp_path):
    with pytest.raises(PermissionError):
        Objective(Request("remember", frozenset({Source.MEMORY})))
    task = Objective(Request("create task: review notes"))
    step = task.next_step
    with pytest.raises(PermissionError):
        task.action(step, lambda _: pytest.fail(), False)
    assert task.status == "failed"
    with pytest.raises(RuntimeError):
        task.action(step, lambda _: pytest.fail(), True)
    task = Objective(Request("documents and memories", frozenset({Source.KNOWLEDGE,Source.MEMORY}), temporary=False))
    ctx = Context(tmp_path,None)
    task.read(task.next_step, ctx)
    with pytest.raises(PermissionError):
        task.read(task.next_step, ctx)
    assert task.status == "failed" and len(task.evidence) == 1
    other = Objective(Request("create task: review notes"))
    other.cancelled.set()
    with pytest.raises(InterruptedError):
        other.action(other.next_step, lambda _: pytest.fail(), True)


def test_retry_preserves_prior_evidence_and_never_exceeds_budget(tmp_path):
    task = Objective(Request("inspect my project", frozenset({Source.PROJECT})))
    ctx = Context(tmp_path, None, None)
    for attempt in range(2):
        with pytest.raises(ValueError):
            task.read(task.next_step, ctx)
        if attempt == 0:
            task.retry_read()
    with pytest.raises(RuntimeError):
        task.retry_read()
    assert task.status == "failed" and not task.evidence


def test_unselected_source_hints_never_grant_read_access():
    task = Objective(Request("inspect my private memory and documents", model="fixture"))
    assert task.allowed == {"inference.local"}
    assert len(task.plan) == 1


def test_objective_deadline_prevents_approved_write():
    task = Objective(Request("create task: test"))
    task.deadline = task.started
    with pytest.raises(TimeoutError):
        task.action(task.next_step, lambda _: pytest.fail(), True)


def test_changed_workflow_requires_new_approval(tmp_path):
    from zivra.productivity.routines import Routines
    store = Routines(tmp_path)
    store.save("brief", ["Open tasks"])
    task = Objective(Request("run workflow: brief"))
    task.preview_workflow(task.next_step, store)
    store.save("brief", ["System report"], replace=True)
    with pytest.raises(ValueError, match="changed"):
        task.run_workflow(task.next_step, store, lambda _: pytest.fail(), True)
    assert task.status == "failed"
    task = Objective(Request("run workflow: brief"))
    task.preview_workflow(task.next_step, store)
    task.run_workflow(task.next_step, store, lambda _: "metrics", True)
    assert task.status == "completed" and "metrics" in task.result


def test_reviewer_flags_invalid_evidence_ids(tmp_path):
    task = Objective(Request("report",frozenset({Source.SYSTEM}),"fixture"))
    task.read(task.next_step, Context(tmp_path, lambda _: "RAM: 8 GB"))
    step = task.next_step
    assert "[E1]" in task.model_input(step)[-1]["content"]
    task.complete(step, "Claim [E9]")
    assert "Unknown evidence references: E9" == task.citation_review


def test_temp_mode_blocks_indirect_workflow_memory_access(tmp_path):
    from zivra.productivity.routines import Routines
    store = Routines(tmp_path)
    store.save("notes", [{"label":"Search saved memory","query":"geometry"}])
    task = Objective(Request("run workflow: notes"))
    with pytest.raises(PermissionError, match="temporary"):
        task.preview_workflow(task.next_step, store)
    assert task.status == "failed"
