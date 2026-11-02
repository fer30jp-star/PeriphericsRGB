"""
OmniRGB - Abstract Device Models
Standardized abstraction for gaming keyboards and mice.
"""

import os
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any, Tuple
from omnirgb.core.enums import (
    DeviceType, ConnectionType, LightingMode, ColorMode,
    KeyboardZone, RGBColor, KeyGroup, DpiStage,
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
        self.secondary_color: RGBColor = RGBColor(255, 0, 85)
        self.color_mode: ColorMode = ColorMode.SINGLE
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
            "secondary_color": self.secondary_color.to_hex(),
            "color_mode": self.color_mode.value,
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

        # Custom Key Groups {group_id: KeyGroup}
        self.groups: Dict[str, KeyGroup] = {}

        # Audio-reactive (Sound Reactive) engine state: smoothed 0..1 level
        self.audio_level: float = 0.0

    def get_base_group(self) -> KeyGroup:
        """Get or initialize the base group (Grupo 1: Todo el Teclado)."""
        if "base_group" not in self.groups:
            self.groups["base_group"] = KeyGroup(
                id="base_group",
                name="Grupo 1 (Todo el Teclado)",
                color=self.primary_color,
                effect=self.lighting_mode,
                brightness=self.brightness,
                speed=self.speed,
                is_base=True,
                keys=[]
            )
        return self.groups["base_group"]

    def create_group(
        self,
        name: str,
        color: RGBColor,
        keys: Optional[List[str]] = None,
        effect: LightingMode = LightingMode.STATIC
    ) -> KeyGroup:
        """Create a new custom key group. Enforces key exclusivity across custom groups."""
        import uuid
        group_id = f"group_{uuid.uuid4().hex[:8]}"
        group = KeyGroup(
            id=group_id,
            name=name,
            color=color,
            keys=[],
            effect=effect,
            brightness=self.brightness,
            speed=self.speed,
            is_base=False
        )
        self.groups[group_id] = group
        if keys:
            for k in keys:
                self.add_key_to_group(group_id, k)
        return group

    def delete_group(self, group_id: str) -> bool:
        """Delete a key group by ID (base_group cannot be deleted)."""
        if group_id == "base_group":
            return False
        if group_id in self.groups:
            del self.groups[group_id]
            return True
        return False

    def add_key_to_group(self, group_id: str, key_id: str):
        """
        Add a key to a specific group.
        Enforces mutual exclusivity: if key_id is in any other custom group, it is removed from that group.
        """
        if group_id not in self.groups or group_id == "base_group":
            return
        # Remove from any other custom group
        for gid, grp in self.groups.items():
            if gid != group_id and not grp.is_base and key_id in grp.keys:
                grp.keys.remove(key_id)
        # Add to target group if not already present
        if key_id not in self.groups[group_id].keys:
            self.groups[group_id].keys.append(key_id)

    def remove_key_from_group(self, group_id: str, key_id: str):
        """Remove a key from a group."""
        if group_id in self.groups and key_id in self.groups[group_id].keys:
            self.groups[group_id].keys.remove(key_id)

    def toggle_key_in_group(self, group_id: str, key_id: str):
        """Toggle key in group: if it is in the group, remove it. Otherwise add it (and remove from others)."""
        if group_id not in self.groups or group_id == "base_group":
            return
        if key_id in self.groups[group_id].keys:
            self.remove_key_from_group(group_id, key_id)
        else:
            self.add_key_to_group(group_id, key_id)

    def get_group_for_key(self, key_id: str) -> Optional[KeyGroup]:
        """Find which custom group a key belongs to, if any."""
        for grp in self.groups.values():
            if not grp.is_base and key_id in grp.keys:
                return grp
        return None

    def get_effective_key_color(self, key_id: str) -> RGBColor:
        """
        Priority Rule:
        If key_id has an explicit per-key color override (key_colors), use it.
        Else, if key_id belongs to a custom group, that group's color has absolute priority.
        Otherwise, returns self.primary_color (general keyboard color / Grupo 1).
        """
        key_override = self.key_colors.get(key_id)
        if key_override is not None:
            return key_override
        grp = self.get_group_for_key(key_id)
        if grp:
            return grp.color
        return self.primary_color

    def get_effective_color_map(self, all_keys: List[str]) -> Dict[str, RGBColor]:
        """Returns a dict mapping every key to its effective color."""
        return {k: self.get_effective_key_color(k) for k in all_keys}

    def to_dict(self) -> Dict[str, Any]:
        data = super().to_dict()
        data["groups"] = {gid: g.to_dict() for gid, g in self.groups.items()}
        data["zone_colors"] = {z.value: c.to_hex() for z, c in self.zone_colors.items()}
        return data

    def set_zone_color(self, zone: KeyboardZone, color: RGBColor):
        self.zone_colors[zone] = color

    def set_key_color(self, key_code: str, color: RGBColor):
        self.key_colors[key_code] = color

    def apply_lighting(self, target_group_id: Optional[str] = None) -> bool:
        """Override in hardware driver subclasses."""
        return True

    def get_ordered_key_ids_bottom_to_top(self) -> List[str]:
        """
        Returns the keyboard key IDs ordered from bottom row to top row
        (physical Y axis: bottom-most key first). Used for effects that must
        travel spatially, e.g. the audio reactive wave moving upwards.
        """
        from omnirgb.core.layout import get_all_keys_in_layout, FULL_104_LAYOUT
        keys = [k.id for k in get_all_keys_in_layout(FULL_104_LAYOUT)]
        return list(reversed(keys))

    def get_audio_wave_colors(self, level: Optional[float] = None) -> Dict[str, RGBColor]:
        """
        Computes the per-key colors for the Sound Reactive (audio) effect.
        The wave travels from the bottom row towards the top row as the sound
        level (0.0 - 1.0) increases, and each lit key's intensity is relative
        to the current sound level.
        """
        lvl = self.audio_level if level is None else float(level)
        lvl = max(0.0, min(1.0, lvl))
        ordered = self.get_ordered_key_ids_bottom_to_top()
        n = len(ordered)
        colors: Dict[str, RGBColor] = {}
        if n == 0:
            return colors
        denom = max(n - 1, 1)
        base = self.primary_color
        for idx, kid in enumerate(ordered):
            v = idx / denom  # 0.0 = bottom row, 1.0 = top row
            lit = lvl if v <= lvl else 0.0
            if lit <= 0.0:
                continue
            intensity = min(lvl, 1.0)
            colors[kid] = RGBColor(
                r=int(base.r * intensity),
                g=int(base.g * intensity),
                b=int(base.b * intensity),
            )
        return colors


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
