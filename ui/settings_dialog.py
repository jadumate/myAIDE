"""Minimal settings dialog (SPEC v0.2 - A6).

Three fields and two buttons. Without this the user has no way to enter an
API key, so the program cannot be used at all.

The key is stored in plain text for Alpha; the dialog says so. Secure
storage is a separate review item. (SPEC v0.2 - B4)
"""

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
)

from config import settings
from core.i18n import tr


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("settings.title"))
        self.setMinimumWidth(460)

        current = settings.load_settings()

        self.base_url_edit = QLineEdit(current["base_url"])
        self.api_key_edit = QLineEdit(current["api_key"])
        # Masked on screen only; this says nothing about how it is stored.
        self.api_key_edit.setEchoMode(QLineEdit.Password)
        self.model_edit = QLineEdit(current["model"])
        self.model_edit.setPlaceholderText("gpt-4o-mini")

        form = QFormLayout()
        form.addRow(tr("settings.base_url"), self.base_url_edit)
        form.addRow(tr("settings.api_key"), self.api_key_edit)
        form.addRow(tr("settings.model"), self.model_edit)

        note = QLabel(tr("settings.note", path=settings.config_path()))
        note.setWordWrap(True)
        note.setStyleSheet("color: gray; font-size: 11px;")

        env_note = QLabel(tr("settings.env_note"))
        env_note.setWordWrap(True)
        env_note.setStyleSheet("color: gray; font-size: 11px;")

        self.buttons = QDialogButtonBox()
        self.save_button = self.buttons.addButton(
            tr("settings.save"), QDialogButtonBox.AcceptRole
        )
        self.cancel_button = self.buttons.addButton(
            tr("settings.cancel"), QDialogButtonBox.RejectRole
        )
        self.buttons.accepted.connect(self.on_save)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addSpacing(4)
        layout.addWidget(note)
        layout.addWidget(env_note)
        layout.addSpacing(4)
        layout.addWidget(self.buttons)

    def values(self) -> tuple[str, str, str]:
        return (
            self.base_url_edit.text().strip(),
            self.api_key_edit.text().strip(),
            self.model_edit.text().strip(),
        )

    def on_save(self) -> None:
        base_url, api_key, model = self.values()
        if not (base_url and api_key and model):
            QMessageBox.warning(
                self, tr("settings.title"), tr("settings.incomplete")
            )
            return
        settings.save_settings(base_url, api_key, model)
        self.accept()
