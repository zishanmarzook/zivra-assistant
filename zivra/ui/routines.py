from threading import Event

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget
from zivra.productivity.routines import Routines, STEPS


class RoutinePanel(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.store = Routines(window.settings.directory)
        self.steps = []
        self.cancelled = Event()
        layout = QVBoxLayout(self)
        self.name = QLineEdit(placeholderText="New manual workflow name")
        self.name.setMaxLength(80)
        layout.addWidget(self.name)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.step = QComboBox()
        self.step.addItems(STEPS)
        row.addWidget(self.step)
        self.button(row, "Append step", self.append)
        self.button(row, "Clear steps", self.clear)
        self.button(row, "Save workflow", self.save)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.saved = QComboBox()
        self.saved.currentIndexChanged.connect(self.preview)
        row.addWidget(self.saved)
        self.button(row, "Run selected", self.run)
        self.button(row, "Remove", self.remove)
        self.cancel = self.button(layout, "Cancel after current step", self.cancelled.set)
        self.cancel.setEnabled(False)
        self.loaded = False

    @staticmethod
    def button(layout, title, callback):
        b = QPushButton(title)
        b.clicked.connect(lambda: callback())
        layout.addWidget(b)
        return b

    def preview(self):
        steps = self.saved.currentData() or []
        self.window.workflow_log.setPlainText(" → ".join(steps))

    def showEvent(self, event):
        super().showEvent(event)
        if not self.loaded:
            self.loaded = True
            self.refresh()

    def refresh(self):
        def loaded(rows, error):
            if error:
                self.window.workflow_log.setPlainText(error)
                return
            self.saved.clear()
            for name, steps in rows:
                self.saved.addItem(name, steps)
        self.window.start_job(self.store.all, loaded)

    def append(self):
        if len(self.steps) < 6:
            self.steps.append(self.step.currentText())
        self.window.workflow_log.setPlainText(" → ".join(self.steps))

    def clear(self):
        self.steps.clear()
        self.window.workflow_log.clear()

    def save(self):
        steps, name = list(self.steps), self.name.text()
        def done(_, error):
            if error:
                self.window.workflow_log.setPlainText(error)
            else:
                self.clear()
                self.refresh()
        self.window.start_job(lambda: self.store.save(name, steps), done)

    def remove(self):
        name = self.saved.currentText()
        if name and self.window.confirm("Remove this saved workflow?"):
            self.window.start_job(lambda: self.store.remove(name),
                                  lambda _, error: self.window.workflow_log.setPlainText(error) if error else self.refresh())

    def run(self):
        steps = self.saved.currentData()
        if not steps:
            return
        self.cancelled.clear()
        def done(result, error):
            self.cancel.setEnabled(False)
            self.window.workflow_log.setPlainText(error or result)
        if self.window.foreground(lambda: self.store.run(steps, self.window.assistant.plugins.execute, self.cancelled), done):
            self.cancel.setEnabled(True)
