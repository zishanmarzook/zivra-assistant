"""Asynchronous provider contract. One operation at a time per instance."""
from PySide6.QtCore import QObject, Signal


class ChatProvider(QObject):
    models = Signal(list)
    delta = Signal(str)
    finished = Signal(str)  # Empty on success, user-facing diagnostic otherwise.

    def discover(self) -> None:
        raise NotImplementedError

    def generate(self, model: str, messages: list[dict], temperature: float,
                 limit: int, timeout: int) -> None:
        raise NotImplementedError

    def cancel(self) -> None:
        raise NotImplementedError
