"""AI analysis sidebar (SPEC v0.1 section 14 / SPEC v0.2 - A8, B6, B7).

Four areas: intent / warnings / alternative A / alternative B.
An EN/KR dropdown and the [AI] button sit at the top right. The dropdown
selects the language the AI answers in; the UI itself is always English.

This file never calls an AI provider. It only displays a result dict.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core import i18n
from core.i18n import tr
from ui.editor import monospace_font


class OutputLanguageCombo(QComboBox):
    """EN / KR dropdown selecting the language the AI answers in."""

    languageChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setToolTip(tr("side.output_tip"))
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("QComboBox { padding: 2px 6px; font-size: 11px; }")

        for code in i18n.OUTPUT_LANGUAGES:
            self.addItem(i18n.OUTPUT_LANGUAGE_LABEL[code], code)
        self.setFixedWidth(64)

        self.sync()
        self.currentIndexChanged.connect(self._on_index_changed)

    def _on_index_changed(self, index: int) -> None:
        code = self.itemData(index)
        if code and code != i18n.output_language():
            self.languageChanged.emit(code)

    def sync(self) -> None:
        """Match the dropdown to the current output language."""
        index = self.findData(i18n.output_language())
        if index >= 0 and index != self.currentIndex():
            blocked = self.blockSignals(True)
            self.setCurrentIndex(index)
            self.blockSignals(blocked)


class CodeBlock(QWidget):
    """One alternative: description + code + [Apply to current code]."""

    applyClicked = Signal()

    def __init__(self, title_key: str, parent=None):
        super().__init__(parent)
        # Do not use isVisible() to decide state: a child widget reports
        # False until its window is shown, which breaks the apply logic.
        self.has_content = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.title = QLabel(tr(title_key))
        self.title.setStyleSheet("font-weight: bold;")

        self.description = QLabel()
        self.description.setWordWrap(True)

        # Suggested code is monospaced too. (SPEC v0.2 - B6)
        self.code = QPlainTextEdit()
        self.code.setReadOnly(True)
        self.code.setFont(monospace_font())
        self.code.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.code.setStyleSheet("background: #f5f5f5;")
        self.code.setMinimumHeight(90)
        self.code.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)

        self.apply_button = QPushButton(tr("side.apply"))
        self.apply_button.setEnabled(False)
        self.apply_button.clicked.connect(self.applyClicked)

        for widget in (self.title, self.description, self.code, self.apply_button):
            layout.addWidget(widget)

    def set_content(self, alternative: dict | None) -> None:
        if not alternative or not alternative.get("code"):
            self.has_content = False
            self.setVisible(False)
            return
        self.has_content = True
        self.setVisible(True)
        self.description.setText(alternative.get("description", ""))
        self.code.setPlainText(alternative["code"])
        self._fit_height()

    def _fit_height(self) -> None:
        lines = self.code.toPlainText().count("\n") + 1
        row = self.code.fontMetrics().lineSpacing()
        self.code.setFixedHeight(min(max(lines, 3), 20) * row + 16)

    def clear(self) -> None:
        self.has_content = False
        self.description.clear()
        self.code.clear()
        self.apply_button.setEnabled(False)
        self.setVisible(False)


class AiSidebar(QWidget):
    analyzeRequested = Signal()
    retryRequested = Signal()
    applyRequested = Signal(str)  # "a" or "b"
    outputLanguageChanged = Signal(str)
    settingsRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.is_stub = False
        self._build()
        self.show_idle()

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        header = QWidget()
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(12, 12, 12, 8)
        header_layout.setSpacing(6)

        # --- title row: heading left, language dropdown + [AI] right ---
        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        self.heading = QLabel(tr("side.heading"))
        self.heading.setStyleSheet("font-weight: bold; font-size: 15px;")
        self.lang_combo = OutputLanguageCombo()
        self.lang_combo.languageChanged.connect(self.outputLanguageChanged)

        # [AI] runs the analysis, right next to the language dropdown.
        self.analyze_button = QPushButton(tr("side.analyze"))
        self.analyze_button.setToolTip(tr("side.analyze_tip"))
        self.analyze_button.setCursor(Qt.PointingHandCursor)
        self.analyze_button.clicked.connect(self.analyzeRequested)

        title_row.addWidget(self.heading)
        title_row.addStretch(1)
        title_row.addWidget(self.lang_combo)
        title_row.addWidget(self.analyze_button)
        header_layout.addLayout(title_row)

        # Extension-based guess only. Manual override is Beta. (SPEC v0.2 - B7)
        self.language_label = QLabel()
        self.language_label.setStyleSheet("color: gray;")

        self.status_label = QLabel()
        self.status_label.setWordWrap(True)

        self.retry_button = QPushButton(tr("side.retry"))
        self.retry_button.clicked.connect(self.retryRequested)
        self.retry_button.setVisible(False)

        # Shown instead of [Retry] when the AI is not configured yet. (A6)
        self.settings_button = QPushButton(tr("side.open_settings"))
        self.settings_button.clicked.connect(self.settingsRequested)
        self.settings_button.setVisible(False)

        for widget in (
            self.language_label,
            self.status_label,
            self.retry_button,
            self.settings_button,
        ):
            header_layout.addWidget(widget)
        outer.addWidget(header)

        # --- scrollable result area ---
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(12, 4, 12, 12)
        body_layout.setSpacing(14)

        self.intent_title = QLabel(tr("side.intent"))
        self.intent_title.setStyleSheet("font-weight: bold;")
        self.intent_label = QLabel()
        self.intent_label.setWordWrap(True)
        self.intent_label.setTextInteractionFlags(Qt.TextSelectableByMouse)

        self.warning_title = QLabel(tr("side.warnings"))
        self.warning_title.setStyleSheet("font-weight: bold;")
        self.warning_label = QLabel()
        self.warning_label.setWordWrap(True)
        self.warning_label.setTextInteractionFlags(Qt.TextSelectableByMouse)

        self.block_a = CodeBlock("side.title_a")
        self.block_b = CodeBlock("side.title_b")
        self.block_a.applyClicked.connect(lambda: self.applyRequested.emit("a"))
        self.block_b.applyClicked.connect(lambda: self.applyRequested.emit("b"))

        for widget in (
            self.intent_title,
            self.intent_label,
            self.warning_title,
            self.warning_label,
            self.block_a,
            self.block_b,
        ):
            body_layout.addWidget(widget)
        body_layout.addStretch(1)

        self.scroll.setWidget(body)
        outer.addWidget(self.scroll, 1)

        self._result_widgets = (
            self.intent_title,
            self.intent_label,
            self.warning_title,
            self.warning_label,
        )

    # ------------------------------------------------------------------
    # language labels
    # ------------------------------------------------------------------

    def set_language(self, language: str) -> None:
        """Programming language of the open file."""
        self.language_label.setText(tr("side.language", lang=language))

    def set_stub_mode(self, is_stub: bool) -> None:
        """Mark the button when a stub client is answering.

        Canned answers look like real ones until you read them closely, so
        the mode has to be visible without opening a menu.
        """
        self.is_stub = is_stub
        if is_stub:
            self.analyze_button.setText(tr("side.analyze_mock"))
            self.analyze_button.setToolTip(tr("side.analyze_mock_tip"))
            self.analyze_button.setStyleSheet(
                "QPushButton { color: #b9770e; font-weight: bold; }"
            )
        else:
            self.analyze_button.setText(tr("side.analyze"))
            self.analyze_button.setToolTip(tr("side.analyze_tip"))
            self.analyze_button.setStyleSheet("")

    def sync_output_language(self) -> None:
        self.lang_combo.sync()

    # ------------------------------------------------------------------
    # status (SPEC v0.1 section 17)
    # ------------------------------------------------------------------

    def _set_status(self, text: str, is_error: bool = False) -> None:
        self.status_label.setStyleSheet(
            "color: #c0392b;" if is_error else "color: gray;"
        )
        self.status_label.setText(text)

    def show_idle(self) -> None:
        self.analyze_button.setEnabled(True)
        self.retry_button.setVisible(False)
        self.settings_button.setVisible(False)
        self.status_label.clear()
        self._set_result_visible(False)

    def show_busy(self, fill_in: bool = False) -> None:
        self.analyze_button.setEnabled(False)
        self.retry_button.setVisible(False)
        self.settings_button.setVisible(False)
        self._set_status(tr("state.filling" if fill_in else "state.busy"))

    def show_error(self, message: str) -> None:
        self.analyze_button.setEnabled(True)
        self.retry_button.setVisible(True)
        self.settings_button.setVisible(False)
        self._set_status(message, is_error=True)
        self._set_result_visible(False)

    def show_notice(self, message: str) -> None:
        """Not an error, but no request was sent (nothing selected, ...)."""
        self.analyze_button.setEnabled(True)
        self.retry_button.setVisible(False)
        self.settings_button.setVisible(False)
        self._set_status(message, is_error=True)

    def show_config_required(self, message: str) -> None:
        """No API settings yet: offer the settings dialog. (SPEC v0.2 - A6)"""
        self.analyze_button.setEnabled(True)
        self.retry_button.setVisible(False)
        self.settings_button.setVisible(True)
        self._set_status(message, is_error=True)

    # ------------------------------------------------------------------
    # result
    # ------------------------------------------------------------------

    def show_result(self, result: dict, fill_in: bool = False) -> None:
        self.analyze_button.setEnabled(True)
        self.retry_button.setVisible(False)
        self.settings_button.setVisible(False)
        self._set_status(tr("state.fill_done" if fill_in else "state.done"))

        self._set_result_visible(True)
        self.intent_label.setText(result.get("intent") or tr("side.no_intent"))

        warnings = result.get("warnings") or []
        self.warning_label.setText(
            "\n".join(f"- {w}" for w in warnings) if warnings else tr("side.no_warning")
        )

        self.block_a.set_content(result.get("alternative_a"))
        self.block_b.set_content(result.get("alternative_b"))
        self.set_apply_enabled(True)

        # A new result starts at the top, not wherever the last one was left.
        self.scroll.verticalScrollBar().setValue(0)

    def set_apply_enabled(self, enabled: bool) -> None:
        """Lock the apply buttons once the snapshot is invalid. (A2)"""
        for block in (self.block_a, self.block_b):
            if block.has_content:
                block.apply_button.setEnabled(enabled)

    def mark_stale(self, fill_in: bool = False) -> None:
        self.set_apply_enabled(False)
        self._set_status(
            tr("state.fill_stale" if fill_in else "state.stale"), is_error=True
        )

    def mark_applied(self, which: str, fill_in: bool = False) -> None:
        """Prevent applying the same result twice. (A2)"""
        self.set_apply_enabled(False)
        self._set_status(
            tr(
                "state.fill_applied" if fill_in else "state.applied",
                which="A" if which == "a" else "B",
            )
        )

    def _set_result_visible(self, visible: bool) -> None:
        for widget in self._result_widgets:
            widget.setVisible(visible)
        if not visible:
            self.block_a.clear()
            self.block_b.clear()
