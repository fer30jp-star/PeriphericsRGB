"""
OmniRGB - Core Enums & Data Types
Defines peripheral device types, lighting effects, zones, and status.
"""

from enum import Enum, auto
from dataclasses import dataclass, field
from typing import List, Tuple, Dict, Any, Optional

class DeviceType(Enum):
    KEYBOARD = "keyboard"
    MOUSE = "mouse"
    COMBO = "combo"

class ConnectionType(Enum):
    USB_WIRED = "USB Cable"
    WIRELESS_DONGLE = "2.4GHz Wireless"
    BLUETOOTH = "Bluetooth"
    UNKNOWN = "Unknown"

class LightingMode(Enum):
    STATIC = "Static"
    BREATHING = "Breathing"
    COLOR_WAVE = "Color Wave"
    SPECTRUM_CYCLE = "Spectrum Cycle"
    REACTIVE_RIPPLE = "Reactive Ripple"
    REACTIVE_LINE = "Reactive Line"
    STARLIGHT = "Starlight"
    HURRICANE = "Hurricane"
    VISOR = "Visor"
    RAINBOW_CIRCLE = "Rainbow Circle"
    SECTORS = "Sector Lighting"
    CUSTOM_MATRIX = "Per-Key Custom"
    OFF = "Off"

class KeyboardZone(Enum):
    ALL = "all"
    WASD = "wasd"
    ARROWS = "arrows"
    NUMPAD = "numpad"
    FUNCTION_ROW = "fn_row"
    ALPHANUMERIC = "alpha"
    MODIFIERS = "modifiers"
    SPACE_CLUSTER = "space_cluster"
    SIDE_GLOW = "side_glow"

@dataclass
class RGBColor:
    r: int = 255
    g: int = 255
    b: int = 255

    @classmethod
    def from_hex(cls, hex_str: str) -> "RGBColor":
        hex_str = hex_str.lstrip("#")
        if len(hex_str) == 6:
            r = int(hex_str[0:2], 16)
            g = int(hex_str[2:4], 16)
            b = int(hex_str[4:6], 16)
            return cls(r, g, b)
        return cls(255, 255, 255)

    def to_hex(self) -> str:
        return f"#{self.r:02X}{self.g:02X}{self.b:02X}"

    def to_tuple(self) -> Tuple[int, int, int]:
        return (self.r, self.g, self.b)

@dataclass
class KeyGroup:
    id: str
    name: str
    color: RGBColor
    keys: List[str] = field(default_factory=list)
    effect: LightingMode = LightingMode.STATIC
    brightness: int = 100
    speed: int = 50
    is_base: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "color": self.color.to_hex(),
            "keys": list(self.keys),
            "effect": self.effect.value,
            "brightness": self.brightness,
            "speed": self.speed,
            "is_base": self.is_base
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "KeyGroup":
        color_val = data.get("color", "#00FF00")
        color = RGBColor.from_hex(color_val) if isinstance(color_val, str) else RGBColor(0, 255, 0)
        effect_val = data.get("effect", LightingMode.STATIC.value)
        try:
            effect = LightingMode(effect_val)
        except ValueError:
            effect = LightingMode.STATIC

        return cls(
            id=str(data.get("id", "")),
            name=str(data.get("name", "Grupo")),
            color=color,
            keys=[str(k) for k in data.get("keys", [])],
            effect=effect,
            brightness=int(data.get("brightness", 100)),
            speed=int(data.get("speed", 50)),
            is_base=bool(data.get("is_base", False))
        )

@dataclass
class DpiStage:
    stage_id: int
    dpi: int
    is_active: bool = False
    is_sniper: bool = False

@dataclass
class MouseCapabilities:
    has_rgb: bool = True
    supports_dpi: bool = True
    min_dpi: int = 100
    max_dpi: int = 25600
    dpi_step: int = 50
    supports_polling_rate: bool = True
    polling_rates: List[int] = field(default_factory=lambda: [125, 250, 500, 1000])
    supports_battery_report: bool = True
    has_onboard_profiles: bool = True
    num_zones: int = 1  # 1 for logo/status, 8 for lightsync strip

@dataclass
class KeyboardCapabilities:
    has_rgb: bool = True
    has_per_key: bool = True
    has_sectors: bool = True
    has_side_strips: bool = False
    brightness_levels: int = 5
    speed_levels: int = 5
    supported_modes: List[LightingMode] = field(default_factory=lambda: [
        LightingMode.STATIC,
        LightingMode.BREATHING,
        LightingMode.COLOR_WAVE,
        LightingMode.SPECTRUM_CYCLE,
        LightingMode.REACTIVE_RIPPLE,
        LightingMode.STARLIGHT,
        LightingMode.SECTORS,
        LightingMode.CUSTOM_MATRIX,
        LightingMode.OFF
    ])
