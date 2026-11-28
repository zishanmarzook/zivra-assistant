import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import time
from PySide6.QtCore import QThread
from PySide6.QtWidgets import QApplication
import pytest
from zivra.config import Settings
from zivra.ui.main_window import MainWindow, PAGES
from zivra.ui.instance import Instance


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def pump(app, condition, timeout=10):
    deadline = time.monotonic() + timeout
    while not condition() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert condition(), "Qt worker did not complete"


def finish(window, app):
    window.timer.stop()
    pump(app, lambda: not window.jobs)
    window.quitting = True
    window.close()


def test_desktop_command_metrics_and_privacy_controls(app, tmp_path):
    window = MainWindow(Settings(tmp_path))
    try:
        window.show()
        assert window.pages.count() == len(PAGES)
        for row in range(len(PAGES)):
            window.navigation.setCurrentRow(row)
            app.processEvents()
            assert window.pages.currentIndex() == row
        window.submit("system status")
        pump(app, lambda: not window.jobs)
        assert "RAM:" in window.chat.toPlainText()
        assert "Disk free:" in window.monitor_text.text()
        window.settings.set("remember_history", True)
        window.history_check.setChecked(True)
        window.submit("help")
        pump(app, lambda: not window.jobs)
        assert window.settings.history()
        window.history_check.setChecked(False)
        assert not window.settings.history()
        window.clear_chat()
        assert not window.chat.toPlainText()
    finally:
        finish(window, app)


def test_worker_callback_runs_on_ui_thread(app, tmp_path):
    window = MainWindow(Settings(tmp_path))
    threads = []
    try:
        window.start_job(lambda: QThread.currentThread(), lambda worker, error: threads.append((worker, QThread.currentThread())))
        pump(app, lambda: bool(threads))
        assert threads[0][0] != app.thread()
        assert threads[0][1] == app.thread()
    finally:
        finish(window, app)


def test_second_instance_only_restores_window(app, tmp_path):
    restored = []
    first = Instance(tmp_path)
    second = Instance(tmp_path)
    try:
        assert first.acquire(lambda: restored.append(True))
        assert not second.acquire(lambda: None)
        pump(app, lambda: bool(restored))
    finally:
        first.close()


def test_agent_system_workspace_reports_real_steps(app, tmp_path):
    window = MainWindow(Settings(tmp_path))
    try:
        page = window.agents
        page.agent.setCurrentText("System")
        page.request.setText("Inspect system")
        page.run.click()
        pump(app, lambda: page.task is None)
        assert page.status.text() == "Completed"
        assert "Completed system.status" in page.timeline.toPlainText()
        assert "RAM:" in page.output.toPlainText()
    finally:
        finish(window, app)


def test_voice_transcript_requires_submission(app, tmp_path, monkeypatch):
    window = MainWindow(Settings(tmp_path))
    try:
        monkeypatch.setattr("zivra.voice.listen_once", lambda: "system status")
        window.listen()
        pump(app, lambda: not window.foreground_busy)
        assert window.transcription.text() == "system status"
        assert not window.chat.toPlainText()
    finally:
        finish(window, app)


def test_memory_review_checkpoint_and_resume(app, tmp_path):
    from zivra.ai.conversation import Turn
    window = MainWindow(Settings(tmp_path))
    try:
        window.show()
        window.navigation.setCurrentRow(PAGES.index("Memory"))
        memory = window.memory
        pump(app, lambda: memory.isEnabled())
        assert not memory.enabled.isChecked()
        window.ai.session.turns.append(Turn("I prefer Rust.", "Understood."))
        memory.propose()
        assert memory.title.text() == "I prefer Rust."
        memory.enabled.click()
        pump(app, lambda: memory.isEnabled() and not window.jobs)
        assert not memory.store.records()
        memory.capture()
        memory.save()
        pump(app, lambda: memory.isEnabled() and memory.list.count() == 1)
        memory.list.setCurrentRow(0)
        memory.open_chat()
        assert window.ai.session.turns == [Turn("I prefer Rust.", "Understood.")]
        assert window.navigation.currentItem().text() == "AI Chat"
    finally:
        finish(window, app)


def test_command_centre_reviewed_sources_and_rejection(app, tmp_path, monkeypatch):
    window = MainWindow(Settings(tmp_path))
    try:
        centre = window.centre
        from zivra.ai.orchestration import Source
        from zivra.productivity.tasks import Tasks
        centre.goal.setText("create task: review")
        centre.sources[Source.SYSTEM].click()
        centre.preview.click()
        assert centre.run.isEnabled()
        monkeypatch.setattr(window, "confirm", lambda _: False)
        centre.run.click()
        pump(app, lambda: not centre.busy)
        assert centre.task.status == "failed"
        assert "RAM:" in centre.report.toPlainText()
        assert not Tasks(tmp_path).rows()
    finally:
        finish(window, app)


def test_screen_preview_discards_on_navigation_without_sending(app, tmp_path):
    from PySide6.QtGui import QPixmap
    window = MainWindow(Settings(tmp_path))
    try:
        window.show()
        window.navigation.setCurrentRow(PAGES.index("Screen"))
        page = window.screen_page
        pixmap = QPixmap(100, 80)
        pixmap.fill()
        page.set_image(pixmap)
        assert page.jpeg and not page.ask.isEnabled() and page.provider.reply is None
        window.navigation.setCurrentRow(0)
        assert not page.jpeg and not page.delay.isActive()
    finally:
        finish(window, app)


def test_compact_is_explicit_and_preserves_full_chat_draft(app, tmp_path):
    window = MainWindow(Settings(tmp_path))
    try:
        assert window.compact is None
        window.open_compact()
        compact = window.compact
        assert compact.isVisible() and not compact.pin.isChecked()
        window.ai.models.addItem("fixture")
        window.ai.entry.setPlainText("draft")
        compact.entry.setText("another question")
        compact.submit()
        assert window.ai.entry.toPlainText() == "draft" and not window.ai.busy
        compact.close()
        assert not compact.timer.isActive()
    finally:
        finish(window, app)


def test_smoke_startup_reports_corrupt_profile_and_releases_lock(tmp_path, monkeypatch, app, capsys):
    from zivra.__main__ import main
    path = tmp_path/"settings.sqlite3"
    original = b"unreadable synthetic store" * 32
    path.write_bytes(original)
    monkeypatch.setenv("ZIVRA_DATA_DIR", str(tmp_path))
    assert main(["--smoke-test"]) == 1
    assert "restoring a backup" in capsys.readouterr().err
    assert path.read_bytes() == original and not (tmp_path/"instance.lock").exists()
