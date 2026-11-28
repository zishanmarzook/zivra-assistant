from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget
from zivra.companion.server import Server


class CompanionPage(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.server = None
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Same-computer browser preview. Access to tasks, workflow history and system metrics."))
        self.address = QLineEdit(readOnly=True, placeholderText="Local service disabled")
        self.code = QLineEdit(readOnly=True, placeholderText="Single-use pairing code")
        layout.addWidget(self.address)
        layout.addWidget(self.code)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.toggle = QPushButton("Enable loopback companion")
        self.issue = QPushButton("Issue 2-minute code")
        self.revoke = QPushButton("Revoke access")
        for button in (self.toggle,self.issue,self.revoke):
            row.addWidget(button)
        self.toggle.clicked.connect(self.switch)
        self.issue.clicked.connect(self.new_code)
        self.revoke.clicked.connect(self.forget)
        self.status = QLabel("Disabled")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        layout.addStretch()
        self.timer = QTimer(self, interval=1000)
        self.timer.timeout.connect(self.update_state)
        self.update_state()

    def switch(self):
        if self.server:
            self.stop()
        else:
            try:
                self.server = Server(self.window.settings.directory)
            except OSError as error:
                self.status.setText(str(error))
                return
            self.address.setText(self.server.origin)
            self.toggle.setText("Disable companion")
            self.timer.start()
            self.update_state()

    def new_code(self):
        self.code.setText(self.server.access.issue())
        self.update_state()

    def forget(self):
        self.server.access.revoke()
        self.update_state()

    def update_state(self):
        self.issue.setEnabled(self.server is not None)
        self.revoke.setEnabled(self.server is not None)
        if self.server:
            self.server.model = self.window.ai.models.currentText()
            name, pending = self.server.access.status()
            self.status.setText("Connected · " + name if name else "Listening on loopback · no paired browser")
            if not pending:
                self.code.clear()

    def stop(self):
        self.timer.stop()
        if self.server:
            self.server.stop()
            self.server = None
        self.address.clear()
        self.code.clear()
        self.status.setText("Disabled")
        self.toggle.setText("Enable loopback companion")
        self.update_state()
