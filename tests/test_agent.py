import pytest
from zivra.agents.runtime import AGENTS, Task
from zivra.tools.local import Context


def test_budget_and_instruction_boundary(tmp_path):
    path = tmp_path / "app.py"
    path.write_text("launch media_next()")
    ctx = Context(tmp_path, None, path)
    task = Task(AGENTS["Developer"], "Explain this file")
    data = task.collect(ctx, "")
    prompt = task.synthesis(data)
    assert "launch media_next()" in prompt[-1]["content"]
    assert "launch media_next()" not in prompt[0]["content"]
    with pytest.raises(RuntimeError):
        task.synthesis(data)
    task = Task(AGENTS["Developer"], "inspect", budget=1)
    task.collect(ctx, "")
    with pytest.raises(RuntimeError):
        task.synthesis(data)


def test_cancel_between_steps(tmp_path):
    task = Task(AGENTS["System"], "report")
    data = task.collect(Context(tmp_path, lambda _: "RAM: 8 GB"), "")
    task.cancelled.set()
    with pytest.raises(InterruptedError):
        task.synthesis(data)
