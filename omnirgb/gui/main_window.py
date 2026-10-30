"""
OmniRGB - Main Application Window
Central dashboard uniting keyboards, mice, profiles, and RGB controls.
"""

from typing import List, Optional
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QComboBox, QFrame, QMessageBox,
    QStackedWidget, QSplitter, QApplication, QTabWidget
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon, QClipboard

from omnirgb.core.device import BaseDevice, KeyboardDevice, MouseDevice
from omnirgb.core.enums import DeviceType, KeyboardZone, RGBColor, LightingMode
from omnirgb.core.detector import PeripheralDetector
from omnirgb.core.profile import ProfileManager
from omnirgb.gui.widgets.device_selector import DeviceSelectorWidget
from omnirgb.gui.widgets.keyboard_view import VisualKeyboardView
from omnirgb.gui.widgets.mouse_view import MouseNativeView
from omnirgb.gui.widgets.color_picker import ColorPickerWidget
from omnirgb.gui.widgets.effects_panel import EffectsPanelWidget
from omnirgb.gui.widgets.groups_panel import GroupsPanelWidget

class MainWindow(QMainWindow):
    """Main GUI Window for OmniRGB."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("OmniRGB — Controlador Universal de Teclados y Ratones")
        self.resize(1180, 760)
        self.setMinimumSize(960, 640)

        self.profile_mgr = ProfileManager()
        self.devices: List[BaseDevice] = []
        self.current_device: Optional[BaseDevice] = None

        self._init_ui()
        self._refresh_hardware()

        # Timer for polling mouse battery
        self.battery_timer = QTimer(self)
        self.battery_timer.timeout.connect(self._poll_battery)
        self.battery_timer.start(10000) # every 10s

    def _init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(16, 14, 16, 14)
        main_layout.setSpacing(12)

        # 1. Top Bar: App Title + Profiles
        top_bar = QHBoxLayout()
        top_bar.setSpacing(12)

        lbl_logo = QLabel("⚡ OmniRGB")
        lbl_logo.setObjectName("header_title")
        top_bar.addWidget(lbl_logo)

        lbl_sub = QLabel("Universal Peripheral Hub")
        lbl_sub.setStyleSheet("color: #8b949e; font-size: 11px;")
        top_bar.addWidget(lbl_sub)

        top_bar.addStretch()

        # Profiles Selector
        lbl_profile = QLabel("Perfil:")
        lbl_profile.setStyleSheet("color: #8b949e; font-weight: bold;")
        self.combo_profiles = QComboBox()
        self.combo_profiles.setMinimumWidth(160)
        for p in self.profile_mgr.list_profiles():
            self.combo_profiles.addItem(p)
        active_prof = self.profile_mgr.get_active_profile_name()
        if active_prof in [self.combo_profiles.itemText(i) for i in range(self.combo_profiles.count())]:
            self.combo_profiles.setCurrentText(active_prof)
        self.combo_profiles.currentTextChanged.connect(self._on_profile_selected)

        top_bar.addWidget(lbl_profile)
        top_bar.addWidget(self.combo_profiles)

        btn_save_profile = QPushButton("💾 Guardar Perfil")
        btn_save_profile.clicked.connect(self._on_save_profile)
        top_bar.addWidget(btn_save_profile)

        btn_rescan = QPushButton("🔄 Buscar Hardware")
        btn_rescan.clicked.connect(self._refresh_hardware)
        top_bar.addWidget(btn_rescan)

        main_layout.addLayout(top_bar)

        # 2. Main Content Splitter (Sidebar + Central Visualizer + Controls)
        content_layout = QHBoxLayout()
        content_layout.setSpacing(14)

        # Left: Device Selector Sidebar
        self.device_sidebar = DeviceSelectorWidget()
        self.device_sidebar.setFixedWidth(270)
        self.device_sidebar.device_selected.connect(self._on_device_selected)
        content_layout.addWidget(self.device_sidebar)

        # Center: Dynamic Device Visualizer
        center_frame = QFrame()
        center_frame.setStyleSheet("background-color: #161b22; border: 1px solid #30363d; border-radius: 8px;")
        center_layout = QVBoxLayout(center_frame)
        center_layout.setContentsMargins(14, 12, 14, 12)

        # Device Header
        self.lbl_selected_title = QLabel("Dispositivo Seleccionado")
        self.lbl_selected_title.setObjectName("device_title")
        self.lbl_selected_info = QLabel("Cargando...")
        self.lbl_selected_info.setStyleSheet("color: #8b949e; font-size: 11px;")
        center_layout.addWidget(self.lbl_selected_title)
        center_layout.addWidget(self.lbl_selected_info)

        # Stacked view: Keyboard or Mouse
        self.stacked_view = QStackedWidget()
        self.kbd_view = VisualKeyboardView()
        self.kbd_view.zone_selected.connect(self._on_zone_selected)
        self.kbd_view.key_clicked.connect(self._on_key_clicked)
        self.kbd_view.key_toggled.connect(self._on_key_toggled)
        self.mouse_view = MouseNativeView()

        self.stacked_view.addWidget(self.kbd_view)
        self.stacked_view.addWidget(self.mouse_view)
        center_layout.addWidget(self.stacked_view)

        content_layout.addWidget(center_frame, stretch=1)

        # Right: RGB & Dynamics Controls with Tabs
        right_panel = QFrame()
        right_panel.setFixedWidth(340)
        right_panel.setStyleSheet("background-color: #161b22; border: 1px solid #30363d; border-radius: 8px;")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(10, 10, 10, 10)
        right_layout.setSpacing(10)

        # Tab widget for switching between Groups and Light Effects
        self.right_tabs = QTabWidget()
        self.right_tabs.setStyleSheet("""
            QTabWidget::pane {
                border: 1px solid #30363d;
                background-color: #161b22;
                border-radius: 6px;
            }
            QTabBar::tab {
                background-color: #0d1117;
                color: #8b949e;
                border: 1px solid #30363d;
                border-bottom: none;
                padding: 6px 10px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                margin-right: 2px;
                font-size: 11px;
                font-weight: bold;
            }
            QTabBar::tab:selected {
                background-color: #161b22;
                color: #58a6ff;
                border-bottom: 2px solid #58a6ff;
            }
        """)

        # Tab 1: Groups Panel (Keyboards)
        self.groups_panel = GroupsPanelWidget()
        self.groups_panel.general_color_changed.connect(self._on_general_color_changed)
        self.groups_panel.groups_updated.connect(self._on_groups_updated)
        self.groups_panel.active_group_changed.connect(self.kbd_view.set_active_group_id)
        self.right_tabs.addTab(self.groups_panel, "🎨 Grupos")

        # Tab 2: Effects Panel
        tab_effects = QWidget()
        layout_effects = QVBoxLayout(tab_effects)
        layout_effects.setContentsMargins(8, 8, 8, 8)
        layout_effects.setSpacing(12)

        self.effects_panel = EffectsPanelWidget()
        self.effects_panel.mode_changed.connect(self._on_mode_changed)
        self.effects_panel.brightness_changed.connect(self._on_brightness_changed)
        self.effects_panel.speed_changed.connect(self._on_speed_changed)
        self.effects_panel.direction_changed.connect(self._on_direction_changed)
        layout_effects.addWidget(self.effects_panel)

        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("color: #30363d;")
        layout_effects.addWidget(sep)

        self.color_picker = ColorPickerWidget()
        self.color_picker.color_changed.connect(self._on_color_changed)
        layout_effects.addWidget(self.color_picker)
        layout_effects.addStretch()

        self.right_tabs.addTab(tab_effects, "✨ Efectos")
        right_layout.addWidget(self.right_tabs)

        content_layout.addWidget(right_panel)
        main_layout.addLayout(content_layout, stretch=1)

        # 3. Bottom Action Bar & Permission Notice
        bottom_layout = QHBoxLayout()
        bottom_layout.setSpacing(12)

        # Permission Banner
        self.perm_banner = QLabel("⚠️ Requiere permisos udev para enviar comandos directos al hardware.")
        self.perm_banner.setStyleSheet("color: #d29922; font-weight: 500;")
        self.btn_copy_udev = QPushButton("Copiar Comando de Permisos")
        self.btn_copy_udev.clicked.connect(self._on_copy_udev_cmd)

        bottom_layout.addWidget(self.perm_banner)
        bottom_layout.addWidget(self.btn_copy_udev)
        bottom_layout.addStretch()

        # Apply Button
        self.btn_apply = QPushButton("⚡ APLICAR A HARDWARE")
        self.btn_apply.setObjectName("btn_primary")
        self.btn_apply.setFixedHeight(38)
        self.btn_apply.clicked.connect(self._on_apply_clicked)
        bottom_layout.addWidget(self.btn_apply)

        main_layout.addLayout(bottom_layout)

    def _refresh_hardware(self):
        """Scan system and refresh device list."""
        self.devices = PeripheralDetector.scan()
        self.profile_mgr.load_active_profile_to_devices(self.devices)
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

        # Update permission banner
        if dev.is_writable:
            self.perm_banner.setText("✅ Hardware listo y con permisos de escritura completos.")
            self.perm_banner.setStyleSheet("color: #3fb950; font-weight: 500;")
            self.btn_copy_udev.setVisible(False)
        else:
            self.perm_banner.setText("⚠️ Para acceso directo sin 'sudo': ejecuta 'sudo ./scripts/install_udev.sh'")
            self.perm_banner.setStyleSheet("color: #d29922; font-weight: 500;")
            self.btn_copy_udev.setVisible(True)

        # Switch view
        if dev.device_type == DeviceType.KEYBOARD:
            self.stacked_view.setCurrentWidget(self.kbd_view)
            self.right_tabs.setTabVisible(0, True)
            self.right_tabs.setCurrentIndex(0)
            self.groups_panel.set_device(dev)
            self.kbd_view.set_layout_for_device(dev.display_name)
            self.kbd_view.update_keyboard_colors(dev)
        else:
            self.stacked_view.setCurrentWidget(self.mouse_view)
            self.right_tabs.setTabVisible(0, False)
            self.right_tabs.setCurrentIndex(1)
            self.mouse_view.update_from_mouse(dev)

        # Update effects and color picker
        self.effects_panel.set_mode(dev.lighting_mode)
        self.effects_panel.set_brightness(dev.brightness)
        self.effects_panel.set_speed(dev.speed)
        self.color_picker.set_color(dev.primary_color)

    def _on_general_color_changed(self, color: RGBColor):
        if isinstance(self.current_device, KeyboardDevice):
            self.current_device.primary_color = color
            self.color_picker.set_color(color)
            self.kbd_view.update_keyboard_colors(self.current_device)
            self.current_device.apply_lighting()

    def _on_groups_updated(self):
        if isinstance(self.current_device, KeyboardDevice):
            self.kbd_view.update_keyboard_colors(self.current_device)
            self.current_device.apply_lighting()

    def _on_key_toggled(self, key_id: str):
        if isinstance(self.current_device, KeyboardDevice):
            self.groups_panel.update_ui_from_device()
            self.current_device.apply_lighting()

    def _on_zone_selected(self, zone: KeyboardZone):
        if isinstance(self.current_device, KeyboardDevice):
            self.current_device.lighting_mode = LightingMode.SECTORS
            self.effects_panel.set_mode(LightingMode.SECTORS)
            self.current_device.set_zone_color(zone, self.color_picker.current_color)
            self.kbd_view.update_keyboard_colors(self.current_device)

    def _on_key_clicked(self, label: str, zone: KeyboardZone):
        if isinstance(self.current_device, KeyboardDevice):
            self.current_device.lighting_mode = LightingMode.SECTORS
            self.effects_panel.set_mode(LightingMode.SECTORS)
            self.current_device.set_zone_color(zone, self.color_picker.current_color)
            self.kbd_view.update_keyboard_colors(self.current_device)

    def _on_color_changed(self, color: RGBColor):
        if not self.current_device:
            return
        self.current_device.primary_color = color
        if isinstance(self.current_device, KeyboardDevice):
            self.groups_panel.update_ui_from_device()
            self.kbd_view.update_keyboard_colors(self.current_device)

    def _on_mode_changed(self, mode: LightingMode):
        if self.current_device:
            self.current_device.lighting_mode = mode
            if isinstance(self.current_device, KeyboardDevice):
                self.kbd_view.update_keyboard_colors(self.current_device)

    def _on_brightness_changed(self, val: int):
        if self.current_device:
            self.current_device.brightness = val

    def _on_speed_changed(self, val: int):
        if self.current_device:
            self.current_device.speed = val

    def _on_direction_changed(self, val: int):
        if self.current_device:
            self.current_device.direction = val

    def _on_apply_clicked(self):
        """Commit current configuration to physical hardware."""
        if not self.current_device:
            return

        success = self.current_device.apply_lighting()
        if isinstance(self.current_device, MouseDevice):
            self.current_device.apply_dpi()
            self.current_device.apply_polling_rate()

        if success:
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
            self.profile_mgr.apply_profile_to_devices(data, self.devices)
            if self.current_device:
                self._on_device_selected(self.current_device.device_id)

    def _on_save_profile(self):
        cur_profile = self.combo_profiles.currentText()
        if not cur_profile:
            cur_profile = "MiPerfil"

        # Build data
        data = {
            "name": cur_profile,
            "description": "Perfil personalizado por usuario",
            "devices": {}
        }
        for dev in self.devices:
            key = None
            if "royuan" in dev.device_id:
                key = "royuan"
            elif "evision" in dev.device_id:
                key = "evision"
            elif "logitech" in dev.device_id:
                key = "logitech"

            if key:
                data["devices"][key] = {
                    "lighting_mode": dev.lighting_mode.value,
                    "primary_color": dev.primary_color.to_hex(),
                    "brightness": dev.brightness,
                    "speed": dev.speed
                }
                if isinstance(dev, KeyboardDevice):
                    data["devices"][key]["groups"] = {
                        gid: g.to_dict() for gid, g in dev.groups.items()
                    }
                    data["devices"][key]["zone_colors"] = {
                        z.value: c.to_hex() for z, c in dev.zone_colors.items()
                    }
                elif isinstance(dev, MouseDevice):
                    data["devices"][key]["dpi"] = dev.current_dpi
                    data["devices"][key]["polling_rate"] = dev.polling_rate

        self.profile_mgr.save_profile(cur_profile, data)
        QMessageBox.information(self, "Perfil Guardado", f"✅ Perfil '{cur_profile}' guardado correctamente.")

    def _on_copy_udev_cmd(self):
        clip = QApplication.clipboard()
        cmd = "sudo cp scripts/99-omnirgb.rules /etc/udev/rules.d/ && sudo udevadm control --reload-rules && sudo udevadm trigger"
        clip.setText(cmd)
        QMessageBox.information(self, "Comando Copiado", f"Comando copiado al portapapeles:\n\n{cmd}")

    def _poll_battery(self):
        """Periodically refresh battery levels."""
        for dev in self.devices:
            if isinstance(dev, MouseDevice):
                dev.refresh_battery()
                if self.current_device and self.current_device.device_id == dev.device_id:
                    self.mouse_view.update_from_mouse(dev)
