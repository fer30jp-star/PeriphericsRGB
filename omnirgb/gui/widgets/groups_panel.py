"""
OmniRGB - Groups Management Panel Widget
Allows users to create and manage custom key groups by typing or pressing keys
on their physical keyboard (e.g. typing 'asdw'), enforcing mutual key exclusivity
across groups and color priority over the base keyboard color.
"""

from typing import Optional, List, Dict
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QColorDialog, QInputDialog,
    QMessageBox, QFrame, QScrollArea, QLineEdit, QSizePolicy
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent
from omnirgb.core.enums import RGBColor, KeyGroup
from omnirgb.core.device import KeyboardDevice
from omnirgb.core.layout import (
    normalize_key_str, parse_keys_from_input, get_key_display_label
)

class KeyRecorderInput(QLineEdit):
    """
    Dedicated input field that records keystrokes typed on the physical keyboard,
    or parses direct text input like 'asdw' or 'w, a, s, d'.
    """
    key_recorded = Signal(str)          # Emitted on individual keypress
    backspace_pressed = Signal()         # Emitted on backspace
    keys_batch_recorded = Signal(list)   # Emitted on enter/submit with list of keys

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPlaceholderText("Teclea aquí (ej: asdw) o escribe y pulsa Enter...")
        self.setStyleSheet("""
            QLineEdit {
                background-color: #0b0e14;
                color: #58a6ff;
                border: 2px solid #30363d;
                border-radius: 6px;
                padding: 7px 10px;
                font-family: monospace;
                font-size: 12px;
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

        # Handle Backspace
        if key == Qt.Key_Backspace:
            if not self.text():
                self.backspace_pressed.emit()
                event.accept()
                return
            else:
                super().keyPressEvent(event)
                return

        # Handle Return/Enter
        if key in (Qt.Key_Return, Qt.Key_Enter):
            self._on_return_pressed()
            event.accept()
            return

        # Special navigation / functional keys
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

        # Character keys (letters, numbers, symbols)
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


class GroupListItemWidget(QWidget):
    """Row widget for displaying a group item in the groups list."""
    def __init__(self, group: KeyGroup, parent=None):
        super().__init__(parent)
        self.group_id = group.id

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(10)

        # Color indicator swatch
        self.swatch = QLabel()
        self.swatch.setFixedSize(18, 18)
        self.set_color(group.color)
        layout.addWidget(self.swatch)

        # Group name
        self.lbl_name = QLabel(group.name)
        self.lbl_name.setStyleSheet("font-weight: bold; color: #ffffff; font-size: 12px;")
        layout.addWidget(self.lbl_name, stretch=1)

        # Key count badge
        self.lbl_count = QLabel(f"{len(group.keys)} teclas")
        self.lbl_count.setStyleSheet(
            "background-color: #21262d; color: #8b949e; "
            "border-radius: 8px; padding: 2px 7px; font-size: 10px;"
        )
        layout.addWidget(self.lbl_count)

    def set_color(self, color: RGBColor):
        self.swatch.setStyleSheet(
            f"background-color: {color.to_hex()}; border-radius: 4px; border: 1px solid #30363d;"
        )

    def update_info(self, group: KeyGroup):
        self.lbl_name.setText(group.name)
        self.lbl_count.setText(f"{len(group.keys)} teclas")
        self.set_color(group.color)


class GroupsPanelWidget(QWidget):
    """
    Groups management panel with typing/keystroke recorder,
    mutual key exclusivity across groups, and priority over general keyboard color.
    """
    general_color_changed = Signal(RGBColor)
    groups_updated = Signal()
    active_group_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.keyboard_dev: Optional[KeyboardDevice] = None
        self.active_group_id: Optional[str] = None
        self._init_ui()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(10)

        # ======================================================================
        # 1. COLOR GENERAL DEL TECLADO (Base color)
        # ======================================================================
        base_frame = QFrame()
        base_frame.setStyleSheet(
            "background-color: #0d1117; border: 1px solid #30363d; "
            "border-radius: 8px; padding: 8px;"
        )
        base_layout = QVBoxLayout(base_frame)
        base_layout.setSpacing(4)

        lbl_base_title = QLabel("COLOR GENERAL DEL TECLADO")
        lbl_base_title.setStyleSheet("font-weight: bold; color: #58a6ff; font-size: 10px;")
        base_layout.addWidget(lbl_base_title)

        row_general = QHBoxLayout()
        row_general.setSpacing(8)

        self.swatch_general = QLabel()
        self.swatch_general.setFixedSize(26, 26)
        self.swatch_general.setStyleSheet(
            "background-color: #00FFC8; border-radius: 5px; border: 1px solid #ffffff;"
        )
        row_general.addWidget(self.swatch_general)

        self.btn_pick_general = QPushButton("🎨 Cambiar Color General")
        self.btn_pick_general.setStyleSheet("""
            QPushButton {
                background-color: #21262d;
                color: #c9d1d9;
                border: 1px solid #30363d;
                border-radius: 6px;
                padding: 5px 10px;
                font-weight: 500;
                font-size: 11px;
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
        lbl_hint.setStyleSheet("color: #8b949e; font-size: 9px;")
        base_layout.addWidget(lbl_hint)

        main_layout.addWidget(base_frame)

        # ======================================================================
        # 2. GRUPOS PERSONALIZADOS
        # ======================================================================
        grp_frame = QFrame()
        grp_frame.setStyleSheet(
            "background-color: #0d1117; border: 1px solid #30363d; "
            "border-radius: 8px; padding: 8px;"
        )
        grp_layout = QVBoxLayout(grp_frame)
        grp_layout.setSpacing(6)

        lbl_grp_title = QLabel("GRUPOS DE TECLAS (PRIORIDAD)")
        lbl_grp_title.setStyleSheet("font-weight: bold; color: #3fb950; font-size: 10px;")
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
        self.list_groups.setFixedHeight(95)
        self.list_groups.currentRowChanged.connect(self._on_group_selection_changed)
        grp_layout.addWidget(self.list_groups)

        # Action Buttons for Groups
        row_actions = QHBoxLayout()
        row_actions.setSpacing(4)

        self.btn_add_group = QPushButton("➕ Nuevo")
        self.btn_add_group.setStyleSheet("""
            QPushButton {
                background-color: #238636;
                color: #ffffff;
                border: none;
                border-radius: 5px;
                padding: 4px 8px;
                font-weight: bold;
                font-size: 11px;
            }
            QPushButton:hover { background-color: #2ea043; }
        """)
        self.btn_add_group.clicked.connect(self._on_add_group)
        row_actions.addWidget(self.btn_add_group)

        self.btn_group_color = QPushButton("🎨 Color")
        self.btn_group_color.setStyleSheet("""
            QPushButton {
                background-color: #21262d;
                color: #c9d1d9;
                border: 1px solid #30363d;
                border-radius: 5px;
                padding: 4px 8px;
                font-size: 11px;
            }
            QPushButton:hover { background-color: #30363d; color: #ffffff; }
        """)
        self.btn_group_color.clicked.connect(self._on_change_group_color)
        row_actions.addWidget(self.btn_group_color)

        self.btn_rename_group = QPushButton("✏️ Renombrar")
        self.btn_rename_group.setStyleSheet("""
            QPushButton {
                background-color: #21262d;
                color: #c9d1d9;
                border: 1px solid #30363d;
                border-radius: 5px;
                padding: 4px 8px;
                font-size: 11px;
            }
            QPushButton:hover { background-color: #30363d; color: #ffffff; }
        """)
        self.btn_rename_group.clicked.connect(self._on_rename_group)
        row_actions.addWidget(self.btn_rename_group)

        self.btn_del_group = QPushButton("🗑️")
        self.btn_del_group.setToolTip("Eliminar grupo")
        self.btn_del_group.setStyleSheet("""
            QPushButton {
                background-color: #21262d;
                color: #f85149;
                border: 1px solid #30363d;
                border-radius: 5px;
                padding: 4px 8px;
                font-size: 11px;
            }
            QPushButton:hover { background-color: #da3633; color: #ffffff; }
        """)
        self.btn_del_group.clicked.connect(self._on_delete_group)
        row_actions.addWidget(self.btn_del_group)

        grp_layout.addLayout(row_actions)
        main_layout.addWidget(grp_frame)

        # ======================================================================
        # 3. REGISTRO DE TECLAS (ESCRIBIR / TECLEAR)
        # ======================================================================
        type_frame = QFrame()
        type_frame.setStyleSheet(
            "background-color: #0d1117; border: 1px solid #30363d; "
            "border-radius: 8px; padding: 8px;"
        )
        type_layout = QVBoxLayout(type_frame)
        type_layout.setSpacing(6)

        lbl_type_title = QLabel("⌨️ REGISTRAR TECLAS (ESCRIBIR AQUÍ)")
        lbl_type_title.setStyleSheet("font-weight: bold; color: #e3b341; font-size: 10px;")
        type_layout.addWidget(lbl_type_title)

        # Key recorder line edit
        row_input = QHBoxLayout()
        row_input.setSpacing(6)

        self.key_input = KeyRecorderInput()
        self.key_input.key_recorded.connect(self._on_single_key_recorded)
        self.key_input.keys_batch_recorded.connect(self._on_batch_keys_recorded)
        self.key_input.backspace_pressed.connect(self._on_backspace_last_key)
        row_input.addWidget(self.key_input, stretch=1)

        self.btn_submit_text = QPushButton("Registrar")
        self.btn_submit_text.setStyleSheet("""
            QPushButton {
                background-color: #1f6feb;
                color: #ffffff;
                border: none;
                border-radius: 6px;
                padding: 6px 10px;
                font-weight: bold;
                font-size: 11px;
            }
            QPushButton:hover { background-color: #388bfd; }
        """)
        self.btn_submit_text.clicked.connect(self._on_submit_input_text)
        row_input.addWidget(self.btn_submit_text)

        type_layout.addLayout(row_input)

        lbl_instruct = QLabel(
            "Escribe directamente las letras (ej: asdw) o presiónalas. "
            "No se repiten teclas entre grupos."
        )
        lbl_instruct.setWordWrap(True)
        lbl_instruct.setStyleSheet("color: #8b949e; font-size: 9px;")
        type_layout.addWidget(lbl_instruct)

        # Display registered keys for currently active group
        lbl_cur_keys = QLabel("Teclas en este grupo:")
        lbl_cur_keys.setStyleSheet("color: #c9d1d9; font-size: 10px; font-weight: bold;")
        type_layout.addWidget(lbl_cur_keys)

        self.scroll_keys = QScrollArea()
        self.scroll_keys.setFixedHeight(56)
        self.scroll_keys.setWidgetResizable(True)
        self.scroll_keys.setStyleSheet("background-color: #161b22; border: 1px solid #30363d; border-radius: 6px;")

        self.widget_keys_container = QWidget()
        self.layout_keys_tags = QHBoxLayout(self.widget_keys_container)
        self.layout_keys_tags.setContentsMargins(4, 4, 4, 4)
        self.layout_keys_tags.setSpacing(4)
        self.layout_keys_tags.addStretch()
        self.scroll_keys.setWidget(self.widget_keys_container)
        type_layout.addWidget(self.scroll_keys)

        # Quick tools: Borrar última, Vaciar
        row_tools = QHBoxLayout()
        row_tools.setSpacing(6)

        self.btn_pop_key = QPushButton("⌫ Borrar Última")
        self.btn_pop_key.setStyleSheet("""
            QPushButton {
                background-color: #21262d;
                color: #c9d1d9;
                border: 1px solid #30363d;
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 10px;
            }
            QPushButton:hover { background-color: #30363d; }
        """)
        self.btn_pop_key.clicked.connect(self._on_backspace_last_key)
        row_tools.addWidget(self.btn_pop_key)

        self.btn_clear_keys = QPushButton("🧹 Vaciar Grupo")
        self.btn_clear_keys.setStyleSheet("""
            QPushButton {
                background-color: #21262d;
                color: #f85149;
                border: 1px solid #30363d;
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 10px;
            }
            QPushButton:hover { background-color: #da3633; color: #ffffff; }
        """)
        self.btn_clear_keys.clicked.connect(self._on_clear_group_keys)
        row_tools.addWidget(self.btn_clear_keys)
        row_tools.addStretch()

        type_layout.addLayout(row_tools)
        main_layout.addWidget(type_frame)

        main_layout.addStretch()

    def set_device(self, keyboard: KeyboardDevice):
        """Bind keyboard device to panel."""
        self.keyboard_dev = keyboard
        self.update_ui_from_device()

    def update_ui_from_device(self):
        """Refresh colors, group list, and keys display from keyboard device."""
        if not self.keyboard_dev:
            return

        # Update general color swatch
        hex_color = self.keyboard_dev.primary_color.to_hex()
        self.swatch_general.setStyleSheet(
            f"background-color: {hex_color}; border-radius: 5px; border: 1px solid #ffffff;"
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

        self._refresh_key_tags()
        self.active_group_changed.emit(self.active_group_id or "")

    def _refresh_key_tags(self):
        """Rebuild key badges for the active group."""
        # Clear existing badges
        while self.layout_keys_tags.count():
            item = self.layout_keys_tags.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not self.keyboard_dev or not self.active_group_id:
            lbl_none = QLabel("Ningún grupo seleccionado")
            lbl_none.setStyleSheet("color: #484f58; font-size: 10px; font-style: italic;")
            self.layout_keys_tags.addWidget(lbl_none)
            self.layout_keys_tags.addStretch()
            return

        grp = self.keyboard_dev.groups.get(self.active_group_id)
        if not grp or not grp.keys:
            lbl_empty = QLabel("Sin teclas registradas. Teclea arriba para añadir.")
            lbl_empty.setStyleSheet("color: #8b949e; font-size: 10px; font-style: italic;")
            self.layout_keys_tags.addWidget(lbl_empty)
            self.layout_keys_tags.addStretch()
            return

        grp_hex = grp.color.to_hex()
        for k in grp.keys:
            label = get_key_display_label(k)
            btn_tag = QPushButton(f"{label} ✕")
            btn_tag.setToolTip(f"Eliminar tecla '{label}' de este grupo")
            btn_tag.setStyleSheet(f"""
                QPushButton {{
                    background-color: #121820;
                    color: #ffffff;
                    border: 1px solid {grp_hex};
                    border-radius: 4px;
                    padding: 2px 6px;
                    font-size: 10px;
                    font-weight: bold;
                }}
                QPushButton:hover {{
                    background-color: #da3633;
                    border-color: #f85149;
                }}
            """)
            btn_tag.clicked.connect(lambda _, kid=k: self._on_remove_single_key(kid))
            self.layout_keys_tags.addWidget(btn_tag)

        self.layout_keys_tags.addStretch()

    def _on_single_key_recorded(self, key_id: str):
        """Add single key typed on physical keyboard."""
        if not self.keyboard_dev:
            return

        # Auto-create group if none exists
        if not self.active_group_id or self.active_group_id not in self.keyboard_dev.groups:
            grp = self.keyboard_dev.create_group("Grupo 1", RGBColor(0, 255, 100))
            self.active_group_id = grp.id

        # Add key (enforces exclusivity across groups automatically)
        self.keyboard_dev.add_key_to_group(self.active_group_id, key_id)
        self.update_ui_from_device()
        self.groups_updated.emit()

    def _on_batch_keys_recorded(self, key_ids: List[str]):
        """Add batch of keys parsed from text (e.g. 'asdw')."""
        if not self.keyboard_dev or not key_ids:
            return

        if not self.active_group_id or self.active_group_id not in self.keyboard_dev.groups:
            grp = self.keyboard_dev.create_group("Grupo 1", RGBColor(0, 255, 100))
            self.active_group_id = grp.id

        for k in key_ids:
            self.keyboard_dev.add_key_to_group(self.active_group_id, k)

        self.update_ui_from_device()
        self.groups_updated.emit()

    def _on_submit_input_text(self):
        """Submit whatever text is in the input field."""
        self.key_input._on_return_pressed()

    def _on_backspace_last_key(self):
        """Remove the most recently added key from the active group."""
        if not self.keyboard_dev or not self.active_group_id:
            return
        grp = self.keyboard_dev.groups.get(self.active_group_id)
        if grp and grp.keys:
            last_key = grp.keys.pop()
            self.update_ui_from_device()
            self.groups_updated.emit()

    def _on_remove_single_key(self, key_id: str):
        """Remove a specific key from active group via tag button."""
        if not self.keyboard_dev or not self.active_group_id:
            return
        self.keyboard_dev.remove_key_from_group(self.active_group_id, key_id)
        self.update_ui_from_device()
        self.groups_updated.emit()

    def _on_clear_group_keys(self):
        """Clear all keys from current active group."""
        if not self.keyboard_dev or not self.active_group_id:
            return
        grp = self.keyboard_dev.groups.get(self.active_group_id)
        if grp and grp.keys:
            grp.keys.clear()
            self.update_ui_from_device()
            self.groups_updated.emit()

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
                f"background-color: {new_color.to_hex()}; border-radius: 5px; border: 1px solid #ffffff;"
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
        self.key_input.setFocus()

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

    def _on_rename_group(self):
        """Rename selected group."""
        if not self.keyboard_dev or not self.active_group_id:
            return
        grp = self.keyboard_dev.groups.get(self.active_group_id)
        if not grp:
            return

        new_name, ok = QInputDialog.getText(
            self, "Renombrar Grupo",
            "Nuevo nombre:", text=grp.name
        )
        if ok and new_name.strip():
            grp.name = new_name.strip()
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
            self._refresh_key_tags()
            return

        groups = list(self.keyboard_dev.groups.values())
        if 0 <= row < len(groups):
            self.active_group_id = groups[row].id
            self.active_group_changed.emit(self.active_group_id)
            self._refresh_key_tags()
            self.key_input.setFocus()
