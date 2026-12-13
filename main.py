#!/usr/bin/env python3
"""Sonance — Linux audio enhancement for PipeWire.

Entry point.  Run with:  python3 main.py
"""

import sys
sys.argv[0] = "sonance"

from pathlib import Path

APP_VERSION = "0.3.0"


def main() -> int:
    try:
        from PySide6.QtGui import QFont, QIcon
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print(
            "PySide6 is not available. Install it with:\n"
            "  sudo pacman -S python-pyside6",
            file=sys.stderr,
        )
        return 2

    from ui.main_window import MainWindow

    from PySide6.QtGui import QGuiApplication
    QGuiApplication.setDesktopFileName("sonance")
    app = QApplication(sys.argv)
    app.setApplicationName("Sonance")
    app.setOrganizationName("Sonance")
    app.setApplicationVersion(APP_VERSION)
    app.setStyle("Fusion")

    icon_path = Path(__file__).resolve().parent / "assets" / "sonance.svg"
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))

    font = QFont("Inter")
    font.setPointSize(11)
    app.setFont(font)

    window = MainWindow()
    from PySide6.QtCore import Qt
    window.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
