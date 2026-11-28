"""Synthetic Ollama HTTP responses exercise the real transport and desktop controls."""
import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from zivra.ai.conversation import Turn, messages
from zivra.ai.ollama import Ollama
from zivra.ui.ai_chat import ChatPage


def pump(app, predicate):
    end = time.monotonic() + 5
    while not predicate() and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)
    assert predicate()


@pytest.fixture
def setup():
    app = QApplication.instance() or QApplication([])
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            assert self.path == "/api/tags"
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"models":[{"name":"test"},{"name":"proxy","remote_model":"remote"}]}')

        def do_POST(self):
            assert self.path == "/api/chat"
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append(body)
            self.send_response(200)
            self.end_headers()
            query = body["messages"][-1]["content"]
            if query == "stall":
                time.sleep(2)
                return
            if query == "malformed":
                self.wfile.write(b'{}\n')
                return
            self.wfile.write(b'{"done":false,"message":{"content":"open "}}\n')
            if query != "interrupted":
                self.wfile.write(b'{"done":true,"message":{"content":"spotify"}}\n')

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    page = ChatPage(provider=Ollama(port=server.server_port))
    try:
        page.refresh.click()
        pump(app, lambda: not page.busy)
        assert page.models.count() == 1
        yield app, page, requests
    finally:
        page.provider.cancel()
        page.close()
        server.shutdown()
        server.server_close()
        thread.join()


def test_streaming_sessions_and_retry(setup):
    app, page, requests = setup
    for question in ("hello", "continue"):
        page.entry.setPlainText(question)
        page.send.click()
        pump(app, lambda: not page.busy)
    assert page.session.turns[-1].answer == "open spotify"
    assert [m["role"] for m in requests[-1]["messages"]] == ["system", "user", "assistant", "user"]
    page.retry.click()
    pump(app, lambda: not page.busy)
    assert len(page.session.turns) == 2
    assert requests[-1] == requests[-2]
    page.new.click()
    assert not page.session.turns
    page.chats.setCurrentIndex(0)
    assert "open spotify" in page.log.toPlainText()


@pytest.mark.parametrize("query", ["interrupted", "malformed", "stall"])
def test_failure_is_retryable(setup, query):
    app, page, requests = setup
    page.timeout.setValue(1)
    page.entry.setPlainText(query)
    page.send.click()
    pump(app, lambda: not page.busy)
    assert page.status.text()
    assert not page.session.turns
    assert page.entry.toPlainText() == query and page.send.isEnabled()


def test_stop_active_request(setup):
    app, page, requests = setup
    page.entry.setPlainText("stall")
    page.send.click()
    pump(app, lambda: bool(requests))
    page.stop.click()
    pump(app, lambda: not page.busy)
    assert "stopped" in page.status.text()
    assert not page.session.turns


def test_context_keeps_only_whole_recent_turns():
    turns = [Turn("a" * 200, "b"), Turn("second", "answer")]
    assert [m["content"] for m in messages("system", turns, "next", 100)] == [
        "system", "second", "answer", "next"]
    with pytest.raises(ValueError):
        messages("system", [], "é" * 80, 100)
