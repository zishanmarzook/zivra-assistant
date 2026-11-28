"""Desktop entry point and a read-only diagnostic CLI for development."""
import argparse
import json
import sys
from sqlite3 import DatabaseError
from zivra import __version__


def main(argv=None):
    parser = argparse.ArgumentParser(description="ZIVRA local Windows assistant")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--diagnose", action="store_true", help="Print a read-only local system report without launching the UI")
    parser.add_argument("--smoke-test", action="store_true", help="Exercise the Qt UI, command worker and monitoring, then exit")
    args = parser.parse_args(argv)
    from zivra.config import Settings, data_directory
    if args.diagnose:
        from zivra.core.assistant import Assistant
        try:
            assistant = Assistant(Settings())
        except (DatabaseError, OSError, ValueError, RuntimeError) as error:
            print(f"Profile unavailable: {error}. Retain a copy before attempting recovery.", file=sys.stderr)
            return 1
        try:
            result = assistant.respond("system status")
            print(result)
            return 1 if result.startswith("Could not complete") else 0
        finally:
            assistant.shutdown()
    from PySide6.QtCore import QTimer, Qt
    from PySide6.QtWidgets import QApplication, QMessageBox
    from zivra.ui.instance import Instance
    from zivra.ui.main_window import MainWindow
    app = QApplication.instance() or QApplication([sys.argv[0]])
    app.setApplicationName("ZIVRA")
    app.setOrganizationName("ZIVRA")
    directory = data_directory()
    instance = None
    window = None
    acquired = False
    try:
        directory.mkdir(parents=True, exist_ok=True)
        instance = Instance(directory)
        acquired = instance.acquire(lambda: window.restore() if window else None)
        if not acquired:
            return 2 if args.smoke_test else 0
        settings = Settings(directory)
        from zivra.productivity.routines import Routines
        from zivra.agents.checkpoints import Checkpoints
        notices = []
        for store, label in ((Routines, "workflow runs"), (Checkpoints, "saved objectives")):
            try:
                count = store(settings.directory).recover_interrupted()
                if count:
                    notices.append(f"{count} interrupted {label}.")
            except (DatabaseError, ValueError) as error:
                notices.append(f"Recovery unavailable for {label}: {error}")
        window = MainWindow(settings)
        if notices:
            window.statusBar().showMessage(" ".join(notices))
        window.show()
        if args.smoke_test:
            # Check real worker results, not just whether a window was constructed.
            window.submit("system status")
            state = {"attempts": 0, "passed": False}

            def verify():
                state["attempts"] += 1
                if not window.foreground_busy and not window.monitor_busy:
                    state["passed"] = "RAM:" in window.chat.toPlainText() and "Disk free:" in window.monitor_text.text()
                    from psutil import Process
                    print(json.dumps({"ui_smoke_passed": state["passed"], "rss_mb": round(Process().memory_info().rss / 1024**2, 1)}), flush=True)
                    window.request_quit()
                elif state["attempts"] >= 100:
                    print("UI smoke test timed out", flush=True)
                    window.request_quit()
                else:
                    QTimer.singleShot(100, verify)

            QTimer.singleShot(300, verify)
        code = app.exec()
        return (0 if state["passed"] else 1) if args.smoke_test else code
    except (DatabaseError, OSError, ValueError, RuntimeError) as error:
        notice = (f"Could not open ZIVRA.\n{error}\n\nProfile: {directory}\n"
                  "Quit other instances and check available disk space and access. Keep a copy of this "
                  "directory before using a compatible version or restoring a backup into a new profile.")
        if args.smoke_test:
            print(notice, file=sys.stderr)
        else:
            dialog = QMessageBox(QMessageBox.Icon.Critical, "ZIVRA startup", "", QMessageBox.StandardButton.Ok)
            dialog.setTextFormat(Qt.TextFormat.PlainText)
            dialog.setText(notice)
            dialog.exec()
        return 1
    finally:
        if acquired:
            instance.close()


if __name__ == "__main__":
    raise SystemExit(main())
