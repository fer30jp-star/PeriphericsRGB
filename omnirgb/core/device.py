"""
OmniRGB - Abstract Device Models
Standardized abstraction for gaming keyboards and mice.
"""

import os
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any, Tuple
from omnirgb.core.enums import (
    DeviceType, ConnectionType, LightingMode,
    KeyboardZone, RGBColor, DpiStage,
    MouseCapabilities, KeyboardCapabilities
)

class BaseDevice(ABC):
    """Base peripheral device class."""

    def __init__(
        self,
        device_id: str,
        name: str,
        device_type: DeviceType,
        vendor_id: int,
        product_id: int,
        hidraw_path: Optional[str] = None,
        connection_type: ConnectionType = ConnectionType.USB_WIRED,
        serial: str = ""
    ):
        self.device_id = device_id
        self.name = name
        self.custom_label = ""
        self.device_type = device_type
        self.vendor_id = vendor_id
        self.product_id = product_id
        self.hidraw_path = hidraw_path
        self.connection_type = connection_type
        self.serial = serial

        # State
        self.is_connected: bool = True
        self.lighting_mode: LightingMode = LightingMode.STATIC
        self.primary_color: RGBColor = RGBColor(0, 255, 200)
        self.brightness: int = 100  # Percentage 0-100
        self.speed: int = 50        # Percentage 0-100
        self.direction: int = 0     # 0: left-to-right, 1: right-to-left

    @property
    def display_name(self) -> str:
        if self.custom_label:
            return f"{self.custom_label} ({self.name})"
        return self.name

    @property
    def is_writable(self) -> bool:
        if not self.hidraw_path or not os.path.exists(self.hidraw_path):
            return False
        return os.access(self.hidraw_path, os.W_OK)

    @abstractmethod
    def apply_lighting(self) -> bool:
        """Commit current lighting settings to the physical hardware."""
        pass

    def to_dict(self) -> Dict[str, Any]:
        return {
            "device_id": self.device_id,
            "name": self.name,
            "custom_label": self.custom_label,
            "device_type": self.device_type.value,
            "vendor_id": hex(self.vendor_id),
            "product_id": hex(self.product_id),
            "hidraw_path": self.hidraw_path,
            "lighting_mode": self.lighting_mode.value,
            "primary_color": self.primary_color.to_hex(),
            "brightness": self.brightness,
            "speed": self.speed,
        }


class KeyboardDevice(BaseDevice):
    """Keyboard peripheral with per-key and sector RGB capabilities."""

    def __init__(
        self,
        device_id: str,
        name: str,
        vendor_id: int,
        product_id: int,
        hidraw_path: Optional[str] = None,
        connection_type: ConnectionType = ConnectionType.USB_WIRED,
        serial: str = ""
    ):
        super().__init__(
            device_id=device_id,
            name=name,
            device_type=DeviceType.KEYBOARD,
            vendor_id=vendor_id,
            product_id=product_id,
            hidraw_path=hidraw_path,
            connection_type=connection_type,
            serial=serial
        )
        self.capabilities = KeyboardCapabilities()

        # Sector lighting colors
        self.zone_colors: Dict[KeyboardZone, RGBColor] = {
            KeyboardZone.ALL: RGBColor(0, 255, 200),
            KeyboardZone.WASD: RGBColor(255, 0, 80),
            KeyboardZone.ARROWS: RGBColor(0, 150, 255),
            KeyboardZone.FUNCTION_ROW: RGBColor(120, 0, 255),
            KeyboardZone.ALPHANUMERIC: RGBColor(0, 255, 200),
            KeyboardZone.MODIFIERS: RGBColor(255, 140, 0),
            KeyboardZone.NUMPAD: RGBColor(0, 200, 100),
            KeyboardZone.SPACE_CLUSTER: RGBColor(255, 0, 200),
        }

        # Per-key custom colors map {KeyIdentifier: RGBColor}
        self.key_colors: Dict[str, RGBColor] = {}

    def set_zone_color(self, zone: KeyboardZone, color: RGBColor):
        self.zone_colors[zone] = color

    def set_key_color(self, key_code: str, color: RGBColor):
        self.key_colors[key_code] = color

    def apply_lighting(self) -> bool:
        """Override in hardware driver subclasses."""
        return True


class MouseDevice(BaseDevice):
    """Mouse peripheral with DPI, polling rate, battery, and lighting controls."""

    def __init__(
        self,
        device_id: str,
        name: str,
        vendor_id: int,
        product_id: int,
        hidraw_path: Optional[str] = None,
        connection_type: ConnectionType = ConnectionType.WIRELESS_DONGLE,
        serial: str = ""
    ):
        super().__init__(
            device_id=device_id,
            name=name,
            device_type=DeviceType.MOUSE,
            vendor_id=vendor_id,
            product_id=product_id,
            hidraw_path=hidraw_path,
            connection_type=connection_type,
            serial=serial
        )
        self.capabilities = MouseCapabilities()

        # Native features
        self.current_dpi: int = 1600
        self.active_stage_index: int = 1
        self.dpi_stages: List[DpiStage] = [
            DpiStage(stage_id=0, dpi=800, is_active=False),
            DpiStage(stage_id=1, dpi=1600, is_active=True),
            DpiStage(stage_id=2, dpi=3200, is_active=False),
            DpiStage(stage_id=3, dpi=6400, is_active=False),
        ]
        self.sniper_dpi: int = 400
        self.polling_rate: int = 1000  # Hz

        # Battery status
        self.battery_percent: Optional[int] = None
        self.battery_status: Optional[str] = None
        self.power_supply_path: Optional[str] = None

    def refresh_battery(self) -> Optional[int]:
        """Read real-time battery status from sysfs or HID++."""
        if self.power_supply_path and os.path.exists(self.power_supply_path):
            cap_file = os.path.join(self.power_supply_path, "capacity")
            status_file = os.path.join(self.power_supply_path, "status")
            try:
                if os.path.exists(cap_file):
                    with open(cap_file, "r") as f:
                        self.battery_percent = int(f.read().strip())
                if os.path.exists(status_file):
                    with open(status_file, "r") as f:
                        self.battery_status = f.read().strip()
                return self.battery_percent
            except Exception:
                pass
        return self.battery_percent

    def set_dpi(self, dpi: int) -> bool:
        """Set current active DPI."""
        self.current_dpi = max(self.capabilities.min_dpi, min(self.capabilities.max_dpi, dpi))
        if 0 <= self.active_stage_index < len(self.dpi_stages):
            self.dpi_stages[self.active_stage_index].dpi = self.current_dpi
        return self.apply_dpi()

    def set_polling_rate(self, rate_hz: int) -> bool:
        """Set report rate (125, 250, 500, 1000)."""
        if rate_hz in self.capabilities.polling_rates:
            self.polling_rate = rate_hz
            return self.apply_polling_rate()
        return False

    def apply_dpi(self) -> bool:
        """Override in hardware driver subclasses."""
        return True

    def apply_polling_rate(self) -> bool:
        """Override in hardware driver subclasses."""
        return True

    def apply_lighting(self) -> bool:
        """Override in hardware driver subclasses."""
        return True
