"""AI client interface and errors (SPEC v0.1 section 11 / v0.2 section 11).

The UI knows this interface and these errors, nothing else. HTTP status
codes and requests exceptions never reach the UI.
"""

from abc import ABC, abstractmethod

from core import i18n


class AIError(Exception):
    """Base class for AI errors.

    The message is stored as a string key and resolved when displayed.
    """

    key = "err.unexpected"
    format_args: dict | None = None

    @property
    def user_message(self) -> str:
        return i18n.tr(self.key, **(self.format_args or {}))

    def __str__(self) -> str:
        return super().__str__() or self.user_message


class AIConnectionError(AIError):
    key = "err.connection"


class AIAuthError(AIError):
    key = "err.auth"


class AIModelError(AIError):
    key = "err.model"


class AITimeoutError(AIError):
    key = "err.timeout"

    def __init__(self, seconds: int | None = None):
        super().__init__()
        if seconds is not None:
            self.key = "err.timeout_sec"
            self.format_args = {"sec": seconds}


class AIParseError(AIError):
    key = "err.parse"


class AIConfigError(AIError):
    key = "err.config"


class AIClient(ABC):
    """Common interface for every AI provider implementation."""

    #: True for stub implementations. The UI marks them so canned answers
    #: are never mistaken for a real analysis.
    is_stub: bool = False

    #: Language the AI answers in; set by the sidebar [EN]/[KR] toggle.
    #: The analyze_code signature stays exactly as SPEC v0.1 section 11.
    response_language: str = i18n.EN

    def set_response_language(self, lang: str) -> None:
        self.response_language = lang

    def is_ready(self) -> bool:
        """False when the client still needs configuration. (SPEC v0.2 - A6)"""
        return True

    @abstractmethod
    def analyze_code(self, language: str, selected_code: str) -> dict:
        """Analyze the selected code and return a dict shaped like this:

            {
                "intent": str,
                "warnings": list[str],
                "alternative_a": {"description": str, "code": str} | None,
                "alternative_b": {"description": str, "code": str} | None,
            }

        Raises an AIError subclass on failure.
        """
        raise NotImplementedError

    def fill_code(self, language: str, context: str) -> dict:
        """Write code where the caret is. Same return shape as analyze_code.

        `context` is the surrounding source with FILL_MARKER at the caret.
        analyze_code keeps its SPEC v0.1 signature; fill-in is a separate
        entry point rather than an extra argument.
        """
        raise NotImplementedError


EMPTY_RESULT = {
    "intent": "",
    "warnings": [],
    "alternative_a": None,
    "alternative_b": None,
}
