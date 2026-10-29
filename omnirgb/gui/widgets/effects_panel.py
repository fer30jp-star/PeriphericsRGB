"""
OmniRGB - Lighting Effects & Dynamics Panel
Controls lighting animations, speed, brightness, and direction.
"""

from typing import List
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QComboBox, QSlider, QCheckBox, QFrame
)
from PySide6.QtCore import Qt, Signal
from omnirgb.core.enums import LightingMode

class EffectsPanelWidget(QWidget):
    """Controls modes, brightness, speed, and animation direction."""
    mode_changed = Signal(LightingMode)
    brightness_changed = Signal(int)
    speed_changed = Signal(int)
    direction_changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # Title
        lbl_title = QLabel("EFECTOS Y ANIMACIONES")
        lbl_title.setObjectName("section_title")
        layout.addWidget(lbl_title)

        # Effect Mode Combo
        mode_row = QHBoxLayout()
        lbl_mode = QLabel("Efecto:")
        lbl_mode.setStyleSheet("font-weight: bold;")
        self.combo_mode = QComboBox()
        for mode in LightingMode:
            self.combo_mode.addItem(mode.value, mode)

        self.combo_mode.currentIndexChanged.connect(self._on_mode_selected)
        mode_row.addWidget(lbl_mode)
        mode_row.addWidget(self.combo_mode)
        layout.addLayout(mode_row)

        # Brightness Slider
        bright_row = QHBoxLayout()
        lbl_bright = QLabel("Brillo:")
        lbl_bright.setFixedWidth(50)
        lbl_bright.setStyleSheet("color: #8b949e;")

        self.slider_bright = QSlider(Qt.Horizontal)
        self.slider_bright.setRange(0, 100)
        self.slider_bright.setValue(100)

        self.lbl_bright_val = QLabel("100%")
        self.lbl_bright_val.setFixedWidth(38)
        self.lbl_bright_val.setStyleSheet("color: #00FFC8; font-weight: bold;")

        self.slider_bright.valueChanged.connect(self._on_brightness_slider)
        bright_row.addWidget(lbl_bright)
        bright_row.addWidget(self.slider_bright)
        bright_row.addWidget(self.lbl_bright_val)
        layout.addLayout(bright_row)

        # Speed Slider
        speed_row = QHBoxLayout()
        lbl_speed = QLabel("Velocidad:")
        lbl_speed.setFixedWidth(50)
        lbl_speed.setStyleSheet("color: #8b949e;")

        self.slider_speed = QSlider(Qt.Horizontal)
        self.slider_speed.setRange(0, 100)
        self.slider_speed.setValue(50)

        self.lbl_speed_val = QLabel("50%")
        self.lbl_speed_val.setFixedWidth(38)
        self.lbl_speed_val.setStyleSheet("color: #FF007F; font-weight: bold;")

        self.slider_speed.valueChanged.connect(self._on_speed_slider)
        speed_row.addWidget(lbl_speed)
        speed_row.addWidget(self.slider_speed)
        speed_row.addWidget(self.lbl_speed_val)
        layout.addLayout(speed_row)

        # Direction Invert Checkbox
        self.chk_reverse = QCheckBox("Invertir dirección de la animación")
        self.chk_reverse.toggled.connect(lambda chk: self.direction_changed.emit(1 if chk else 0))
        layout.addWidget(self.chk_reverse)

    def set_mode(self, mode: LightingMode):
        idx = self.combo_mode.findData(mode)
        if idx >= 0:
            self.combo_mode.blockSignals(True)
            self.combo_mode.setCurrentIndex(idx)
            self.combo_mode.blockSignals(False)

    def set_brightness(self, val: int):
        self.slider_bright.blockSignals(True)
        self.slider_bright.setValue(val)
        self.lbl_bright_val.setText(f"{val}%")
        self.slider_bright.blockSignals(False)

    def set_speed(self, val: int):
        self.slider_speed.blockSignals(True)
        self.slider_speed.setValue(val)
        self.lbl_speed_val.setText(f"{val}%")
        self.slider_speed.blockSignals(False)

    def _on_mode_selected(self, index: int):
        mode = self.combo_mode.itemData(index)
        if mode:
            self.mode_changed.emit(mode)

    def _on_brightness_slider(self, val: int):
        self.lbl_bright_val.setText(f"{val}%")
        self.brightness_changed.emit(val)

    def _on_speed_slider(self, val: int):
        self.lbl_speed_val.setText(f"{val}%")
        self.speed_changed.emit(val)
