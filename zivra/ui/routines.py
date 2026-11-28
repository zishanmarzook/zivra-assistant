from datetime import datetime
from threading import Event

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
                               QTabWidget, QVBoxLayout, QWidget)
from zivra.productivity.routines import Routines, STEPS, INTERVALS, Action, validate


class RoutinePanel(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.store = Routines(window.settings.directory)
        self.cancelled = Event()
        self.scheduled_stop = Event()
        self.polling = False
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        layout.addWidget(tabs)
        edit, schedules = QWidget(), QWidget()
        tabs.addTab(edit, "Workflow editor")
        tabs.addTab(schedules, "Local schedules")
        form, timing = QVBoxLayout(edit), QVBoxLayout(schedules)
        row = self.row(form)
        self.saved = QComboBox()
        row.addWidget(self.saved, 1)
        self.template = QComboBox()
        self.template.addItems(["Morning briefing", "System health report", "Research workflow"])
        row.addWidget(self.template)
        self.button(row, "Use template", self.use_template)
        self.button(row, "Load", self.load)
        self.button(row, "Duplicate", self.duplicate)
        self.button(row, "Remove saved", self.remove)
        self.name = QLineEdit(placeholderText="Workflow name")
        self.name.setMaxLength(80)
        form.addWidget(self.name)
        self.steps = QListWidget()
        self.steps.setMaximumHeight(110)
        form.addWidget(self.steps)
        row = self.row(form)
        self.step = QComboBox()
        self.step.addItems(STEPS)
        row.addWidget(self.step)
        self.term = QLineEdit(placeholderText="Search term / task filter")
        self.term.setMaxLength(180)
        row.addWidget(self.term)
        self.when = QComboBox()
        self.when.addItems(["Always","If open tasks"])
        row.addWidget(self.when)
        row = self.row(form)
        self.button(row, "Add", self.append)
        self.button(row, "Update step", self.update_step)
        self.button(row, "Up", lambda: self.move(-1))
        self.button(row, "Down", lambda: self.move(1))
        self.button(row, "Remove step", lambda: self.steps.takeItem(self.steps.currentRow()))
        row = self.row(form)
        self.button(row, "Validate and preview", self.preview)
        self.button(row, "Save", self.save)
        self.button(row, "Run draft", self.run)
        self.cancel = self.button(row, "Stop after step", self.cancelled.set)
        self.cancel.setEnabled(False)
        self.workflow = QComboBox()
        timing.addWidget(self.workflow)
        row = self.row(timing)
        self.frequency = QComboBox()
        self.frequency.addItems(INTERVALS)
        row.addWidget(self.frequency)
        self.due = QLineEdit(placeholderText="Local time · YYYY-MM-DD HH:MM")
        row.addWidget(self.due)
        self.button(row, "Schedule", self.schedule)
        self.schedules = QComboBox()
        timing.addWidget(self.schedules)
        row = self.row(timing)
        self.button(row, "Enable / disable", self.toggle)
        self.button(row, "Remove schedule", self.unschedule)
        self.button(row, "Run history", self.history)
        self.scheduled_cancel = self.button(row, "Stop active run", self.scheduled_stop.set)
        self.scheduled_cancel.setEnabled(False)
        self.tabs = tabs
        self.search_target = None
        self.loaded = False
        self.timer = QTimer(self, interval=60000)
        self.timer.timeout.connect(self.tick)
        self.timer.start()

    @staticmethod
    def row(layout):
        row = QHBoxLayout()
        layout.addLayout(row)
        return row

    @staticmethod
    def button(layout, title, callback):
        button = QPushButton(title)
        button.clicked.connect(lambda: callback())
        layout.addWidget(button)
        return button

    def showEvent(self, event):
        super().showEvent(event)
        if self.search_target is not None or not self.loaded:
            self.loaded = True
            self.refresh()

    def log(self, text):
        self.window.workflow_log.setPlainText(text)

    def draft(self):
        steps = [self.steps.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.steps.count())]
        validate(steps)
        return steps

    def job(self, operation, done):
        self.setEnabled(False)
        def finish(value, error):
            self.setEnabled(True)
            if error:
                self.log(error)
            else:
                done(value)
        self.window.start_job(operation, finish)

    def refresh(self):
        def loaded(result):
            workflows, schedules = result
            self.saved.clear()
            self.workflow.clear()
            for name, steps in workflows:
                self.saved.addItem(name, steps)
                self.workflow.addItem(name)
            if self.search_target is not None:
                self.tabs.setCurrentIndex(0)
                self.saved.setCurrentIndex(self.saved.findText(self.search_target))
                self.load()
                self.search_target = None
            self.schedules.clear()
            for identifier,name,frequency,due,enabled in schedules:
                self.schedules.addItem(f"{name} · {frequency} · {due} · {'Enabled' if enabled else 'Disabled'}",
                                       (identifier,enabled,name))
        self.job(lambda: (self.store.all(), self.store.schedules()), loaded)

    def load(self):
        if self.saved.currentData():
            self.name.setText(self.saved.currentText())
            self.steps.clear()
            for value in self.saved.currentData():
                self.insert_action(value)

    def duplicate(self):
        self.load()
        if self.saved.currentData():
            self.name.setText(self.name.text()[:74] + " copy")

    def move(self, amount):
        i = self.steps.currentRow()
        target = i + amount
        if i >= 0 and 0 <= target < self.steps.count():
            item = self.steps.takeItem(i)
            self.steps.insertItem(target, item)
            self.steps.setCurrentRow(target)

    def use_template(self):
        name = self.template.currentText()
        samples = {"Morning briefing":["Local date","Open tasks"],
                   "System health report":["System report"],
                   "Research workflow":[{"label":"Search knowledge","query":"revision"}]}
        self.name.setText(name)
        self.steps.clear()
        for value in samples[name]:
            self.insert_action(value)

    def insert_action(self, value, item=None):
        action = Action.parse(value)
        if item is None:
            item = QListWidgetItem()
            self.steps.addItem(item)
        item.setText(action.describe())
        item.setData(Qt.ItemDataRole.UserRole, value)

    def configured(self):
        return {"label":self.step.currentText(), "query":self.term.text(), "when":self.when.currentText()}

    def update_step(self):
        if self.steps.currentItem():
            try:
                self.insert_action(self.configured(), self.steps.currentItem())
            except ValueError as error:
                self.log(str(error))

    def append(self):
        if self.steps.count() < 6:
            try:
                self.insert_action(self.configured())
            except ValueError as error:
                self.log(str(error))
                return
            self.steps.setCurrentRow(self.steps.count()-1)

    def preview(self):
        try:
            self.log(" → ".join(a.describe() for a in validate(self.draft())))
        except ValueError as error:
            self.log(str(error))

    def save(self):
        name = self.name.text().strip()
        replace = self.saved.findText(name) >= 0
        try:
            steps = self.draft()
        except ValueError as error:
            self.log(str(error))
            return
        if replace and not self.window.confirm("Replace this workflow and disable its schedules for review?"):
            return
        self.job(lambda: self.store.save(name, steps, replace=replace), lambda _: self.refresh())

    def remove(self):
        name = self.saved.currentText()
        if name and self.window.confirm("Delete the workflow and its schedules?"):
            self.job(lambda: self.store.remove(name), lambda _: self.refresh())

    def run(self):
        try:
            steps = self.draft()
        except ValueError as error:
            self.log(str(error))
            return
        if self.window.foreground_busy:
            self.log("Finish the active foreground operation first.")
            return
        self.cancelled.clear()
        name = self.name.text().strip() or "Manual report"
        def done(result, error):
            self.cancel.setEnabled(False)
            self.log(error or result)
        if self.window.foreground(lambda: self.store.run(steps, self.window.assistant.plugins.execute,
                                                         self.cancelled, name=name), done):
            self.cancel.setEnabled(True)

    def schedule(self):
        name, freq, due = self.workflow.currentText(), self.frequency.currentText(), self.due.text()
        from html import escape
        raw = self.saved.itemData(self.saved.findText(name)) if name else None
        preview = " → ".join(a.describe() for a in validate(raw)) if raw else ""
        if raw and self.window.confirm(f"Schedule {escape(name)} ({freq}) from {escape(due)} while running? "
                                        + escape(preview)):
            self.job(lambda: self.store.schedule(name, freq, due, reviewed=raw), lambda _: self.refresh())

    def toggle(self):
        data = self.schedules.currentData()
        if data:
            raw = None
            if not data[1]:
                from html import escape
                raw = self.saved.itemData(self.saved.findText(data[2]))
                if not raw or not self.window.confirm("Enable schedule for these read-only steps? " +
                        escape(" → ".join(a.describe() for a in validate(raw)))):
                    return
            self.job(lambda: self.store.set_enabled(data[0], not data[1], reviewed=raw), lambda _: self.refresh())

    def unschedule(self):
        data = self.schedules.currentData()
        if data and self.window.confirm("Delete this schedule?"):
            self.job(lambda: self.store.unschedule(data[0]), lambda _: self.refresh())

    def history(self):
        self.job(self.store.history, lambda rows: self.log("\n".join(" · ".join(row) for row in rows) or "No runs yet."))

    def tick(self):
        if self.polling or self.window.quitting:
            return
        self.polling = True
        self.scheduled_stop.clear()
        def claimed(occurrence, error):
            if error or not occurrence:
                self.polling = False
                if error:
                    self.log(error)
                return
            self.scheduled_cancel.setEnabled(True)
            def ended(result, failure):
                self.polling = False
                self.scheduled_cancel.setEnabled(False)
                self.log(f"Scheduled · {occurrence.name}\n{failure or result}")
                self.window.statusBar().showMessage("Scheduled workflow finished · " + occurrence.name, 10000)
            self.window.start_job(lambda: self.store.run(list(occurrence.steps), self.window.assistant.plugins.execute,
                                                         self.scheduled_stop, occurrence=occurrence), ended)
        self.window.start_job(lambda: self.store.claim_due(datetime.now()), claimed)
