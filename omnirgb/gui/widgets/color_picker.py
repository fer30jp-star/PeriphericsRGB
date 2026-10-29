"""
OmniRGB - Color Picker & Palette Widget
Provides quick presets, RGB sliders, Hex input, and live color swatch.
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QSlider, QLineEdit, QFrame
)
from PySide6.QtCore import Qt, Signal
from omnirgb.core.enums import RGBColor

PRESET_COLORS = [
    ("#00FFC8", "Cyan"),
    ("#FF007F", "Magenta"),
    ("#0099FF", "Azul"),
    ("#39FF14", "Verde Neón"),
    ("#FF9900", "Ámbar"),
    ("#FF1E27", "Rojo"),
    ("#9D00FF", "Púrpura"),
    ("#FFFFFF", "Blanco Puro"),
    ("#FFE4C4", "Blanco Cálido"),
]

class ColorPickerWidget(QWidget):
    """Interactive RGB Color Picker with presets and fine adjustment."""
    color_changed = Signal(RGBColor)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_color = RGBColor(0, 255, 200)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # Title
        lbl_title = QLabel("SELECTOR DE COLOR")
        lbl_title.setObjectName("section_title")
        layout.addWidget(lbl_title)

        # Presets Row
        presets_layout = QHBoxLayout()
        presets_layout.setSpacing(6)
        for hex_code, name in PRESET_COLORS:
            btn = QPushButton()
            btn.setFixedSize(26, 26)
            btn.setToolTip(name)
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {hex_code};
                    border: 2px solid #30363d;
                    border-radius: 13px;
                }}
                QPushButton:hover {{
                    border: 2px solid #ffffff;
                }}
            """)
            btn.clicked.connect(lambda _, h=hex_code: self.set_color_hex(h))
            presets_layout.addWidget(btn)
        presets_layout.addStretch()
        layout.addLayout(presets_layout)

        # Preview Swatch & Hex Input
        hex_row = QHBoxLayout()
        self.swatch = QFrame()
        self.swatch.setFixedSize(32, 32)
        self.swatch.setStyleSheet(f"background-color: {self.current_color.to_hex()}; border-radius: 6px; border: 1px solid #30363d;")
        hex_row.addWidget(self.swatch)

        lbl_hex = QLabel("HEX:")
        lbl_hex.setStyleSheet("color: #8b949e; font-weight: bold;")
        self.edit_hex = QLineEdit(self.current_color.to_hex())
        self.edit_hex.setMaximumWidth(90)
        self.edit_hex.textEdited.connect(self._on_hex_edited)

        hex_row.addWidget(lbl_hex)
        hex_row.addWidget(self.edit_hex)
        hex_row.addStretch()
        layout.addLayout(hex_row)

        # RGB Sliders
        sliders_layout = QVBoxLayout()
        sliders_layout.setSpacing(4)

        # Red
        self.slider_r, self.lbl_r = self._create_slider_row("R", 255, "#ff4444")
        self.slider_r.valueChanged.connect(self._on_slider_changed)
        sliders_layout.addLayout(self.lbl_r)

        # Green
        self.slider_g, self.lbl_g = self._create_slider_row("G", 255, "#44ff44")
        self.slider_g.valueChanged.connect(self._on_slider_changed)
        sliders_layout.addLayout(self.lbl_g)

        # Blue
        self.slider_b, self.lbl_b = self._create_slider_row("B", 255, "#4488ff")
        self.slider_b.valueChanged.connect(self._on_slider_changed)
        sliders_layout.addLayout(self.lbl_b)

        layout.addLayout(sliders_layout)
        self.update_ui_from_color()

    def _create_slider_row(self, label: str, max_val: int, accent: str):
        row = QHBoxLayout()
        lbl = QLabel(label)
        lbl.setFixedWidth(16)
        lbl.setStyleSheet(f"color: {accent}; font-weight: bold;")

        slider = QSlider(Qt.Horizontal)
        slider.setRange(0, max_val)

        val_lbl = QLabel(str(slider.value()))
        val_lbl.setFixedWidth(28)
        val_lbl.setStyleSheet("color: #8b949e; font-size: 11px;")
        slider.valueChanged.connect(lambda v: val_lbl.setText(str(v)))

        row.addWidget(lbl)
        row.addWidget(slider)
        row.addWidget(val_lbl)
        return slider, row

    def update_ui_from_color(self):
        """Sync sliders, hex field, and swatch with current color."""
        self.slider_r.blockSignals(True)
        self.slider_g.blockSignals(True)
        self.slider_b.blockSignals(True)
        self.edit_hex.blockSignals(True)

        self.slider_r.setValue(self.current_color.r)
        self.slider_g.setValue(self.current_color.g)
        self.slider_b.setValue(self.current_color.b)
        self.edit_hex.setText(self.current_color.to_hex())
        self.swatch.setStyleSheet(f"background-color: {self.current_color.to_hex()}; border-radius: 6px; border: 1px solid #30363d;")

        self.slider_r.blockSignals(False)
        self.slider_g.blockSignals(False)
        self.slider_b.blockSignals(False)
        self.edit_hex.blockSignals(False)

    def set_color(self, color: RGBColor):
        self.current_color = color
        self.update_ui_from_color()
        self.color_changed.emit(self.current_color)

    def set_color_hex(self, hex_code: str):
        self.set_color(RGBColor.from_hex(hex_code))

    def _on_slider_changed(self):
        self.current_color = RGBColor(
            self.slider_r.value(),
            self.slider_g.value(),
            self.slider_b.value()
        )
        self.edit_hex.setText(self.current_color.to_hex())
        self.swatch.setStyleSheet(f"background-color: {self.current_color.to_hex()}; border-radius: 6px; border: 1px solid #30363d;")
        self.color_changed.emit(self.current_color)

    def _on_hex_edited(self, text: str):
        if len(text.lstrip("#")) == 6:
            try:
                self.set_color(RGBColor.from_hex(text))
            except ValueError:
                pass
