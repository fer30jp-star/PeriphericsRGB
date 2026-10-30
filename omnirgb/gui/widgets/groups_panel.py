"""
OmniRGB - Groups Management Panel Widget
Provides intuitive controls for creating and managing custom key groups,
picking group colors, enforcing priority over general keyboard color,
and quick cluster presets.
"""

from typing import Optional, List, Dict
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QColorDialog, QInputDialog,
    QMessageBox, QFrame, QScrollArea
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPixmap, QPainter, QBrush
from omnirgb.core.enums import RGBColor, KeyGroup
from omnirgb.core.device import KeyboardDevice

class GroupListItemWidget(QWidget):
    """Custom row widget for a group in the group list."""
    def __init__(self, group: KeyGroup, parent=None):
        super().__init__(parent)
        self.group_id = group.id

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(10)

        # Color indicator swatch
        self.swatch = QLabel()
        self.swatch.setFixedSize(20, 20)
        self.set_color(group.color)
        layout.addWidget(self.swatch)

        # Group name
        self.lbl_name = QLabel(group.name)
        self.lbl_name.setStyleSheet("font-weight: bold; color: #ffffff; font-size: 13px;")
        layout.addWidget(self.lbl_name, stretch=1)

        # Key count badge
        self.lbl_count = QLabel(f"{len(group.keys)} teclas")
        self.lbl_count.setStyleSheet(
            "background-color: #21262d; color: #8b949e; "
            "border-radius: 10px; padding: 2px 8px; font-size: 11px;"
        )
        layout.addWidget(self.lbl_count)

    def set_color(self, color: RGBColor):
        self.swatch.setStyleSheet(
            f"background-color: {color.to_hex()}; border-radius: 4px; "
            f"border: 1px solid #30363d;"
        )

    def update_info(self, group: KeyGroup):
        self.lbl_name.setText(group.name)
        self.lbl_count.setText(f"{len(group.keys)} teclas")
        self.set_color(group.color)


class GroupsPanelWidget(QWidget):
    """Widget managing key groups and the general keyboard color."""
    general_color_changed = Signal(RGBColor)
    groups_updated = Signal()
    active_group_changed = Signal(str) # Emits active group_id (or "" if none)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.keyboard_dev: Optional[KeyboardDevice] = None
        self.active_group_id: Optional[str] = None
        self._init_ui()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(12)

        # ======================================================================
        # 1. COLOR GENERAL DEL TECLADO (Base color)
        # ======================================================================
        base_frame = QFrame()
        base_frame.setStyleSheet(
            "background-color: #0d1117; border: 1px solid #30363d; "
            "border-radius: 8px; padding: 10px;"
        )
        base_layout = QVBoxLayout(base_frame)
        base_layout.setSpacing(6)

        lbl_base_title = QLabel("COLOR GENERAL DEL TECLADO")
        lbl_base_title.setStyleSheet("font-weight: bold; color: #58a6ff; font-size: 11px;")
        base_layout.addWidget(lbl_base_title)

        row_general = QHBoxLayout()
        row_general.setSpacing(8)

        self.swatch_general = QLabel()
        self.swatch_general.setFixedSize(28, 28)
        self.swatch_general.setStyleSheet(
            "background-color: #00FFC8; border-radius: 6px; border: 1px solid #ffffff;"
        )
        row_general.addWidget(self.swatch_general)

        self.btn_pick_general = QPushButton("🎨 Cambiar Color General")
        self.btn_pick_general.setStyleSheet("""
            QPushButton {
                background-color: #21262d;
                color: #c9d1d9;
                border: 1px solid #30363d;
                border-radius: 6px;
                padding: 6px 12px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #30363d;
                color: #ffffff;
            }
        """)
        self.btn_pick_general.clicked.connect(self._on_pick_general_color)
        row_general.addWidget(self.btn_pick_general, stretch=1)
        base_layout.addLayout(row_general)

        lbl_hint = QLabel("Aplica a todas las teclas sin grupo. Los grupos tienen prioridad.")
        lbl_hint.setStyleSheet("color: #8b949e; font-size: 10px;")
        base_layout.addWidget(lbl_hint)

        main_layout.addWidget(base_frame)

        # ======================================================================
        # 2. GRUPOS PERSONALIZADOS (Prioridad Alta)
        # ======================================================================
        grp_frame = QFrame()
        grp_frame.setStyleSheet(
            "background-color: #0d1117; border: 1px solid #30363d; "
            "border-radius: 8px; padding: 10px;"
        )
        grp_layout = QVBoxLayout(grp_frame)
        grp_layout.setSpacing(8)

        lbl_grp_title = QLabel("GRUPOS DE TECLAS (PRIORIDAD)")
        lbl_grp_title.setStyleSheet("font-weight: bold; color: #3fb950; font-size: 11px;")
        grp_layout.addWidget(lbl_grp_title)

        # List of groups
        self.list_groups = QListWidget()
        self.list_groups.setStyleSheet("""
            QListWidget {
                background-color: #161b22;
                border: 1px solid #30363d;
                border-radius: 6px;
                outline: none;
            }
            QListWidget::item {
                border-bottom: 1px solid #21262d;
                padding: 2px;
            }
            QListWidget::item:selected {
                background-color: #1f2937;
                border-left: 3px solid #3fb950;
            }
        """)
        self.list_groups.setFixedHeight(140)
        self.list_groups.currentRowChanged.connect(self._on_group_selection_changed)
        grp_layout.addWidget(self.list_groups)

        # Action Buttons for Groups
        row_actions1 = QHBoxLayout()
        row_actions1.setSpacing(6)

        self.btn_add_group = QPushButton("➕ Nuevo Grupo")
        self.btn_add_group.setStyleSheet("""
            QPushButton {
                background-color: #238636;
                color: #ffffff;
                border: none;
                border-radius: 6px;
                padding: 6px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #2ea043; }
        """)
        self.btn_add_group.clicked.connect(self._on_add_group)
        row_actions1.addWidget(self.btn_add_group)

        self.btn_group_color = QPushButton("🎨 Color")
        self.btn_group_color.setStyleSheet("""
            QPushButton {
                background-color: #21262d;
                color: #c9d1d9;
                border: 1px solid #30363d;
                border-radius: 6px;
                padding: 6px;
            }
            QPushButton:hover { background-color: #30363d; color: #ffffff; }
        """)
        self.btn_group_color.clicked.connect(self._on_change_group_color)
        row_actions1.addWidget(self.btn_group_color)

        self.btn_del_group = QPushButton("🗑️ Eliminar")
        self.btn_del_group.setStyleSheet("""
            QPushButton {
                background-color: #21262d;
                color: #f85149;
                border: 1px solid #30363d;
                border-radius: 6px;
                padding: 6px;
            }
            QPushButton:hover { background-color: #da3633; color: #ffffff; }
        """)
        self.btn_del_group.clicked.connect(self._on_delete_group)
        row_actions1.addWidget(self.btn_del_group)

        grp_layout.addLayout(row_actions1)

        # Presets row for fast cluster addition
        lbl_presets = QLabel("Añadir al grupo seleccionado:")
        lbl_presets.setStyleSheet("color: #8b949e; font-size: 10px; font-weight: bold;")
        grp_layout.addWidget(lbl_presets)

        row_presets = QHBoxLayout()
        row_presets.setSpacing(4)

        presets = [
            ("WASD", ["KEY_W", "KEY_A", "KEY_S", "KEY_D"]),
            ("Flechas", ["KEY_UP", "KEY_LEFT", "KEY_DOWN", "KEY_RIGHT"]),
            ("NumPad", [
                "KEY_NUM_0", "KEY_NUM_1", "KEY_NUM_2", "KEY_NUM_3",
                "KEY_NUM_4", "KEY_NUM_5", "KEY_NUM_6", "KEY_NUM_7",
                "KEY_NUM_8", "KEY_NUM_9", "KEY_NUM_ENTER", "KEY_NUM_DOT",
                "KEY_NUM_PLUS", "KEY_NUM_MINUS", "KEY_NUM_STAR", "KEY_NUM_SLASH"
            ]),
            ("F1-F12", [f"KEY_F{i}" for i in range(1, 13)])
        ]

        for p_name, p_keys in presets:
            btn_p = QPushButton(p_name)
            btn_p.setStyleSheet("""
                QPushButton {
                    background-color: #161b22;
                    color: #8b949e;
                    border: 1px solid #30363d;
                    border-radius: 4px;
                    padding: 4px 6px;
                    font-size: 10px;
                }
                QPushButton:hover {
                    background-color: #21262d;
                    color: #58a6ff;
                    border-color: #58a6ff;
                }
            """)
            btn_p.clicked.connect(lambda _, k=p_keys: self._on_apply_preset_keys(k))
            row_presets.addWidget(btn_p)

        grp_layout.addLayout(row_presets)

        # Instructions Banner
        self.lbl_help = QLabel(
            "💡 Haz clic en cualquier tecla en el teclado visual para asignarla o quitarla del grupo activo."
        )
        self.lbl_help.setWordWrap(True)
        self.lbl_help.setStyleSheet(
            "color: #8b949e; font-size: 10px; background-color: #161b22; "
            "padding: 6px; border-radius: 4px;"
        )
        grp_layout.addWidget(self.lbl_help)

        main_layout.addWidget(grp_frame)
        main_layout.addStretch()

    def set_device(self, keyboard: KeyboardDevice):
        """Bind keyboard device to panel."""
        self.keyboard_dev = keyboard
        self.update_ui_from_device()

    def update_ui_from_device(self):
        """Refresh colors and group list from keyboard device."""
        if not self.keyboard_dev:
            return

        # Update general color swatch
        hex_color = self.keyboard_dev.primary_color.to_hex()
        self.swatch_general.setStyleSheet(
            f"background-color: {hex_color}; border-radius: 6px; border: 1px solid #ffffff;"
        )

        # Populate groups list
        self.list_groups.blockSignals(True)
        self.list_groups.clear()

        groups = list(self.keyboard_dev.groups.values())
        for grp in groups:
            item = QListWidgetItem(self.list_groups)
            widget = GroupListItemWidget(grp)
            item.setSizeHint(widget.sizeHint())
            self.list_groups.addItem(item)
            self.list_groups.setItemWidget(item, widget)

        self.list_groups.blockSignals(False)

        # Reselect active group or select first
        if groups:
            target_idx = 0
            if self.active_group_id:
                for idx, g in enumerate(groups):
                    if g.id == self.active_group_id:
                        target_idx = idx
                        break
            self.list_groups.setCurrentRow(target_idx)
            self.active_group_id = groups[target_idx].id
        else:
            self.active_group_id = None

        self.active_group_changed.emit(self.active_group_id or "")

    def _on_pick_general_color(self):
        """Pick new general color for the keyboard."""
        if not self.keyboard_dev:
            return

        current_q = QColor(
            self.keyboard_dev.primary_color.r,
            self.keyboard_dev.primary_color.g,
            self.keyboard_dev.primary_color.b
        )
        new_q = QColorDialog.getColor(current_q, self, "Seleccionar Color General del Teclado")
        if new_q.isValid():
            new_color = RGBColor(new_q.red(), new_q.green(), new_q.blue())
            self.keyboard_dev.primary_color = new_color
            self.swatch_general.setStyleSheet(
                f"background-color: {new_color.to_hex()}; border-radius: 6px; border: 1px solid #ffffff;"
            )
            self.general_color_changed.emit(new_color)

    def _on_add_group(self):
        """Create a new key group."""
        if not self.keyboard_dev:
            return

        next_idx = len(self.keyboard_dev.groups) + 1
        name, ok = QInputDialog.getText(
            self, "Nuevo Grupo de Teclas",
            "Nombre del grupo:", text=f"Grupo {next_idx}"
        )
        if not ok or not name.strip():
            return

        # Assign a distinct default color
        palette = [
            RGBColor(0, 255, 100),   # Bright Green
            RGBColor(255, 0, 100),   # Bright Pink/Red
            RGBColor(0, 200, 255),   # Cyan
            RGBColor(255, 200, 0),   # Yellow
            RGBColor(180, 0, 255),   # Purple
            RGBColor(255, 120, 0),   # Orange
        ]
        chosen_color = palette[len(self.keyboard_dev.groups) % len(palette)]
        group = self.keyboard_dev.create_group(name=name.strip(), color=chosen_color)
        self.active_group_id = group.id
        self.update_ui_from_device()
        self.groups_updated.emit()

    def _on_change_group_color(self):
        """Change color of selected group."""
        if not self.keyboard_dev or not self.active_group_id:
            return

        grp = self.keyboard_dev.groups.get(self.active_group_id)
        if not grp:
            return

        cur_q = QColor(grp.color.r, grp.color.g, grp.color.b)
        new_q = QColorDialog.getColor(cur_q, self, f"Color para '{grp.name}'")
        if new_q.isValid():
            grp.color = RGBColor(new_q.red(), new_q.green(), new_q.blue())
            self.update_ui_from_device()
            self.groups_updated.emit()

    def _on_delete_group(self):
        """Delete selected group."""
        if not self.keyboard_dev or not self.active_group_id:
            return

        grp = self.keyboard_dev.groups.get(self.active_group_id)
        if not grp:
            return

        confirm = QMessageBox.question(
            self, "Eliminar Grupo",
            f"¿Deseas eliminar el grupo '{grp.name}'?\nSus teclas volverán al color general del teclado.",
            QMessageBox.Yes | QMessageBox.No
        )
        if confirm == QMessageBox.Yes:
            self.keyboard_dev.delete_group(self.active_group_id)
            self.active_group_id = None
            self.update_ui_from_device()
            self.groups_updated.emit()

    def _on_group_selection_changed(self, row: int):
        """Handle active group row selection."""
        if not self.keyboard_dev or row < 0:
            self.active_group_id = None
            self.active_group_changed.emit("")
            return

        groups = list(self.keyboard_dev.groups.values())
        if 0 <= row < len(groups):
            self.active_group_id = groups[row].id
            self.active_group_changed.emit(self.active_group_id)

    def _on_apply_preset_keys(self, key_ids: List[str]):
        """Add preset keys to active group."""
        if not self.keyboard_dev:
            return

        if not self.active_group_id:
            # Auto-create group if none exists
            grp = self.keyboard_dev.create_group("Grupo Preset", RGBColor(0, 255, 100))
            self.active_group_id = grp.id

        for k in key_ids:
            self.keyboard_dev.add_key_to_group(self.active_group_id, k)

        self.update_ui_from_device()
        self.groups_updated.emit()
