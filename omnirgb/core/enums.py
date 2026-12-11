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
    DIGITAL_RAIN = "Digital Rain"
    CLOUDS = "Clouds"
    METEOR = "Meteor"
    FLOWERS = "Flowers"
    ACCUMULATE = "Accumulate"
    SURMOUNT = "Surmount"
    BOTH_WAYS = "Both Ways"
    WINDING_PATHS = "Winding Paths"
    TRIAL_LIGHT = "Trial of Light"
    FAST_FURIOUS = "Fast & Furious"
    SECTORS = "Sector Lighting"
    CUSTOM_MATRIX = "Per-Key Custom"
    OFF = "Off"
    SOUND_REACTIVE = "Sound Reactive"

class ColorMode(Enum):
    SINGLE = "single"                          # Color fijo / personalizado
    MULTICOLOR_SIMULTANEOUS = "multicolor"     # Distintos colores al mismo tiempo / Onda multicolor
    COLOR_CYCLE = "cycle"                      # Ciclo cambiando de color en color de uno en uno
    RANDOM_COLORS = "random"                   # Colores aleatorios al momento en distintas teclas
    DUAL_PALETTE = "palette"                   # Paleta armónica bicolor
    SPECTRUM = "multicolor"                    # Alias retrocompatible para MULTICOLOR_SIMULTANEOUS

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
class ColorPreset:
    id: str
    name: str
    primary: RGBColor
    secondary: RGBColor
    description: str = ""

POPULAR_COLOR_PRESETS: List[ColorPreset] = [
    ColorPreset("matrix", "Matrix Cyber", RGBColor(0, 255, 65), RGBColor(0, 59, 0), "Verde Matrix fósforo digital"),
    ColorPreset("cyberpunk", "Cyberpunk Neon", RGBColor(0, 240, 255), RGBColor(255, 0, 85), "Cian Neón y Fucsia Eléctrico"),
    ColorPreset("synthwave", "Synthwave Sunset", RGBColor(157, 0, 255), RGBColor(255, 107, 0), "Púrpura y Naranja Atardecer"),
    ColorPreset("ocean", "Brisa Oceánica", RGBColor(0, 85, 255), RGBColor(0, 255, 200), "Azul Cobalto y Turquesa Menta"),
    ColorPreset("tokyo", "Tokyo Night", RGBColor(123, 44, 191), RGBColor(76, 201, 240), "Violeta Profundo y Azul Neón"),
    ColorPreset("fire_ice", "Fuego y Hielo", RGBColor(255, 30, 0), RGBColor(0, 229, 255), "Rojo Magma y Cian Glacial"),
    ColorPreset("solar", "Ámbar Solar", RGBColor(255, 183, 3), RGBColor(214, 40, 40), "Ámbar Radiante y Carmesí"),
    ColorPreset("sakura", "Sakura Dream", RGBColor(255, 117, 143), RGBColor(226, 175, 252), "Rosa Flor de Cerezo y Lavanda"),
    ColorPreset("emerald", "Esmeralda Dorada", RGBColor(6, 214, 160), RGBColor(255, 209, 102), "Verde Jade y Oro Cálido"),
]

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
class KeyGroup:
    """
    A layer of keys with its own, fully independent lighting settings.

    The base group (is_base=True, id "base_group") covers every key that does
    not belong to a custom group. Custom groups always have priority over it.
    """
    id: str
    name: str
    color: RGBColor
    keys: List[str] = field(default_factory=list)
    effect: LightingMode = LightingMode.STATIC
    brightness: int = 100
    speed: int = 50
    is_base: bool = False
    color_mode: ColorMode = ColorMode.SINGLE
    secondary_color: RGBColor = field(default_factory=lambda: RGBColor(255, 0, 85))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "color": self.color.to_hex(),
            "secondary_color": self.secondary_color.to_hex(),
            "keys": list(self.keys),
            "effect": self.effect.value,
            "color_mode": self.color_mode.value,
            "brightness": self.brightness,
            "speed": self.speed,
            "is_base": self.is_base
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "KeyGroup":
        color_val = data.get("color", "#00FF00")
        color = RGBColor.from_hex(color_val) if isinstance(color_val, str) else RGBColor(0, 255, 0)
        sec_val = data.get("secondary_color", "#FF0055")
        secondary = RGBColor.from_hex(sec_val) if isinstance(sec_val, str) else RGBColor(255, 0, 85)
        effect_val = data.get("effect", LightingMode.STATIC.value)
        try:
            effect = LightingMode(effect_val)
        except ValueError:
            effect = LightingMode.STATIC
        try:
            color_mode = ColorMode(data.get("color_mode", ColorMode.SINGLE.value))
        except ValueError:
            color_mode = ColorMode.SINGLE

        return cls(
            id=str(data.get("id", "")),
            name=str(data.get("name", "Grupo")),
            color=color,
            keys=[str(k) for k in data.get("keys", [])],
            effect=effect,
            brightness=int(data.get("brightness", 100)),
            speed=int(data.get("speed", 50)),
            is_base=bool(data.get("is_base", False)),
            color_mode=color_mode,
            secondary_color=secondary,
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
        LightingMode.RAINBOW_CIRCLE,
        LightingMode.DIGITAL_RAIN,
        LightingMode.CLOUDS,
        LightingMode.METEOR,
        LightingMode.FLOWERS,
        LightingMode.ACCUMULATE,
        LightingMode.SURMOUNT,
        LightingMode.BOTH_WAYS,
        LightingMode.WINDING_PATHS,
        LightingMode.TRIAL_LIGHT,
        LightingMode.FAST_FURIOUS,
        LightingMode.REACTIVE_RIPPLE,
        LightingMode.REACTIVE_LINE,
        LightingMode.STARLIGHT,
        LightingMode.HURRICANE,
        LightingMode.VISOR,
        LightingMode.SECTORS,
        LightingMode.CUSTOM_MATRIX,
        LightingMode.OFF,
        LightingMode.SOUND_REACTIVE
    ])
