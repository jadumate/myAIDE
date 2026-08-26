"""Left-hand file explorer.

A convenience for opening files, not a project view. myAIDE still edits one
file at a time and still analyzes only the current selection; the tree just
saves a trip through the Open dialog. (SPEC v0.1 section 7 stays intact.)

Multi-file context and project-wide analysis remain Beta 2.
"""

from pathlib import Path

from PySide6.QtCore import QDir, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileSystemModel,
    QLabel,
    QPushButton,
    QStackedWidget,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from core.i18n import tr
from core.language import EXT_MAP

# Plain-text formats worth showing next to source files. Anything opened
# with an unknown extension is still treated as plain text by the editor.
EXTRA_PATTERNS = ["*.txt", "*.md", "*.json", "*.yml", "*.yaml", "*.ini", "*.cfg"]

SOURCE_PATTERNS = [f"*{ext}" for ext in sorted(EXT_MAP)] + EXTRA_PATTERNS


class FileExplorer(QWidget):
    """Folder tree. Emits a path when the user picks a file."""

    fileActivated = Signal(str)
    openFolderRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.root_path: str | None = None
        self._build()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.header = QLabel(tr("explorer.title"))
        self.header.setStyleSheet(
            "font-weight: bold; padding: 10px 12px 8px 12px;"
        )
        layout.addWidget(self.header)

        # Two states: a placeholder with a button, or the tree itself.
        self.stack = QStackedWidget()

        placeholder = QWidget()
        placeholder_layout = QVBoxLayout(placeholder)
        placeholder_layout.setContentsMargins(12, 4, 12, 12)
        hint = QLabel(tr("explorer.empty"))
        hint.setStyleSheet("color: gray;")
        hint.setWordWrap(True)
        self.open_button = QPushButton(tr("explorer.open_button"))
        self.open_button.setCursor(Qt.PointingHandCursor)
        self.open_button.clicked.connect(self.openFolderRequested)
        placeholder_layout.addWidget(hint)
        placeholder_layout.addWidget(self.open_button)
        placeholder_layout.addStretch(1)
        self.stack.addWidget(placeholder)

        self.model = QFileSystemModel(self)
        self.model.setReadOnly(True)
        self.model.setFilter(
            QDir.AllDirs | QDir.Files | QDir.NoDotAndDotDot
        )
        self.model.setNameFilters(SOURCE_PATTERNS)
        # Hide non-matching files instead of greying them out.
        self.model.setNameFilterDisables(False)

        self.tree = QTreeView()
        self.tree.setModel(self.model)
        self.tree.setHeaderHidden(True)
        self.tree.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tree.setAnimated(False)
        self.tree.setExpandsOnDoubleClick(True)
        # Size, type and date columns are noise in a narrow panel.
        for column in (1, 2, 3):
            self.tree.setColumnHidden(column, True)
        self.tree.activated.connect(self._on_activated)
        self.stack.addWidget(self.tree)

        layout.addWidget(self.stack, 1)
        self.stack.setCurrentIndex(0)

    # ------------------------------------------------------------------

    def set_root(self, path: str) -> bool:
        """Show `path` as the tree root. False when it is not a folder."""
        folder = Path(path)
        if not folder.is_dir():
            return False

        self.root_path = str(folder)
        self.model.setRootPath(self.root_path)
        self.tree.setRootIndex(self.model.index(self.root_path))
        self.header.setText(folder.name or self.root_path)
        self.header.setToolTip(self.root_path)
        self.stack.setCurrentIndex(1)
        return True

    def clear_root(self) -> None:
        self.root_path = None
        self.header.setText(tr("explorer.title"))
        self.header.setToolTip("")
        self.stack.setCurrentIndex(0)

    def has_root(self) -> bool:
        return self.root_path is not None

    def set_show_all_files(self, show_all: bool) -> None:
        """Toggle between source-only and every file."""
        self.model.setNameFilters([] if show_all else SOURCE_PATTERNS)

    def select_path(self, path: str | None) -> None:
        """Highlight a file in the tree, expanding to reach it."""
        if not path or not self.has_root():
            return
        try:
            Path(path).relative_to(self.root_path)
        except ValueError:
            # The open file lives outside the folder on show; nothing to mark.
            self.tree.clearSelection()
            return
        index = self.model.index(str(path))
        if index.isValid():
            self.tree.setCurrentIndex(index)
            self.tree.scrollTo(index)

    # ------------------------------------------------------------------

    def _on_activated(self, index) -> None:
        """Double-click or Enter. Folders expand, files are opened."""
        if not index.isValid():
            return
        path = self.model.filePath(index)
        if self.model.isDir(index):
            self.tree.setExpanded(index, not self.tree.isExpanded(index))
            return
        self.fileActivated.emit(path)
