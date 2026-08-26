"""myAIDE entry point."""

import sys

from PySide6.QtWidgets import QApplication

from config import settings
from ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(settings.APP_NAME)

    window = MainWindow()
    if len(sys.argv) > 1:
        window._load_file(sys.argv[1])
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
