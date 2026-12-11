"""
OmniRGB - Main Application Window
Central peripheral management console uniting keyboards, mice, profiles,
key groups, and hardware lighting effects.
"""

from typing import List, Optional
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QComboBox, QFrame, QMessageBox,
    QStackedWidget, QApplication
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QClipboard

from omnirgb.core.device import BaseDevice, KeyboardDevice, MouseDevice
from omnirgb.core.enums import DeviceType, RGBColor, LightingMode
from omnirgb.core.detector import PeripheralDetector
from omnirgb.core.profile import ProfileManager
from omnirgb.gui.widgets.device_selector import DeviceSelectorWidget
from omnirgb.gui.widgets.mouse_view import MouseNativeView
from omnirgb.gui.widgets.groups_effects_panel import GroupsEffectsPanelWidget

class MainWindow(QMainWindow):
    """Main GUI Window for OmniRGB."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("OmniRGB — Controlador Universal de Teclados y Ratones")
        self.resize(1020, 720)
        self.setMinimumSize(880, 600)

        self.profile_mgr = ProfileManager()
        self.devices: List[BaseDevice] = []
        self.current_device: Optional[BaseDevice] = None

        self._init_ui()
        self._refresh_hardware()

        # Timer for polling mouse battery
        self.battery_timer = QTimer(self)
        self.battery_timer.timeout.connect(self._poll_battery)
        self.battery_timer.start(10000)

    def _init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(14, 12, 14, 12)
        main_layout.setSpacing(12)

        # 1. Top Bar: App Title + Profiles + Rescan
        top_bar = QHBoxLayout()
        top_bar.setSpacing(10)

        lbl_logo = QLabel("⚡ OmniRGB")
        lbl_logo.setObjectName("header_title")
        lbl_logo.setStyleSheet("font-size: 18px; font-weight: bold; color: #58a6ff;")
        top_bar.addWidget(lbl_logo)

        lbl_sub = QLabel("Hardware Lighting & Peripheral Hub")
        lbl_sub.setStyleSheet("color: #8b949e; font-size: 11px;")
        top_bar.addWidget(lbl_sub)

        top_bar.addStretch()

        # Profiles Selector
        lbl_profile = QLabel("Perfil:")
        lbl_profile.setStyleSheet("color: #8b949e; font-weight: bold; font-size: 11px;")
        self.combo_profiles = QComboBox()
        self.combo_profiles.setMinimumWidth(160)
        self.combo_profiles.setStyleSheet("""
            QComboBox {
                background-color: #21262d; color: #c9d1d9; border: 1px solid #30363d;
                border-radius: 6px; padding: 4px 10px; font-size: 11px;
            }
        """)
        for p in self.profile_mgr.list_profiles():
            self.combo_profiles.addItem(p)
        active_prof = self.profile_mgr.get_active_profile_name()
        if active_prof in [self.combo_profiles.itemText(i) for i in range(self.combo_profiles.count())]:
            self.combo_profiles.setCurrentText(active_prof)
        self.combo_profiles.currentTextChanged.connect(self._on_profile_selected)

        top_bar.addWidget(lbl_profile)
        top_bar.addWidget(self.combo_profiles)

        btn_save_profile = QPushButton("💾 Guardar Perfil")
        btn_save_profile.setStyleSheet("""
            QPushButton {
                background-color: #21262d; color: #c9d1d9; border: 1px solid #30363d;
                border-radius: 6px; padding: 5px 12px; font-size: 11px;
            }
            QPushButton:hover { background-color: #30363d; color: #ffffff; }
        """)
        btn_save_profile.clicked.connect(self._on_save_profile)
        top_bar.addWidget(btn_save_profile)

        btn_rescan = QPushButton("🔄 Buscar Hardware")
        btn_rescan.setStyleSheet("""
            QPushButton {
                background-color: #21262d; color: #c9d1d9; border: 1px solid #30363d;
                border-radius: 6px; padding: 5px 12px; font-size: 11px;
            }
            QPushButton:hover { background-color: #30363d; color: #ffffff; }
        """)
        btn_rescan.clicked.connect(self._refresh_hardware)
        top_bar.addWidget(btn_rescan)

        main_layout.addLayout(top_bar)

        # 2. Main Body Split: Left Sidebar + Center Workspace
        body_layout = QHBoxLayout()
        body_layout.setSpacing(12)

        # Left: Device Selector Sidebar
        self.device_sidebar = DeviceSelectorWidget()
        self.device_sidebar.setFixedWidth(260)
        self.device_sidebar.device_selected.connect(self._on_device_selected)
        body_layout.addWidget(self.device_sidebar)

        # Center: Workspace Frame
        center_frame = QFrame()
        center_frame.setStyleSheet(
            "background-color: #161b22; border: 1px solid #30363d; border-radius: 8px;"
        )
        center_layout = QVBoxLayout(center_frame)
        center_layout.setContentsMargins(14, 12, 14, 12)
        center_layout.setSpacing(10)

        # Selected Device Header
        header_box = QHBoxLayout()
        self.lbl_selected_title = QLabel("Dispositivo Seleccionado")
        self.lbl_selected_title.setStyleSheet("font-size: 16px; font-weight: bold; color: #ffffff;")
        header_box.addWidget(self.lbl_selected_title)
        header_box.addStretch()

        self.lbl_selected_info = QLabel("Cargando...")
        self.lbl_selected_info.setStyleSheet("color: #8b949e; font-size: 11px;")
        header_box.addWidget(self.lbl_selected_info)
        center_layout.addLayout(header_box)

        # Stacked view: Keyboard Groups/Effects Panel OR Mouse View
        self.stacked_view = QStackedWidget()

        # Keyboard Panel
        self.keyboard_panel = GroupsEffectsPanelWidget()
        self.keyboard_panel.settings_changed.connect(self._on_settings_changed)
        self.keyboard_panel.apply_requested.connect(self._on_group_apply_requested)
        self.keyboard_panel.engine.hardware_result.connect(self._on_hardware_result)

        # Mouse View
        self.mouse_view = MouseNativeView()

        self.stacked_view.addWidget(self.keyboard_panel) # Index 0
        self.stacked_view.addWidget(self.mouse_view)     # Index 1
        center_layout.addWidget(self.stacked_view, stretch=1)

        body_layout.addWidget(center_frame, stretch=1)
        main_layout.addLayout(body_layout, stretch=1)

        # 3. Bottom Action Bar
        bottom_layout = QHBoxLayout()
        bottom_layout.setSpacing(12)

        self.perm_banner = QLabel("✅ Hardware listo y con permisos de escritura completos.")
        self.perm_banner.setStyleSheet("color: #3fb950; font-weight: 500; font-size: 11px;")
        self.btn_copy_udev = QPushButton("Copiar Comando de Permisos")
        self.btn_copy_udev.clicked.connect(self._on_copy_udev_cmd)

        bottom_layout.addWidget(self.perm_banner)
        bottom_layout.addWidget(self.btn_copy_udev)
        bottom_layout.addStretch()

        # Main Apply Button
        self.btn_apply = QPushButton("⚡ APLICAR A HARDWARE")
        self.btn_apply.setObjectName("btn_primary")
        self.btn_apply.setFixedHeight(38)
        self.btn_apply.setStyleSheet("""
            QPushButton#btn_primary {
                background-color: #238636;
                color: #ffffff;
                font-weight: bold;
                font-size: 13px;
                border-radius: 6px;
                padding: 0 24px;
            }
            QPushButton#btn_primary:hover {
                background-color: #2ea043;
            }
        """)
        self.btn_apply.clicked.connect(self._on_apply_clicked)
        bottom_layout.addWidget(self.btn_apply)

        main_layout.addLayout(bottom_layout)

    def _refresh_hardware(self):
        """Scan system and refresh device list."""
        self.devices = PeripheralDetector.scan()
        # Keyboards are written by the engine, in the background
        self.profile_mgr.load_active_profile_to_devices(self.devices, push_to_hardware=False)
        self.keyboard_panel.engine.set_keyboards(
            [d for d in self.devices if isinstance(d, KeyboardDevice)]
        )
        self.device_sidebar.set_devices(self.devices)
        if self.devices:
            self._on_device_selected(self.devices[0].device_id)

    def _on_device_selected(self, device_id: str):
        dev = next((d for d in self.devices if d.device_id == device_id), None)
        if not dev:
            return

        self.current_device = dev
        self.lbl_selected_title.setText(dev.display_name)
        self.lbl_selected_info.setText(
            f"VID: {hex(dev.vendor_id)} | PID: {hex(dev.product_id)} | Endpoint: {dev.hidraw_path or 'N/A'}"
        )

        if dev.is_writable:
            self.perm_banner.setText("✅ Hardware listo y con permisos de escritura completos.")
            self.perm_banner.setStyleSheet("color: #3fb950; font-weight: 500; font-size: 11px;")
            self.btn_copy_udev.setVisible(False)
        else:
            self.perm_banner.setText("⚠️ Para acceso directo sin 'sudo': ejecuta 'sudo ./scripts/install_udev.sh'")
            self.perm_banner.setStyleSheet("color: #d29922; font-weight: 500; font-size: 11px;")
            self.btn_copy_udev.setVisible(True)

        if dev.device_type == DeviceType.KEYBOARD:
            self.stacked_view.setCurrentWidget(self.keyboard_panel)
            self.keyboard_panel.set_device(dev)
        else:
            self.stacked_view.setCurrentWidget(self.mouse_view)
            self.mouse_view.update_from_mouse(dev)

    def _on_settings_changed(self):
        """Triggered when user modifies colors/effects in panel."""
        pass

    def _on_group_apply_requested(self, group_id: str):
        """Apply the whole composed frame (base effect + groups) to hardware."""
        if isinstance(self.current_device, KeyboardDevice):
            self._apply_keyboard(self.current_device)

    def _apply_keyboard(self, dev: KeyboardDevice):
        """Save and send in the background: a flash upload can take several seconds."""
        self.profile_mgr.save_device_state(dev)
        self.perm_banner.setText(f"⏳ Enviando a {dev.display_name}…")
        self.perm_banner.setStyleSheet("color: #d29922; font-weight: 500; font-size: 11px;")
        self.keyboard_panel.engine.push_hardware(immediate=True, device=dev)

    def _on_hardware_result(self, device_id: str, ok: bool):
        dev = next((d for d in self.devices if d.device_id == device_id), None)
        if dev is None:
            return
        if ok:
            self.perm_banner.setText(f"✅ {dev.display_name}: aplicado.")
            self.perm_banner.setStyleSheet("color: #3fb950; font-weight: 500; font-size: 11px;")
        else:
            self.perm_banner.setText(
                f"⚠️ {dev.display_name}: no se pudo escribir en {dev.hidraw_path}. "
                "Si persiste, revisa permisos udev o reconecta el teclado."
            )
            self.perm_banner.setStyleSheet("color: #f85149; font-weight: 500; font-size: 11px;")

    def _on_apply_clicked(self):
        """Commit current configuration to physical hardware."""
        if not self.current_device:
            return

        if isinstance(self.current_device, KeyboardDevice):
            self._apply_keyboard(self.current_device)
            return

        success = self.current_device.apply_lighting()
        if isinstance(self.current_device, MouseDevice):
            self.current_device.apply_dpi()
            self.current_device.apply_polling_rate()

        if success:
            self.profile_mgr.save_device_state(self.current_device)
            QMessageBox.information(
                self,
                "Configuración Aplicada",
                f"✅ Parámetros enviados con éxito a:\n{self.current_device.display_name}"
            )
        else:
            if not self.current_device.is_writable:
                QMessageBox.warning(
                    self,
                    "Permiso Requerido",
                    f"⚠️ No hay permisos de escritura en {self.current_device.hidraw_path}.\n\n"
                    "Para otorgar permisos permanentes sin contraseña ejecuta:\n"
                    "sudo ./scripts/install_udev.sh\n\n"
                    "Los cambios se mantendrán guardados en tu perfil."
                )
            else:
                QMessageBox.warning(
                    self,
                    "Aviso de Dispositivo",
                    "El comando se procesó, pero el dispositivo no devolvió confirmación directa."
                )

    def _on_profile_selected(self, profile_name: str):
        self.profile_mgr.set_active_profile_name(profile_name)
        data = self.profile_mgr.load_profile(profile_name)
        if data:
            self.profile_mgr.apply_profile_to_devices(data, self.devices, push_to_hardware=False)
            self.keyboard_panel.engine.set_keyboards(
                [d for d in self.devices if isinstance(d, KeyboardDevice)]
            )
            if self.current_device:
                self._on_device_selected(self.current_device.device_id)

    def _on_save_profile(self):
        cur_profile = self.combo_profiles.currentText() or "MiPerfil"
        # Persists everything: base group, custom groups (effect, color mode,
        # speed, brightness), zone colors, layout, DPI and polling rate.
        if self.profile_mgr.save_devices_to_profile(cur_profile, self.devices):
            QMessageBox.information(self, "Perfil Guardado", f"✅ Perfil '{cur_profile}' guardado correctamente.")
        else:
            QMessageBox.warning(self, "Perfil", f"No se pudo guardar el perfil '{cur_profile}'.")

    def _on_copy_udev_cmd(self):
        clip = QApplication.clipboard()
        cmd = "sudo cp scripts/99-omnirgb.rules /etc/udev/rules.d/ && sudo udevadm control --reload-rules && sudo udevadm trigger"
        clip.setText(cmd)
        QMessageBox.information(self, "Comando Copiado", f"Comando copiado al portapapeles:\n\n{cmd}")

    def closeEvent(self, event):
        self.keyboard_panel.engine.shutdown()
        super().closeEvent(event)

    def _poll_battery(self):
        for dev in self.devices:
            if isinstance(dev, MouseDevice):
                dev.refresh_battery()
                if self.current_device and self.current_device.device_id == dev.device_id:
                    self.mouse_view.update_from_mouse(dev)
