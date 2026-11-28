"""In-memory operational measurements. Events deliberately exclude user content."""
from datetime import datetime
from PySide6.QtWidgets import QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget


class Laboratory(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        self.resources = QLabel("Waiting for resource sample")
        layout.addWidget(self.resources)
        self.events = QPlainTextEdit(readOnly=True, placeholderText="Run chat, retrieval, a tool or an agent to see local events.")
        self.events.document().setMaximumBlockCount(200)
        layout.addWidget(self.events, 1)
        clear = QPushButton("Clear events")
        clear.clicked.connect(self.events.clear)
        layout.addWidget(clear)

    def record(self, event, **fields):
        values = "   ".join(f"{name}={value}" for name, value in fields.items())
        self.events.appendPlainText(f"{datetime.now():%H:%M:%S}   {event}   {values}")
