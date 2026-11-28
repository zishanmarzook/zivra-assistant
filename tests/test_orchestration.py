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
