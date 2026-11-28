from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)
from zivra.core.search import CATEGORIES, search


class SearchPage(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.matches = []
        self.epoch = 0
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.query = QLineEdit(placeholderText="Search documents, tasks and saved workflows")
        self.query.setMaxLength(180)
        row.addWidget(self.query, 1)
        self.category = QComboBox()
        self.category.addItems(("All", *CATEGORIES))
        row.addWidget(self.category)
        self.go = QPushButton("Search")
        self.go.clicked.connect(self.find)
        row.addWidget(self.go)
        self.memory = QCheckBox("Include approved memories and saved conversations")
        layout.addWidget(self.memory)
        self.list = QListWidget()
        layout.addWidget(self.list, 1)
        self.preview = QPlainTextEdit(readOnly=True)
        self.preview.setMaximumHeight(120)
        layout.addWidget(self.preview)
        self.status = QLabel()
        layout.addWidget(self.status)
        self.open = QPushButton("Open matching record")
        layout.addWidget(self.open)
        self.query.returnPressed.connect(self.find)
        self.query.textChanged.connect(self.clear)
        self.category.currentTextChanged.connect(self.clear)
        self.memory.toggled.connect(self.clear)
        self.list.currentRowChanged.connect(self.selected)
        self.list.itemDoubleClicked.connect(self.open_record)
        self.open.clicked.connect(self.open_record)
        self.clear()

    def clear(self):
        self.epoch += 1
        self.matches.clear()
        self.list.clear()
        self.preview.clear()
        self.open.setEnabled(False)
        self.status.clear()

    def hideEvent(self, event):
        self.clear()
        super().hideEvent(event)

    def find(self):
        self.clear()
        token = self.epoch
        args = (self.window.settings.directory, self.query.text(), self.category.currentText(), self.memory.isChecked())
        self.go.setEnabled(False)
        def finished(rows, error):
            self.go.setEnabled(True)
            if self.epoch != token:
                return
            self.matches = rows or []
            self.list.addItems([f"{m.kind}   ·   {m.title}" for m in self.matches])
            self.status.setText(error or f"{len(self.matches)} results")
        self.window.start_job(lambda: search(*args), finished)

    def selected(self, i):
        self.open.setEnabled(i >= 0)
        self.preview.setPlainText(self.matches[i].excerpt if 0 <= i < len(self.matches) else "")

    def open_record(self):
        i = self.list.currentRow()
        if i < 0:
            return
        match = self.matches[i]
        destination = {"Knowledge": self.window.knowledge, "Tasks": self.window.tasks,
                       "Memory": self.window.memory, "Workflows": self.window.routines}[match.kind]
        destination.search_target = match.identifier
        if match.kind in ("Tasks", "Memory"):
            destination.search.clear()
        page = "Automation" if match.kind == "Workflows" else match.kind
        self.window.navigation.setCurrentRow(self.window.pages.indexOf(self.window.layouts[page].parentWidget()))
