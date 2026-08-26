"""Code editor (SPEC v0.1 section 6).

QPlainTextEdit based: monospaced font, selection, clipboard, undo/redo.
Alpha has no line numbers and no syntax highlighting. (SPEC v0.2 - B5/B6)
This file never calls an AI provider. (SPEC v0.1 section 10)
"""

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QPlainTextEdit

from config import settings


def monospace_font() -> QFont:
    """Pick the first configured monospaced family the system actually has."""
    available = set(QFontDatabase.families())
    for family in settings.EDITOR_FONT_FAMILIES:
        if family in available:
            font = QFont(family, settings.EDITOR_FONT_SIZE)
            break
    else:
        font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        font.setPointSize(settings.EDITOR_FONT_SIZE)
    font.setFixedPitch(True)
    font.setStyleHint(QFont.Monospace)
    return font


class CodeEditor(QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFont(monospace_font())
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setTabStopDistance(
            4 * self.fontMetrics().horizontalAdvance(" ")
        )
        self.setUndoRedoEnabled(True)

    # --- selection ---

    def has_selection(self) -> bool:
        return self.textCursor().hasSelection()

    def selected_text(self) -> str:
        """Selected text. Qt uses U+2029 for newlines; convert back to LF."""
        return self.textCursor().selectedText().replace(" ", "\n")

    def selection_range(self) -> tuple[int, int]:
        cursor = self.textCursor()
        return cursor.selectionStart(), cursor.selectionEnd()

    def text_in_range(self, start: int, end: int) -> str:
        """Current text in a character range. Used for snapshot checks."""
        doc_text = self.toPlainText()
        return doc_text[start:end]

    # --- cursor position, for the status bar ---

    def cursor_line_col(self) -> tuple[int, int]:
        cursor = self.textCursor()
        return cursor.blockNumber() + 1, cursor.positionInBlock() + 1
