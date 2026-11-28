from pathlib import Path

from PySide6.QtWidgets import QCheckBox, QFileDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget
from PySide6.QtCore import Qt
from zivra.backup import export_profile, preview, restore


class BackupPanel(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.memory = QCheckBox("Include approved memories and saved chats")
        self.documents = QCheckBox("Include knowledge text")
        row.addWidget(self.memory)
        row.addWidget(self.documents)
        row = QHBoxLayout()
        layout.addLayout(row)
        for name, action in (("Export profile…", self.export), ("Preview and restore…", self.choose)):
            button = QPushButton(name)
            row.addWidget(button)
            button.clicked.connect(action)
        self.status = QLabel("Backups contain plaintext. Restore creates a separate profile.")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)

    def run(self, work, completed):
        self.setEnabled(False)
        self.status.setText("Validating profile data…")
        def done(value, error):
            self.setEnabled(True)
            if error:
                self.status.setText(error)
            else:
                completed(value)
        self.window.start_job(work, done)

    def export(self):
        file, _ = QFileDialog.getSaveFileName(self, "Create a new backup", "zivra-profile.json", "JSON (*.json)")
        if file:
            memory, docs = self.memory.isChecked(), self.documents.isChecked()
            self.run(lambda: export_profile(self.window.settings.directory, Path(file), memory=memory, knowledge=docs),
                     lambda _: self.status.setText("Backup saved to " + file))

    def choose(self):
        file, _ = QFileDialog.getOpenFileName(self, "Preview backup", "", "JSON (*.json)")
        if file:
            path = Path(file)
            self.run(lambda: preview(path), lambda info: self.review(path, info))

    def review(self, path, info):
        counts = " · ".join(f"{key} {n}" for key,n in info["counts"].items())
        self.status.setText(counts)
        if self.window.confirm(counts + "\nRestore these records into a new, separate profile?"):
            folder = QFileDialog.getExistingDirectory(self, "Parent folder for the restored profile")
            if folder:
                self.run(lambda: restore(path, Path(folder), info["sha256"]),
                         lambda destination: self.status.setText(f"To open after quitting, set ZIVRA_DATA_DIR to {destination}"))
