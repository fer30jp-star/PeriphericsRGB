"""
OmniRGB - Visual Interactive Keyboard Widget
Interactive key matrix and sector editor for mechanical gaming & typing keyboards.
"""

from typing import Dict, Optional, List
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QLabel, QFrame, QButtonGroup
)
from PySide6.QtCore import Qt, Signal
from omnirgb.core.enums import KeyboardZone, RGBColor
from omnirgb.core.device import KeyboardDevice

# Keyboard layout definition (rows of [key_label, width_multiplier, zone])
KBD_LAYOUT = [
    # Row 0 (Function row)
    [("Esc", 1.0, KeyboardZone.FUNCTION_ROW), ("F1", 1.0, KeyboardZone.FUNCTION_ROW), ("F2", 1.0, KeyboardZone.FUNCTION_ROW),
     ("F3", 1.0, KeyboardZone.FUNCTION_ROW), ("F4", 1.0, KeyboardZone.FUNCTION_ROW), ("F5", 1.0, KeyboardZone.FUNCTION_ROW),
     ("F6", 1.0, KeyboardZone.FUNCTION_ROW), ("F7", 1.0, KeyboardZone.FUNCTION_ROW), ("F8", 1.0, KeyboardZone.FUNCTION_ROW),
     ("F9", 1.0, KeyboardZone.FUNCTION_ROW), ("F10", 1.0, KeyboardZone.FUNCTION_ROW), ("F11", 1.0, KeyboardZone.FUNCTION_ROW),
     ("F12", 1.0, KeyboardZone.FUNCTION_ROW), ("PrtSc", 1.0, KeyboardZone.FUNCTION_ROW), ("Del", 1.0, KeyboardZone.FUNCTION_ROW)],
    # Row 1 (Numbers)
    [("`", 1.0, KeyboardZone.ALPHANUMERIC), ("1", 1.0, KeyboardZone.ALPHANUMERIC), ("2", 1.0, KeyboardZone.ALPHANUMERIC),
     ("3", 1.0, KeyboardZone.ALPHANUMERIC), ("4", 1.0, KeyboardZone.ALPHANUMERIC), ("5", 1.0, KeyboardZone.ALPHANUMERIC),
     ("6", 1.0, KeyboardZone.ALPHANUMERIC), ("7", 1.0, KeyboardZone.ALPHANUMERIC), ("8", 1.0, KeyboardZone.ALPHANUMERIC),
     ("9", 1.0, KeyboardZone.ALPHANUMERIC), ("0", 1.0, KeyboardZone.ALPHANUMERIC), ("-", 1.0, KeyboardZone.ALPHANUMERIC),
     ("=", 1.0, KeyboardZone.ALPHANUMERIC), ("Backspace", 2.0, KeyboardZone.MODIFIERS)],
    # Row 2 (QWERTY)
    [("Tab", 1.5, KeyboardZone.MODIFIERS), ("Q", 1.0, KeyboardZone.ALPHANUMERIC), ("W", 1.0, KeyboardZone.WASD),
     ("E", 1.0, KeyboardZone.ALPHANUMERIC), ("R", 1.0, KeyboardZone.ALPHANUMERIC), ("T", 1.0, KeyboardZone.ALPHANUMERIC),
     ("Y", 1.0, KeyboardZone.ALPHANUMERIC), ("U", 1.0, KeyboardZone.ALPHANUMERIC), ("I", 1.0, KeyboardZone.ALPHANUMERIC),
     ("O", 1.0, KeyboardZone.ALPHANUMERIC), ("P", 1.0, KeyboardZone.ALPHANUMERIC), ("[", 1.0, KeyboardZone.ALPHANUMERIC),
     ("]", 1.0, KeyboardZone.ALPHANUMERIC), ("\\", 1.5, KeyboardZone.ALPHANUMERIC)],
    # Row 3 (ASDF)
    [("Caps", 1.75, KeyboardZone.MODIFIERS), ("A", 1.0, KeyboardZone.WASD), ("S", 1.0, KeyboardZone.WASD),
     ("D", 1.0, KeyboardZone.WASD), ("F", 1.0, KeyboardZone.ALPHANUMERIC), ("G", 1.0, KeyboardZone.ALPHANUMERIC),
     ("H", 1.0, KeyboardZone.ALPHANUMERIC), ("J", 1.0, KeyboardZone.ALPHANUMERIC), ("K", 1.0, KeyboardZone.ALPHANUMERIC),
     ("L", 1.0, KeyboardZone.ALPHANUMERIC), (";", 1.0, KeyboardZone.ALPHANUMERIC), ("'", 1.0, KeyboardZone.ALPHANUMERIC),
     ("Enter", 2.25, KeyboardZone.MODIFIERS)],
    # Row 4 (ZXCV + Arrows)
    [("Shift", 2.25, KeyboardZone.MODIFIERS), ("Z", 1.0, KeyboardZone.ALPHANUMERIC), ("X", 1.0, KeyboardZone.ALPHANUMERIC),
     ("C", 1.0, KeyboardZone.ALPHANUMERIC), ("V", 1.0, KeyboardZone.ALPHANUMERIC), ("B", 1.0, KeyboardZone.ALPHANUMERIC),
     ("N", 1.0, KeyboardZone.ALPHANUMERIC), ("M", 1.0, KeyboardZone.ALPHANUMERIC), (",", 1.0, KeyboardZone.ALPHANUMERIC),
     (".", 1.0, KeyboardZone.ALPHANUMERIC), ("/", 1.0, KeyboardZone.ALPHANUMERIC), ("Shift", 1.75, KeyboardZone.MODIFIERS),
     ("↑", 1.0, KeyboardZone.ARROWS)],
    # Row 5 (Bottom Row)
    [("Ctrl", 1.25, KeyboardZone.MODIFIERS), ("Win", 1.25, KeyboardZone.MODIFIERS), ("Alt", 1.25, KeyboardZone.MODIFIERS),
     ("Espacio", 6.25, KeyboardZone.SPACE_CLUSTER), ("Alt", 1.25, KeyboardZone.MODIFIERS), ("Fn", 1.25, KeyboardZone.MODIFIERS),
     ("←", 1.0, KeyboardZone.ARROWS), ("↓", 1.0, KeyboardZone.ARROWS), ("→", 1.0, KeyboardZone.ARROWS)]
]

SECTOR_PRESETS = [
    ("⚡ Zona WASD (Gaming)", KeyboardZone.WASD),
    ("🎯 Flechas de Dirección", KeyboardZone.ARROWS),
    ("🔤 Bloque Alfanumérico", KeyboardZone.ALPHANUMERIC),
    ("🛠️ Fila de Función (F1-F12)", KeyboardZone.FUNCTION_ROW),
    ("⌨️ Modificadores (Shift, Ctrl, Alt)", KeyboardZone.MODIFIERS),
    ("✨ Espacio & Clúster", KeyboardZone.SPACE_CLUSTER),
    ("🌈 Todo el Teclado", KeyboardZone.ALL),
]

class KeyButton(QPushButton):
    """Button representing an individual key on the virtual keyboard."""
    def __init__(self, label: str, zone: KeyboardZone, width_mult: float = 1.0, parent=None):
        super().__init__(label, parent)
        self.key_label = label
        self.zone = zone
        self.width_mult = width_mult
        base_w = 34
        self.setFixedSize(int(base_w * width_mult), 34)
        self.setCursor(Qt.PointingHandCursor)

    def set_key_color(self, hex_color: str):
        self.setStyleSheet(f"""
            QPushButton {{
                background-color: #1a1f26;
                color: #ffffff;
                border: 2px solid {hex_color};
                border-radius: 4px;
                font-weight: bold;
                font-size: 10px;
            }}
            QPushButton:hover {{
                background-color: {hex_color};
                color: #000000;
            }}
        """)


class VisualKeyboardView(QWidget):
    """Visual interactive keyboard representation and sector controller."""
    zone_selected = Signal(KeyboardZone)
    key_clicked = Signal(str, KeyboardZone)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.active_zone: KeyboardZone = KeyboardZone.ALL
        self.key_buttons: List[KeyButton] = []
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(12)

        # Title
        lbl_title = QLabel("PERSONALIZACIÓN POR SECTORES Y TECLAS")
        lbl_title.setObjectName("section_title")
        layout.addWidget(lbl_title)

        # Sector quick selectors
        sectors_frame = QFrame()
        sectors_frame.setStyleSheet("background-color: #161b22; border-radius: 6px; padding: 4px;")
        sectors_layout = QHBoxLayout(sectors_frame)
        sectors_layout.setContentsMargins(6, 6, 6, 6)
        sectors_layout.setSpacing(6)

        self.zone_group = QButtonGroup(self)
        for name, zone in SECTOR_PRESETS:
            btn = QPushButton(name)
            btn.setCheckable(True)
            if zone == KeyboardZone.ALL:
                btn.setChecked(True)
            btn.clicked.connect(lambda _, z=zone: self._on_zone_button_clicked(z))
            self.zone_group.addButton(btn)
            sectors_layout.addWidget(btn)
        sectors_layout.addStretch()
        layout.addWidget(sectors_frame)

        # Keyboard visual container
        kbd_container = QFrame()
        kbd_container.setStyleSheet("background-color: #0b0e14; border: 2px solid #30363d; border-radius: 10px; padding: 12px;")
        kbd_layout = QVBoxLayout(kbd_container)
        kbd_layout.setSpacing(4)

        for row_keys in KBD_LAYOUT:
            row_layout = QHBoxLayout()
            row_layout.setSpacing(4)
            for label, w_mult, zone in row_keys:
                key_btn = KeyButton(label, zone, w_mult)
                key_btn.clicked.connect(lambda _, lbl=label, z=zone: self._on_key_clicked(lbl, z))
                self.key_buttons.append(key_btn)
                row_layout.addWidget(key_btn)
            row_layout.addStretch()
            kbd_layout.addLayout(row_layout)

        layout.addWidget(kbd_container)

    def _on_zone_button_clicked(self, zone: KeyboardZone):
        self.active_zone = zone
        self.zone_selected.emit(zone)

    def _on_key_clicked(self, label: str, zone: KeyboardZone):
        self.key_clicked.emit(label, zone)

    def update_keyboard_colors(self, keyboard: KeyboardDevice):
        """Colorize virtual keys based on keyboard's zone and primary colors."""
        for btn in self.key_buttons:
            # Check if per-zone color exists
            color = keyboard.zone_colors.get(btn.zone, keyboard.primary_color)
            if keyboard.lighting_mode.value == "Off":
                btn.set_key_color("#30363d")
            else:
                btn.set_key_color(color.to_hex())
