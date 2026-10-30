"""
OmniRGB - Groups & Effects Panel Widget
Complete control center for keyboards:
- Grupo 1 (Todo el teclado / Base) with its own effect, color, speed, brightness.
- Custom Groups (specific keys typed by the user, e.g. 'asdw') with priority, exclusive key allocation, and dedicated effects.
- Direct hardware application without confusing or non-functional visual representations.
"""

from typing import Optional, List, Dict
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QSlider, QFrame, QScrollArea, QLineEdit,
    QColorDialog, QInputDialog, QMessageBox, QSizePolicy
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent

from omnirgb.core.enums import RGBColor, LightingMode, KeyGroup
from omnirgb.core.device import KeyboardDevice
from omnirgb.core.layout import (
    normalize_key_str, parse_keys_from_input, get_key_display_label
)

AVAILABLE_EFFECTS = [
    ("Estático (Color Fijo)", LightingMode.STATIC),
    ("Olas de Color (Color Wave)", LightingMode.COLOR_WAVE),
    ("Respiración (Breathing)", LightingMode.BREATHING),
    ("Ciclo de Espectro (Spectrum Cycle)", LightingMode.SPECTRUM_CYCLE),
    ("Círculo Arcoíris (Rainbow Circle)", LightingMode.RAINBOW_CIRCLE),
    ("Reactivo Ondas (Reactive Ripple)", LightingMode.REACTIVE_RIPPLE),
    ("Reactivo Línea (Reactive Line)", LightingMode.REACTIVE_LINE),
    ("Lluvia de Estrellas (Starlight)", LightingMode.STARLIGHT),
    ("Huracán / Espiral (Hurricane)", LightingMode.HURRICANE),
    ("Visor / Escaneo (Visor)", LightingMode.VISOR),
    ("Apagado (Off)", LightingMode.OFF),
]

class KeyRecorderInput(QLineEdit):
    """
    Input field that records keystrokes typed directly on the physical keyboard,
    or parses written strings like 'asdw' or 'w, a, s, d'.
    """
    key_recorded = Signal(str)
    backspace_pressed = Signal()
    keys_batch_recorded = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPlaceholderText("Teclea aquí (ej: asdw) o escribe las letras y pulsa Enter...")
        self.setStyleSheet("""
            QLineEdit {
                background-color: #0b0e14;
                color: #58a6ff;
                border: 2px solid #30363d;
                border-radius: 6px;
                padding: 8px 12px;
                font-family: monospace;
                font-size: 13px;
                font-weight: bold;
            }
            QLineEdit:focus {
                border: 2px solid #58a6ff;
                background-color: #121820;
            }
        """)
        self.returnPressed.connect(self._on_return_pressed)

    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()
        text = event.text()

        if key == Qt.Key_Backspace:
            if not self.text():
                self.backspace_pressed.emit()
                event.accept()
                return
            else:
                super().keyPressEvent(event)
                return

        if key in (Qt.Key_Return, Qt.Key_Enter):
            self._on_return_pressed()
            event.accept()
            return

        qt_special_map = {
            Qt.Key_Space: "KEY_SPACE",
            Qt.Key_Tab: "KEY_TAB",
            Qt.Key_Escape: "KEY_ESC",
            Qt.Key_Up: "KEY_UP",
            Qt.Key_Down: "KEY_DOWN",
            Qt.Key_Left: "KEY_LEFT",
            Qt.Key_Right: "KEY_RIGHT",
            Qt.Key_Insert: "KEY_INS",
            Qt.Key_Delete: "KEY_DEL",
            Qt.Key_Home: "KEY_HOME",
            Qt.Key_End: "KEY_END",
            Qt.Key_PageUp: "KEY_PGUP",
            Qt.Key_PageDown: "KEY_PGDN",
            Qt.Key_F1: "KEY_F1", Qt.Key_F2: "KEY_F2", Qt.Key_F3: "KEY_F3",
            Qt.Key_F4: "KEY_F4", Qt.Key_F5: "KEY_F5", Qt.Key_F6: "KEY_F6",
            Qt.Key_F7: "KEY_F7", Qt.Key_F8: "KEY_F8", Qt.Key_F9: "KEY_F9",
            Qt.Key_F10: "KEY_F10", Qt.Key_F11: "KEY_F11", Qt.Key_F12: "KEY_F12",
        }

        if key in qt_special_map:
            self.key_recorded.emit(qt_special_map[key])
            event.accept()
            return

        if text and len(text) == 1:
            key_id = normalize_key_str(text)
            if key_id:
                self.key_recorded.emit(key_id)
                self.clear()
                event.accept()
                return

        super().keyPressEvent(event)

    def _on_return_pressed(self):
        txt = self.text().strip()
        if txt:
            keys = parse_keys_from_input(txt)
            if keys:
                self.keys_batch_recorded.emit(keys)
            self.clear()


class GroupsEffectsPanelWidget(QWidget):
    """
    Integrated Functional Controller for Keyboard Groups and Lighting Effects.
    """
    settings_changed = Signal()
    apply_requested = Signal(str) # Emits group_id to apply to hardware

    def __init__(self, parent=None):
        super().__init__(parent)
        self.keyboard_dev: Optional[KeyboardDevice] = None
        self.active_custom_group_id: Optional[str] = None
        self._init_ui()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(14)

        # ======================================================================
        # 1. GRUPO 1: TODO EL TECLADO (BASE GLOBAL)
        # ======================================================================
        frame_base = QFrame()
        frame_base.setStyleSheet("""
            QFrame#frame_base {
                background-color: #0d1117;
                border: 2px solid #1f6feb;
                border-radius: 10px;
                padding: 12px;
            }
        """)
        frame_base.setObjectName("frame_base")
        layout_base = QVBoxLayout(frame_base)
        layout_base.setSpacing(10)

        # Title & Status
        row_title_base = QHBoxLayout()
        lbl_base_title = QLabel("🌐 GRUPO 1 — TODO EL TECLADO (BASE GLOBAL)")
        lbl_base_title.setStyleSheet("font-weight: bold; color: #58a6ff; font-size: 13px;")
        row_title_base.addWidget(lbl_base_title)
        row_title_base.addStretch()

        btn_apply_base = QPushButton("⚡ Aplicar Efecto al Teclado")
        btn_apply_base.setStyleSheet("""
            QPushButton {
                background-color: #1f6feb;
                color: #ffffff;
                border: none;
                border-radius: 6px;
                padding: 5px 12px;
                font-weight: bold;
                font-size: 11px;
            }
            QPushButton:hover { background-color: #388bfd; }
        """)
        btn_apply_base.clicked.connect(lambda: self._on_apply_group("base_group"))
        row_title_base.addWidget(btn_apply_base)
        layout_base.addLayout(row_title_base)

        # Effect selector and Color row
        row_controls_base = QHBoxLayout()
        row_controls_base.setSpacing(10)

        # Effect selector
        lbl_eff_base = QLabel("Efecto:")
        lbl_eff_base.setStyleSheet("color: #8b949e; font-weight: bold; font-size: 11px;")
        row_controls_base.addWidget(lbl_eff_base)

        self.combo_effect_base = QComboBox()
        self.combo_effect_base.setMinimumWidth(210)
        self.combo_effect_base.setStyleSheet("""
            QComboBox {
                background-color: #161b22;
                color: #c9d1d9;
                border: 1px solid #30363d;
                border-radius: 6px;
                padding: 6px 10px;
                font-size: 12px;
                font-weight: 500;
            }
            QComboBox QAbstractItemView {
                background-color: #161b22;
                color: #c9d1d9;
                selection-background-color: #30363d;
            }
        """)
        for name, mode in AVAILABLE_EFFECTS:
            self.combo_effect_base.addItem(name, mode)
        self.combo_effect_base.currentIndexChanged.connect(self._on_base_effect_changed)
        row_controls_base.addWidget(self.combo_effect_base)

        # Base Color Swatch & Picker
        lbl_col_base = QLabel("Color:")
        lbl_col_base.setStyleSheet("color: #8b949e; font-weight: bold; font-size: 11px;")
        row_controls_base.addWidget(lbl_col_base)

        self.swatch_base = QLabel()
        self.swatch_base.setFixedSize(32, 28)
        self.swatch_base.setStyleSheet(
            "background-color: #00FFC8; border-radius: 6px; border: 1px solid #ffffff;"
        )
        row_controls_base.addWidget(self.swatch_base)

        self.btn_color_base = QPushButton("🎨 Elegir Color")
        self.btn_color_base.setStyleSheet("""
            QPushButton {
                background-color: #21262d;
                color: #c9d1d9;
                border: 1px solid #30363d;
                border-radius: 6px;
                padding: 6px 12px;
                font-weight: 500;
                font-size: 11px;
            }
            QPushButton:hover { background-color: #30363d; color: #ffffff; }
        """)
        self.btn_color_base.clicked.connect(self._on_pick_base_color)
        row_controls_base.addWidget(self.btn_color_base)

        row_controls_base.addStretch()
        layout_base.addLayout(row_controls_base)

        # Brightness and Speed Sliders
        row_sliders_base = QHBoxLayout()
        row_sliders_base.setSpacing(12)

        lbl_b_base = QLabel("Brillo:")
        lbl_b_base.setStyleSheet("color: #8b949e; font-size: 11px;")
        row_sliders_base.addWidget(lbl_b_base)

        self.slider_bright_base = QSlider(Qt.Horizontal)
        self.slider_bright_base.setRange(0, 100)
        self.slider_bright_base.setValue(100)
        self.slider_bright_base.valueChanged.connect(self._on_base_bright_changed)
        row_sliders_base.addWidget(self.slider_bright_base)

        lbl_s_base = QLabel("Velocidad:")
        lbl_s_base.setStyleSheet("color: #8b949e; font-size: 11px;")
        row_sliders_base.addWidget(lbl_s_base)

        self.slider_speed_base = QSlider(Qt.Horizontal)
        self.slider_speed_base.setRange(0, 100)
        self.slider_speed_base.setValue(50)
        self.slider_speed_base.valueChanged.connect(self._on_base_speed_changed)
        row_sliders_base.addWidget(self.slider_speed_base)

        layout_base.addLayout(row_sliders_base)
        main_layout.addWidget(frame_base)

        # ======================================================================
        # 2. GRUPOS PERSONALIZADOS (LETRAS / SECTORES PRIORITARIOS)
        # ======================================================================
        frame_custom = QFrame()
        frame_custom.setStyleSheet("""
            QFrame#frame_custom {
                background-color: #0d1117;
                border: 2px solid #238636;
                border-radius: 10px;
                padding: 12px;
            }
        """)
        frame_custom.setObjectName("frame_custom")
        layout_custom = QVBoxLayout(frame_custom)
        layout_custom.setSpacing(10)

        # Header with Group Selection and Actions
        row_title_custom = QHBoxLayout()
        lbl_custom_title = QLabel("⚡ GRUPOS PERSONALIZADOS (LETRAS Y SECTORES CON PRIORIDAD)")
        lbl_custom_title.setStyleSheet("font-weight: bold; color: #3fb950; font-size: 13px;")
        row_title_custom.addWidget(lbl_custom_title)
        row_title_custom.addStretch()

        self.btn_new_group = QPushButton("➕ Crear Nuevo Grupo")
        self.btn_new_group.setStyleSheet("""
            QPushButton {
                background-color: #238636;
                color: #ffffff;
                border: none;
                border-radius: 6px;
                padding: 5px 12px;
                font-weight: bold;
                font-size: 11px;
            }
            QPushButton:hover { background-color: #2ea043; }
        """)
        self.btn_new_group.clicked.connect(self._on_add_new_group)
        row_title_custom.addWidget(self.btn_new_group)
        layout_custom.addLayout(row_title_custom)

        # Active Custom Group Selector Bar
        row_sel_grp = QHBoxLayout()
        row_sel_grp.setSpacing(8)

        lbl_sel_g = QLabel("Grupo Activo:")
        lbl_sel_g.setStyleSheet("color: #8b949e; font-weight: bold; font-size: 11px;")
        row_sel_grp.addWidget(lbl_sel_g)

        self.combo_custom_groups = QComboBox()
        self.combo_custom_groups.setMinimumWidth(200)
        self.combo_custom_groups.setStyleSheet("""
            QComboBox {
                background-color: #161b22;
                color: #ffffff;
                border: 1px solid #30363d;
                border-radius: 6px;
                padding: 5px 10px;
                font-weight: bold;
                font-size: 12px;
            }
            QComboBox QAbstractItemView {
                background-color: #161b22;
                color: #ffffff;
                selection-background-color: #238636;
            }
        """)
        self.combo_custom_groups.currentIndexChanged.connect(self._on_custom_group_selected)
        row_sel_grp.addWidget(self.combo_custom_groups)

        self.btn_rename_grp = QPushButton("✏️ Renombrar")
        self.btn_rename_grp.setStyleSheet("""
            QPushButton {
                background-color: #21262d; color: #c9d1d9; border: 1px solid #30363d;
                border-radius: 6px; padding: 5px 10px; font-size: 11px;
            }
            QPushButton:hover { background-color: #30363d; color: #ffffff; }
        """)
        self.btn_rename_grp.clicked.connect(self._on_rename_current_group)
        row_sel_grp.addWidget(self.btn_rename_grp)

        self.btn_del_grp = QPushButton("🗑️ Eliminar Grupo")
        self.btn_del_grp.setStyleSheet("""
            QPushButton {
                background-color: #21262d; color: #f85149; border: 1px solid #30363d;
                border-radius: 6px; padding: 5px 10px; font-size: 11px;
            }
            QPushButton:hover { background-color: #da3633; color: #ffffff; }
        """)
        self.btn_del_grp.clicked.connect(self._on_delete_current_group)
        row_sel_grp.addWidget(self.btn_del_grp)

        row_sel_grp.addStretch()

        self.btn_apply_current_grp = QPushButton("⚡ Aplicar este Grupo al Teclado")
        self.btn_apply_current_grp.setStyleSheet("""
            QPushButton {
                background-color: #238636;
                color: #ffffff;
                border: none;
                border-radius: 6px;
                padding: 5px 12px;
                font-weight: bold;
                font-size: 11px;
            }
            QPushButton:hover { background-color: #2ea043; }
        """)
        self.btn_apply_current_grp.clicked.connect(self._on_apply_active_custom_group)
        row_sel_grp.addWidget(self.btn_apply_current_grp)

        layout_custom.addLayout(row_sel_grp)

        # Group Effect & Color Configuration
        row_grp_eff_col = QHBoxLayout()
        row_grp_eff_col.setSpacing(10)

        lbl_g_eff = QLabel("Efecto del Grupo:")
        lbl_g_eff.setStyleSheet("color: #8b949e; font-weight: bold; font-size: 11px;")
        row_grp_eff_col.addWidget(lbl_g_eff)

        self.combo_effect_custom = QComboBox()
        self.combo_effect_custom.setMinimumWidth(210)
        self.combo_effect_custom.setStyleSheet("""
            QComboBox {
                background-color: #161b22;
                color: #c9d1d9;
                border: 1px solid #30363d;
                border-radius: 6px;
                padding: 6px 10px;
                font-size: 12px;
            }
            QComboBox QAbstractItemView {
                background-color: #161b22;
                color: #c9d1d9;
                selection-background-color: #30363d;
            }
        """)
        for name, mode in AVAILABLE_EFFECTS:
            self.combo_effect_custom.addItem(name, mode)
        self.combo_effect_custom.currentIndexChanged.connect(self._on_custom_effect_changed)
        row_grp_eff_col.addWidget(self.combo_effect_custom)

        lbl_g_col = QLabel("Color del Grupo:")
        lbl_g_col.setStyleSheet("color: #8b949e; font-weight: bold; font-size: 11px;")
        row_grp_eff_col.addWidget(lbl_g_col)

        self.swatch_custom = QLabel()
        self.swatch_custom.setFixedSize(32, 28)
        self.swatch_custom.setStyleSheet(
            "background-color: #00FF00; border-radius: 6px; border: 1px solid #ffffff;"
        )
        row_grp_eff_col.addWidget(self.swatch_custom)

        self.btn_color_custom = QPushButton("🎨 Elegir Color")
        self.btn_color_custom.setStyleSheet("""
            QPushButton {
                background-color: #21262d;
                color: #c9d1d9;
                border: 1px solid #30363d;
                border-radius: 6px;
                padding: 6px 12px;
                font-weight: 500;
                font-size: 11px;
            }
            QPushButton:hover { background-color: #30363d; color: #ffffff; }
        """)
        self.btn_color_custom.clicked.connect(self._on_pick_custom_color)
        row_grp_eff_col.addWidget(self.btn_color_custom)

        row_grp_eff_col.addStretch()
        layout_custom.addLayout(row_grp_eff_col)

        # Key Registration Section
        box_input_frame = QFrame()
        box_input_frame.setStyleSheet(
            "background-color: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 8px;"
        )
        box_input_layout = QVBoxLayout(box_input_frame)
        box_input_layout.setSpacing(6)

        lbl_reg_hdr = QLabel("⌨️ REGISTRAR TECLAS PARA ESTE GRUPO (ESCRIBIR / TECLEAR)")
        lbl_reg_hdr.setStyleSheet("font-weight: bold; color: #e3b341; font-size: 11px;")
        box_input_layout.addWidget(lbl_reg_hdr)

        row_key_in = QHBoxLayout()
        row_key_in.setSpacing(8)

        self.key_input = KeyRecorderInput()
        self.key_input.key_recorded.connect(self._on_single_key_recorded)
        self.key_input.keys_batch_recorded.connect(self._on_batch_keys_recorded)
        self.key_input.backspace_pressed.connect(self._on_backspace_last_key)
        row_key_in.addWidget(self.key_input, stretch=1)

        self.btn_submit_input = QPushButton("Registrar")
        self.btn_submit_input.setStyleSheet("""
            QPushButton {
                background-color: #1f6feb;
                color: #ffffff;
                border: none;
                border-radius: 6px;
                padding: 7px 14px;
                font-weight: bold;
                font-size: 11px;
            }
            QPushButton:hover { background-color: #388bfd; }
        """)
        self.btn_submit_input.clicked.connect(self._on_submit_input_text)
        row_key_in.addWidget(self.btn_submit_input)

        box_input_layout.addLayout(row_key_in)

        lbl_instruct = QLabel(
            "💡 Escribe directamente las letras (ej: asdw) o presiónalas. "
            "Cada tecla pertenecerá exclusivamente a un único grupo (sin duplicados)."
        )
        lbl_instruct.setStyleSheet("color: #8b949e; font-size: 10px;")
        box_input_layout.addWidget(lbl_instruct)

        # Registered Keys Tags Viewer
        row_tags_header = QHBoxLayout()
        lbl_tags_title = QLabel("Teclas registradas en este grupo:")
        lbl_tags_title.setStyleSheet("color: #c9d1d9; font-size: 11px; font-weight: bold;")
        row_tags_header.addWidget(lbl_tags_title)
        row_tags_header.addStretch()

        btn_pop = QPushButton("⌫ Borrar Última")
        btn_pop.setStyleSheet("""
            QPushButton {
                background-color: #21262d; color: #c9d1d9; border: 1px solid #30363d;
                border-radius: 4px; padding: 3px 8px; font-size: 10px;
            }
            QPushButton:hover { background-color: #30363d; color: #ffffff; }
        """)
        btn_pop.clicked.connect(self._on_backspace_last_key)
        row_tags_header.addWidget(btn_pop)

        btn_clr = QPushButton("🧹 Vaciar Teclas")
        btn_clr.setStyleSheet("""
            QPushButton {
                background-color: #21262d; color: #f85149; border: 1px solid #30363d;
                border-radius: 4px; padding: 3px 8px; font-size: 10px;
            }
            QPushButton:hover { background-color: #da3633; color: #ffffff; }
        """)
        btn_clr.clicked.connect(self._on_clear_current_group_keys)
        row_tags_header.addWidget(btn_clr)

        box_input_layout.addLayout(row_tags_header)

        # Scroll area for key badges
        self.scroll_tags = QScrollArea()
        self.scroll_tags.setFixedHeight(54)
        self.scroll_tags.setWidgetResizable(True)
        self.scroll_tags.setStyleSheet(
            "background-color: #0d1117; border: 1px solid #30363d; border-radius: 6px;"
        )

        self.tags_container = QWidget()
        self.layout_tags = QHBoxLayout(self.tags_container)
        self.layout_tags.setContentsMargins(4, 4, 4, 4)
        self.layout_tags.setSpacing(4)
        self.layout_tags.addStretch()
        self.scroll_tags.setWidget(self.tags_container)
        box_input_layout.addWidget(self.scroll_tags)

        layout_custom.addWidget(box_input_frame)
        main_layout.addWidget(frame_custom)

        main_layout.addStretch()

    def set_device(self, keyboard: KeyboardDevice):
        """Bind keyboard device to panel."""
        self.keyboard_dev = keyboard
        self.update_ui_from_device()

    def update_ui_from_device(self):
        """Update all inputs, sliders, and groups from current device."""
        if not self.keyboard_dev:
            return

        base = self.keyboard_dev.get_base_group()

        # Update Base Group controls
        self.swatch_base.setStyleSheet(
            f"background-color: {base.color.to_hex()}; border-radius: 6px; border: 1px solid #ffffff;"
        )
        self.combo_effect_base.blockSignals(True)
        for i in range(self.combo_effect_base.count()):
            if self.combo_effect_base.itemData(i) == base.effect:
                self.combo_effect_base.setCurrentIndex(i)
                break
        self.combo_effect_base.blockSignals(False)

        self.slider_bright_base.blockSignals(True)
        self.slider_bright_base.setValue(base.brightness)
        self.slider_bright_base.blockSignals(False)

        self.slider_speed_base.blockSignals(True)
        self.slider_speed_base.setValue(base.speed)
        self.slider_speed_base.blockSignals(False)

        # Update Custom Groups selector
        self.combo_custom_groups.blockSignals(True)
        self.combo_custom_groups.clear()

        custom_groups = [g for g in self.keyboard_dev.groups.values() if not g.is_base]
        for grp in custom_groups:
            self.combo_custom_groups.addItem(f"{grp.name} ({len(grp.keys)} teclas)", grp.id)

        self.combo_custom_groups.blockSignals(False)

        # Select active custom group
        if custom_groups:
            target_idx = 0
            if self.active_custom_group_id:
                for idx, g in enumerate(custom_groups):
                    if g.id == self.active_custom_group_id:
                        target_idx = idx
                        break
            self.combo_custom_groups.setCurrentIndex(target_idx)
            self.active_custom_group_id = custom_groups[target_idx].id
        else:
            self.active_custom_group_id = None

        self._refresh_active_custom_group_controls()

    def _refresh_active_custom_group_controls(self):
        """Refresh effect, color swatch, and key badges for the active custom group."""
        has_group = bool(self.keyboard_dev and self.active_custom_group_id in self.keyboard_dev.groups)

        self.btn_rename_grp.setEnabled(has_group)
        self.btn_del_grp.setEnabled(has_group)
        self.btn_apply_current_grp.setEnabled(has_group)
        self.combo_effect_custom.setEnabled(has_group)
        self.btn_color_custom.setEnabled(has_group)
        self.key_input.setEnabled(has_group)

        # Clear key badges
        while self.layout_tags.count():
            item = self.layout_tags.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not has_group:
            self.swatch_custom.setStyleSheet(
                "background-color: #30363d; border-radius: 6px; border: 1px solid #484f58;"
            )
            lbl_none = QLabel("No hay grupos de teclas creados. Haz clic en '➕ Crear Nuevo Grupo'.")
            lbl_none.setStyleSheet("color: #8b949e; font-size: 11px; font-style: italic;")
            self.layout_tags.addWidget(lbl_none)
            self.layout_tags.addStretch()
            return

        grp = self.keyboard_dev.groups[self.active_custom_group_id]

        # Update swatch and effect combo
        self.swatch_custom.setStyleSheet(
            f"background-color: {grp.color.to_hex()}; border-radius: 6px; border: 1px solid #ffffff;"
        )
        self.combo_effect_custom.blockSignals(True)
        for i in range(self.combo_effect_custom.count()):
            if self.combo_effect_custom.itemData(i) == grp.effect:
                self.combo_effect_custom.setCurrentIndex(i)
                break
        self.combo_effect_custom.blockSignals(False)

        # Populate key badges
        if not grp.keys:
            lbl_empty = QLabel("Sin teclas registradas. Teclea arriba para añadir (ej: asdw).")
            lbl_empty.setStyleSheet("color: #8b949e; font-size: 11px; font-style: italic;")
            self.layout_tags.addWidget(lbl_empty)
            self.layout_tags.addStretch()
            return

        hex_c = grp.color.to_hex()
        for k in grp.keys:
            label = get_key_display_label(k)
            btn_t = QPushButton(f"{label} ✕")
            btn_t.setStyleSheet(f"""
                QPushButton {{
                    background-color: #121820;
                    color: #ffffff;
                    border: 1px solid {hex_c};
                    border-radius: 4px;
                    padding: 2px 8px;
                    font-size: 10px;
                    font-weight: bold;
                }}
                QPushButton:hover {{
                    background-color: #da3633;
                    border-color: #f85149;
                }}
            """)
            btn_t.clicked.connect(lambda _, kid=k: self._on_remove_key(kid))
            self.layout_tags.addWidget(btn_t)

        self.layout_tags.addStretch()

    # --- Base Group Handlers ---
    def _on_base_effect_changed(self, index: int):
        if not self.keyboard_dev:
            return
        mode = self.combo_effect_base.itemData(index)
        base = self.keyboard_dev.get_base_group()
        base.effect = mode
        self.keyboard_dev.lighting_mode = mode
        self.settings_changed.emit()

    def _on_pick_base_color(self):
        if not self.keyboard_dev:
            return
        base = self.keyboard_dev.get_base_group()
        cur_q = QColor(base.color.r, base.color.g, base.color.b)
        new_q = QColorDialog.getColor(cur_q, self, "Color para Todo el Teclado (Grupo 1)")
        if new_q.isValid():
            new_c = RGBColor(new_q.red(), new_q.green(), new_q.blue())
            base.color = new_c
            self.keyboard_dev.primary_color = new_c
            self.swatch_base.setStyleSheet(
                f"background-color: {new_c.to_hex()}; border-radius: 6px; border: 1px solid #ffffff;"
            )
            self.settings_changed.emit()

    def _on_base_bright_changed(self, val: int):
        if self.keyboard_dev:
            base = self.keyboard_dev.get_base_group()
            base.brightness = val
            self.keyboard_dev.brightness = val
            self.settings_changed.emit()

    def _on_base_speed_changed(self, val: int):
        if self.keyboard_dev:
            base = self.keyboard_dev.get_base_group()
            base.speed = val
            self.keyboard_dev.speed = val
            self.settings_changed.emit()

    # --- Custom Groups Handlers ---
    def _on_add_new_group(self):
        if not self.keyboard_dev:
            return
        custom_count = len([g for g in self.keyboard_dev.groups.values() if not g.is_base])
        name, ok = QInputDialog.getText(
            self, "Nuevo Grupo de Teclas",
            "Nombre del grupo:", text=f"Grupo {custom_count + 2}"
        )
        if not ok or not name.strip():
            return

        palette = [
            RGBColor(0, 255, 100),   # Green
            RGBColor(255, 0, 100),   # Pink/Red
            RGBColor(0, 200, 255),   # Cyan
            RGBColor(255, 200, 0),   # Yellow
            RGBColor(180, 0, 255),   # Purple
            RGBColor(255, 120, 0),   # Orange
        ]
        chosen_color = palette[custom_count % len(palette)]
        group = self.keyboard_dev.create_group(name=name.strip(), color=chosen_color, effect=LightingMode.STATIC)
        self.active_custom_group_id = group.id
        self.update_ui_from_device()
        self.key_input.setFocus()
        self.settings_changed.emit()

    def _on_custom_group_selected(self, index: int):
        if not self.keyboard_dev or index < 0:
            return
        self.active_custom_group_id = self.combo_custom_groups.itemData(index)
        self._refresh_active_custom_group_controls()
        self.key_input.setFocus()

    def _on_rename_current_group(self):
        if not self.keyboard_dev or not self.active_custom_group_id:
            return
        grp = self.keyboard_dev.groups.get(self.active_custom_group_id)
        if not grp:
            return
        new_name, ok = QInputDialog.getText(self, "Renombrar Grupo", "Nuevo nombre:", text=grp.name)
        if ok and new_name.strip():
            grp.name = new_name.strip()
            self.update_ui_from_device()
            self.settings_changed.emit()

    def _on_delete_current_group(self):
        if not self.keyboard_dev or not self.active_custom_group_id:
            return
        grp = self.keyboard_dev.groups.get(self.active_custom_group_id)
        if not grp:
            return
        confirm = QMessageBox.question(
            self, "Eliminar Grupo",
            f"¿Deseas eliminar el grupo '{grp.name}'?",
            QMessageBox.Yes | QMessageBox.No
        )
        if confirm == QMessageBox.Yes:
            self.keyboard_dev.delete_group(self.active_custom_group_id)
            self.active_custom_group_id = None
            self.update_ui_from_device()
            self.settings_changed.emit()

    def _on_custom_effect_changed(self, index: int):
        if not self.keyboard_dev or not self.active_custom_group_id:
            return
        grp = self.keyboard_dev.groups.get(self.active_custom_group_id)
        if grp:
            grp.effect = self.combo_effect_custom.itemData(index)
            self.settings_changed.emit()

    def _on_pick_custom_color(self):
        if not self.keyboard_dev or not self.active_custom_group_id:
            return
        grp = self.keyboard_dev.groups.get(self.active_custom_group_id)
        if not grp:
            return
        cur_q = QColor(grp.color.r, grp.color.g, grp.color.b)
        new_q = QColorDialog.getColor(cur_q, self, f"Color para '{grp.name}'")
        if new_q.isValid():
            grp.color = RGBColor(new_q.red(), new_q.green(), new_q.blue())
            self.update_ui_from_device()
            self.settings_changed.emit()

    # --- Keystroke Registration Handlers ---
    def _on_single_key_recorded(self, key_id: str):
        if not self.keyboard_dev:
            return
        # If no custom group exists, create one automatically
        if not self.active_custom_group_id or self.active_custom_group_id not in self.keyboard_dev.groups:
            grp = self.keyboard_dev.create_group("Grupo 2", RGBColor(0, 255, 100))
            self.active_custom_group_id = grp.id
            self.update_ui_from_device()

        # Add key (enforces mutual exclusivity automatically)
        self.keyboard_dev.add_key_to_group(self.active_custom_group_id, key_id)
        self.update_ui_from_device()
        self.settings_changed.emit()

    def _on_batch_keys_recorded(self, key_ids: List[str]):
        if not self.keyboard_dev or not key_ids:
            return
        if not self.active_custom_group_id or self.active_custom_group_id not in self.keyboard_dev.groups:
            grp = self.keyboard_dev.create_group("Grupo 2", RGBColor(0, 255, 100))
            self.active_custom_group_id = grp.id
            self.update_ui_from_device()

        for k in key_ids:
            self.keyboard_dev.add_key_to_group(self.active_custom_group_id, k)

        self.update_ui_from_device()
        self.settings_changed.emit()

    def _on_submit_input_text(self):
        self.key_input._on_return_pressed()

    def _on_backspace_last_key(self):
        if not self.keyboard_dev or not self.active_custom_group_id:
            return
        grp = self.keyboard_dev.groups.get(self.active_custom_group_id)
        if grp and grp.keys:
            grp.keys.pop()
            self.update_ui_from_device()
            self.settings_changed.emit()

    def _on_remove_key(self, key_id: str):
        if not self.keyboard_dev or not self.active_custom_group_id:
            return
        self.keyboard_dev.remove_key_from_group(self.active_custom_group_id, key_id)
        self.update_ui_from_device()
        self.settings_changed.emit()

    def _on_clear_current_group_keys(self):
        if not self.keyboard_dev or not self.active_custom_group_id:
            return
        grp = self.keyboard_dev.groups.get(self.active_custom_group_id)
        if grp and grp.keys:
            grp.keys.clear()
            self.update_ui_from_device()
            self.settings_changed.emit()

    # --- Hardware Apply Actions ---
    def _on_apply_group(self, group_id: str):
        self.apply_requested.emit(group_id)

    def _on_apply_active_custom_group(self):
        if self.active_custom_group_id:
            self.apply_requested.emit(self.active_custom_group_id)
