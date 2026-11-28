"""Small bundled SDK example exposing local interpreter and Qt versions."""
from platform import python_version
from PySide6.QtCore import qVersion
from zivra import __version__
from .base import Manifest, Plugin


def create():
    manifest = Manifest("runtime", "Runtime information", "1.0.0",
                        "Read local application and runtime versions", ("runtime.info",), ("runtime.read",))
    def report(intent):
        if intent.action != "runtime.info" or intent.detail:
            raise ValueError("Runtime information accepts no arguments.")
        return f"ZIVRA {__version__} · Python {python_version()} · Qt {qVersion()}"
    return Plugin(manifest, report)
