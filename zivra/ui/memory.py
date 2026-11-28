"""Explicit review and editing of personal records."""
import json
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QMessageBox, QPlainTextEdit, QPushButton,
                               QVBoxLayout, QWidget)

from zivra.ai.conversation import Turn
from zivra.memory.personal import CATEGORIES, PersonalMemory, Record, extract


class MemoryPage(QWidget):
    revoked = Signal()

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.store = PersonalMemory(window.settings.directory)
        self.rows = []
        self.search_target = None
        self.edit_id = None
        layout = QVBoxLayout(self)
        self.enabled = QCheckBox("Enable personal memory on this device")
        layout.addWidget(self.enabled)
        self.search = QLineEdit(placeholderText="Search saved memories")
        layout.addWidget(self.search)
        self.list = QListWidget()
        layout.addWidget(self.list)
        self.category = QComboBox()
        self.category.addItems(CATEGORIES)
        self.title = QLineEdit(placeholderText="Title")
        self.tags = QLineEdit(placeholderText="Tags")
        self.body = QPlainTextEdit(placeholderText="Review the exact content before saving. Exclude credentials.")
        for field in (self.category, self.title, self.tags, self.body):
            layout.addWidget(field)
        for buttons in ((("New", self.clear), ("Propose from chat", self.propose),
                         ("Capture chat", self.capture), ("Save reviewed content", self.save)),
                        (("Open in chat", self.open_chat), ("Delete", self.delete),
                         ("Import", self.load_file), ("Export", self.export), ("Reset memory", self.reset))):
            row = QHBoxLayout()
            layout.addLayout(row)
            for title, callback in buttons:
                button = QPushButton(title)
                row.addWidget(button)
                button.clicked.connect(callback)
        self.status = QLabel("Chats are temporary. Capture and save to keep a checkpoint.")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        self.enabled.clicked.connect(self.toggle)
        self.search.returnPressed.connect(self.refresh)
        self.list.currentRowChanged.connect(self.select)

    def job(self, action, done):
        self.setEnabled(False)
        def finished(value, error):
            self.setEnabled(True)
            if error:
                self.status.setText(error)
            else:
                done(value)
        self.window.start_job(action, finished)

    def showEvent(self, event):
        super().showEvent(event)
        self.job(self.store.state, self.initial)

    def initial(self, enabled):
        self.enabled.setChecked(enabled)
        if enabled:
            self.refresh()
        else:
            self.show_rows([])
            self.revoked.emit()

    def toggle(self, enabled):
        self.job(lambda: self.store.enable(enabled), lambda _: self.initial(enabled))

    def refresh(self):
        query = self.search.text()
        self.job(lambda: self.store.records(query), self.show_rows)

    def show_rows(self, rows):
        self.list.clear()
        self.rows = rows
        for _, record in rows:
            self.list.addItem(f"{record.category} · {record.title}")
        self.clear()
        if self.search_target is not None:
            self.list.setCurrentRow(next((i for i,r in enumerate(rows) if r[0] == self.search_target), -1))
            self.search_target = None

    def clear(self):
        self.list.setCurrentRow(-1)
        self.edit_id = None
        self.title.clear()
        self.tags.clear()
        self.body.clear()
        self.category.setCurrentIndex(0)

    def fill(self, record):
        self.category.setCurrentText(record.category)
        self.title.setText(record.title)
        self.body.setPlainText(record.body)
        self.tags.setText(record.tags)

    def select(self, index):
        if 0 <= index < len(self.rows):
            self.edit_id, record = self.rows[index]
            self.fill(record)

    def propose(self):
        chat = self.window.ai
        if chat.session.turns:
            self.clear()
            self.fill(extract(chat.session.turns[-1].question))
            self.status.setText("Review and edit this proposed memory, then save.")
        else:
            self.status.setText("Complete a chat turn first.")

    def capture(self):
        chat = self.window.ai
        if not chat.session.turns or chat.session.evidence:
            self.status.setText("Capture requires a completed ordinary chat.")
            return
        self.clear()
        pairs = [[t.question, t.answer] for t in chat.session.turns]
        self.fill(Record("Conversation", chat.chats.currentText(), json.dumps(pairs, ensure_ascii=False)))
        self.status.setText("Review the conversation checkpoint before saving.")

    def save(self):
        record = Record(self.category.currentText(), self.title.text(), self.body.toPlainText(), self.tags.text())
        identifier = self.edit_id
        self.job(lambda: self.store.save([record], identifier), lambda _: self.refresh())

    def open_chat(self):
        chat = self.window.ai
        if self.edit_id is None or not chat.new.isEnabled():
            self.status.setText("Select a saved record and ensure a new chat is available.")
            return
        record = next(r for i, r in self.rows if i == self.edit_id)
        chat.new_chat()
        if record.category == "Conversation":
            pairs = json.loads(record.body)
            chat.session.turns = [Turn(*pair) for pair in pairs]
            chat.session.entries = [f"You\n{q}\n\nSaved response\n{a}" for q, a in pairs]
        else:
            chat.session.evidence = f"Approved memory: {record.title}\n{record.body}"
        chat.chats.setItemText(chat.chats.currentIndex(), record.title)
        chat.render()
        self.window.navigation.setCurrentRow(self.window.pages.indexOf(self.window.layouts["AI Chat"].parentWidget()))

    def delete(self):
        identifier = self.edit_id
        if identifier is not None and self.window.confirm("Delete the selected memory?"):
            self.job(lambda: self.store.remove(identifier), lambda _: self.refresh())

    def reset(self):
        if self.window.confirm("Delete all saved memories and conversation checkpoints and disable memory?"):
            self.job(self.store.reset, lambda _: self.initial(False))

    def load_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import approved memory records", "", "JSON (*.json)")
        if path and self.window.confirm("Add the memory records in this selected export to this device?"):
            self.job(lambda: self.store.import_data(Path(path)), lambda _: self.refresh())

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save plaintext memory export", "", "JSON (*.json)")
        if path:
            self.job(lambda: self.store.export_data(Path(path)), lambda _: self.status.setText("Memory exported."))
