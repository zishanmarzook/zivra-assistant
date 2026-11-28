from datetime import datetime
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QPushButton, QVBoxLayout, QWidget)
from zivra.productivity.tasks import Tasks


class TaskPage(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.store = Tasks(window.settings.directory)
        self.rows = []
        self.search_target = None
        layout = QVBoxLayout(self)
        self.search = QLineEdit(placeholderText="Search tasks and categories · Enter to filter")
        layout.addWidget(self.search)
        self.list = QListWidget()
        self.list.setMaximumWidth(16777215)
        layout.addWidget(self.list, 1)
        self.title = QLineEdit(placeholderText="New task title")
        self.title.setMaxLength(180)
        layout.addWidget(self.title)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.category = QLineEdit(placeholderText="Category")
        self.priority = QComboBox()
        self.priority.addItems(["Normal", "High", "Low"])
        self.due = QLineEdit(placeholderText="Local due date · YYYY-MM-DD HH:MM")
        self.remind = QCheckBox("Notify when due")
        self.repeat = QComboBox()
        for label, days in (("Once", 0), ("Daily", 1), ("Weekly", 7)):
            self.repeat.addItem(label, days)
        self.repeat.setEnabled(False)
        self.remind.toggled.connect(self.repeat.setEnabled)
        for field in (self.category,self.priority,self.due,self.remind,self.repeat):
            row.addWidget(field)
        row = QHBoxLayout()
        layout.addLayout(row)
        for label, callback in (("Add task", self.add), ("Add subtask", lambda: self.add(True)),
                                ("Toggle reminder", self.toggle_reminder), ("Toggle completion", self.complete), ("Delete", self.remove)):
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, fn=callback: fn())
            row.addWidget(button)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        self.search.returnPressed.connect(self.refresh)
        self.timer = QTimer(self, interval=60000)
        self.timer.timeout.connect(self.reminders)
        self.timer.start()
        self.checking = False

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def work(self, fn, done):
        self.setEnabled(False)
        def result(value, error):
            self.setEnabled(True)
            if error:
                self.status.setText(error)
            else:
                done(value)
        self.window.start_job(fn, result)

    def refresh(self):
        query = self.search.text()
        def show(rows):
            self.rows = rows
            self.list.clear()
            for _, parent, title, category, priority, due, done in rows:
                self.list.addItem(f"{'    ↳ ' if parent else ''}{title}   ·   {priority}   {category}   {due}   {'Completed' if done else 'Open'}")
            if self.search_target is not None:
                self.list.setCurrentRow(next((i for i,r in enumerate(rows) if r[0] == self.search_target), -1))
                self.search_target = None
            self.status.setText(f"{len(rows)} matching tasks")
        self.work(lambda: self.store.rows(query), show)

    def selected(self):
        i = self.list.currentRow()
        if i >= 0:
            return self.rows[i]
        self.status.setText("Select a task first.")

    def add(self, subtask=False):
        parent = self.selected() if subtask else None
        if subtask and not parent:
            return
        args = (self.title.text(), self.category.text(), self.priority.currentText(), self.due.text(),
                parent[0] if parent else None, self.remind.isChecked(),
                self.repeat.currentData() if self.remind.isChecked() else 0)
        def added(_):
            self.title.clear()
            self.refresh()
        self.work(lambda: self.store.add(*args), added)

    def toggle_reminder(self):
        row = self.selected()
        if row:
            self.work(lambda: self.store.toggle_reminder(row[0]), self.status.setText)

    def complete(self):
        row = self.selected()
        if row:
            self.work(lambda: self.store.complete(row[0], not row[-1]), lambda _: self.refresh())

    def remove(self):
        row = self.selected()
        if row and self.window.confirm("Delete this task and any subtasks?"):
            self.work(lambda: self.store.remove(row[0]), lambda _: self.refresh())

    def reminders(self):
        if self.window.quitting or self.checking:
            return
        self.checking = True
        def show(titles, error):
            self.checking = False
            if error:
                self.status.setText(error)
            elif titles:
                message = "Due: " + ", ".join(titles)
                self.window.statusBar().showMessage(message, 60000)
                if self.window.tray:
                    self.window.tray.showMessage("ZIVRA task reminder", message)
        self.window.start_job(lambda: self.store.due(datetime.now()), show)
