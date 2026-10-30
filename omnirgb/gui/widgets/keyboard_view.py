"""
OmniRGB - Visual Interactive Keyboard Widget
Interactive key matrix and group editor for Full (104-key with Numpad)
and Compact (60% Redragon) mechanical keyboards.
"""

from typing import Dict, Optional, List
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QFrame, QButtonGroup, QComboBox, QSizePolicy
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCursor
from omnirgb.core.enums import KeyboardZone, RGBColor, KeyGroup
from omnirgb.core.device import KeyboardDevice
from omnirgb.core.layout import (
    KeyDef, FULL_104_LAYOUT, COMPACT_60_LAYOUT, get_all_keys_in_layout
)

class KeyButton(QPushButton):
    """Button representing an individual key on the virtual keyboard."""

    def __init__(self, key_def: KeyDef, base_width: int = 28, base_height: int = 28, parent=None):
        super().__init__(key_def.label, parent)
        self.key_def = key_def
        self.key_id = key_def.id
        self.zone = key_def.zone
        self.width_mult = key_def.width
        self.base_width = base_width
        self.base_height = base_height

        btn_w = max(int(base_width * key_def.width), base_width)
        self.setFixedSize(btn_w, base_height)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def set_visual_state(self, color_hex: str, group_name: Optional[str] = None, is_off: bool = False):
        """Update button styles and tooltips based on group or general color."""
        if is_off:
            self.setStyleSheet("""
                QPushButton {
                    background-color: #161b22;
                    color: #484f58;
                    border: 1px solid #30363d;
                    border-radius: 4px;
                    font-size: 9px;
                    font-weight: 500;
                }
            """)
            self.setToolTip(f"{self.key_def.label} (Iluminación apagada)")
            return

        if group_name:
            # Highlight as prioritized group key
            self.setStyleSheet(f"""
                QPushButton {{
                    background-color: #1c2128;
                    color: #ffffff;
                    border: 2px solid {color_hex};
                    border-radius: 4px;
                    font-weight: bold;
                    font-size: 9px;
                }}
                QPushButton:hover {{
                    background-color: {color_hex};
                    color: #000000;
                }}
            """)
            self.setToolTip(f"{self.key_def.label}\nGrupo: {group_name}\nColor: {color_hex} (Prioritario)")
        else:
            # General color key
            self.setStyleSheet(f"""
                QPushButton {{
                    background-color: #12161c;
                    color: #c9d1d9;
                    border: 1px solid {color_hex};
                    border-radius: 4px;
                    font-size: 9px;
                }}
                QPushButton:hover {{
                    background-color: {color_hex};
                    color: #000000;
                }}
            """)
            self.setToolTip(f"{self.key_def.label}\nColor General: {color_hex}")


class VisualKeyboardView(QWidget):
    """Visual interactive keyboard representation and group/sector controller."""
    zone_selected = Signal(KeyboardZone)
    key_clicked = Signal(str, KeyboardZone)
    key_toggled = Signal(str) # Emits key_id

    def __init__(self, parent=None):
        super().__init__(parent)
        self.keyboard_dev: Optional[KeyboardDevice] = None
        self.active_group_id: Optional[str] = None
        self.current_layout_name = "full" # "full" or "compact"
        self.key_buttons_map: Dict[str, KeyButton] = {}

        self._init_ui()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(10)

        # 1. Top Header with Title and Layout Switcher
        header_layout = QHBoxLayout()
        header_layout.setSpacing(10)

        lbl_title = QLabel("TECLADO VIRTUAL (REFERENCIA VISUAL)")
        lbl_title.setObjectName("section_title")
        header_layout.addWidget(lbl_title)

        header_layout.addStretch()

        # Layout selector
        lbl_layout = QLabel("Distribución:")
        lbl_layout.setStyleSheet("color: #8b949e; font-size: 11px; font-weight: bold;")
        header_layout.addWidget(lbl_layout)

        self.combo_layout = QComboBox()
        self.combo_layout.setStyleSheet("""
            QComboBox {
                background-color: #21262d;
                color: #c9d1d9;
                border: 1px solid #30363d;
                border-radius: 6px;
                padding: 4px 10px;
                font-size: 11px;
            }
            QComboBox QAbstractItemView {
                background-color: #161b22;
                color: #c9d1d9;
                selection-background-color: #30363d;
            }
        """)
        self.combo_layout.addItem("⌨️ Completo (104 teclas con Teclado Numérico)", "full")
        self.combo_layout.addItem("⌨️ Compacto 60% (Redragon)", "compact")
        self.combo_layout.currentIndexChanged.connect(self._on_layout_combo_changed)
        header_layout.addWidget(self.combo_layout)

        main_layout.addLayout(header_layout)

        # 2. Keyboard Visual Frame Container
        self.kbd_frame = QFrame()
        self.kbd_frame.setStyleSheet(
            "background-color: #0b0e14; border: 2px solid #30363d; "
            "border-radius: 10px; padding: 10px;"
        )
        self.kbd_rows_layout = QVBoxLayout(self.kbd_frame)
        self.kbd_rows_layout.setSpacing(3)
        self.kbd_rows_layout.setContentsMargins(6, 6, 6, 6)

        main_layout.addWidget(self.kbd_frame)

        # Build initial layout
        self._rebuild_keyboard_grid()

        # Legend / Guide bar
        legend_layout = QHBoxLayout()
        legend_layout.setSpacing(12)

        lbl_leg1 = QLabel("■ Borde iluminado con nombre: Tecla en Grupo (Prioridad)")
        lbl_leg1.setStyleSheet("color: #3fb950; font-size: 10px;")
        legend_layout.addWidget(lbl_leg1)

        lbl_leg2 = QLabel("■ Borde estándar: Tecla con Color General")
        lbl_leg2.setStyleSheet("color: #58a6ff; font-size: 10px;")
        legend_layout.addWidget(lbl_leg2)

        legend_layout.addStretch()
        main_layout.addLayout(legend_layout)

    def set_active_group_id(self, group_id: Optional[str]):
        """Set the active group ID currently being edited."""
        self.active_group_id = group_id if group_id else None

    def _on_layout_combo_changed(self, index: int):
        layout_code = self.combo_layout.currentData()
        self.current_layout_name = layout_code
        self._rebuild_keyboard_grid()
        if self.keyboard_dev:
            self.update_keyboard_colors(self.keyboard_dev)

    def set_layout_for_device(self, dev_name: str):
        """Auto-select appropriate layout based on device name."""
        lower = dev_name.lower()
        if any(w in lower for w in ["evision", "redragon", "60%", "k617", "k630", "fizz", "dragonborn"]):
            self.combo_layout.setCurrentIndex(1) # Compact 60%
        else:
            self.combo_layout.setCurrentIndex(0) # Full 104

    def _rebuild_keyboard_grid(self):
        """Clear and rebuild buttons according to current layout."""
        # Clear existing layout
        while self.kbd_rows_layout.count():
            item = self.kbd_rows_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                while item.layout().count():
                    child = item.layout().takeAt(0)
                    if child.widget():
                        child.widget().deleteLater()

        self.key_buttons_map.clear()

        # Choose layout definition and button sizing
        if self.current_layout_name == "full":
            layout_data = FULL_104_LAYOUT
            base_w = 26
            base_h = 26
        else:
            layout_data = COMPACT_60_LAYOUT
            base_w = 34
            base_h = 32

        for row in layout_data:
            row_layout = QHBoxLayout()
            row_layout.setSpacing(3)
            row_layout.setContentsMargins(0, 0, 0, 0)

            for key_def in row:
                if key_def.is_spacer:
                    spacer_lbl = QLabel()
                    spacer_w = max(int(base_w * key_def.width), 4)
                    spacer_lbl.setFixedWidth(spacer_w)
                    row_layout.addWidget(spacer_lbl)
                else:
                    btn = KeyButton(key_def, base_width=base_w, base_height=base_h)
                    btn.clicked.connect(lambda _, kd=key_def: self._on_key_clicked(kd))
                    self.key_buttons_map[key_def.id] = btn
                    row_layout.addWidget(btn)

            row_layout.addStretch()
            self.kbd_rows_layout.addLayout(row_layout)

    def _on_key_clicked(self, key_def: KeyDef):
        """Handle key press: toggle in active group if available, emit signals."""
        self.key_clicked.emit(key_def.label, key_def.zone)
        self.zone_selected.emit(key_def.zone)

        if self.keyboard_dev and self.active_group_id:
            # Toggle key in the active group (enforces exclusivity)
            self.keyboard_dev.toggle_key_in_group(self.active_group_id, key_def.id)
            self.update_keyboard_colors(self.keyboard_dev)
            self.key_toggled.emit(key_def.id)

    def update_keyboard_colors(self, keyboard: KeyboardDevice):
        """Colorize virtual keys based on groups (priority) and general color."""
        self.keyboard_dev = keyboard
        is_off = (keyboard.lighting_mode.value == "Off")
        general_hex = keyboard.primary_color.to_hex()

        for key_id, btn in self.key_buttons_map.items():
            grp = keyboard.get_group_for_key(key_id)
            if grp:
                btn.set_visual_state(grp.color.to_hex(), group_name=grp.name, is_off=is_off)
            else:
                btn.set_visual_state(general_hex, group_name=None, is_off=is_off)
