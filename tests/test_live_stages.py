from zivra.ai.acceptance import live
from zivra.ai.ollama import Ollama
from zivra.ai.setup import report


def test_live_failure_does_not_hide_independent_memory_stage():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    result = live("missing", "missing", Ollama(port=1), stages=["chat", "memory"])
    assert [(e["stage"], e["status"]) for e in result["events"]] == [("chat", "failed"), ("memory", "passed")]
    assert not result["ai_gate"]["verified"] and not result["passed"]


def test_setup_lists_hardware_and_capability_choices(tmp_path):
    text = report(tmp_path)
    for item in ("Available RAM", "all-minilm", "qwen2.5vl", "Programming", "CLI"):
        assert item in text
