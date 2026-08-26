"""Selection snapshot and validation (SPEC v0.2 - A2).

The selection is captured when the analysis is requested and re-checked when
the user applies a suggestion. If the range no longer matches, nothing is
applied. Edited ranges are never auto-corrected: rejecting and asking for a
fresh analysis is simpler and safer.
"""

from dataclasses import dataclass

from config import settings
from core.i18n import tr


@dataclass(frozen=True)
class SelectionSnapshot:
    start: int
    end: int
    text: str
    language: str

    @property
    def line_count(self) -> int:
        return self.text.count("\n") + 1

    @property
    def char_count(self) -> int:
        return len(self.text)


def is_still_valid(document_text: str, snap: SelectionSnapshot) -> bool:
    """True if the snapshot range still holds the same text."""
    if snap.end > len(document_text):
        return False
    return document_text[snap.start : snap.end] == snap.text


def check_size(snap: SelectionSnapshot) -> str | None:
    """Return a message when the selection is too large, else None.

    (SPEC v0.2 - A5. Wired into the UI in Phase 4.)
    """
    if (
        snap.line_count > settings.MAX_SELECTION_LINES
        or snap.char_count > settings.MAX_SELECTION_CHARS
    ):
        return tr(
            "err.too_large",
            lines=settings.MAX_SELECTION_LINES,
            chars=settings.MAX_SELECTION_CHARS,
        )
    return None
