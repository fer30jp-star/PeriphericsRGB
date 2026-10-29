"""
OmniRGB - GUI Application Entry Point
"""

import sys
import os
from PySide6.QtWidgets import QApplication
from omnirgb.gui.theme import DARK_THEME_QSS
from omnirgb.gui.main_window import MainWindow

def run_gui():
    """Launch OmniRGB GUI application."""
    # Ensure correct Qt platform plugins
    if "QT_QPA_PLATFORM" not in os.environ:
        os.environ["QT_QPA_PLATFORM"] = "wayland;xcb"

    app = QApplication(sys.argv)
    app.setApplicationName("OmniRGB")
    app.setOrganizationName("OmniRGB")
    app.setStyleSheet(DARK_THEME_QSS)

    window = MainWindow()
    window.show()

    return app.exec()

if __name__ == "__main__":
    sys.exit(run_gui())
