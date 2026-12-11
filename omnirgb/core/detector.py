"""
OmniRGB - Peripheral Detector & Hardware Scanner
Detects keyboards and mice, identifies control endpoints, and instantiates drivers.
Strictly scoped to keyboards and mice.
"""

import os
import glob
from typing import List, Dict, Optional, Tuple
from omnirgb.core.enums import DeviceType, ConnectionType
from omnirgb.core.device import BaseDevice, KeyboardDevice, MouseDevice
from omnirgb.drivers.royuan import RoyuanKeyboardDriver
from omnirgb.drivers.evision import EvisionKeyboardDriver
from omnirgb.drivers.logitech import LogitechMouseDriver
from omnirgb.drivers.generic_hid import GenericHIDKeyboard, GenericHIDMouse
from omnirgb.core.hidio import parse_report_descriptor, find_vendor_report

# Ignore known non-keyboard/non-mouse hardware
BLACKLIST_KEYWORDS = [
    "cooler", "commander", "lcd cap", "headset", "headphone",
    "microphone", "quadcast", "barracuda", "speaker", "audio",
    "power button", "camera", "webcam"
]

def parse_report_descriptor_usages(data: bytes) -> List[Tuple[int, int]]:
    """Extract (usage_page, usage) pairs from raw HID report descriptor."""
    usages = []
    usage_page = 0
    i = 0
    while i < len(data):
        b0 = data[i]
        bSize = b0 & 0x03
        if bSize == 3:
            bSize = 4
        bType = (b0 >> 2) & 0x03
        bTag = (b0 >> 4) & 0x0F
        val_bytes = data[i+1:i+1+bSize]
        val = int.from_bytes(val_bytes, 'little') if val_bytes else 0
        if bType == 1 and bTag == 0: # Global: Usage Page
            usage_page = val
        elif bType == 2 and bTag == 0: # Local: Usage
            usages.append((usage_page, val))
        i += 1 + bSize
    return usages

class PeripheralDetector:
    """Scans system for connected keyboards and mice."""

    @staticmethod
    def scan() -> List[BaseDevice]:
        """Scan all connected keyboards and mice."""
        discovered: Dict[str, BaseDevice] = {}

        # 1. Inspect all /sys/class/hidraw/* nodes
        hidraw_candidates = []
        for p in sorted(glob.glob("/sys/class/hidraw/*")):
            device_dir = os.path.join(p, "device")
            uevent_path = os.path.join(device_dir, "uevent")
            rdesc_path = os.path.join(device_dir, "report_descriptor")

            if not os.path.exists(uevent_path):
                continue

            props = {}
            with open(uevent_path, "r", errors="ignore") as f:
                for line in f:
                    if "=" in line:
                        k, v = line.strip().split("=", 1)
                        props[k] = v

            name = props.get("HID_NAME", "").strip()
            hid_id = props.get("HID_ID", "") # e.g. 0003:00003151:00004010
            driver = props.get("DRIVER", "")
            node_path = f"/dev/{os.path.basename(p)}"

            # Filter blacklist
            lower_name = name.lower()
            if any(blk in lower_name for blk in BLACKLIST_KEYWORDS):
                continue

            # Parse VID:PID
            vid, pid = 0, 0
            if hid_id:
                parts = hid_id.split(":")
                if len(parts) >= 3:
                    try:
                        vid = int(parts[1], 16)
                        pid = int(parts[2], 16)
                    except ValueError:
                        pass

            usages = []
            reports = []
            if os.path.exists(rdesc_path):
                try:
                    with open(rdesc_path, "rb") as rf:
                        raw_desc = rf.read()
                    usages = parse_report_descriptor_usages(raw_desc)
                    reports = parse_report_descriptor(raw_desc)
                except Exception:
                    pass

            hidraw_candidates.append({
                "node": node_path,
                "name": name,
                "vid": vid,
                "pid": pid,
                "driver": driver,
                "usages": usages,
                "control": find_vendor_report(reports),
            })

        # 2. Match and instantiate drivers
        # ROYUAN Keyboards (VID 0x3151)
        royuan_nodes = [c for c in hidraw_candidates if c["vid"] == 0x3151]
        if royuan_nodes:
            # Control interface = vendor page with a 64-byte FEATURE report.
            # (Another interface also uses page 0xFFFF, but only for input.)
            ctrl_node = None
            for cand in royuan_nodes:
                ctl = cand["control"]
                if ctl and ctl.kind == "feature":
                    ctrl_node = cand["node"]
                    break
            if not ctrl_node:
                ctrl_node = royuan_nodes[-1]["node"]

            dev_id = f"royuan_{royuan_nodes[0]['vid']:04x}_{royuan_nodes[0]['pid']:04x}"
            kbd = RoyuanKeyboardDriver(
                device_id=dev_id,
                name="ROYUAN RGB Keyboard",
                vendor_id=royuan_nodes[0]["vid"],
                product_id=royuan_nodes[0]["pid"],
                hidraw_path=ctrl_node,
                connection_type=ConnectionType.USB_WIRED
            )
            kbd.custom_label = "Teclado Completo (104 Teclas)"
            discovered[dev_id] = kbd

        # Evision / Redragon Keyboards (VID 0x320F) - Redragon K585 DITI 42-Key Gaming Keypad
        evision_nodes = [c for c in hidraw_candidates if c["vid"] == 0x320F]
        if evision_nodes:
            # Control interface = vendor page 0xFF1C with Output report ID 4
            ctrl_node = None
            for cand in evision_nodes:
                ctl = cand["control"]
                if ctl and ctl.usage_page == 0xFF1C:
                    ctrl_node = cand["node"]
                    break
            if not ctrl_node:
                ctrl_node = evision_nodes[-1]["node"]

            dev_id = f"evision_{evision_nodes[0]['vid']:04x}_{evision_nodes[0]['pid']:04x}"
            kbd = EvisionKeyboardDriver(
                device_id=dev_id,
                name="Redragon K585 DITI RGB",
                vendor_id=evision_nodes[0]["vid"],
                product_id=evision_nodes[0]["pid"],
                hidraw_path=ctrl_node,
                connection_type=ConnectionType.USB_WIRED
            )
            kbd.custom_label = "Teclado Gaming Redragon (42 Teclas)"
            discovered[dev_id] = kbd

        # Logitech Mice (VID 0x046D)
        logitech_nodes = [c for c in hidraw_candidates if c["vid"] == 0x046D]
        if logitech_nodes:
            # Prefer logitech-hidpp-device node
            ctrl_node = None
            name = "Logitech G502 X LIGHTSPEED"
            pid = 0x409F
            for cand in logitech_nodes:
                if cand["driver"] == "logitech-hidpp-device":
                    ctrl_node = cand["node"]
                    name = cand["name"]
                    pid = cand["pid"]
                    break
            if not ctrl_node:
                ctrl_node = logitech_nodes[0]["node"]

            dev_id = f"logitech_{0x046D:04x}_{pid:04x}"
            mouse = LogitechMouseDriver(
                device_id=dev_id,
                name=name,
                vendor_id=0x046D,
                product_id=pid,
                hidraw_path=ctrl_node,
                connection_type=ConnectionType.WIRELESS_DONGLE
            )
            mouse.custom_label = "Ratón Inalámbrico"
            discovered[dev_id] = mouse

        # Generic Keyboards & Mice fallback
        for cand in hidraw_candidates:
            vid = cand["vid"]
            pid = cand["pid"]
            if vid in [0x3151, 0x320F, 0x046D]:
                continue # Handled above

            lower_name = cand["name"].lower()
            is_kbd = "keyboard" in lower_name
            is_mouse = "mouse" in lower_name

            if is_kbd:
                dev_id = f"kbd_{vid:04x}_{pid:04x}"
                if dev_id not in discovered:
                    discovered[dev_id] = GenericHIDKeyboard(
                        device_id=dev_id,
                        name=cand["name"] or "Generic Keyboard",
                        vendor_id=vid,
                        product_id=pid,
                        hidraw_path=cand["node"]
                    )
            elif is_mouse:
                dev_id = f"mouse_{vid:04x}_{pid:04x}"
                if dev_id not in discovered:
                    discovered[dev_id] = GenericHIDMouse(
                        device_id=dev_id,
                        name=cand["name"] or "Generic Mouse",
                        vendor_id=vid,
                        product_id=pid,
                        hidraw_path=cand["node"]
                    )

        return list(discovered.values())
