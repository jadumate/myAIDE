"""AI worker thread (SPEC v0.2 - A1).

Every AI call runs here so the UI thread never blocks. The worker never
touches widgets; results travel back as signals.
"""

from PySide6.QtCore import QThread, Signal

from ai.client_base import AIClient, AIError
from core.i18n import tr


class AnalyzeWorker(QThread):
    """One-shot thread that performs a single analyze_code call."""

    succeeded = Signal(dict)
    failed = Signal(str)  # message to show the user

    def __init__(self, client: AIClient, language: str, code: str, parent=None):
        super().__init__(parent)
        self._client = client
        self._language = language
        self._code = code
        self._cancelled = False

    def cancel(self) -> None:
        """Discard the result. The request itself is not aborted. (B1)"""
        self._cancelled = True

    def run(self) -> None:
        try:
            result = self._client.analyze_code(self._language, self._code)
        except AIError as exc:
            if not self._cancelled:
                self.failed.emit(exc.user_message)
            return
        except Exception as exc:  # an unexpected error must not kill the UI
            if not self._cancelled:
                self.failed.emit(tr("err.unexpected", detail=exc))
            return

        if not self._cancelled:
            self.succeeded.emit(result)
