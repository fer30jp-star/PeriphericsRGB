"""
OmniRGB - Groups & Effects Panel Widget
Complete control center for keyboards:
- Hardware Lighting Effects (Matrix Rain, Color Wave, Breathing, Starlight, Meteor, etc.)
- Multi-Color & Spectrum Modes (Single Color, Full Spectrum RGB / Rainbow, Harmonious Dual Palette)
- Harmonious Color Presets Bar (Matrix Cyber, Cyberpunk, Synthwave, Tokyo Night, etc.)
- LED Animation & Color Transition Speed Slider (0-100%)
- Authentic Redragon K585 DITI OEM Game Presets (FPS, MMO, MOBA, RTS, Native Matrix)
- Secondary Collapsible Key Groups Manager (with priority rule and typed recording)
"""

from typing import Optional, List, Dict
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QSlider, QFrame, QScrollArea, QLineEdit,
    QColorDialog, QInputDialog, QMessageBox, QSizePolicy,
    QGridLayout, QButtonGroup, QRadioButton, QCheckBox
)
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QColor, QKeyEvent

from omnirgb.core.enums import (
    RGBColor, LightingMode, ColorMode, KeyGroup,
    POPULAR_COLOR_PRESETS, ColorPreset
)
from omnirgb.core.device import KeyboardDevice
from omnirgb.core.layout import (
    normalize_key_str, parse_keys_from_input, get_key_display_label,
    list_layouts, get_layout
)
from omnirgb.drivers.evision import OEM_K585_PRESETS
from omnirgb.gui.lighting_engine import LightingEngine
from omnirgb.gui.widgets.keyboard_preview import KeyboardPreview

COLOR_MODE_ITEMS = [
    ("🎨 Color Personalizado Único", ColorMode.SINGLE),
    ("🌈 Arcoíris Multicolor (Varios Colores a la Vez)", ColorMode.MULTICOLOR_SIMULTANEOUS),
    ("🔄 Arcoíris Sincronizado (De Color en Color de uno en uno)", ColorMode.COLOR_CYCLE),
    ("🎲 Colores Aleatorios al Momento", ColorMode.RANDOM_COLORS),
    ("🎭 Paleta Armónica Bicolor", ColorMode.DUAL_PALETTE),
]

GROUP_PALETTE = [
    RGBColor(0, 255, 100), RGBColor(255, 0, 100), RGBColor(0, 200, 255),
    RGBColor(255, 200, 0), RGBColor(180, 0, 255), RGBColor(255, 120, 0),
]

AVAILABLE_EFFECTS = [
    ("🔊 Sonido (Audio Reactive)", LightingMode.SOUND_REACTIVE),
    ("🌧️ Lluvia Matrix (Digital Rain)", LightingMode.DIGITAL_RAIN),
    ("🌊 Olas de Color (Color Wave)", LightingMode.COLOR_WAVE),
    ("🌬️ Respiración (Breathing)", LightingMode.BREATHING),
    ("🔮 Ciclo de Espectro (Spectrum Cycle)", LightingMode.SPECTRUM_CYCLE),
    ("💫 Círculo Arcoíris (Rainbow Circle)", LightingMode.RAINBOW_CIRCLE),
    ("🌠 Meteorito / Estrellas Fugaces (Meteor)", LightingMode.METEOR),
    ("☁️ Nubes Ondulantes (Clouds Fly)", LightingMode.CLOUDS),
    ("🌸 Florecimiento (Flowers)", LightingMode.FLOWERS),
    ("💧 Reactivo Ondas (Reactive Ripple)", LightingMode.REACTIVE_RIPPLE),
    ("⚡ Reactivo Línea (Reactive Line)", LightingMode.REACTIVE_LINE),
    ("✨ Lluvia de Estrellas (Starlight)", LightingMode.STARLIGHT),
    ("🌀 Huracán / Espiral (Hurricane)", LightingMode.HURRICANE),
    ("👁️ Visor / Escaneo (Visor)", LightingMode.VISOR),
    ("🚀 Rápido y Furioso (Fast & Furious)", LightingMode.FAST_FURIOUS),
    ("🛤️ Caminos Sinuosos (Winding Paths)", LightingMode.WINDING_PATHS),
    ("⚖️ Juicio de Luz (Trial of Light)", LightingMode.TRIAL_LIGHT),
    ("⛰️ Centro a Extremos (Surmount)", LightingMode.SURMOUNT),
    ("↔️ Doble Dirección (Both Ways)", LightingMode.BOTH_WAYS),
    ("🔋 Acumulación (Accumulate)", LightingMode.ACCUMULATE),
    ("💡 Estático (Color Fijo)", LightingMode.STATIC),
    ("⛔ Apagado (Off)", LightingMode.OFF),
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
        self.setPlaceholderText("Teclea aquí (ej: asdw) o escribe las teclas y pulsa Enter...")
        self.setStyleSheet("""
            QLineEdit {
                background-color: #0b0e14;
                color: #58a6ff;
                border: 2px solid #30363d;
                border-radius: 6px;
                padding: 7px 12px;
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
    Integrated Controller for Keyboard Effects, Multi-Color Modes, Presets, and Groups.
    """
    settings_changed = Signal()
    apply_requested = Signal(str) # Emits group_id or base to apply to hardware

    def __init__(self, parent=None):
        super().__init__(parent)
        self.keyboard_dev: Optional[KeyboardDevice] = None
        self.active_custom_group_id: Optional[str] = None
        # Live engine: renders base + group effects for the preview and
        # decides how to drive the hardware (native / per-key / streaming).
        self.engine = LightingEngine(self)
        self._init_ui()
        self.engine.frame_rendered.connect(self.preview.set_frame)
        self.engine.status_changed.connect(self.lbl_hw_status.setText)

    def _init_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)

        # Scroll area enclosing all panels
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        container = QWidget()
        main_layout = QVBoxLayout(container)
        main_layout.setContentsMargins(10, 8, 10, 8)
        main_layout.setSpacing(12)

        # ======================================================================
        # 0. VISTA PREVIA EN VIVO (compositor: efecto base + grupos con prioridad)
        # ======================================================================
        frame_prev = QFrame()
        frame_prev.setObjectName("frame_prev")
        frame_prev.setStyleSheet("""
            QFrame#frame_prev {
                background-color: #0d1117;
                border: 2px solid #3fb950;
                border-radius: 10px;
                padding: 10px;
            }
        """)
        layout_prev = QVBoxLayout(frame_prev)
        layout_prev.setSpacing(8)

        row_prev_title = QHBoxLayout()
        lbl_prev = QLabel("👁️ VISTA PREVIA EN VIVO — efecto base + grupos (los grupos tienen prioridad)")
        lbl_prev.setStyleSheet("font-weight: bold; color: #3fb950; font-size: 13px;")
        row_prev_title.addWidget(lbl_prev)
        row_prev_title.addStretch()
        lbl_layout = QLabel("Distribución:")
        lbl_layout.setStyleSheet("color: #8b949e; font-size: 11px;")
        row_prev_title.addWidget(lbl_layout)
        self.combo_layout = QComboBox()
        self.combo_layout.setToolTip(
            "Módulo de layout del teclado (teclas, geometría y mapa de LEDs).\n"
            "Puedes agregar los tuyos en ~/.config/omnirgb/layouts/*.json"
        )
        for lay in list_layouts():
            self.combo_layout.addItem(f"⌨️ {lay.name}", lay.id)
        self.combo_layout.setStyleSheet(
            "QComboBox { background-color: #161b22; color: #c9d1d9; border: 1px solid #30363d;"
            " border-radius: 6px; padding: 4px 8px; font-size: 11px; }"
        )
        self.combo_layout.currentIndexChanged.connect(self._on_layout_changed)
        row_prev_title.addWidget(self.combo_layout)
        self.btn_calibrate = QPushButton("🔦 Calibrar LEDs")
        self.btn_calibrate.setToolTip(
            "Enciende un LED a la vez y haz clic en la tecla que se iluminó.\n"
            "Se guarda aparte para este teclado y este layout."
        )
        self.btn_calibrate.setStyleSheet(
            "QPushButton { background-color: #21262d; color: #e3b341; border: 1px solid #30363d;"
            " border-radius: 6px; padding: 4px 10px; font-size: 11px; }"
            "QPushButton:hover { background-color: #30363d; }"
        )
        self.btn_calibrate.clicked.connect(self._on_calibrate)
        row_prev_title.addWidget(self.btn_calibrate)
        layout_prev.addLayout(row_prev_title)

        self.preview = KeyboardPreview()
        self.preview.setMinimumHeight(180)
        self.preview.key_clicked.connect(self._on_preview_key_clicked)
        layout_prev.addWidget(self.preview)

        lbl_prev_hint = QLabel(
            "Clic en una tecla = añadirla/quitarla del grupo activo (si no hay grupo se crea uno). "
            "Borde blanco: grupo activo · Borde punteado: otro grupo."
        )
        lbl_prev_hint.setWordWrap(True)
        lbl_prev_hint.setStyleSheet("color: #8b949e; font-size: 10px;")
        layout_prev.addWidget(lbl_prev_hint)

        row_status = QHBoxLayout()
        self.lbl_hw_status = QLabel("")
        self.lbl_hw_status.setWordWrap(True)
        self.lbl_hw_status.setStyleSheet("color: #c9d1d9; font-size: 11px;")
        row_status.addWidget(self.lbl_hw_status, stretch=1)
        self.chk_stream = QCheckBox("🎞️ Animar en vivo en el teclado (experimental)")
        self.chk_stream.setToolTip(
            "Envía los efectos animados de los grupos cuadro a cuadro al teclado.\n"
            "Desactivado: el teclado recibe una instantánea estática de los colores.\n"
            "Experimental: algunos firmwares guardan el modo personalizado en su memoria\n"
            "flash en cada envío; úsalo con moderación hasta confirmar que tu modelo no lo hace."
        )
        self.chk_stream.setStyleSheet("color: #d2a8ff; font-size: 11px;")
        self.chk_stream.toggled.connect(self._on_stream_toggled)
        row_status.addWidget(self.chk_stream)
        layout_prev.addLayout(row_status)
        main_layout.addWidget(frame_prev)

        # ======================================================================
        # 1. PANEL PRINCIPAL: EFECTOS DE HARDWARE, VELOCIDAD Y MODO DE COLOR
        # ======================================================================
        frame_main = QFrame()
        frame_main.setStyleSheet("""
            QFrame#frame_main {
                background-color: #0d1117;
                border: 2px solid #1f6feb;
                border-radius: 10px;
                padding: 14px;
            }
        """)
        frame_main.setObjectName("frame_main")
        layout_main = QVBoxLayout(frame_main)
        layout_main.setSpacing(12)

        # Header Title
        row_title = QHBoxLayout()
        lbl_title = QLabel("⚡ EFECTOS DE HARDWARE Y COLORES")
        lbl_title.setStyleSheet("font-weight: bold; color: #58a6ff; font-size: 14px;")
        row_title.addWidget(lbl_title)
        row_title.addStretch()

        btn_apply_main = QPushButton("⚡ Aplicar Efecto a Hardware")
        btn_apply_main.setStyleSheet("""
            QPushButton {
                background-color: #238636;
                color: #ffffff;
                border: none;
                border-radius: 6px;
                padding: 6px 16px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover { background-color: #2ea043; }
        """)
        btn_apply_main.clicked.connect(lambda: self._on_apply_group("base_group"))
        row_title.addWidget(btn_apply_main)
        layout_main.addLayout(row_title)

        # Effect selector row
        row_fx = QHBoxLayout()
        row_fx.setSpacing(10)

        lbl_eff = QLabel("Efecto de Iluminación:")
        lbl_eff.setStyleSheet("color: #c9d1d9; font-weight: bold; font-size: 12px;")
        row_fx.addWidget(lbl_eff)

        self.combo_effect = QComboBox()
        self.combo_effect.setMinimumWidth(260)
        self.combo_effect.setStyleSheet("""
            QComboBox {
                background-color: #161b22;
                color: #ffffff;
                border: 1px solid #30363d;
                border-radius: 6px;
                padding: 6px 12px;
                font-size: 12px;
                font-weight: 600;
            }
            QComboBox QAbstractItemView {
                background-color: #161b22;
                color: #ffffff;
                selection-background-color: #1f6feb;
            }
        """)
        for name, mode in AVAILABLE_EFFECTS:
            self.combo_effect.addItem(name, mode)
        self.combo_effect.currentIndexChanged.connect(self._on_effect_changed)
        row_fx.addWidget(self.combo_effect)

        row_fx.addStretch()
        layout_main.addLayout(row_fx)

        # Color Mode row (Single Color | Full Spectrum RGB | Dual Palette)
        row_col_mode = QHBoxLayout()
        row_col_mode.setSpacing(12)

        lbl_cm = QLabel("Modo de Color:")
        lbl_cm.setStyleSheet("color: #c9d1d9; font-weight: bold; font-size: 12px;")
        row_col_mode.addWidget(lbl_cm)

        self.combo_color_mode = QComboBox()
        self.combo_color_mode.setMinimumWidth(240)
        self.combo_color_mode.setStyleSheet("""
            QComboBox {
                background-color: #161b22;
                color: #c9d1d9;
                border: 1px solid #30363d;
                border-radius: 6px;
                padding: 5px 10px;
                font-size: 11px;
                font-weight: 500;
            }
            QComboBox QAbstractItemView {
                background-color: #161b22;
                color: #c9d1d9;
                selection-background-color: #30363d;
            }
        """)
        for cm_name, cm in COLOR_MODE_ITEMS:
            self.combo_color_mode.addItem(cm_name, cm)
        self.combo_color_mode.currentIndexChanged.connect(self._on_color_mode_changed)
        row_col_mode.addWidget(self.combo_color_mode)

        # Swatches & Pickers
        self.swatch_primary = QLabel()
        self.swatch_primary.setFixedSize(30, 26)
        self.swatch_primary.setStyleSheet(
            "background-color: #00FF41; border-radius: 5px; border: 1px solid #ffffff;"
        )
        row_col_mode.addWidget(self.swatch_primary)

        self.btn_pick_primary = QPushButton("Elegir Color")
        self.btn_pick_primary.setStyleSheet("""
            QPushButton {
                background-color: #21262d; color: #c9d1d9; border: 1px solid #30363d;
                border-radius: 6px; padding: 5px 10px; font-size: 11px; font-weight: 500;
            }
            QPushButton:hover { background-color: #30363d; color: #ffffff; }
        """)
        self.btn_pick_primary.clicked.connect(self._on_pick_primary_color)
        row_col_mode.addWidget(self.btn_pick_primary)

        # Secondary color (for dual palette)
        self.lbl_sec_color = QLabel("Color 2:")
        self.lbl_sec_color.setStyleSheet("color: #8b949e; font-size: 11px;")
        row_col_mode.addWidget(self.lbl_sec_color)

        self.swatch_secondary = QLabel()
        self.swatch_secondary.setFixedSize(30, 26)
        self.swatch_secondary.setStyleSheet(
            "background-color: #003B00; border-radius: 5px; border: 1px solid #ffffff;"
        )
        row_col_mode.addWidget(self.swatch_secondary)

        self.btn_pick_secondary = QPushButton("Elegir Secundario")
        self.btn_pick_secondary.setStyleSheet("""
            QPushButton {
                background-color: #21262d; color: #c9d1d9; border: 1px solid #30363d;
                border-radius: 6px; padding: 5px 10px; font-size: 11px; font-weight: 500;
            }
            QPushButton:hover { background-color: #30363d; color: #ffffff; }
        """)
        self.btn_pick_secondary.clicked.connect(self._on_pick_secondary_color)
        row_col_mode.addWidget(self.btn_pick_secondary)

        row_col_mode.addStretch()
        layout_main.addLayout(row_col_mode)

        # Harmonious Presets Chips Bar
        box_presets = QVBoxLayout()
        box_presets.setSpacing(6)

        lbl_presets_title = QLabel("🎨 Paletas de Color Armónicas y Populares (1 Clic):")
        lbl_presets_title.setStyleSheet("color: #8b949e; font-size: 11px; font-weight: bold;")
        box_presets.addWidget(lbl_presets_title)

        grid_presets = QGridLayout()
        grid_presets.setSpacing(6)

        for idx, preset in enumerate(POPULAR_COLOR_PRESETS):
            btn_p = QPushButton(f"● {preset.name}")
            p_hex = preset.primary.to_hex()
            s_hex = preset.secondary.to_hex()
            btn_p.setToolTip(f"{preset.description}\nPrimario: {p_hex} | Secundario: {s_hex}")
            btn_p.setStyleSheet(f"""
                QPushButton {{
                    background-color: #161b22;
                    color: {p_hex};
                    border: 1px solid #30363d;
                    border-left: 4px solid {p_hex};
                    border-radius: 5px;
                    padding: 5px 8px;
                    font-size: 11px;
                    font-weight: 600;
                    text-align: left;
                }}
                QPushButton:hover {{
                    background-color: #21262d;
                    border-color: {p_hex};
                }}
            """)
            btn_p.clicked.connect(lambda _, p=preset: self._on_apply_preset(p))
            row = idx // 3
            col = idx % 3
            grid_presets.addWidget(btn_p, row, col)

        box_presets.addLayout(grid_presets)
        layout_main.addLayout(box_presets)

        # Sliders: Speed of Color Change + LED Brightness
        row_sliders = QHBoxLayout()
        row_sliders.setSpacing(14)

        # Speed
        vbox_speed = QVBoxLayout()
        vbox_speed.setSpacing(4)
        row_sp_label = QHBoxLayout()
        lbl_sp_title = QLabel("⚡ Velocidad de Cambio de Color / Animación:")
        lbl_sp_title.setStyleSheet("color: #c9d1d9; font-size: 11px; font-weight: bold;")
        row_sp_label.addWidget(lbl_sp_title)
        self.lbl_speed_val = QLabel("50% (Normal)")
        self.lbl_speed_val.setStyleSheet("color: #58a6ff; font-size: 11px; font-weight: bold;")
        row_sp_label.addWidget(self.lbl_speed_val)
        row_sp_label.addStretch()

        btn_turbo = QPushButton("⚡ Turbo 100%")
        btn_turbo.setToolTip("Pone la velocidad al máximo (Hardware Clock 25 / Matrix ultra rápida)")
        btn_turbo.setStyleSheet("""
            QPushButton {
                background-color: #1f6feb; color: #ffffff; border: none;
                border-radius: 4px; padding: 2px 8px; font-size: 10px; font-weight: bold;
            }
            QPushButton:hover { background-color: #388bfd; }
        """)
        btn_turbo.clicked.connect(self._on_turbo_speed_clicked)
        row_sp_label.addWidget(btn_turbo)

        vbox_speed.addLayout(row_sp_label)

        self.slider_speed = QSlider(Qt.Horizontal)
        self.slider_speed.setRange(0, 100)
        self.slider_speed.setValue(50)
        self.slider_speed.valueChanged.connect(self._on_speed_changed)
        self.slider_speed.sliderReleased.connect(self._on_speed_slider_released)
        vbox_speed.addWidget(self.slider_speed)
        row_sliders.addLayout(vbox_speed)

        # Brightness
        vbox_bright = QVBoxLayout()
        vbox_bright.setSpacing(4)
        row_br_label = QHBoxLayout()
        lbl_br_title = QLabel("☀️ Brillo de Iluminación:")
        lbl_br_title.setStyleSheet("color: #c9d1d9; font-size: 11px; font-weight: bold;")
        row_br_label.addWidget(lbl_br_title)
        self.lbl_bright_val = QLabel("100% (Máximo)")
        self.lbl_bright_val.setStyleSheet("color: #3fb950; font-size: 11px; font-weight: bold;")
        row_br_label.addWidget(self.lbl_bright_val)
        row_br_label.addStretch()
        vbox_bright.addLayout(row_br_label)

        self.slider_bright = QSlider(Qt.Horizontal)
        self.slider_bright.setRange(0, 100)
        self.slider_bright.setValue(100)
        self.slider_bright.valueChanged.connect(self._on_bright_changed)
        self.slider_bright.sliderReleased.connect(self._on_bright_slider_released)
        vbox_bright.addWidget(self.slider_bright)
        row_sliders.addLayout(vbox_bright)

        layout_main.addLayout(row_sliders)
        main_layout.addWidget(frame_main)

        # ======================================================================
        # 2. PANEL DE PRESETS ORIGINALES OEM K585 (REDRAGON OFICIAL)
        # ======================================================================
        self.frame_oem = QFrame()
        self.frame_oem.setStyleSheet("""
            QFrame#frame_oem {
                background-color: #0d1117;
                border: 2px solid #8957e5;
                border-radius: 10px;
                padding: 12px;
            }
        """)
        self.frame_oem.setObjectName("frame_oem")
        layout_oem = QVBoxLayout(self.frame_oem)
        layout_oem.setSpacing(8)

        row_oem_title = QHBoxLayout()
        lbl_oem_title = QLabel("🎮 PRESETS DE JUEGO OEM K585 (SOFTWARE ORIGINAL)")
        lbl_oem_title.setStyleSheet("font-weight: bold; color: #bc8cff; font-size: 13px;")
        row_oem_title.addWidget(lbl_oem_title)
        row_oem_title.addStretch()
        layout_oem.addLayout(row_oem_title)

        lbl_oem_desc = QLabel(
            "Configuraciones de fábrica extraídas directamente del instalador del Redragon K585 DITI:"
        )
        lbl_oem_desc.setStyleSheet("color: #8b949e; font-size: 11px;")
        layout_oem.addWidget(lbl_oem_desc)

        row_oem_btns = QHBoxLayout()
        row_oem_btns.setSpacing(8)

        oem_presets_def = [
            ("fps", "🎯 Modo FPS", "#ff7b72", "WASD y Números 1-5"),
            ("mmo", "⚔️ Modo MMO", "#7ee787", "Teclas 1-6 y Habilidades"),
            ("moba", "🛡️ Modo MOBA", "#d29922", "QWER y Hechizos DF"),
            ("rts", "🏰 Modo RTS", "#79c0ff", "Grupos y Macro-teclas"),
            ("matrix", "🌧️ Lluvia Matrix", "#00FF65", "Efecto Digital K585"),
        ]

        for pkey, plabel, pcolor, ptooltip in oem_presets_def:
            btn_oem = QPushButton(plabel)
            btn_oem.setToolTip(ptooltip)
            btn_oem.setStyleSheet(f"""
                QPushButton {{
                    background-color: #161b22;
                    color: {pcolor};
                    border: 1px solid #30363d;
                    border-bottom: 2px solid {pcolor};
                    border-radius: 6px;
                    padding: 6px 10px;
                    font-size: 11px;
                    font-weight: bold;
                }}
                QPushButton:hover {{
                    background-color: #21262d;
                    border-color: {pcolor};
                }}
            """)
            btn_oem.clicked.connect(lambda _, k=pkey: self._on_apply_oem_preset(k))
            row_oem_btns.addWidget(btn_oem)

        layout_oem.addLayout(row_oem_btns)
        main_layout.addWidget(self.frame_oem)

        # ======================================================================
        # 3. SECCIÓN DE GRUPOS PERSONALIZADOS (COLAPSABLE / OPCIONAL)
        # ======================================================================
        self.frame_custom = QFrame()
        self.frame_custom.setStyleSheet("""
            QFrame#frame_custom {
                background-color: #0d1117;
                border: 1px solid #30363d;
                border-radius: 10px;
                padding: 10px 12px;
            }
        """)
        self.frame_custom.setObjectName("frame_custom")
        layout_custom = QVBoxLayout(self.frame_custom)
        layout_custom.setSpacing(10)

        # Collapsible header
        row_title_custom = QHBoxLayout()
        lbl_custom_title = QLabel("⚙️ Grupos de Teclas con Prioridad (Avanzado / Opcional)")
        lbl_custom_title.setStyleSheet("font-weight: bold; color: #8b949e; font-size: 12px;")
        row_title_custom.addWidget(lbl_custom_title)
        row_title_custom.addStretch()

        self.btn_toggle_groups = QPushButton("▲ Ocultar Grupos")
        self.btn_toggle_groups.setStyleSheet("""
            QPushButton {
                background-color: #21262d; color: #c9d1d9; border: 1px solid #30363d;
                border-radius: 4px; padding: 4px 8px; font-size: 10px;
            }
            QPushButton:hover { background-color: #30363d; color: #ffffff; }
        """)
        self.btn_toggle_groups.clicked.connect(self._on_toggle_groups_visibility)
        row_title_custom.addWidget(self.btn_toggle_groups)

        self.btn_new_group = QPushButton("➕ Nuevo Grupo")
        self.btn_new_group.setStyleSheet("""
            QPushButton {
                background-color: #238636; color: #ffffff; border: none;
                border-radius: 4px; padding: 4px 10px; font-weight: bold; font-size: 10px;
            }
            QPushButton:hover { background-color: #2ea043; }
        """)
        self.btn_new_group.clicked.connect(self._on_add_new_group)
        row_title_custom.addWidget(self.btn_new_group)
        layout_custom.addLayout(row_title_custom)

        # Container for collapsible group content
        self.groups_content_widget = QWidget()
        layout_groups_content = QVBoxLayout(self.groups_content_widget)
        layout_groups_content.setContentsMargins(0, 4, 0, 0)
        layout_groups_content.setSpacing(8)

        # Active Custom Group Selector Bar
        row_sel_grp = QHBoxLayout()
        row_sel_grp.setSpacing(8)

        lbl_sel_grp = QLabel("Grupo Activo:")
        lbl_sel_grp.setStyleSheet("color: #8b949e; font-size: 11px;")
        row_sel_grp.addWidget(lbl_sel_grp)

        self.combo_custom_groups = QComboBox()
        self.combo_custom_groups.setMinimumWidth(180)
        self.combo_custom_groups.setStyleSheet("""
            QComboBox {
                background-color: #161b22; color: #c9d1d9; border: 1px solid #30363d;
                border-radius: 6px; padding: 4px 8px; font-size: 11px;
            }
        """)
        self.combo_custom_groups.currentIndexChanged.connect(self._on_custom_group_selected)
        row_sel_grp.addWidget(self.combo_custom_groups)

        self.btn_rename_grp = QPushButton("✏️")
        self.btn_rename_grp.setToolTip("Renombrar grupo")
        self.btn_rename_grp.setFixedSize(28, 26)
        self.btn_rename_grp.setStyleSheet("background-color: #21262d; border: 1px solid #30363d; border-radius: 4px; color: #c9d1d9;")
        self.btn_rename_grp.clicked.connect(self._on_rename_current_group)
        row_sel_grp.addWidget(self.btn_rename_grp)

        self.btn_del_grp = QPushButton("🗑️")
        self.btn_del_grp.setToolTip("Eliminar grupo")
        self.btn_del_grp.setFixedSize(28, 26)
        self.btn_del_grp.setStyleSheet("background-color: #21262d; border: 1px solid #30363d; border-radius: 4px; color: #f85149;")
        self.btn_del_grp.clicked.connect(self._on_delete_current_group)
        row_sel_grp.addWidget(self.btn_del_grp)

        row_sel_grp.addStretch()

        self.btn_apply_current_grp = QPushButton("⚡ Aplicar Teclado + Grupos")
        self.btn_apply_current_grp.setToolTip(
            "Envía al teclado el cuadro completo: el efecto base en las teclas libres\n"
            "y el efecto propio de cada grupo en sus teclas (los grupos tienen prioridad)."
        )
        self.btn_apply_current_grp.setStyleSheet("""
            QPushButton {
                background-color: #238636; color: #ffffff; border: none;
                border-radius: 5px; padding: 4px 10px; font-size: 11px; font-weight: bold;
            }
            QPushButton:hover { background-color: #2ea043; }
        """)
        self.btn_apply_current_grp.clicked.connect(self._on_apply_active_custom_group)
        row_sel_grp.addWidget(self.btn_apply_current_grp)
        layout_groups_content.addLayout(row_sel_grp)

        # Custom Group Effect and Color Row
        row_cust_ctrl = QHBoxLayout()
        row_cust_ctrl.setSpacing(10)

        lbl_eff_c = QLabel("Efecto Grupo:")
        lbl_eff_c.setStyleSheet("color: #8b949e; font-size: 11px;")
        row_cust_ctrl.addWidget(lbl_eff_c)

        self.combo_effect_custom = QComboBox()
        self.combo_effect_custom.setMinimumWidth(180)
        self.combo_effect_custom.setStyleSheet("""
            QComboBox {
                background-color: #161b22; color: #c9d1d9; border: 1px solid #30363d;
                border-radius: 6px; padding: 4px 8px; font-size: 11px;
            }
        """)
        for name, mode in AVAILABLE_EFFECTS:
            self.combo_effect_custom.addItem(name, mode)
        self.combo_effect_custom.currentIndexChanged.connect(self._on_custom_effect_changed)
        row_cust_ctrl.addWidget(self.combo_effect_custom)

        lbl_col_c = QLabel("Color Grupo:")
        lbl_col_c.setStyleSheet("color: #8b949e; font-size: 11px;")
        row_cust_ctrl.addWidget(lbl_col_c)

        self.swatch_custom = QLabel()
        self.swatch_custom.setFixedSize(26, 22)
        self.swatch_custom.setStyleSheet("background-color: #3fb950; border-radius: 4px; border: 1px solid #ffffff;")
        row_cust_ctrl.addWidget(self.swatch_custom)

        self.btn_color_custom = QPushButton("Elegir")
        self.btn_color_custom.setStyleSheet("""
            QPushButton {
                background-color: #21262d; color: #c9d1d9; border: 1px solid #30363d;
                border-radius: 4px; padding: 4px 8px; font-size: 11px;
            }
            QPushButton:hover { background-color: #30363d; color: #ffffff; }
        """)
        self.btn_color_custom.clicked.connect(self._on_pick_custom_color)
        row_cust_ctrl.addWidget(self.btn_color_custom)
        row_cust_ctrl.addStretch()
        layout_groups_content.addLayout(row_cust_ctrl)

        # Group color mode + secondary color
        row_cust_ctrl2 = QHBoxLayout()
        row_cust_ctrl2.setSpacing(10)
        lbl_cm_c = QLabel("Modo Color Grupo:")
        lbl_cm_c.setStyleSheet("color: #8b949e; font-size: 11px;")
        row_cust_ctrl2.addWidget(lbl_cm_c)
        self.combo_color_mode_custom = QComboBox()
        self.combo_color_mode_custom.setMinimumWidth(200)
        self.combo_color_mode_custom.setStyleSheet("""
            QComboBox {
                background-color: #161b22; color: #c9d1d9; border: 1px solid #30363d;
                border-radius: 6px; padding: 4px 8px; font-size: 11px;
            }
        """)
        for cm_name, cm in COLOR_MODE_ITEMS:
            self.combo_color_mode_custom.addItem(cm_name, cm)
        self.combo_color_mode_custom.currentIndexChanged.connect(self._on_custom_color_mode_changed)
        row_cust_ctrl2.addWidget(self.combo_color_mode_custom)

        self.lbl_sec_custom = QLabel("Color 2:")
        self.lbl_sec_custom.setStyleSheet("color: #8b949e; font-size: 11px;")
        row_cust_ctrl2.addWidget(self.lbl_sec_custom)
        self.swatch_sec_custom = QLabel()
        self.swatch_sec_custom.setFixedSize(26, 22)
        row_cust_ctrl2.addWidget(self.swatch_sec_custom)
        self.btn_sec_custom = QPushButton("Elegir")
        self.btn_sec_custom.setStyleSheet("""
            QPushButton {
                background-color: #21262d; color: #c9d1d9; border: 1px solid #30363d;
                border-radius: 4px; padding: 4px 8px; font-size: 11px;
            }
            QPushButton:hover { background-color: #30363d; color: #ffffff; }
        """)
        self.btn_sec_custom.clicked.connect(self._on_pick_custom_secondary)
        row_cust_ctrl2.addWidget(self.btn_sec_custom)
        row_cust_ctrl2.addStretch()
        layout_groups_content.addLayout(row_cust_ctrl2)

        # Group speed + brightness (independent from the base effect)
        row_cust_sliders = QHBoxLayout()
        row_cust_sliders.setSpacing(10)
        self.lbl_speed_custom = QLabel("Velocidad Grupo: 50%")
        self.lbl_speed_custom.setStyleSheet("color: #8b949e; font-size: 11px;")
        self.lbl_speed_custom.setMinimumWidth(130)
        row_cust_sliders.addWidget(self.lbl_speed_custom)
        self.slider_speed_custom = QSlider(Qt.Horizontal)
        self.slider_speed_custom.setRange(0, 100)
        self.slider_speed_custom.valueChanged.connect(self._on_custom_speed_changed)
        row_cust_sliders.addWidget(self.slider_speed_custom, stretch=1)
        self.lbl_bright_custom = QLabel("Brillo Grupo: 100%")
        self.lbl_bright_custom.setStyleSheet("color: #8b949e; font-size: 11px;")
        self.lbl_bright_custom.setMinimumWidth(120)
        row_cust_sliders.addWidget(self.lbl_bright_custom)
        self.slider_bright_custom = QSlider(Qt.Horizontal)
        self.slider_bright_custom.setRange(0, 100)
        self.slider_bright_custom.valueChanged.connect(self._on_custom_bright_changed)
        row_cust_sliders.addWidget(self.slider_bright_custom, stretch=1)
        layout_groups_content.addLayout(row_cust_sliders)

        # Keystroke input
        row_input = QHBoxLayout()
        row_input.setSpacing(6)
        self.key_input = KeyRecorderInput()
        self.key_input.key_recorded.connect(self._on_single_key_recorded)
        self.key_input.keys_batch_recorded.connect(self._on_batch_keys_recorded)
        self.key_input.backspace_pressed.connect(self._on_backspace_last_key)
        row_input.addWidget(self.key_input, stretch=1)

        btn_submit = QPushButton("Añadir")
        btn_submit.setStyleSheet("""
            QPushButton {
                background-color: #21262d; color: #58a6ff; border: 1px solid #30363d;
                border-radius: 6px; padding: 7px 12px; font-weight: bold; font-size: 11px;
            }
            QPushButton:hover { background-color: #30363d; color: #ffffff; }
        """)
        btn_submit.clicked.connect(self._on_submit_input_text)
        row_input.addWidget(btn_submit)
        layout_groups_content.addLayout(row_input)

        # Key tags container
        self.scroll_tags = QScrollArea()
        self.scroll_tags.setFixedHeight(48)
        self.scroll_tags.setWidgetResizable(True)
        self.scroll_tags.setStyleSheet("background-color: #0b0e14; border: 1px solid #30363d; border-radius: 6px;")

        self.tags_container = QWidget()
        self.layout_tags = QHBoxLayout(self.tags_container)
        self.layout_tags.setContentsMargins(4, 4, 4, 4)
        self.layout_tags.setSpacing(4)
        self.layout_tags.addStretch()
        self.scroll_tags.setWidget(self.tags_container)
        layout_groups_content.addWidget(self.scroll_tags)

        layout_custom.addWidget(self.groups_content_widget)
        # Groups are the main feature of this panel: show them by default
        self.groups_content_widget.setVisible(True)
        main_layout.addWidget(self.frame_custom)

        main_layout.addStretch()
        scroll.setWidget(container)
        root_layout.addWidget(scroll)

    def _on_toggle_groups_visibility(self):
        is_visible = self.groups_content_widget.isVisible()
        self.groups_content_widget.setVisible(not is_visible)
        self.btn_toggle_groups.setText("▲ Ocultar Grupos" if not is_visible else "▼ Mostrar Grupos")

    def set_device(self, keyboard: KeyboardDevice):
        """Bind keyboard device to panel."""
        self.keyboard_dev = keyboard

        # Check if active keyboard is Redragon K585 DITI
        is_k585 = (
            "evision" in keyboard.device_id.lower()
            or "k585" in keyboard.name.lower()
            or keyboard.vendor_id == 0x320F
        )
        self.frame_oem.setVisible(is_k585)

        self.combo_layout.blockSignals(True)
        idx = self.combo_layout.findData(keyboard.layout_id)
        self.combo_layout.setCurrentIndex(max(0, idx))
        self.combo_layout.blockSignals(False)
        self.preview.set_layout(keyboard.layout().rows)
        self.btn_calibrate.setEnabled(keyboard.supports_per_key and keyboard.led_probe_safe)
        self.btn_calibrate.setToolTip(
            self.btn_calibrate.toolTip() if keyboard.led_probe_safe else keyboard.per_key_note
        )

        self.chk_stream.blockSignals(True)
        self.chk_stream.setChecked(keyboard.stream_enabled)
        # Only offered where it is a real choice: RAM boards always stream, flash-only never
        self.chk_stream.setVisible(
            keyboard.supports_per_key and keyboard.max_stream_fps > 0 and not keyboard.always_streams()
        )
        self.chk_stream.blockSignals(False)

        self.engine.set_device(keyboard)
        self.update_ui_from_device()

    def update_ui_from_device(self):
        """Update all inputs, sliders, and groups from current device."""
        if not self.keyboard_dev:
            return

        base = self.keyboard_dev.get_base_group()

        # Update Effect combo
        self.combo_effect.blockSignals(True)
        for i in range(self.combo_effect.count()):
            if self.combo_effect.itemData(i) == base.effect:
                self.combo_effect.setCurrentIndex(i)
                break
        self.combo_effect.blockSignals(False)

        # Update Color Mode combo
        self.combo_color_mode.blockSignals(True)
        for i in range(self.combo_color_mode.count()):
            if self.combo_color_mode.itemData(i) == self.keyboard_dev.color_mode:
                self.combo_color_mode.setCurrentIndex(i)
                break
        self.combo_color_mode.blockSignals(False)

        # Update Color Swatches
        self.swatch_primary.setStyleSheet(
            f"background-color: {base.color.to_hex()}; border-radius: 5px; border: 1px solid #ffffff;"
        )
        self.swatch_secondary.setStyleSheet(
            f"background-color: {self.keyboard_dev.secondary_color.to_hex()}; border-radius: 5px; border: 1px solid #ffffff;"
        )

        is_palette = (self.keyboard_dev.color_mode == ColorMode.DUAL_PALETTE)
        self.lbl_sec_color.setVisible(is_palette)
        self.swatch_secondary.setVisible(is_palette)
        self.btn_pick_secondary.setVisible(is_palette)

        # Sliders
        self.slider_bright.blockSignals(True)
        self.slider_bright.setValue(base.brightness)
        self.slider_bright.blockSignals(False)
        self._update_bright_label(base.brightness)

        self.slider_speed.blockSignals(True)
        self.slider_speed.setValue(base.speed)
        self.slider_speed.blockSignals(False)
        self._update_speed_label(base.speed)

        # Custom Groups selector
        self.combo_custom_groups.blockSignals(True)
        self.combo_custom_groups.clear()

        custom_groups = [g for g in self.keyboard_dev.groups.values() if not g.is_base]
        for grp in custom_groups:
            self.combo_custom_groups.addItem(f"{grp.name} ({len(grp.keys)} teclas)", grp.id)

        self.combo_custom_groups.blockSignals(False)

        if custom_groups:
            target_idx = 0
            if self.active_custom_group_id:
                for idx, g in enumerate(custom_groups):
                    if g.id == self.active_custom_group_id:
                        target_idx = idx
                        break
            self.combo_custom_groups.blockSignals(True)
            self.combo_custom_groups.setCurrentIndex(target_idx)
            self.combo_custom_groups.blockSignals(False)
            self.active_custom_group_id = custom_groups[target_idx].id
        else:
            self.active_custom_group_id = None

        self._refresh_active_custom_group_controls()
        self._refresh_preview_membership()

    def _update_bright_label(self, val: int):
        desc = "Apagado" if val == 0 else ("Tenue" if val < 30 else ("Medio" if val < 70 else "Máximo"))
        self.lbl_bright_val.setText(f"{val}% ({desc})")

    def _update_speed_label(self, val: int):
        if val >= 90:
            desc = "⚡ Turbo Máximo"
        elif val >= 70:
            desc = "Ultra Rápido"
        elif val >= 40:
            desc = "Normal"
        else:
            desc = "Lento"
        self.lbl_speed_val.setText(f"{val}% ({desc})")

    # --- Effects & Color Handlers ---
    def _on_effect_changed(self, index: int):
        if not self.keyboard_dev:
            return
        # The base group is the single source of truth (lighting_mode proxies it).
        # Sound Reactive is handled by the LightingEngine (audio capture + render).
        self.keyboard_dev.lighting_mode = self.combo_effect.itemData(index)
        self._changed()

    def _on_color_mode_changed(self, index: int):
        if not self.keyboard_dev:
            return
        mode = self.combo_color_mode.itemData(index)
        self.keyboard_dev.color_mode = mode
        is_palette = (mode == ColorMode.DUAL_PALETTE)
        self.lbl_sec_color.setVisible(is_palette)
        self.swatch_secondary.setVisible(is_palette)
        self.btn_pick_secondary.setVisible(is_palette)
        self._changed()
        self.engine.push_hardware()

    def _on_pick_primary_color(self):
        if not self.keyboard_dev:
            return
        base = self.keyboard_dev.get_base_group()
        cur_q = QColor(base.color.r, base.color.g, base.color.b)
        new_q = QColorDialog.getColor(cur_q, self, "Color Primario de Iluminación")
        if new_q.isValid():
            new_c = RGBColor(new_q.red(), new_q.green(), new_q.blue())
            base.color = new_c
            self.keyboard_dev.primary_color = new_c
            self.swatch_primary.setStyleSheet(
                f"background-color: {new_c.to_hex()}; border-radius: 5px; border: 1px solid #ffffff;"
            )
            # If currently in rainbow/multicolor mode, automatically switch to SINGLE so the custom color is visible
            if self.keyboard_dev.color_mode in (ColorMode.MULTICOLOR_SIMULTANEOUS, ColorMode.COLOR_CYCLE, ColorMode.RANDOM_COLORS):
                self.keyboard_dev.color_mode = ColorMode.SINGLE
                self.combo_color_mode.blockSignals(True)
                for i in range(self.combo_color_mode.count()):
                    if self.combo_color_mode.itemData(i) == ColorMode.SINGLE:
                        self.combo_color_mode.setCurrentIndex(i)
                        break
                self.combo_color_mode.blockSignals(False)
            self._changed()
            self.engine.push_hardware()

    def _on_pick_secondary_color(self):
        if not self.keyboard_dev:
            return
        cur_q = QColor(self.keyboard_dev.secondary_color.r, self.keyboard_dev.secondary_color.g, self.keyboard_dev.secondary_color.b)
        new_q = QColorDialog.getColor(cur_q, self, "Color Secundario (Paleta Armónica)")
        if new_q.isValid():
            new_c = RGBColor(new_q.red(), new_q.green(), new_q.blue())
            self.keyboard_dev.secondary_color = new_c
            self.swatch_secondary.setStyleSheet(
                f"background-color: {new_c.to_hex()}; border-radius: 5px; border: 1px solid #ffffff;"
            )
            self._changed()
            self.engine.push_hardware()

    def _on_apply_preset(self, preset: ColorPreset):
        if not self.keyboard_dev:
            return
        base = self.keyboard_dev.get_base_group()
        base.color = preset.primary
        self.keyboard_dev.primary_color = preset.primary
        self.keyboard_dev.secondary_color = preset.secondary

        # If Matrix preset clicked, automatically switch effect to Matrix Rain and Max Turbo Speed
        if preset.id == "matrix":
            base.effect = LightingMode.DIGITAL_RAIN
            self.keyboard_dev.lighting_mode = LightingMode.DIGITAL_RAIN
            base.speed = 100
            self.keyboard_dev.speed = 100
            for i in range(self.combo_effect.count()):
                if self.combo_effect.itemData(i) == LightingMode.DIGITAL_RAIN:
                    self.combo_effect.setCurrentIndex(i)
                    break

        self.update_ui_from_device()
        self._changed()

        # Apply immediately to hardware for quick feedback
        self.engine.push_hardware()

    def _on_apply_oem_preset(self, preset_key: str):
        if not self.keyboard_dev:
            return
        if hasattr(self.keyboard_dev, "apply_oem_preset"):
            self.keyboard_dev.apply_oem_preset(preset_key)
            self.update_ui_from_device()
            self._changed()
            QMessageBox.information(
                self, "Preset OEM Aplicado",
                f"✅ Preset OEM '{preset_key.upper()}' aplicado correctamente al Redragon K585."
            )

    def _on_turbo_speed_clicked(self):
        if self.keyboard_dev:
            self.slider_speed.setValue(100)
            self._on_speed_changed(100)
            self.engine.push_hardware(immediate=True)

    def _on_speed_changed(self, val: int):
        if self.keyboard_dev:
            base = self.keyboard_dev.get_base_group()
            base.speed = val
            self.keyboard_dev.speed = val
            self._update_speed_label(val)
            self._changed()

    def _on_speed_slider_released(self):
        if self.keyboard_dev:
            self.engine.push_hardware(immediate=True)

    def _on_bright_changed(self, val: int):
        if self.keyboard_dev:
            base = self.keyboard_dev.get_base_group()
            base.brightness = val
            self.keyboard_dev.brightness = val
            self._update_bright_label(val)
            self._changed()

    def _on_bright_slider_released(self):
        if self.keyboard_dev:
            self.engine.push_hardware(immediate=True)

    # --- Custom Groups Logic ---
    def _refresh_active_custom_group_controls(self):
        has_group = bool(self.keyboard_dev and self.active_custom_group_id in self.keyboard_dev.groups)

        self.btn_rename_grp.setEnabled(has_group)
        self.btn_del_grp.setEnabled(has_group)
        self.btn_apply_current_grp.setEnabled(has_group)
        self.combo_effect_custom.setEnabled(has_group)
        self.btn_color_custom.setEnabled(has_group)
        self.key_input.setEnabled(has_group)
        for w in (self.combo_color_mode_custom, self.btn_sec_custom,
                  self.slider_speed_custom, self.slider_bright_custom):
            w.setEnabled(has_group)

        while self.layout_tags.count():
            item = self.layout_tags.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not has_group:
            self.swatch_custom.setStyleSheet("background-color: #30363d; border-radius: 4px; border: 1px solid #484f58;")
            for w in (self.lbl_sec_custom, self.swatch_sec_custom, self.btn_sec_custom):
                w.setVisible(False)
            lbl_none = QLabel("No hay grupos activos. Pulsa '➕ Nuevo Grupo'.")
            lbl_none.setStyleSheet("color: #8b949e; font-size: 11px; font-style: italic;")
            self.layout_tags.addWidget(lbl_none)
            self.layout_tags.addStretch()
            return

        grp = self.keyboard_dev.groups[self.active_custom_group_id]
        self.swatch_custom.setStyleSheet(f"background-color: {grp.color.to_hex()}; border-radius: 4px; border: 1px solid #ffffff;")

        self.combo_effect_custom.blockSignals(True)
        for i in range(self.combo_effect_custom.count()):
            if self.combo_effect_custom.itemData(i) == grp.effect:
                self.combo_effect_custom.setCurrentIndex(i)
                break
        self.combo_effect_custom.blockSignals(False)

        self.combo_color_mode_custom.blockSignals(True)
        for i in range(self.combo_color_mode_custom.count()):
            if self.combo_color_mode_custom.itemData(i) == grp.color_mode:
                self.combo_color_mode_custom.setCurrentIndex(i)
                break
        self.combo_color_mode_custom.blockSignals(False)
        is_pal = grp.color_mode == ColorMode.DUAL_PALETTE
        for w in (self.lbl_sec_custom, self.swatch_sec_custom, self.btn_sec_custom):
            w.setVisible(is_pal)
        self.swatch_sec_custom.setStyleSheet(
            f"background-color: {grp.secondary_color.to_hex()}; border-radius: 4px; border: 1px solid #ffffff;"
        )
        for slider, val in ((self.slider_speed_custom, grp.speed), (self.slider_bright_custom, grp.brightness)):
            slider.blockSignals(True)
            slider.setValue(val)
            slider.blockSignals(False)
        self.lbl_speed_custom.setText(f"Velocidad Grupo: {grp.speed}%")
        self.lbl_bright_custom.setText(f"Brillo Grupo: {grp.brightness}%")

        if not grp.keys:
            lbl_empty = QLabel("Sin teclas registradas. Teclea arriba para registrar.")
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
                    background-color: #121820; color: #ffffff; border: 1px solid {hex_c};
                    border-radius: 3px; padding: 2px 6px; font-size: 10px; font-weight: bold;
                }}
                QPushButton:hover {{ background-color: #da3633; border-color: #f85149; }}
            """)
            btn_t.clicked.connect(lambda _, kid=k: self._on_remove_key(kid))
            self.layout_tags.addWidget(btn_t)

        self.layout_tags.addStretch()

    def _on_add_new_group(self):
        if not self.keyboard_dev:
            return
        custom_count = len([g for g in self.keyboard_dev.groups.values() if not g.is_base])
        name, ok = QInputDialog.getText(self, "Nuevo Grupo de Teclas", "Nombre del grupo:", text=f"Grupo {custom_count + 1}")
        if not ok or not name.strip():
            return
        chosen = GROUP_PALETTE[custom_count % len(GROUP_PALETTE)]
        group = self.keyboard_dev.create_group(name=name.strip(), color=chosen, effect=LightingMode.STATIC)
        self.active_custom_group_id = group.id
        self.groups_content_widget.setVisible(True)
        self.btn_toggle_groups.setText("▲ Ocultar Grupos")
        self.update_ui_from_device()
        self.key_input.setFocus()
        self._changed()

    def _on_custom_group_selected(self, index: int):
        if not self.keyboard_dev or index < 0:
            return
        self.active_custom_group_id = self.combo_custom_groups.itemData(index)
        self._refresh_active_custom_group_controls()
        self._refresh_preview_membership()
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
            self._changed()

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
            self._changed()

    def _on_custom_effect_changed(self, index: int):
        if not self.keyboard_dev or not self.active_custom_group_id:
            return
        grp = self.keyboard_dev.groups.get(self.active_custom_group_id)
        if grp:
            grp.effect = self.combo_effect_custom.itemData(index)
            self._changed()
            self.engine.push_hardware()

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
            self._changed()
            if self.active_custom_group_id:
                self.engine.push_hardware()

    def _on_single_key_recorded(self, key_id: str):
        if not self.keyboard_dev:
            return
        if not self.active_custom_group_id or self.active_custom_group_id not in self.keyboard_dev.groups:
            grp = self.keyboard_dev.create_group("Grupo 2", RGBColor(0, 255, 100))
            self.active_custom_group_id = grp.id
            self.update_ui_from_device()
        self.keyboard_dev.add_key_to_group(self.active_custom_group_id, key_id)
        self.update_ui_from_device()
        self._changed()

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
        self._changed()

    def _on_submit_input_text(self):
        self.key_input._on_return_pressed()

    def _on_backspace_last_key(self):
        if not self.keyboard_dev or not self.active_custom_group_id:
            return
        grp = self.keyboard_dev.groups.get(self.active_custom_group_id)
        if grp and grp.keys:
            grp.keys.pop()
            self.update_ui_from_device()
            self._changed()

    def _on_remove_key(self, key_id: str):
        if not self.keyboard_dev or not self.active_custom_group_id:
            return
        self.keyboard_dev.remove_key_from_group(self.active_custom_group_id, key_id)
        self.update_ui_from_device()
        self._changed()

    def _on_apply_group(self, group_id: str):
        self.apply_requested.emit(group_id)

    def _on_apply_active_custom_group(self):
        if self.active_custom_group_id:
            self.apply_requested.emit(self.active_custom_group_id)

    # --- Central change handling / live preview ---
    def _changed(self, immediate: bool = False):
        """Single entry point after any lighting change: notify, refresh preview, push to hardware."""
        self.settings_changed.emit()
        self._refresh_preview_membership()
        if self.keyboard_dev:
            self.engine.push_hardware(immediate=immediate)

    def _refresh_preview_membership(self):
        self.preview.set_membership(self.keyboard_dev, self.active_custom_group_id)

    def _on_layout_changed(self, index: int):
        layout_id = self.combo_layout.itemData(index)
        if self.keyboard_dev:
            self.keyboard_dev.layout_id = layout_id
        self.preview.set_layout(get_layout(layout_id).rows)
        self._changed()

    def _on_calibrate(self):
        if not self.keyboard_dev:
            return
        from omnirgb.gui.widgets.calibration_dialog import LedCalibrationDialog
        LedCalibrationDialog(self.keyboard_dev, self.engine, self).exec()

    def _on_stream_toggled(self, checked: bool):
        if self.keyboard_dev:
            self.keyboard_dev.stream_enabled = bool(checked)
            self._changed(immediate=True)

    def _on_preview_key_clicked(self, key_id: str):
        if not self.keyboard_dev:
            return
        if not self.active_custom_group_id or self.active_custom_group_id not in self.keyboard_dev.groups:
            n = len(self.keyboard_dev.custom_groups())
            grp = self.keyboard_dev.create_group(f"Grupo {n + 1}", GROUP_PALETTE[n % len(GROUP_PALETTE)])
            self.active_custom_group_id = grp.id
            self.groups_content_widget.setVisible(True)
            self.btn_toggle_groups.setText("▲ Ocultar Grupos")
        self.keyboard_dev.toggle_key_in_group(self.active_custom_group_id, key_id)
        self.update_ui_from_device()
        self._changed()

    def _active_group(self) -> Optional[KeyGroup]:
        if not self.keyboard_dev or not self.active_custom_group_id:
            return None
        return self.keyboard_dev.groups.get(self.active_custom_group_id)

    def _on_custom_color_mode_changed(self, index: int):
        grp = self._active_group()
        if grp:
            grp.color_mode = self.combo_color_mode_custom.itemData(index)
            self._refresh_active_custom_group_controls()
            self._changed()

    def _on_pick_custom_secondary(self):
        grp = self._active_group()
        if not grp:
            return
        cur = QColor(grp.secondary_color.r, grp.secondary_color.g, grp.secondary_color.b)
        new_q = QColorDialog.getColor(cur, self, f"Color 2 para '{grp.name}'")
        if new_q.isValid():
            grp.secondary_color = RGBColor(new_q.red(), new_q.green(), new_q.blue())
            self._refresh_active_custom_group_controls()
            self._changed()

    def _on_custom_speed_changed(self, val: int):
        grp = self._active_group()
        if grp:
            grp.speed = val
            self.lbl_speed_custom.setText(f"Velocidad Grupo: {val}%")
            self._changed()

    def _on_custom_bright_changed(self, val: int):
        grp = self._active_group()
        if grp:
            grp.brightness = val
            self.lbl_bright_custom.setText(f"Brillo Grupo: {val}%")
            self._changed()
