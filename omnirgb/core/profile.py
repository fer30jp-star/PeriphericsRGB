"""
OmniRGB - Profile Management System
Handles persistent profiles for keyboards and mice (Gaming, Typing, Eco, Custom).
"""

import os
import json
from typing import Dict, Any, List, Optional
from omnirgb.core.enums import LightingMode, ColorMode, RGBColor, KeyboardZone, KeyGroup
from omnirgb.core.device import BaseDevice, KeyboardDevice, MouseDevice

DEFAULT_PROFILES_DIR = os.path.expanduser("~/.config/omnirgb/profiles")

class ProfileManager:
    """Manages loading, saving, and switching configuration profiles."""

    def __init__(self, profiles_dir: Optional[str] = None):
        self.profiles_dir = profiles_dir or DEFAULT_PROFILES_DIR
        os.makedirs(self.profiles_dir, exist_ok=True)
        self._ensure_built_in_profiles()

    def _ensure_built_in_profiles(self):
        """Create standard default profiles if none exist."""
        gaming_path = os.path.join(self.profiles_dir, "Gaming.json")
        typing_path = os.path.join(self.profiles_dir, "Typing.json")
        cyberpunk_path = os.path.join(self.profiles_dir, "Cyberpunk.json")
        eco_path = os.path.join(self.profiles_dir, "Eco_Stealth.json")

        if not os.path.exists(gaming_path):
            self.save_profile("Gaming", {
                "name": "Gaming",
                "description": "Alto rendimiento: WASD en rojo, teclado reactivo, ratón a 1000Hz y 1600 DPI",
                "devices": {
                    "royuan": {
                        "lighting_mode": LightingMode.SECTORS.value,
                        "primary_color": "#00FFC8",
                        "brightness": 100,
                        "speed": 75,
                        "zone_colors": {
                            KeyboardZone.WASD.value: "#FF0055",
                            KeyboardZone.ARROWS.value: "#00E5FF",
                            KeyboardZone.ALPHANUMERIC.value: "#1A0033",
                            KeyboardZone.FUNCTION_ROW.value: "#9D00FF"
                        }
                    },
                    "evision": {
                        "lighting_mode": LightingMode.COLOR_WAVE.value,
                        "primary_color": "#FF007F",
                        "brightness": 50,
                        "speed": 50
                    },
                    "logitech": {
                        "dpi": 1600,
                        "polling_rate": 1000,
                        "lighting_mode": LightingMode.STATIC.value,
                        "primary_color": "#00FFC8",
                        "brightness": 100
                    }
                }
            })

        if not os.path.exists(typing_path):
            self.save_profile("Typing", {
                "name": "Typing",
                "description": "Enfocado en escritura: blanco cálido estático suave, ratón en modo eco 500Hz",
                "devices": {
                    "royuan": {
                        "lighting_mode": LightingMode.STATIC.value,
                        "primary_color": "#FFAA66",
                        "brightness": 40,
                        "speed": 0
                    },
                    "evision": {
                        "lighting_mode": LightingMode.STATIC.value,
                        "primary_color": "#FFEEDD",
                        "brightness": 60,
                        "speed": 0
                    },
                    "logitech": {
                        "dpi": 1200,
                        "polling_rate": 500,
                        "lighting_mode": LightingMode.BREATHING.value,
                        "primary_color": "#FFAA66",
                        "brightness": 50
                    }
                }
            })

        if not os.path.exists(cyberpunk_path):
            self.save_profile("Cyberpunk", {
                "name": "Cyberpunk",
                "description": "Estética Cyberpunk: Neón Cyan y Magenta con olas de color",
                "devices": {
                    "royuan": {
                        "lighting_mode": LightingMode.COLOR_WAVE.value,
                        "primary_color": "#00F0FF",
                        "brightness": 100,
                        "speed": 80
                    },
                    "evision": {
                        "lighting_mode": LightingMode.COLOR_WAVE.value,
                        "primary_color": "#FF0055",
                        "brightness": 100,
                        "speed": 80
                    },
                    "logitech": {
                        "dpi": 1600,
                        "polling_rate": 1000,
                        "lighting_mode": LightingMode.BREATHING.value,
                        "primary_color": "#00F0FF",
                        "brightness": 100
                    }
                }
            })

        if not os.path.exists(eco_path):
            self.save_profile("Eco_Stealth", {
                "name": "Eco / Stealth",
                "description": "Sin iluminación para máxima duración de batería del ratón y discreción",
                "devices": {
                    "royuan": {
                        "lighting_mode": LightingMode.OFF.value,
                        "primary_color": "#000000",
                        "brightness": 0
                    },
                    "evision": {
                        "lighting_mode": LightingMode.OFF.value,
                        "primary_color": "#000000",
                        "brightness": 0
                    },
                    "logitech": {
                        "dpi": 1000,
                        "polling_rate": 250,
                        "lighting_mode": LightingMode.OFF.value,
                        "primary_color": "#000000",
                        "brightness": 0
                    }
                }
            })

    def list_profiles(self) -> List[str]:
        """List all available profile names."""
        profiles = []
        for f in sorted(os.listdir(self.profiles_dir)):
            if f.endswith(".json"):
                profiles.append(os.path.splitext(f)[0])
        return profiles

    def get_active_profile_name(self) -> str:
        state_file = os.path.join(os.path.dirname(self.profiles_dir), "state.json")
        if os.path.exists(state_file):
            try:
                with open(state_file, "r") as f:
                    return json.load(f).get("active_profile", "Gaming")
            except Exception:
                pass
        return "Gaming"

    def set_active_profile_name(self, name: str):
        state_file = os.path.join(os.path.dirname(self.profiles_dir), "state.json")
        try:
            with open(state_file, "w") as f:
                json.dump({"active_profile": name}, f)
        except Exception:
            pass

    def load_active_profile_to_devices(self, devices: List[BaseDevice], push_to_hardware: bool = True):
        active_name = self.get_active_profile_name()
        data = self.load_profile(active_name)
        if data:
            self.apply_profile_to_devices(data, devices, push_to_hardware)

    @staticmethod
    def device_profile_key(device: BaseDevice) -> Optional[str]:
        for key in ("royuan", "evision", "logitech"):
            if key in device.device_id:
                return key
        return None

    @staticmethod
    def serialize_device(device: BaseDevice) -> Dict[str, Any]:
        """Snapshot of every persisted setting of a device."""
        dev_data: Dict[str, Any] = {
            "lighting_mode": device.lighting_mode.value,
            "primary_color": device.primary_color.to_hex(),
            "secondary_color": device.secondary_color.to_hex(),
            "color_mode": device.color_mode.value,
            "brightness": device.brightness,
            "speed": device.speed,
        }
        if isinstance(device, KeyboardDevice):
            dev_data["groups"] = {gid: g.to_dict() for gid, g in device.groups.items()}
            dev_data["zone_colors"] = {z.value: c.to_hex() for z, c in device.zone_colors.items()}
            dev_data["layout"] = device.layout_id
            dev_data["stream_enabled"] = device.stream_enabled
        elif isinstance(device, MouseDevice):
            dev_data["dpi"] = device.current_dpi
            dev_data["polling_rate"] = device.polling_rate
        return dev_data

    def save_devices_to_profile(self, name: str, devices: List[BaseDevice],
                                description: str = "Perfil personalizado por usuario") -> bool:
        prof_data = self.load_profile(name) or {"name": name, "description": description, "devices": {}}
        prof_data.setdefault("devices", {})
        for dev in devices:
            key = self.device_profile_key(dev)
            if key:
                prof_data["devices"][key] = self.serialize_device(dev)
        return self.save_profile(name, prof_data)

    def save_device_state(self, device: BaseDevice):
        """Save a device's current state into the active profile."""
        self.save_devices_to_profile(self.get_active_profile_name(), [device],
                                     description="Perfil activo del sistema")

    def load_profile(self, name: str) -> Optional[Dict[str, Any]]:
        """Load profile by name."""
        file_path = os.path.join(self.profiles_dir, f"{name}.json")
        if os.path.exists(file_path):
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return None

    def save_profile(self, name: str, data: Dict[str, Any]) -> bool:
        """Save profile data to disk."""
        file_path = os.path.join(self.profiles_dir, f"{name}.json")
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            return True
        except Exception:
            return False

    def apply_profile_to_devices(self, profile_data: Dict[str, Any], devices: List[BaseDevice],
                                 push_to_hardware: bool = True):
        """Apply profile settings to currently connected devices."""
        dev_configs = profile_data.get("devices", {})

        for dev in devices:
            key = self.device_profile_key(dev)
            if not key or key not in dev_configs:
                continue
            cfg = dev_configs[key]

            # Keyboards: restore groups FIRST. The base group stores the
            # whole-keyboard settings, so restoring it after the flat fields
            # would silently overwrite them (old bug).
            has_saved_base = False
            if isinstance(dev, KeyboardDevice):
                if "groups" in cfg:
                    dev.groups.clear()
                    for g_data in cfg["groups"].values():
                        grp = KeyGroup.from_dict(g_data)
                        if grp.is_base:
                            grp.id = KeyboardDevice.BASE_GROUP_ID
                            has_saved_base = True
                        dev.groups[grp.id] = grp
                if "zone_colors" in cfg:
                    for z_name, z_hex in cfg["zone_colors"].items():
                        try:
                            dev.zone_colors[KeyboardZone(z_name)] = RGBColor.from_hex(z_hex)
                        except ValueError:
                            pass
                if cfg.get("layout"):
                    dev.layout_name = cfg["layout"]   # accepts legacy "full"/"compact"
                if "stream_enabled" in cfg:
                    dev.stream_enabled = bool(cfg["stream_enabled"])

            # Flat fields: authoritative for mice and for legacy keyboard
            # profiles that have no saved base group.
            if not has_saved_base:
                if "lighting_mode" in cfg:
                    try:
                        dev.lighting_mode = LightingMode(cfg["lighting_mode"])
                    except ValueError:
                        pass
                if "primary_color" in cfg:
                    dev.primary_color = RGBColor.from_hex(cfg["primary_color"])
                if "secondary_color" in cfg:
                    dev.secondary_color = RGBColor.from_hex(cfg["secondary_color"])
                if "color_mode" in cfg:
                    try:
                        dev.color_mode = ColorMode(cfg["color_mode"])
                    except ValueError:
                        pass
                if "brightness" in cfg:
                    dev.brightness = cfg["brightness"]
                if "speed" in cfg:
                    dev.speed = cfg["speed"]

            # Mouse DPI & Polling Rate
            if isinstance(dev, MouseDevice):
                if "dpi" in cfg:
                    dev.set_dpi(cfg["dpi"])
                if "polling_rate" in cfg:
                    dev.set_polling_rate(cfg["polling_rate"])

            if push_to_hardware:
                dev.apply_lighting()
