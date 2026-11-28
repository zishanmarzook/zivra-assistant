"""Single intentional screen capture with local preview and separate submission."""
from PySide6.QtCore import QBuffer, QIODevice, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget
from zivra.ai.ollama import Ollama


class ScreenPage(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.provider = Ollama(self)
        self.jpeg = b""
        self.phase = ""
        self.target = ""
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.screens = QComboBox()
        row.addWidget(self.screens)
        self.capture = self.button(row, "Capture in 3 seconds", self.arm)
        self.discard = self.button(row, "Discard", self.clear)
        self.preview = QLabel("No capture")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(100)
        layout.addWidget(self.preview, 1)
        self.question = QLineEdit(placeholderText="Question about the visible screen")
        self.question.setMaxLength(512)
        layout.addWidget(self.question)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.inspect = self.button(row, "Check selected chat model", self.check_model)
        self.ask = self.button(row, "Send preview to local model", self.analyze)
        self.stop = self.button(row, "Stop", self.provider.cancel)
        self.status = QLabel("Capture only a screen you intend to review. Hide sensitive information first.")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        self.result = QPlainTextEdit(readOnly=True)
        layout.addWidget(self.result, 1)
        self.delay = QTimer(self, interval=3000, singleShot=True)
        self.delay.timeout.connect(self.grab_once)
        self.provider.finished.connect(self.done)
        self.provider.delta.connect(self.result.insertPlainText)
        self.question.textChanged.connect(self.controls)
        window.ai.models.currentTextChanged.connect(self.controls)
        self.controls()

    @staticmethod
    def button(row, title, callback):
        button = QPushButton(title)
        button.clicked.connect(lambda: callback())
        row.addWidget(button)
        return button

    def showEvent(self, event):
        super().showEvent(event)
        self.screens.clear()
        for i, screen in enumerate(QGuiApplication.screens(), 1):
            self.screens.addItem(f"Screen {i} · {screen.name()}", screen)
        self.controls()

    def hideEvent(self, event):
        self.clear()
        super().hideEvent(event)

    def controls(self):
        idle = not self.phase and not self.delay.isActive()
        self.capture.setEnabled(idle and self.screens.currentIndex() >= 0)
        self.screens.setEnabled(idle)
        self.discard.setEnabled(bool(self.jpeg) or self.delay.isActive())
        selected = self.window.ai.models.currentText()
        self.inspect.setEnabled(idle and bool(selected))
        self.ask.setEnabled(idle and bool(self.jpeg and self.question.text().strip() and selected)
                            and selected == self.provider.vision_model)
        self.stop.setEnabled(bool(self.phase))

    def arm(self):
        self.clear()
        self.status.setText("Capture armed for three seconds. Discard to cancel.")
        self.delay.start()
        self.controls()

    def grab_once(self):
        screen = self.screens.currentData()
        if screen not in QGuiApplication.screens() or not self.isVisible():
            self.clear()
            return
        pixmap = screen.grabWindow(0)
        if pixmap.isNull():
            self.status.setText("Screen capture unavailable on this display.")
        else:
            self.set_image(pixmap)
        self.controls()

    def set_image(self, pixmap):
        bounded = pixmap.scaled(1280, 900, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not bounded.save(buffer, "JPEG", 82) or buffer.size() > 1024*1024:
            self.status.setText("Capture could not be encoded within the size limit.")
            return
        self.jpeg = bytes(buffer.data())
        self.preview.setPixmap(bounded.scaled(540, 220, Qt.AspectRatioMode.KeepAspectRatio))
        self.status.setText("Preview ready. Review it before sending.")
        self.controls()

    def clear(self):
        self.delay.stop()
        self.provider.cancel()
        self.jpeg = b""
        self.preview.setText("No capture")
        self.result.clear()
        self.status.setText("Capture discarded.")
        self.controls()

    def check_model(self):
        self.target = self.window.ai.models.currentText()
        self.phase = "discover"
        self.status.setText("Checking local model metadata…")
        self.controls()
        self.provider.discover()

    def analyze(self):
        self.phase = "analyze"
        self.result.clear()
        self.status.setText("Analyzing the reviewed capture locally…")
        self.controls()
        try:
            self.provider.analyze_image(self.window.ai.models.currentText(), self.question.text().strip(), self.jpeg)
        except ValueError as exc:
            self.done(str(exc))

    def done(self, error):
        if self.phase == "discover" and not error:
            self.phase = "show"
            try:
                self.provider.inspect_vision(self.target)
                return
            except ValueError as exc:
                error = str(exc)
        if self.phase == "show":
            message = (f"Vision supported · {self.target}" if self.target == self.provider.vision_model
                       else "This model did not advertise vision capability.")
        else:
            message = "Analysis completed." if self.result.toPlainText().strip() else "Model returned no answer."
        self.phase = ""
        self.status.setText(error or message)
        self.controls()
