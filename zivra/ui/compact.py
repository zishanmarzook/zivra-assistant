"""Optional small window sharing the actual AI Chat session and provider."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget


class CompactWindow(QWidget):
    def __init__(self, window):
        flags = Qt.WindowType.Window | Qt.WindowType.WindowMinimizeButtonHint | Qt.WindowType.WindowCloseButtonHint
        super().__init__(window, flags)
        self.window = window
        self.setWindowTitle("ZIVRA · Compact")
        self.resize(430, 310)
        layout = QVBoxLayout(self)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.output = QPlainTextEdit(readOnly=True, placeholderText="The latest answer in the selected chat appears here.")
        layout.addWidget(self.output, 1)
        self.entry = QLineEdit(placeholderText="Message the current chat")
        self.entry.setMaxLength(1024)
        layout.addWidget(self.entry)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.send = window.button(row, "Send", self.submit)
        self.stop = window.button(row, "Stop", window.ai.provider.cancel)
        self.voice = window.button(row, "Listen once", self.listen)
        window.button(row, "Open full app", self.full)
        self.pin = QCheckBox("Always on top")
        self.pin.toggled.connect(self.set_pin)
        layout.addWidget(self.pin)
        self.timer = QTimer(self, interval=350)
        self.timer.timeout.connect(self.refresh)
        self.entry.returnPressed.connect(self.submit)
        self.entry.textChanged.connect(self.refresh)

    def showEvent(self, event):
        super().showEvent(event)
        self.timer.start()
        self.refresh()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def set_pin(self, checked):
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, checked)
        self.show()

    def refresh(self):
        chat = self.window.ai
        model = chat.models.currentText()
        self.status.setText(f"{model or 'Select a local model in AI Chat'} · {chat.chats.currentText()}\n{chat.status.text()}")
        value = (chat.answer if chat.busy and chat.question else
                 chat.session.turns[-1].answer if chat.session.turns else "")
        if self.output.toPlainText() != value:
            self.output.setPlainText(value)
            self.output.verticalScrollBar().setValue(self.output.verticalScrollBar().maximum())
        self.send.setEnabled(bool(model and self.entry.text().strip() and not chat.busy and not chat.entry.toPlainText()))
        self.stop.setEnabled(chat.stop.isEnabled())
        self.voice.setEnabled(self.window.listen_button.isEnabled())

    def submit(self):
        if self.window.submit_chat_text(self.entry.text()):
            self.entry.clear()
        self.refresh()

    def full(self):
        self.window.restore()
        self.window.navigation.setCurrentRow(self.window.pages.indexOf(self.window.layouts["AI Chat"].parentWidget()))
        self.hide()

    def listen(self):
        self.full()
        self.window.navigation.setCurrentRow(self.window.pages.indexOf(self.window.layouts["Voice Assistant"].parentWidget()))
        self.window.listen()
