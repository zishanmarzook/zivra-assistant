"""Agent operations and evidence stay visible independently of model output."""
from pathlib import Path
from time import monotonic

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QSplitter, QVBoxLayout, QWidget)

from zivra.agents.runtime import AGENTS, Task
from zivra.ai.ollama import Ollama
from zivra.tools.local import Context


class AgentPage(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.task = None
        self.selection = None
        self.provider = Ollama(self)
        self.provider.delta.connect(self.delta)
        self.provider.finished.connect(self.provider_done)
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.agent = QComboBox()
        self.agent.addItems(AGENTS)
        row.addWidget(self.agent)
        self.choose = QPushButton()
        row.addWidget(self.choose)
        self.target = QLabel()
        self.target.setTextFormat(Qt.TextFormat.PlainText)
        row.addWidget(self.target, 1)
        self.instructions = QLabel()
        self.instructions.setWordWrap(True)
        layout.addWidget(self.instructions)
        self.request = QLineEdit(placeholderText="Task or question")
        self.request.setMaxLength(512)
        layout.addWidget(self.request)
        self.filter = QLineEdit(placeholderText="Optional filename filter")
        self.filter.setMaxLength(128)
        layout.addWidget(self.filter)
        self.summarize = QCheckBox("Generate a report with the model selected in AI Chat")
        layout.addWidget(self.summarize)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.run = QPushButton("Run task")
        self.stop = QPushButton("Cancel")
        self.stop.setEnabled(False)
        row.addWidget(self.run)
        row.addWidget(self.stop)
        self.status = QLabel("Ready")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        row.addWidget(self.status, 1)
        split = QSplitter(Qt.Orientation.Vertical)
        layout.addWidget(split, 1)
        self.timeline = QPlainTextEdit(readOnly=True, placeholderText="Operational timeline")
        self.output = QPlainTextEdit(readOnly=True, placeholderText="Collected evidence and final report")
        split.addWidget(self.timeline)
        split.addWidget(self.output)
        split.setSizes([110, 270])
        self.agent.currentTextChanged.connect(self.changed)
        self.choose.clicked.connect(self.select)
        self.run.clicked.connect(self.start)
        self.stop.clicked.connect(self.cancel)
        self.changed()

    def changed(self):
        name = self.agent.currentText()
        self.selection = None
        self.choose.setVisible(name in ("Files", "Developer"))
        self.choose.setText("Choose folder" if name == "Files" else "Choose source files")
        self.filter.setVisible(name == "Files")
        self.target.clear()
        self.instructions.setText(AGENTS[name].instruction)

    def select(self):
        if self.agent.currentText() == "Files":
            path = QFileDialog.getExistingDirectory(self, "Approve this directory for inspection")
        else:
            paths, _ = QFileDialog.getOpenFileNames(self, "Approve up to eight source files")
            if 1 <= len(paths) <= 8:
                self.selection = tuple(Path(p) for p in paths)
                self.target.setText(f"{len(paths)} selected")
                self.target.setToolTip("\n".join(paths))
            elif paths:
                self.status.setText("Choose at most eight files.")
            return
        if path:
            self.selection = Path(path)
            self.target.setText(path)

    def active(self, busy):
        for widget in (self.agent, self.choose, self.request, self.run, self.filter, self.summarize):
            widget.setEnabled(not busy)
        self.stop.setEnabled(busy)

    def event_line(self, text):
        self.timeline.appendPlainText(f"{monotonic() - self.task.started:.2f} s   {text}")

    def start(self):
        agent = AGENTS[self.agent.currentText()]
        self.model = self.window.ai.models.currentText() if self.summarize.isChecked() else ""
        if self.summarize.isChecked() and not self.model:
            self.status.setText("Refresh and select an installed model in AI Chat first.")
            return
        if agent.name in ("Developer", "Files") and self.selection is None:
            self.status.setText("Choose a target first.")
            return
        try:
            self.task = Task(agent, self.request.text(), budget=2 if self.model else 1)
        except ValueError as error:
            self.status.setText(str(error))
            return
        self.timeline.clear()
        self.output.clear()
        self.active(True)
        self.status.setText("Collecting evidence")
        self.event_line(f"Started {agent.tool} · {agent.capability}")
        ctx = Context(self.window.settings.directory, self.window.assistant.plugins.execute, self.selection)
        query = self.filter.text() if agent.name == "Files" else self.task.request
        self.window.start_job(lambda: self.task.collect(ctx, query), self.collected)

    def collected(self, evidence, error):
        if self.task.cancelled.is_set() or error:
            self.finish(error or "Cancelled")
            return
        self.window.lab.record("Agent tool", name=self.task.agent.tool, seconds=round(monotonic()-self.task.started, 3))
        self.event_line(f"Completed {self.task.agent.tool}")
        self.output.setPlainText(evidence)
        if not self.model:
            self.finish()
            return
        self.context = self.task.synthesis(evidence)
        self.status.setText("Checking local model")
        self.phase = "discover"
        self.provider.discover()

    def provider_done(self, error):
        if not self.task:
            return
        if self.task.cancelled.is_set() or error:
            self.finish(error or "Cancelled")
        elif self.phase == "discover":
            self.phase = "generate"
            self.event_line(f"Starting local synthesis · {self.model}")
            self.output.appendPlainText("\nModel report\n")
            self.status.setText("Generating")
            self.has_text = False
            try:
                self.provider.generate(self.model, self.context, 0.3, 512, 90, allow_tools=False)
            except ValueError as exc:
                self.finish(str(exc))
        else:
            self.finish("" if self.has_text else "Model returned an empty response.")

    def delta(self, text):
        from PySide6.QtGui import QTextCursor
        self.has_text = True
        self.output.moveCursor(QTextCursor.MoveOperation.End)
        self.output.insertPlainText(text)

    def cancel(self):
        if self.task:
            self.task.cancelled.set()
            self.stop.setEnabled(False)
            self.status.setText("Cancelling")
            self.provider.cancel()

    def finish(self, error=""):
        state = "Cancelled" if self.task.cancelled.is_set() else ("Failed" if error else "Completed")
        self.event_line(state + (f" · {error}" if error else ""))
        self.status.setText(state)
        self.window.lab.record("Agent task", agent=self.task.agent.name, state=state, seconds=round(monotonic()-self.task.started, 3))
        self.task = None
        self.active(False)
