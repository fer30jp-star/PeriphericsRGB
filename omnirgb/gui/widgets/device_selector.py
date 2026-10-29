"""
OmniRGB - Device Selector Sidebar
Displays detected keyboards and mice with real-time battery & connection telemetry.
"""

from typing import List, Optional, Callable
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QFrame, QPushButton, QScrollArea
)
from PySide6.QtCore import Qt, Signal
from omnirgb.core.device import BaseDevice, KeyboardDevice, MouseDevice
from omnirgb.core.enums import DeviceType

class DeviceCard(QFrame):
    """Card representing a single peripheral in the sidebar."""
    clicked = Signal(str)

    def __init__(self, device: BaseDevice, parent=None):
        super().__init__(parent)
        self.device = device
        self.device_id = device.device_id
        self.setObjectName("device_card")
        self.setCursor(Qt.PointingHandCursor)
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        # Top row: Type Icon + Custom Label
        top_row = QHBoxLayout()
        icon = "⌨️" if self.device.device_type == DeviceType.KEYBOARD else "🖱️"
        lbl_icon = QLabel(icon)
        lbl_icon.setStyleSheet("font-size: 16px;")

        lbl_name = QLabel(self.device.custom_label or self.device.name)
        lbl_name.setObjectName("device_title")

        top_row.addWidget(lbl_icon)
        top_row.addWidget(lbl_name)
        top_row.addStretch()

        # Battery Badge if wireless mouse
        if isinstance(self.device, MouseDevice):
            self.device.refresh_battery()
            if self.device.battery_percent is not None:
                lbl_bat = QLabel(f"🔋 {self.device.battery_percent}%")
                lbl_bat.setObjectName("battery_badge")
                top_row.addWidget(lbl_bat)

        layout.addLayout(top_row)

        # Hardware Model Name
        lbl_model = QLabel(self.device.name)
        lbl_model.setStyleSheet("color: #8b949e; font-size: 11px;")
        layout.addWidget(lbl_model)

        # Bottom row: Connection type + Node info
        bottom_row = QHBoxLayout()
        lbl_conn = QLabel(self.device.connection_type.value)
        lbl_conn.setObjectName("badge")
        bottom_row.addWidget(lbl_conn)

        # Permissions status indicator
        if self.device.is_writable:
            lbl_perm = QLabel("● Conectado")
            lbl_perm.setStyleSheet("color: #3fb950; font-size: 11px;")
        else:
            lbl_perm = QLabel("⚠️ Requiere udev")
            lbl_perm.setStyleSheet("color: #d29922; font-size: 11px;")
        bottom_row.addWidget(lbl_perm)
        bottom_row.addStretch()

        layout.addLayout(bottom_row)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.device_id)
        super().mousePressEvent(event)

    def set_selected(self, selected: bool):
        self.setProperty("selected", "true" if selected else "false")
        self.style().unpolish(self)
        self.style().polish(self)


class DeviceSelectorWidget(QWidget):
    """Sidebar containing all detected devices."""
    device_selected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cards: List[DeviceCard] = []
        self.selected_device_id: Optional[str] = None
        self._init_ui()

    def _init_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(10, 10, 10, 10)
        self.main_layout.setSpacing(10)

        # Header
        header = QLabel("DISPOSITIVOS")
        header.setStyleSheet("color: #8b949e; font-weight: bold; font-size: 11px; letter-spacing: 1px;")
        self.main_layout.addWidget(header)

        # Scroll area for cards
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll_content = QWidget()
        self.cards_layout = QVBoxLayout(self.scroll_content)
        self.cards_layout.setContentsMargins(0, 0, 0, 0)
        self.cards_layout.setSpacing(8)
        self.cards_layout.addStretch()

        self.scroll.setWidget(self.scroll_content)
        self.main_layout.addWidget(self.scroll)

    def set_devices(self, devices: List[BaseDevice]):
        """Populate cards from detected devices."""
        # Clear existing
        for card in self.cards:
            self.cards_layout.removeWidget(card)
            card.deleteLater()
        self.cards.clear()

        # Add new cards
        for dev in devices:
            card = DeviceCard(dev)
            card.clicked.connect(self._on_card_clicked)
            self.cards.append(card)
            # Insert before stretch
            self.cards_layout.insertWidget(len(self.cards) - 1, card)

        # Select first device by default
        if self.cards:
            if not self.selected_device_id or not any(c.device_id == self.selected_device_id for c in self.cards):
                self._on_card_clicked(self.cards[0].device_id)
            else:
                self._update_selection()

    def _on_card_clicked(self, device_id: str):
        self.selected_device_id = device_id
        self._update_selection()
        self.device_selected.emit(device_id)

    def _update_selection(self):
        for card in self.cards:
            card.set_selected(card.device_id == self.selected_device_id)
