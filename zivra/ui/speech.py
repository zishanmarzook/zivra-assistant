"""User-activated Windows speech output through Qt's local SAPI backend."""
from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from zivra.system.windows import IS_WINDOWS


class SpeechPanel(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.engine = None
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        layout.addLayout(row)
        activate = QPushButton("Enable Windows speech output")
        activate.setEnabled(IS_WINDOWS)
        activate.clicked.connect(self.activate)
        row.addWidget(activate)
        self.voice = QComboBox()
        row.addWidget(self.voice)
        self.rate = QDoubleSpinBox()
        self.rate.setRange(-1, 1)
        self.rate.setSingleStep(0.1)
        self.rate.setPrefix("Rate ")
        row.addWidget(self.rate)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.speak = QPushButton("Speak latest chat answer")
        self.stop = QPushButton("Stop speaking")
        self.mute = QCheckBox("Mute")
        for widget in (self.speak, self.stop, self.mute):
            row.addWidget(widget)
        self.status = QLabel("Speech output off" if IS_WINDOWS else "Speech output requires Windows SAPI.")
        layout.addWidget(self.status)
        self.speak.setEnabled(False)
        self.stop.setEnabled(False)
        self.speak.clicked.connect(self.read_answer)
        self.stop.clicked.connect(self.silence)
        self.mute.toggled.connect(self.muted)

    def activate(self):
        from PySide6.QtTextToSpeech import QTextToSpeech
        if self.engine is None:
            if "sapi" not in QTextToSpeech.availableEngines():
                self.status.setText("Windows SAPI engine unavailable.")
                return
            self.engine = QTextToSpeech("sapi", self)
            self.engine.stateChanged.connect(lambda state: self.status.setText("Speech output · " + state.name))
        self.voice.clear()
        for voice in self.engine.availableVoices():
            self.voice.addItem(voice.name(), voice)
        ready = self.voice.count() > 0
        self.speak.setEnabled(ready and not self.mute.isChecked())
        self.stop.setEnabled(ready)
        self.status.setText("Ready" if ready else "No installed SAPI voices found.")

    def muted(self, checked):
        if checked:
            self.silence()
        self.speak.setEnabled(bool(self.voice.count()) and not checked)

    def silence(self):
        if self.engine:
            self.engine.stop()

    def read_answer(self):
        turns = self.window.ai.session.turns
        if not turns:
            self.status.setText("Complete an AI chat turn first.")
            return
        if self.engine and not self.mute.isChecked():
            self.engine.setVoice(self.voice.currentData())
            self.engine.setRate(self.rate.value())
            self.engine.say(turns[-1].answer[:8000])
