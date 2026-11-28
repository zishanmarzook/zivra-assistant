"""User-owned source grants, plan preview and sequential objective execution."""
from pathlib import Path
from time import monotonic

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QSplitter, QVBoxLayout, QWidget)

from zivra.ai.ollama import Ollama
from zivra.ai.orchestration import Objective, Request, Source, suggested_sources
from zivra.tools.local import Context
from zivra.ui.checkpoints import SnapshotControls


class CommandCentre(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.task = None
        self.project = None
        self.busy = False
        self.provider = Ollama(self)
        self.provider.delta.connect(self.delta)
        self.provider.finished.connect(self.provider_done)
        layout = QVBoxLayout(self)
        self.goal = QLineEdit(placeholderText="Objective, or create task: <title>")
        self.goal.setMaxLength(512)
        layout.addWidget(self.goal)
        sources = QHBoxLayout()
        layout.addLayout(sources)
        self.sources = {}
        for source in Source:
            box = QCheckBox(source.value)
            self.sources[source] = box
            sources.addWidget(box)
            box.toggled.connect(self.invalidate)
        self.choose = QPushButton("Choose project folder")
        sources.addWidget(self.choose)
        self.choose.clicked.connect(self.select)
        self.path_label = QLabel("No project selected")
        self.path_label.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.path_label)
        options = QHBoxLayout()
        layout.addLayout(options)
        self.temporary = QCheckBox("Temporary · exclude personal memory")
        self.temporary.setChecked(True)
        self.sources[Source.MEMORY].setEnabled(False)
        self.temporary.toggled.connect(self.change_mode)
        options.addWidget(self.temporary)
        self.model = QCheckBox("Use selected local chat model")
        self.model.toggled.connect(self.invalidate)
        options.addWidget(self.model)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.preview = self.button(row, "Preview plan", self.plan)
        self.run = self.button(row, "Run plan", self.start)
        self.retry = self.button(row, "Retry failed read", self.retry_read)
        self.stop = self.button(row, "Cancel", self.cancel)
        self.snapshots = SnapshotControls(self, options)
        self.status = QLabel("Choose the sources this objective may read.")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        split = QSplitter(Qt.Orientation.Vertical)
        self.timeline = QPlainTextEdit(readOnly=True, placeholderText="Plan and execution events")
        self.report = QPlainTextEdit(readOnly=True, placeholderText="Evidence and final report")
        split.addWidget(self.timeline)
        split.addWidget(self.report)
        split.setSizes([140, 260])
        layout.addWidget(split, 1)
        self.goal.textChanged.connect(self.invalidate)
        self.goal.returnPressed.connect(self.plan)
        self.phase = ""
        self.controls()

    @staticmethod
    def button(row, text, callback):
        button = QPushButton(text)
        row.addWidget(button)
        button.clicked.connect(lambda: callback())
        return button

    def change_mode(self):
        if self.temporary.isChecked():
            self.sources[Source.MEMORY].setChecked(False)
        self.invalidate()

    def select(self):
        folder = QFileDialog.getExistingDirectory(self, "Select project for bounded read-only inspection")
        if folder:
            self.project = Path(folder)
            self.path_label.setText(folder)
            self.sources[Source.PROJECT].setChecked(True)
            self.invalidate()

    def invalidate(self):
        if self.busy:
            return
        self.task = None
        self.timeline.clear()
        self.report.clear()
        hints = ", ".join(s.value for s in suggested_sources(self.goal.text()))
        self.status.setText(f"Suggested sources · {hints}" if hints else "Preview the plan to review access.")
        self.controls()

    def controls(self):
        self.snapshots.controls()
        idle = not self.busy and not self.snapshots.writing
        for widget in (self.goal, self.preview, self.temporary, self.model, self.choose, *self.sources.values()):
            widget.setEnabled(idle)
        self.sources[Source.MEMORY].setEnabled(idle and not self.temporary.isChecked())
        self.run.setEnabled(bool(idle and self.task and self.task.status == "ready"))
        self.stop.setEnabled(self.busy)
        self.retry.setEnabled(bool(idle and self.task and self.task.status == "failed" and self.task.next_step
                                   and self.task.next_step.kind == "read" and self.task.retries == 0))

    def plan(self):
        sources = frozenset(s for s, b in self.sources.items() if b.isChecked())
        model = self.window.ai.models.currentText() if self.model.isChecked() else ""
        if self.model.isChecked() and not model:
            self.status.setText("Refresh and select a local model in AI Chat first.")
            return
        if Source.PROJECT in sources and not self.project:
            self.status.setText("Choose the project folder first.")
            return
        try:
            self.task = Objective(Request(self.goal.text(), sources, model, self.temporary.isChecked()))
        except (ValueError, PermissionError) as error:
            self.task = None
            self.status.setText(str(error))
            self.controls()
            return
        self.report.clear()
        self.display()
        self.status.setText(f"Ready · {len(self.task.plan)} steps · 120 s deadline · {self.task.id[:8]}")
        self.controls()

    def display(self):
        lines = [f"{i}. {s.agent}   {s.name}   {s.capability}" +
                 (f"   · approval required {s.argument}" if s.kind in ("approval","workflow_run") else "")
                 for i,s in enumerate(self.task.plan, 1)]
        lines.extend(f"{e.seconds:.2f} s   {e.name}   {e.status}" for e in self.task.events)
        self.timeline.setPlainText("\n".join(lines))
        self.report.setPlainText("\n\n".join(filter(None, (self.task.result, self.task.citation_review))))

    def start(self):
        if not self.task or self.busy or self.task.status != "ready":
            return
        self.busy = True
        self.controls()
        self.snapshots.after_step(self.advance)

    def retry_read(self):
        try:
            self.task.retry_read()
        except (RuntimeError, TimeoutError, InterruptedError) as error:
            self.status.setText(str(error))
            return
        self.start()

    def advance(self):
        task = self.task
        try:
            task.check()
            step = task.next_step
            self.status.setText(f"Running · {step.agent} · {step.name}")
            if step.kind == "read":
                ctx = Context(self.window.settings.directory, self.window.assistant.plugins.execute, self.project)
                self.window.start_job(lambda: task.read(step, ctx), self.returned)
            elif step.kind == "workflow_preview":
                self.window.start_job(lambda: task.preview_workflow(step, self.window.routines.store), self.returned)
            elif step.kind == "workflow_run":
                from html import escape
                approved = self.window.confirm(f"Run {escape(step.argument)}? " + escape(task.evidence[-1].content))
                self.window.start_job(lambda: task.run_workflow(step, self.window.routines.store,
                                      self.window.assistant.plugins.execute, approved), self.returned)
            elif step.kind == "approval":
                from html import escape
                approved = self.window.confirm(f"Execute {step.name}({escape(step.argument)})? " +
                    ("This saves one local task." if step.name == "task_create" else "This reads system information."))
                self.window.start_job(lambda: task.action(step, self.window.assistant.dispatch_reviewed, approved),
                                      self.returned)
            else:
                self.context = task.model_input(step)
                self.answer = ""
                self.phase = "discover"
                self.provider.discover()
        except (TimeoutError, InterruptedError, RuntimeError, ValueError) as error:
            self.returned(None, str(error))

    def returned(self, _, error):
        if error:
            self.task.fail(error)
        elif self.task.status == "ready" and self.task.cancelled.is_set():
            self.task.fail("Objective cancelled before the next step.")
        self.snapshots.after_step(self.after_snapshot)

    def after_snapshot(self):
        self.display()
        if self.task.status == "ready" and not self.task.cancelled.is_set():
            self.advance()
            return
        if self.task.cancelled.is_set() and self.task.status == "ready":
            self.task.fail("Objective cancelled before the next step.")
        self.busy = False
        self.phase = ""
        self.display()
        self.status.setText(f"{self.task.status.capitalize()} · {self.task.error or self.task.id[:8]}")
        self.window.lab.record("Objective", status=self.task.status, completed=self.task.cursor,
                               seconds=round(monotonic()-self.task.started, 2))
        self.controls()

    def delta(self, text):
        self.answer += text
        self.report.moveCursor(QTextCursor.MoveOperation.End)
        self.report.insertPlainText(text)

    def provider_done(self, error):
        if not self.task or not self.busy:
            return
        try:
            self.task.check()
            if error:
                raise ValueError(error)
            if self.phase == "discover":
                self.phase = "generate"
                self.report.appendPlainText("\nLocal response\n")
                remaining = max(1, int(self.task.deadline-monotonic()))
                self.provider.generate(self.task.request.model, self.context, 0.3, 512, remaining, allow_tools=False)
                return
            if not self.answer.strip():
                raise ValueError("Empty model response.")
            self.task.complete(self.task.next_step, self.answer)
            self.returned(None, None)
        except (TimeoutError, InterruptedError, ValueError, RuntimeError) as exc:
            self.returned(None, str(exc))

    def revoke_memory(self):
        if self.task and Source.MEMORY in self.task.request.sources:
            self.cancel()
            self.sources[Source.MEMORY].setChecked(False)
            if not self.busy:
                self.invalidate()

    def cancel(self):
        if self.busy:
            self.task.cancelled.set()
            self.status.setText("Cancelling · waiting for active step")
            self.provider.cancel()
