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

LEDMAPS_DIR = os.path.expanduser("~/.config/omnirgb/ledmaps")


def _ledmap_path(vendor_id: int, product_id: int, layout_id: Optional[str] = None) -> str:
    suffix = f"_{layout_id}" if layout_id else ""
    return os.path.join(LEDMAPS_DIR, f"{vendor_id:04x}_{product_id:04x}{suffix}.json")


def load_calibrated_led_map(vendor_id: int, product_id: int,
                            layout_id: Optional[str] = None) -> Dict[str, int]:
    """
    Load a user calibration {key_id: led_index} written by the calibration
    wizard / `omnirgb calibrate`. Calibrations are stored per layout module;
    a legacy per-device file (no layout) is used as fallback.
    """
    import json
    for path in ([_ledmap_path(vendor_id, product_id, layout_id)] if layout_id else []) + \
            [_ledmap_path(vendor_id, product_id)]:
        if not os.path.exists(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return {str(k): int(v) for k, v in data.get("keys", {}).items()}
        except Exception:
            return {}
    return {}


def save_calibrated_led_map(vendor_id: int, product_id: int, mapping: Dict[str, int],
                            layout_id: Optional[str] = None) -> str:
    import json
    os.makedirs(LEDMAPS_DIR, exist_ok=True)
    path = _ledmap_path(vendor_id, product_id, layout_id)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"vendor_id": hex(vendor_id), "product_id": hex(product_id),
                   "layout": layout_id, "keys": mapping}, f, indent=2)
    return path


QUIRKS_DIR = os.path.expanduser("~/.config/omnirgb/quirks")


def load_device_quirks(vendor_id: int, product_id: int) -> Dict[str, Any]:
    """
    Small per-model facts that must survive restarts, e.g. a digest of the picture
    already stored in the keyboard's flash, or {"perkey": false} to turn per-key
    output off for a model where it misbehaves.
    """
    import json
    path = os.path.join(QUIRKS_DIR, f"{vendor_id:04x}_{product_id:04x}.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_device_quirks(vendor_id: int, product_id: int, quirks: Dict[str, Any]) -> str:
    import json
    os.makedirs(QUIRKS_DIR, exist_ok=True)
    path = os.path.join(QUIRKS_DIR, f"{vendor_id:04x}_{product_id:04x}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(quirks, f, indent=2)
    return path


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

        # Serializes multi-packet HID transactions (GUI thread vs. streamer)
        import threading
        self.hw_lock = threading.RLock()

    @property
    def display_name(self) -> str:
        if self.custom_label:
            return f"{self.custom_label} ({self.name})"
        return self.name

    @property
    def is_writable(self) -> bool:
        from omnirgb.core.hidio import node_writable
        return node_writable(self.hidraw_path)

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
    """
    Keyboard peripheral with per-key and sector RGB capabilities.

    Lighting state model
    --------------------
    * The base group ("base_group") is the SINGLE source of truth for the
      whole-keyboard effect. `lighting_mode`, `primary_color`, `secondary_color`,
      `color_mode`, `brightness` and `speed` are properties that read/write it,
      so the old duplicated fields can no longer drift apart.
    * Custom groups are independent layers with priority over the base group.
    * `key_colors` holds explicit per-key overrides (highest priority).

    Hardware output strategy (see `hardware_strategy()`)
    ----------------------------------------------------
    * No custom group with keys  -> native firmware effect (`apply_native`).
    * Custom groups + driver with per-key support -> the frame is composed in
      software (omnirgb.core.effects) and sent with `send_key_colors`, either
      once (snapshot) or continuously (live streaming, opt-in).
    * Custom groups + driver WITHOUT per-key support -> native base effect;
      groups are only visible in the GUI preview.
    """

    BASE_GROUP_ID = "base_group"

    # ---- Per-key capabilities: drivers override these ----
    supports_per_key: bool = False
    per_key_note: str = (
        "El protocolo de color por tecla de este teclado aún no está implementado; "
        "los grupos solo se ven en la vista previa."
    )
    max_stream_fps: int = 0           # Upper bound for live animation streaming
    led_count: int = 0                # Size of the driver's per-LED index space
    led_probe_safe: bool = True       # Lighting LEDs one by one does no harm (no flash wear)
    DRIVER_LED_MAP: Dict[str, int] = {}   # Default key -> LED index for this firmware
    default_layout: str = "full_104"  # Layout module id (omnirgb.core.layout registry)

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
        # Must exist BEFORE BaseDevice.__init__ assigns the lighting properties
        self.groups: Dict[str, KeyGroup] = {}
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

        # Sector lighting colors (used by the SECTORS effect)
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

        # Per-key explicit color overrides {KeyIdentifier: RGBColor} (top priority)
        self.key_colors: Dict[str, RGBColor] = {}

        # Audio-reactive (Sound Reactive) engine state: smoothed 0..1 level
        self.audio_level: float = 0.0

        # Physical layout module used for rendering and LED mapping. A layout
        # registered for this VID:PID (e.g. redragon_k585) wins over the default.
        from omnirgb.core.layout import default_layout_for
        self.layout_id: str = default_layout_for(vendor_id, product_id) or self.default_layout

        # User opt-in: stream animated frames continuously to the keyboard
        self.stream_enabled: bool = False

        self._last_rebind_attempt: float = 0.0
        self._quirks: Optional[Dict[str, Any]] = None

    # ------------------------------------------------------------------
    # Base group = single source of truth for whole-keyboard settings
    # ------------------------------------------------------------------
    def get_base_group(self) -> KeyGroup:
        """Get or initialize the base group (Todo el Teclado)."""
        grp = self.groups.get(self.BASE_GROUP_ID)
        if grp is None:
            grp = KeyGroup(
                id=self.BASE_GROUP_ID,
                name="Todo el Teclado",
                color=RGBColor(0, 255, 200),
                effect=LightingMode.STATIC,
                is_base=True,
                keys=[],
            )
            self.groups[self.BASE_GROUP_ID] = grp
        return grp

    @property
    def lighting_mode(self) -> LightingMode:
        return self.get_base_group().effect

    @lighting_mode.setter
    def lighting_mode(self, value: LightingMode):
        self.get_base_group().effect = value

    @property
    def primary_color(self) -> RGBColor:
        return self.get_base_group().color

    @primary_color.setter
    def primary_color(self, value: RGBColor):
        self.get_base_group().color = value

    @property
    def secondary_color(self) -> RGBColor:
        return self.get_base_group().secondary_color

    @secondary_color.setter
    def secondary_color(self, value: RGBColor):
        self.get_base_group().secondary_color = value

    @property
    def color_mode(self) -> ColorMode:
        return self.get_base_group().color_mode

    @color_mode.setter
    def color_mode(self, value: ColorMode):
        self.get_base_group().color_mode = value

    @property
    def brightness(self) -> int:
        return self.get_base_group().brightness

    @brightness.setter
    def brightness(self, value: int):
        self.get_base_group().brightness = int(value)

    @property
    def speed(self) -> int:
        return self.get_base_group().speed

    @speed.setter
    def speed(self, value: int):
        self.get_base_group().speed = int(value)

    # ------------------------------------------------------------------
    # Groups
    # ------------------------------------------------------------------
    def custom_groups(self) -> List[KeyGroup]:
        return [g for g in self.groups.values() if not g.is_base]

    def has_active_groups(self) -> bool:
        """True if at least one custom group owns keys (needs per-key output)."""
        return any(g.keys for g in self.custom_groups())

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
        base = self.get_base_group()
        group = KeyGroup(
            id=group_id,
            name=name,
            color=color,
            keys=[],
            effect=effect,
            brightness=base.brightness,
            speed=base.speed,
            is_base=False,
            color_mode=ColorMode.SINGLE,
            secondary_color=base.secondary_color,
        )
        self.groups[group_id] = group
        if keys:
            for k in keys:
                self.add_key_to_group(group_id, k)
        return group

    def delete_group(self, group_id: str) -> bool:
        """Delete a key group by ID (base_group cannot be deleted)."""
        if group_id == self.BASE_GROUP_ID:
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
        if group_id not in self.groups or group_id == self.BASE_GROUP_ID:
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
        if group_id not in self.groups or group_id == self.BASE_GROUP_ID:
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
        Static priority rule (ignores animation):
        per-key override > custom group color > base (general keyboard) color.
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

    # ------------------------------------------------------------------
    # Rendering (software compositor)
    # ------------------------------------------------------------------
    @property
    def layout_name(self) -> str:
        """Backwards-compatible alias of layout_id."""
        return self.layout_id

    @layout_name.setter
    def layout_name(self, value: str):
        from omnirgb.core.layout import get_layout
        self.layout_id = get_layout(value).id

    def layout(self):
        from omnirgb.core.layout import get_layout
        return get_layout(self.layout_id)

    def layout_definition(self):
        return self.layout().rows

    def layout_geometry(self):
        from omnirgb.core.effects import layout_geometry
        return layout_geometry(self.layout_definition())

    def render_frame(self, t: float = 0.0, audio_level: Optional[float] = None) -> Dict[str, RGBColor]:
        """Compose the colors of every key at time t (groups have priority)."""
        from omnirgb.core.effects import render_frame
        return render_frame(self, self.layout_geometry(), t, audio_level)

    def render_snapshot(self) -> Dict[str, RGBColor]:
        """One deterministic still frame, for keyboards that cannot animate per key."""
        from omnirgb.core.effects import render_frame
        return render_frame(self, self.layout_geometry(), 0.0, 0.0, snapshot=True)

    def frame_is_animated(self) -> bool:
        from omnirgb.core.effects import frame_is_animated
        return frame_is_animated(self)

    # ------------------------------------------------------------------
    # Hardware output
    # ------------------------------------------------------------------
    def hardware_strategy(self) -> str:
        """
        "native"            -> firmware effect for the whole board (no groups)
        "per_key_snapshot"  -> software frame sent once per change
        "per_key_stream"    -> software frames streamed continuously
        "preview_only"      -> groups exist but the driver cannot do per-key
        """
        if not self.has_active_groups():
            return "native"
        if not self.per_key_usable():
            return "preview_only"
        if self.always_streams():
            return "per_key_stream"
        if self.stream_enabled and self.max_stream_fps > 0 and self.frame_is_animated():
            return "per_key_stream"
        return "per_key_snapshot"

    def apply_lighting(self, target_group_id: Optional[str] = None, t: float = 0.0) -> bool:
        """
        Commit the current lighting state to the hardware.

        `target_group_id` is accepted for backwards compatibility but no longer
        changes the result: groups are layers of ONE composed frame, so applying
        "a group" means applying the whole frame where that group has priority.
        """
        if self.has_active_groups() and self.per_key_usable():
            if self.hardware_strategy() == "per_key_stream":
                return self.send_key_colors(self.render_frame(t))
            return self.send_key_colors(self.render_snapshot())
        return self.apply_native()

    def apply_native(self) -> bool:
        """Send the base group as a native firmware effect. Override in drivers."""
        return True

    def per_key_usable(self) -> bool:
        """The driver implements per-key colors and the hardware test did not rule them out."""
        return self.supports_per_key and self.quirks().get("perkey", True) not in (None, False)

    def quirks(self) -> Dict[str, Any]:
        if self._quirks is None:
            self._quirks = load_device_quirks(self.vendor_id, self.product_id)
        return self._quirks

    def led_index_map(self) -> Dict[str, int]:
        """
        Key -> LED index, resolved in layers:
        driver default map < layout module "leds" < user calibration.
        """
        layout = self.layout()
        mapping = {} if layout.leds_exclusive else dict(self.DRIVER_LED_MAP)
        mapping.update(layout.leds)
        mapping.update(load_calibrated_led_map(self.vendor_id, self.product_id, self.layout_id))
        return mapping

    def led_slots(self) -> int:
        """LED slots of this model: the layout module's value, else the driver's."""
        return self.layout().led_count or self.led_count

    def send_led_colors(self, leds: Dict[int, RGBColor]) -> bool:
        """Low-level per-LED write {led_index: color}. Override in drivers."""
        return False

    def _background_color(self, colors: Dict[str, RGBColor]) -> RGBColor:
        """Most common color among keys that are not in a custom group."""
        counts: Dict[Tuple[int, int, int], int] = {}
        for key, col in colors.items():
            if self.get_group_for_key(key) is None:
                counts[col.to_tuple()] = counts.get(col.to_tuple(), 0) + 1
        if not counts:
            return RGBColor(0, 0, 0)
        return RGBColor(*max(counts, key=counts.get))

    def frame_to_leds(self, colors: Dict[str, RGBColor]) -> Dict[int, RGBColor]:
        """
        {key_id: color} -> {led_index: color}. LEDs whose key the map does not know
        yet get the background color instead of staying dark, so an incomplete map
        shows a wrong color on a few keys rather than holes in the keyboard.
        """
        mapping = self.led_index_map()
        leds = {mapping[k]: c for k, c in colors.items() if k in mapping}
        background = self._background_color(colors)
        for idx in range(self.led_slots()):
            leds.setdefault(idx, background)
        return leds

    def send_key_colors(self, colors: Dict[str, RGBColor]) -> bool:
        """Send one composed frame {key_id: color}."""
        return self.send_led_colors(self.frame_to_leds(colors))

    def always_streams(self) -> bool:
        """Per-key colors only live while refreshed, so groups are always streamed."""
        return False

    def needs_keepalive(self) -> bool:
        """send_led_colors() output fades away unless it is sent again."""
        return False

    def end_direct(self) -> None:
        """Stop a live per-key output, if any."""

    def on_app_exit(self) -> None:
        """Last chance to leave the keyboard in a sensible state."""

    def _ensure_valid_hidraw_path(self, min_interval: float = 3.0):
        """Auto-rebind to the active hidraw endpoint if the device re-enumerated (throttled)."""
        from omnirgb.core.hidio import node_exists
        if node_exists(self.hidraw_path):
            return
        import time
        now = time.monotonic()
        if now - self._last_rebind_attempt < min_interval:
            return
        self._last_rebind_attempt = now
        from omnirgb.core.detector import PeripheralDetector
        for d in PeripheralDetector.scan():
            if d.vendor_id == self.vendor_id and d.product_id == self.product_id:
                self.hidraw_path = d.hidraw_path
                break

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
