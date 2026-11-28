"""Explicit snapshot and recovery controls attached to the Command Centre."""
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QInputDialog, QLabel, QPlainTextEdit, QVBoxLayout

from zivra.agents.checkpoints import Checkpoints, eligible
from zivra.ai.orchestration import Objective


class SnapshotControls:
    def __init__(self, centre, row):
        self.centre = centre
        self.store = Checkpoints(centre.window.settings.directory)
        self.tracked = None
        self.writing = False
        self.save = centre.button(row, "Save checkpoint", self.begin)
        self.browse = centre.button(row, "Saved objectives", self.choose)

    def controls(self):
        c = self.centre
        self.browse.setEnabled(not c.busy and not self.writing)
        self.save.setEnabled(bool(not c.busy and not self.writing and c.task and eligible(c.task)))

    def job(self, work, done):
        c = self.centre
        self.writing = True
        c.controls()

        def ended(value, error):
            self.writing = False
            c.controls()
            if error:
                c.status.setText(error)
            else:
                done(value)
        c.window.start_job(work, ended)

    def begin(self):
        c = self.centre
        if not c.window.confirm("Save this objective and completed evidence locally, including future steps of this run?"):
            return
        task, project = c.task, c.project

        def saved(_):
            self.tracked = task.id
            c.status.setText("Checkpoint saved. Completed steps will update this snapshot.")
        self.job(lambda: self.store.save(task, project), saved)

    def after_step(self, proceed):
        c = self.centre
        if c.task.id != self.tracked:
            proceed()
            return
        task, project = c.task, c.project

        def saved(_, error):
            if error:
                self.tracked = None
                c.window.show_error("Checkpoint update failed. The previous snapshot is preserved. " + error)
            proceed()
        c.window.start_job(lambda: self.store.save(task, project, active=True), saved)

    def choose(self):
        self.job(self.store.entries, self.listed)

    def listed(self, rows):
        c = self.centre
        if not rows:
            c.status.setText("No saved objectives.")
            return
        items = [f"{key[:8]} · {state} · {goal}" for key, goal, state in rows]
        item, ok = QInputDialog.getItem(c, "Saved objectives", "Select a snapshot", items, 0, False)
        if ok:
            key = rows[items.index(item)][0]
            self.job(lambda: self.store.get(key), lambda data: self.open(key, data))

    def open(self, key, data):
        c = self.centre
        goal, state, record = data
        dialog = QDialog(c)
        dialog.setWindowTitle("Saved objective")
        dialog.resize(660, 430)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Saved evidence · " + state))
        text = QPlainTextEdit(readOnly=True)
        text.setPlainText(goal + "\nSources: " + ", ".join(record["sources"]) + "\n\n" +
                          "\n\n".join(f"{name}\n{value}" for name, value in record["evidence"]))
        layout.addWidget(text)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        restart = buttons.addButton("New plan from objective", QDialogButtonBox.ButtonRole.ActionRole)
        resume = buttons.addButton("Resume in previewed plan", QDialogButtonBox.ButtonRole.ActionRole)
        erase = buttons.addButton("Delete", QDialogButtonBox.ButtonRole.DestructiveRole)
        layout.addWidget(buttons)
        resume.setEnabled(bool(c.task and eligible(c.task) and c.task.request.objective == goal))
        buttons.rejected.connect(dialog.reject)
        restart.clicked.connect(lambda: dialog.done(2))
        resume.clicked.connect(lambda: dialog.done(3))
        erase.clicked.connect(lambda: dialog.done(4))
        choice = dialog.exec()
        if choice == 2:
            for box in c.sources.values():
                box.setChecked(False)
            c.project = None
            c.path_label.setText("No project selected")
            c.temporary.setChecked(True)
            c.model.setChecked(False)
            c.goal.setText(goal)
            c.invalidate()
            c.status.setText("Choose sources again. Turn off Temporary to resume a saved read-only objective.")
        elif choice == 3:
            previewed = c.task
            fresh, project = Objective(previewed.request), c.project

            def resumed(_):
                if c.task is not previewed or c.project != project:
                    c.status.setText("Source selections changed. Preview a new plan before resuming.")
                    return
                c.task = fresh
                c.display()
                c.controls()
                c.status.setText("Saved reads restored. Review the remaining steps before Run plan.")
            self.job(lambda: self.store.resume(key, fresh, project), resumed)
        elif choice == 4 and c.window.confirm("Permanently delete this saved objective and evidence?"):
            if self.tracked == key:
                self.tracked = None
            self.job(lambda: self.store.remove(key), lambda _: c.status.setText("Saved objective deleted."))
