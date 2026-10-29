"""
OmniRGB - Mouse Native Feature Emulator Widget
Replicates native proprietary software (Logitech G-HUB) for gaming mice:
DPI stages, HERO sensor curve, polling rate, live battery gauge, and RGB.
"""

from typing import List, Optional
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QSlider, QFrame, QProgressBar, QButtonGroup
)
from PySide6.QtCore import Qt, Signal
from omnirgb.core.device import MouseDevice
from omnirgb.core.enums import DpiStage

POLLING_RATES = [
    (1000, "1000 Hz (1 ms - Esports)"),
    (500, "500 Hz (2 ms - Equilibrado)"),
    (250, "250 Hz (4 ms - Ahorro)"),
    (125, "125 Hz (8 ms - Eco Máx)"),
]

class MouseNativeView(QWidget):
    """Emulates Logitech G-HUB native controls for gaming mice."""
    dpi_changed = Signal(int)
    polling_rate_changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mouse: Optional[MouseDevice] = None
        self.stage_buttons: List[QPushButton] = []
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(14)

        # 1. Battery Telemetry Card
        self.bat_frame = QFrame()
        self.bat_frame.setStyleSheet("""
            QFrame {
                background-color: #161b22;
                border: 1px solid #30363d;
                border-radius: 8px;
                padding: 10px;
            }
        """)
        bat_layout = QHBoxLayout(self.bat_frame)

        lbl_bat_icon = QLabel("🔋")
        lbl_bat_icon.setStyleSheet("font-size: 20px;")
        bat_layout.addWidget(lbl_bat_icon)

        bat_text_layout = QVBoxLayout()
        self.lbl_bat_title = QLabel("Batería Inalámbrica")
        self.lbl_bat_title.setStyleSheet("font-weight: bold; color: #ffffff;")
        self.lbl_bat_status = QLabel("Estado: Descargando (Uso normal)")
        self.lbl_bat_status.setStyleSheet("color: #8b949e; font-size: 11px;")
        bat_text_layout.addWidget(self.lbl_bat_title)
        bat_text_layout.addWidget(self.lbl_bat_status)
        bat_layout.addLayout(bat_text_layout)

        bat_layout.addStretch()

        self.bat_bar = QProgressBar()
        self.bat_bar.setRange(0, 100)
        self.bat_bar.setValue(87)
        self.bat_bar.setFixedWidth(140)
        self.bat_bar.setStyleSheet("""
            QProgressBar {
                background-color: #21262d;
                border: 1px solid #30363d;
                border-radius: 4px;
                text-align: center;
                color: #ffffff;
                font-weight: bold;
            }
            QProgressBar::chunk {
                background-color: #3fb950;
                border-radius: 3px;
            }
        """)
        bat_layout.addWidget(self.bat_bar)

        layout.addWidget(self.bat_frame)

        # 2. DPI Configuration Card (G-HUB emulation)
        dpi_frame = QFrame()
        dpi_frame.setStyleSheet("""
            QFrame {
                background-color: #161b22;
                border: 1px solid #30363d;
                border-radius: 8px;
                padding: 12px;
            }
        """)
        dpi_layout = QVBoxLayout(dpi_frame)
        dpi_layout.setSpacing(10)

        lbl_dpi_title = QLabel("RESOLUCIÓN DEL SENSOR (DPI)")
        lbl_dpi_title.setObjectName("section_title")
        dpi_layout.addWidget(lbl_dpi_title)

        # DPI Stages buttons
        stages_layout = QHBoxLayout()
        self.stage_group = QButtonGroup(self)
        default_stages = [400, 800, 1600, 3200, 6400]
        for idx, dpi in enumerate(default_stages):
            btn = QPushButton(f"{dpi} DPI")
            btn.setCheckable(True)
            if dpi == 1600:
                btn.setChecked(True)
            btn.clicked.connect(lambda _, d=dpi, i=idx: self._on_stage_clicked(i, d))
            self.stage_group.addButton(btn)
            self.stage_buttons.append(btn)
            stages_layout.addWidget(btn)
        stages_layout.addStretch()
        dpi_layout.addLayout(stages_layout)

        # Fine DPI slider
        slider_row = QHBoxLayout()
        lbl_cur_dpi = QLabel("DPI Activo:")
        lbl_cur_dpi.setStyleSheet("font-weight: bold;")

        self.slider_dpi = QSlider(Qt.Horizontal)
        self.slider_dpi.setRange(100, 25600)
        self.slider_dpi.setSingleStep(50)
        self.slider_dpi.setValue(1600)

        self.lbl_dpi_value = QLabel("1600 DPI")
        self.lbl_dpi_value.setStyleSheet("color: #00FFC8; font-size: 16px; font-weight: bold;")
        self.lbl_dpi_value.setFixedWidth(80)

        self.slider_dpi.valueChanged.connect(self._on_slider_dpi_changed)
        slider_row.addWidget(lbl_cur_dpi)
        slider_row.addWidget(self.slider_dpi)
        slider_row.addWidget(self.lbl_dpi_value)
        dpi_layout.addLayout(slider_row)

        layout.addWidget(dpi_frame)

        # 3. Polling Rate / Tasa de Informe
        poll_frame = QFrame()
        poll_frame.setStyleSheet("""
            QFrame {
                background-color: #161b22;
                border: 1px solid #30363d;
                border-radius: 8px;
                padding: 12px;
            }
        """)
        poll_layout = QVBoxLayout(poll_frame)
        poll_layout.setSpacing(8)

        lbl_poll_title = QLabel("TASA DE INFORME (POLLING RATE)")
        lbl_poll_title.setObjectName("section_title")
        poll_layout.addWidget(lbl_poll_title)

        poll_btns_layout = QHBoxLayout()
        self.poll_group = QButtonGroup(self)
        for rate, label in POLLING_RATES:
            btn = QPushButton(label)
            btn.setCheckable(True)
            if rate == 1000:
                btn.setChecked(True)
            btn.clicked.connect(lambda _, r=rate: self._on_polling_rate_clicked(r))
            self.poll_group.addButton(btn)
            poll_btns_layout.addWidget(btn)
        poll_btns_layout.addStretch()
        poll_layout.addLayout(poll_btns_layout)

        layout.addWidget(poll_frame)
        layout.addStretch()

    def update_from_mouse(self, mouse: MouseDevice):
        """Update telemetry and settings from the physical mouse."""
        self.mouse = mouse
        # Refresh battery
        mouse.refresh_battery()
        if mouse.battery_percent is not None:
            self.bat_bar.setValue(mouse.battery_percent)
            self.lbl_bat_status.setText(f"Estado: {mouse.battery_status or 'Conectado'}")
        else:
            self.bat_bar.setValue(100)
            self.lbl_bat_status.setText("Alimentación directa por cable")

        # Update DPI slider
        self.slider_dpi.blockSignals(True)
        self.slider_dpi.setValue(mouse.current_dpi)
        self.lbl_dpi_value.setText(f"{mouse.current_dpi} DPI")
        self.slider_dpi.blockSignals(False)

    def _on_stage_clicked(self, stage_idx: int, dpi: int):
        self.slider_dpi.setValue(dpi)
        if self.mouse:
            self.mouse.active_stage_index = stage_idx
            self.mouse.set_dpi(dpi)
        self.dpi_changed.emit(dpi)

    def _on_slider_dpi_changed(self, value: int):
        # Snap to step of 50
        snapped = int(round(value / 50.0)) * 50
        self.lbl_dpi_value.setText(f"{snapped} DPI")
        if self.mouse:
            self.mouse.set_dpi(snapped)
        self.dpi_changed.emit(snapped)

    def _on_polling_rate_clicked(self, rate: int):
        if self.mouse:
            self.mouse.set_polling_rate(rate)
        self.polling_rate_changed.emit(rate)
