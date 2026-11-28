"""Session grants and existing privacy controls in one place."""
from PySide6.QtWidgets import QHBoxLayout, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget
from zivra.ai.orchestration import Source


class PrivacyPage(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        layout = QVBoxLayout(self)
        from zivra.ui.backup import BackupPanel
        layout.addWidget(BackupPanel(window))
        self.details = QPlainTextEdit(readOnly=True)
        layout.addWidget(self.details, 1)
        for buttons in ((("Refresh", self.refresh), ("Clear project and agent selections", self.clear_paths),
                         ("Reject pending chat proposal", self.reject)),
                        (("Manage memory", lambda: self.open("Memory")),
                         ("Manage schedules", lambda: self.open("Automation")),
                         ("Manage capabilities", lambda: self.open("Plugins")),
                         ("Execution events", lambda: self.open("Laboratory")))):
            row = QHBoxLayout()
            layout.addLayout(row)
            for title, action in buttons:
                button = QPushButton(title)
                row.addWidget(button)
                button.clicked.connect(lambda checked=False, callback=action: callback())

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def open(self, name):
        self.window.navigation.setCurrentRow(self.window.pages.indexOf(self.window.layouts[name].parentWidget()))

    def refresh(self):
        window = self.window
        def show(state, error):
            paths = window.agents.selection
            selections = list(paths) if isinstance(paths, tuple) else ([paths] if paths else [])
            project = window.centre.project
            task = window.centre.task
            lines = ["LOCAL DATA", str(window.settings.directory),
                     "Personal memory · " + (error or ("Enabled" if state else "Disabled")),
                     "Model requests · http://127.0.0.1:11434", "External account connections · none",
                     "", "CURRENT SELECTIONS", "Project · " + str(project or "None"),
                     "Agent selections · " + (", ".join(map(str,selections)) or "None"),
                     "", "COMMAND CENTRE", "Objective · " + (task.status if task else "None"),
                     "Plan capabilities · " + (", ".join(sorted(task.allowed)) if task else "None"),
                     "Pending chat proposal · " + (window.ai.pending.name if window.ai.pending else "None"),
                     "", "BUNDLED CAPABILITIES"]
            for identifier, status in window.assistant.plugins.status().items():
                lines.append(f"{identifier} · {status}")
            lines.extend(["", "Scheduled workflows can run reviewed read-only reports while ZIVRA is open.",
                          "Open Memory to export or reset saved records. Open Laboratory for execution events."])
            self.details.setPlainText("\n".join(lines))
        window.start_job(window.memory.store.state, show)

    def clear_paths(self):
        w = self.window
        if w.centre.task and Source.PROJECT in w.centre.task.request.sources:
            w.centre.cancel()
        w.centre.project = None
        w.centre.path_label.setText("No project selected")
        w.centre.sources[Source.PROJECT].setChecked(False)
        if w.agents.selection is not None:
            w.agents.cancel()
            w.agents.selection = None
            w.agents.target.clear()
        self.refresh()

    def reject(self):
        self.window.ai.forget_proposal()
        self.refresh()
