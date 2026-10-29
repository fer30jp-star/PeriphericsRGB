"""
OmniRGB - Modern Gaming Dark Theme
High-contrast, sleek cyberpunk theme for PySide6 on Linux / Wayland.
"""

DARK_THEME_QSS = """
/* Base Window & Dialogs */
QMainWindow, QDialog, QWidget {
    background-color: #0d1117;
    color: #e6edf3;
    font-family: 'Segoe UI', 'Ubuntu', 'Inter', 'Noto Sans', sans-serif;
    font-size: 13px;
}

/* Scrollbars */
QScrollBar:vertical {
    border: none;
    background: #161b22;
    width: 8px;
    margin: 0px;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #30363d;
    min-height: 20px;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: #00FFC8;
}

/* Sidebar / Panels */
QFrame#sidebar, QFrame#device_card {
    background-color: #161b22;
    border: 1px solid #30363d;
    border-radius: 8px;
}

QFrame#device_card:hover {
    border: 1px solid #00FFC8;
}

QFrame#device_card[selected="true"] {
    background-color: #1c2128;
    border: 2px solid #00FFC8;
}

/* Headers & Labels */
QLabel#header_title {
    font-size: 18px;
    font-weight: bold;
    color: #00FFC8;
}

QLabel#device_title {
    font-size: 15px;
    font-weight: bold;
    color: #ffffff;
}

QLabel#section_title {
    font-size: 14px;
    font-weight: bold;
    color: #58a6ff;
    margin-top: 10px;
    margin-bottom: 5px;
}

QLabel#badge {
    background-color: #21262d;
    color: #8b949e;
    border: 1px solid #30363d;
    border-radius: 4px;
    padding: 2px 6px;
    font-size: 11px;
}

QLabel#battery_badge {
    background-color: #1b382b;
    color: #3fb950;
    border: 1px solid #238636;
    border-radius: 4px;
    padding: 3px 8px;
    font-weight: bold;
    font-size: 12px;
}

/* Buttons */
QPushButton {
    background-color: #21262d;
    color: #c9d1d9;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 8px 16px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #30363d;
    color: #ffffff;
    border-color: #8b949e;
}

QPushButton:pressed {
    background-color: #161b22;
}

QPushButton#btn_primary {
    background-color: #00FFC8;
    color: #0d1117;
    border: none;
    font-weight: bold;
}

QPushButton#btn_primary:hover {
    background-color: #00e5b3;
    color: #000000;
}

QPushButton#btn_accent {
    background-color: #FF007F;
    color: #ffffff;
    border: none;
    font-weight: bold;
}

QPushButton#btn_accent:hover {
    background-color: #e60072;
}

/* ComboBox */
QComboBox {
    background-color: #21262d;
    color: #c9d1d9;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 6px 12px;
    min-height: 24px;
}

QComboBox:hover {
    border-color: #58a6ff;
}

QComboBox::drop-down {
    border: none;
}

QComboBox QAbstractItemView {
    background-color: #161b22;
    color: #c9d1d9;
    selection-background-color: #00FFC8;
    selection-color: #0d1117;
    border: 1px solid #30363d;
}

/* Sliders */
QSlider::groove:horizontal {
    height: 6px;
    background: #21262d;
    border-radius: 3px;
}

QSlider::sub-page:horizontal {
    background: #00FFC8;
    border-radius: 3px;
}

QSlider::handle:horizontal {
    background: #ffffff;
    border: 2px solid #00FFC8;
    width: 16px;
    margin-top: -5px;
    margin-bottom: -5px;
    border-radius: 8px;
}

QSlider::handle:horizontal:hover {
    background: #00FFC8;
}

/* LineEdit */
QLineEdit {
    background-color: #0d1117;
    color: #c9d1d9;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 6px 10px;
}

QLineEdit:focus {
    border: 1px solid #00FFC8;
}

/* GroupBox */
QGroupBox {
    border: 1px solid #30363d;
    border-radius: 8px;
    margin-top: 15px;
    padding-top: 15px;
    font-weight: bold;
    color: #8b949e;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 5px;
}
"""
