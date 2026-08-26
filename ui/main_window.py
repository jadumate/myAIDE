"""Main window (SPEC v0.1 section 5 / SPEC v0.2 - A1, A2, A3, A5, A7).

Phase 1: editor shell, open/save, encoding, close confirmation, undo/redo.
Phase 2: AI sidebar, worker thread, snapshot check, reindent, apply A/B.
Phase 3: settings dialog and the real OpenAI-compatible client.
Phase 4: size limit, error handling and UI polish.

All user-visible text comes from core.i18n. The UI is English only.
"""

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence, QTextCursor
from PySide6.QtWidgets import (
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QSplitter,
)

from ai.client_base import AIClient
from ai.client_mock import MockClient
from ai.client_openai import OpenAIClient
from ai.worker import AnalyzeWorker
from config import settings
from core import fileio, i18n, indent
from core.i18n import tr
from core.language import EXT_MAP, PLAIN_TEXT, detect_language
from core.selection import SelectionSnapshot, check_size, is_still_valid
from ui.ai_sidebar import AiSidebar
from ui.editor import CodeEditor
from ui.settings_dialog import SettingsDialog

FILE_FILTER = tr(
    "file.filter", exts=" ".join(f"*{ext}" for ext in sorted(EXT_MAP))
)


def default_client() -> AIClient:
    """Real client by default; MYAIDE_MOCK=1 keeps the Phase 2 stub."""
    if os.environ.get("MYAIDE_MOCK"):
        return MockClient()
    return OpenAIClient()


class MainWindow(QMainWindow):
    def __init__(self, client: AIClient | None = None):
        super().__init__()
        self.current_path: str | None = None
        self.current_encoding = "UTF-8"
        self.language = PLAIN_TEXT

        self.client: AIClient = client or default_client()
        self.client.set_response_language(i18n.output_language())
        self.worker: AnalyzeWorker | None = None
        self.snapshot: SelectionSnapshot | None = None
        self.result: dict | None = None
        self._applying = False

        self.resize(settings.WINDOW_WIDTH, settings.WINDOW_HEIGHT)

        self.editor = CodeEditor()
        self._build_ui()
        self._build_menu()
        self._connect_signals()
        self._update_title()
        self._update_status()

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.addWidget(self.editor)

        self.sidebar = AiSidebar()
        self.splitter.addWidget(self.sidebar)

        self.splitter.setStretchFactor(0, settings.SPLITTER_RATIO[0])
        self.splitter.setStretchFactor(1, settings.SPLITTER_RATIO[1])
        total = settings.WINDOW_WIDTH
        self.splitter.setSizes(
            [
                total * settings.SPLITTER_RATIO[0] // 100,
                total * settings.SPLITTER_RATIO[1] // 100,
            ]
        )
        self.splitter.setChildrenCollapsible(False)
        self.editor.setMinimumWidth(320)
        self.sidebar.setMinimumWidth(300)
        self.setCentralWidget(self.splitter)

        self.status_label = QLabel()
        self.statusBar().addPermanentWidget(self.status_label)

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu(tr("menu.file"))
        self.act_open = QAction(tr("menu.open"), self)
        self.act_open.setShortcut(QKeySequence.Open)
        self.act_save = QAction(tr("menu.save"), self)
        self.act_save.setShortcut(QKeySequence.Save)
        self.act_save_as = QAction(tr("menu.save_as"), self)
        self.act_save_as.setShortcut(QKeySequence.SaveAs)
        self.act_settings = QAction(tr("menu.settings"), self)
        self.act_exit = QAction(tr("menu.exit"), self)
        self.act_exit.setShortcut(QKeySequence.Quit)
        for act in (self.act_open, self.act_save, self.act_save_as):
            file_menu.addAction(act)
        file_menu.addSeparator()
        file_menu.addAction(self.act_settings)
        file_menu.addSeparator()
        file_menu.addAction(self.act_exit)

        edit_menu = self.menuBar().addMenu(tr("menu.edit"))
        self.act_undo = QAction(tr("menu.undo"), self)
        self.act_undo.setShortcut(QKeySequence.Undo)
        self.act_redo = QAction(tr("menu.redo"), self)
        self.act_redo.setShortcut(QKeySequence.Redo)
        self.act_cut = QAction(tr("menu.cut"), self)
        self.act_cut.setShortcut(QKeySequence.Cut)
        self.act_copy = QAction(tr("menu.copy"), self)
        self.act_copy.setShortcut(QKeySequence.Copy)
        self.act_paste = QAction(tr("menu.paste"), self)
        self.act_paste.setShortcut(QKeySequence.Paste)
        for act in (self.act_undo, self.act_redo):
            edit_menu.addAction(act)
        edit_menu.addSeparator()
        for act in (self.act_cut, self.act_copy, self.act_paste):
            edit_menu.addAction(act)

        # [AI] on the menu bar runs the analysis directly - no submenu.
        self.act_analyze = QAction(tr("menu.ai"), self)
        self.act_analyze.setShortcut(QKeySequence("Ctrl+Shift+A"))
        self.menuBar().addAction(self.act_analyze)

    def _connect_signals(self) -> None:
        self.act_open.triggered.connect(self.on_open)
        self.act_save.triggered.connect(self.on_save)
        self.act_save_as.triggered.connect(self.on_save_as)
        self.act_settings.triggered.connect(self.on_settings)
        self.act_exit.triggered.connect(self.close)

        self.act_undo.triggered.connect(self.editor.undo)
        self.act_redo.triggered.connect(self.editor.redo)
        self.act_cut.triggered.connect(self.editor.cut)
        self.act_copy.triggered.connect(self.editor.copy)
        self.act_paste.triggered.connect(self.editor.paste)

        self.act_analyze.triggered.connect(self.on_analyze)
        self.sidebar.analyzeRequested.connect(self.on_analyze)
        self.sidebar.retryRequested.connect(self.on_retry)
        self.sidebar.applyRequested.connect(self.on_apply)
        self.sidebar.outputLanguageChanged.connect(self.on_output_language_changed)
        self.sidebar.settingsRequested.connect(self.on_settings)

        doc = self.editor.document()
        doc.modificationChanged.connect(lambda _: self._update_title())
        doc.contentsChanged.connect(self._on_document_changed)
        self.editor.cursorPositionChanged.connect(self._update_status)
        self.editor.selectionChanged.connect(self._update_status)

        self.act_undo.setEnabled(False)
        self.act_redo.setEnabled(False)
        doc.undoAvailable.connect(self.act_undo.setEnabled)
        doc.redoAvailable.connect(self.act_redo.setEnabled)

    # ------------------------------------------------------------------
    # display
    # ------------------------------------------------------------------

    def _update_title(self) -> None:
        name = (
            Path(self.current_path).name
            if self.current_path
            else tr("file.untitled")
        )
        mark = " *" if self.editor.document().isModified() else ""
        self.setWindowTitle(f"{settings.APP_NAME} - {name}{mark}")

    def _update_status(self) -> None:
        line, col = self.editor.cursor_line_col()
        text = tr(
            "status.position",
            enc=self.current_encoding,
            lang=self.language,
            line=line,
            col=col,
        )
        if self.editor.has_selection():
            start, end = self.editor.selection_range()
            selected = self.editor.text_in_range(start, end)
            text += tr(
                "status.selection",
                lines=selected.count("\n") + 1,
                chars=len(selected),
            )
        self.status_label.setText(text)
        self.sidebar.set_language(self.language)

    def _on_document_changed(self) -> None:
        """A document edit invalidates a pending result. (SPEC v0.2 - A2)"""
        if self._applying or self.snapshot is None or self.result is None:
            return
        if not is_still_valid(self.editor.toPlainText(), self.snapshot):
            self.sidebar.mark_stale()

    # ------------------------------------------------------------------
    # files
    # ------------------------------------------------------------------

    def on_open(self) -> None:
        if not self._confirm_discard_changes():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, tr("file.open_title"), "", FILE_FILTER
        )
        if not path:
            return
        self._load_file(path)

    def _load_file(self, path: str) -> None:
        try:
            text, encoding = fileio.read_text(path)
        except fileio.EncodingError:
            QMessageBox.critical(
                self, settings.APP_NAME, tr("file.read_error")
            )
            return
        except OSError as exc:
            QMessageBox.critical(
                self, settings.APP_NAME, tr("file.open_error", detail=exc)
            )
            return

        self.editor.setPlainText(text)
        # setPlainText marks the document modified; undo that explicitly.
        self.editor.document().setModified(False)
        self.editor.document().clearUndoRedoStacks()

        self.current_path = path
        self.current_encoding = encoding
        self.language = detect_language(path)
        self.snapshot = None
        self.result = None
        self.sidebar.show_idle()
        self._update_title()
        self._update_status()

    def on_save(self) -> bool:
        if not self.current_path:
            return self.on_save_as()
        return self._write_to(self.current_path)

    def on_save_as(self) -> bool:
        path, _ = QFileDialog.getSaveFileName(
            self, tr("file.save_as_title"), self.current_path or "", FILE_FILTER
        )
        if not path:
            return False
        if not self._write_to(path):
            return False
        self.current_path = path
        self.language = detect_language(path)
        self._update_title()
        self._update_status()
        return True

    def _write_to(self, path: str) -> bool:
        try:
            encoding = fileio.write_text(path, self.editor.toPlainText())
        except OSError as exc:
            QMessageBox.critical(
                self, settings.APP_NAME, tr("file.save_error", detail=exc)
            )
            return False
        self.current_encoding = encoding
        self.editor.document().setModified(False)
        self._update_title()
        self._update_status()
        self.statusBar().showMessage(tr("file.saved"), 2000)
        return True

    # ------------------------------------------------------------------
    # AI analysis (SPEC v0.2 - A1, A2)
    # ------------------------------------------------------------------

    def on_output_language_changed(self, lang: str) -> None:
        """[EN]/[KR] changes the AI answer language only, never the UI."""
        i18n.set_output_language(lang)
        self.client.set_response_language(lang)
        self.sidebar.sync_output_language()

    def on_settings(self) -> None:
        """Open the settings dialog. (SPEC v0.2 - A6)"""
        dialog = SettingsDialog(self)
        if dialog.exec() == SettingsDialog.Accepted:
            self.statusBar().showMessage(tr("settings.saved"), 2000)
            if self.client.is_ready():
                self.sidebar.show_idle()

    def on_retry(self) -> None:
        """Re-send the failed request unchanged. (SPEC v0.1 section 17)

        Retry must not silently analyze a different fragment just because
        the caret moved while the error was on screen.
        """
        if self.worker is not None and self.worker.isRunning():
            return
        if self.snapshot is not None and is_still_valid(
            self.editor.toPlainText(), self.snapshot
        ):
            self._start_analysis(self.snapshot)
            return
        self.on_analyze()

    def on_analyze(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return  # block duplicate requests

        # Without an API key nothing can be sent; offer the dialog instead.
        if not self.client.is_ready():
            self.sidebar.show_config_required(tr("err.config"))
            return

        if not self.editor.has_selection():
            self.sidebar.show_notice(tr("state.select_first"))
            return

        start, end = self.editor.selection_range()
        snapshot = SelectionSnapshot(
            start=start,
            end=end,
            text=self.editor.text_in_range(start, end),
            language=self.language,
        )
        too_large = check_size(snapshot)
        if too_large:
            self.snapshot = None
            self.sidebar.show_notice(too_large)
            return

        self._start_analysis(snapshot)

    def _start_analysis(self, snapshot: SelectionSnapshot) -> None:
        self.snapshot = snapshot
        self.result = None

        self.sidebar.show_busy()
        self.worker = AnalyzeWorker(self.client, snapshot.language, snapshot.text)
        self.worker.succeeded.connect(self._on_analysis_done)
        self.worker.failed.connect(self._on_analysis_failed)
        self.worker.finished.connect(self._on_worker_finished)
        self.worker.start()

    def _on_analysis_done(self, result: dict) -> None:
        self.result = result
        self.sidebar.show_result(result)
        # The code may have changed while the request was in flight.
        self._on_document_changed()

    def _on_analysis_failed(self, message: str) -> None:
        self.result = None
        self.sidebar.show_error(message)

    def _on_worker_finished(self) -> None:
        if self.worker is not None:
            self.worker.deleteLater()
            self.worker = None

    # ------------------------------------------------------------------
    # applying a suggestion (SPEC v0.1 section 15 / SPEC v0.2 - A2, A3)
    # ------------------------------------------------------------------

    def on_apply(self, which: str) -> None:
        if self.snapshot is None or self.result is None:
            return

        key = "alternative_a" if which == "a" else "alternative_b"
        alternative = self.result.get(key)
        if not alternative or not alternative.get("code"):
            return

        # The button should already be locked; this is the last line of defence.
        if not is_still_valid(self.editor.toPlainText(), self.snapshot):
            self.sidebar.mark_stale()
            return

        new_text = indent.apply_to_selection(alternative["code"], self.snapshot.text)

        # One undo unit. Without this, Ctrl+Z has to be pressed many times.
        self._applying = True
        cursor = self.editor.textCursor()
        cursor.beginEditBlock()
        cursor.setPosition(self.snapshot.start)
        cursor.setPosition(self.snapshot.end, QTextCursor.KeepAnchor)
        cursor.insertText(new_text)
        cursor.endEditBlock()
        self.editor.setTextCursor(cursor)
        self._applying = False

        self.editor.setFocus()

        self.sidebar.mark_applied(which)
        self.snapshot = None
        self.result = None

    # ------------------------------------------------------------------
    # unsaved changes (SPEC v0.2 - A7)
    # ------------------------------------------------------------------

    def _confirm_discard_changes(self) -> bool:
        """True if it is safe to continue, False if the user cancelled."""
        if not self.editor.document().isModified():
            return True

        name = (
            Path(self.current_path).name
            if self.current_path
            else tr("file.untitled")
        )
        box = QMessageBox(self)
        box.setWindowTitle(settings.APP_NAME)
        box.setIcon(QMessageBox.Warning)
        box.setText(tr("confirm.text"))
        box.setInformativeText(name)
        save_btn = box.addButton(tr("confirm.save"), QMessageBox.AcceptRole)
        discard_btn = box.addButton(tr("confirm.discard"), QMessageBox.DestructiveRole)
        cancel_btn = box.addButton(tr("confirm.cancel"), QMessageBox.RejectRole)
        box.setDefaultButton(save_btn)
        box.setEscapeButton(cancel_btn)
        box.exec()  # modal

        clicked = box.clickedButton()
        if clicked is discard_btn:
            return True
        if clicked is save_btn:
            return self.on_save()  # a failed or cancelled save stops the flow
        return False

    def closeEvent(self, event) -> None:
        if not self._confirm_discard_changes():
            event.ignore()
            return

        # A live worker outliving its window makes Qt warn or crash. (A1 + A7)
        if self.worker is not None and self.worker.isRunning():
            self.worker.cancel()
            self.worker.quit()
            if not self.worker.wait(3000):
                self.worker.terminate()
                self.worker.wait(1000)
        event.accept()
