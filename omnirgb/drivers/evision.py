"""
OmniRGB - EVision / Sonix keyboard driver (VID 0x320F), e.g. Redragon K585 DITI.

Protocol reference: OpenRGB's EVisionKeyboardController (V1, the controller it
registers for 320F:5000) and EVisionV2KeyboardController, cross-checked with the
mode list and per-key tables shipped in the OEM K585 software.

Every packet is 64 bytes on the vendor interface (usage page 0xFF1C), output
report ID 4:
    [0] 0x04  [1..2] 16-bit LE checksum of bytes 3..63  [3] command
    [4] data size  [5..6] offset LE  [7] status (replies)  [8..] data
The controller answers every packet with an input report that echoes the header.

Firmware variants (detected at runtime with READ_CAPABILITIES):
    Parameters: offset 0 on most boards (V1); boards answering AA 55 keep the
        active profile at offset 0 and profile N at N*0x40+1 (V2).
    Per-key: boards that answer the capability query (AA 55, or 55 AA like the
        K585) take live colors in RAM with 0x12/0x13 ("direct"): safe to stream,
        and the stored effect comes back when it stops. Others use mode 0x14 + 0x11,
        which the firmware saves by itself, so it must not be written in a loop.
Parameter ranges (both): brightness 0..4, speed 0 (fastest)..5 (slowest).
"""

import math
import time
from typing import Optional, Dict, List, Tuple
from omnirgb.core.device import KeyboardDevice
from omnirgb.core.enums import (
    ConnectionType, LightingMode, ColorMode, RGBColor, KeyboardZone
)
from omnirgb.core.hidio import HidrawDevice, node_exists

REPORT_ID = 0x04
PACKET_SIZE = 64
MAX_V2_CHUNK = PACKET_SIZE - 8    # 56 data bytes per report

CMD_UNLOCK = 0x01                 # Begin configure
CMD_COMMIT = 0x02                 # End configure
CMD_READ_CAPABILITIES = 0x03      # V2 only: AA 55 .. map_size macros_size
CMD_READ_MEM = 0x05
CMD_WRITE_MEM = 0x06
CMD_V2_READ_CUSTOM = 0x0A
CMD_V2_WRITE_CUSTOM = 0x0B
CMD_READ_CUSTOM_COLORS = 0x10     # V1
CMD_WRITE_CUSTOM_COLORS = 0x11    # V1: per-LED RGB data shown by mode 0x14
CMD_V2_SEND_DYNAMIC = 0x12        # V2: live per-LED colors (RAM)
CMD_V2_END_DYNAMIC = 0x13

MODE_CUSTOM = 0x14                # Per-key colors ("Coastal")
MAX_COLOR_CHUNK = 0x36            # V1: 54 data bytes per report (18 LEDs)
EVISION_LED_COUNT = 126           # 6 rows x 21 columns LED matrix
EVISION_MATRIX_COLS = 21

V2_OFFSET_CURRENT_PROFILE = 0x00
V2_OFFSET_FIRST_PROFILE = 0x01
V2_PROFILE_SIZE = 0x40
V2_MODE_BLOCK_SIZE = 18

SPEED_FASTEST = 0
SPEED_SLOWEST = 5
BRIGHTNESS_MAX = 4


def _build_evision_led_map() -> Dict[str, int]:
    """
    Key -> LED index for 320F:5000 boards (OpenRGB's V1 matrix). Same numbering
    as the OEM K585 per-key tables: W=44, A=64, S=65, D=66, 1..5=22..26, B=90.
    """
    rows = {
        0: ["KEY_ESC", "KEY_F1", "KEY_F2", "KEY_F3", "KEY_F4", "KEY_F5", "KEY_F6",
            "KEY_F7", "KEY_F8", "KEY_F9", "KEY_F10", "KEY_F11", "KEY_F12", None,
            "KEY_PRTSC", "KEY_SCRLK", "KEY_PAUSE"],
        21: ["KEY_GRAVE", "KEY_1", "KEY_2", "KEY_3", "KEY_4", "KEY_5", "KEY_6",
             "KEY_7", "KEY_8", "KEY_9", "KEY_0", "KEY_MINUS", "KEY_EQUAL",
             "KEY_BACKSPACE", "KEY_INS", "KEY_HOME", "KEY_PGUP", "KEY_NUM_LOCK",
             "KEY_NUM_SLASH", "KEY_NUM_STAR", "KEY_NUM_MINUS"],
        42: ["KEY_TAB", "KEY_Q", "KEY_W", "KEY_E", "KEY_R", "KEY_T", "KEY_Y", "KEY_U",
             "KEY_I", "KEY_O", "KEY_P", "KEY_LBRACKET", "KEY_RBRACKET",
             "KEY_BACKSLASH", "KEY_DEL", "KEY_END", "KEY_PGDN", "KEY_NUM_7",
             "KEY_NUM_8", "KEY_NUM_9", "KEY_NUM_PLUS"],
        63: ["KEY_CAPS", "KEY_A", "KEY_S", "KEY_D", "KEY_F", "KEY_G", "KEY_H",
             "KEY_J", "KEY_K", "KEY_L", "KEY_SEMICOLON", "KEY_QUOTE", None,
             "KEY_ENTER", None, None, None, "KEY_NUM_4", "KEY_NUM_5", "KEY_NUM_6"],
        84: ["KEY_LSHIFT", None, "KEY_Z", "KEY_X", "KEY_C", "KEY_V", "KEY_B",
             "KEY_N", "KEY_M", "KEY_COMMA", "KEY_DOT", "KEY_SLASH", None,
             "KEY_RSHIFT", None, "KEY_UP", None, "KEY_NUM_1", "KEY_NUM_2",
             "KEY_NUM_3", "KEY_NUM_ENTER"],
        105: ["KEY_LCTRL", "KEY_LWIN", "KEY_LALT", "KEY_SPACE", "KEY_RALT", "KEY_RWIN",
              "KEY_MENU", None, "KEY_RCTRL", None, None, None, None, None,
              "KEY_LEFT", "KEY_DOWN", "KEY_RIGHT", None, "KEY_NUM_0", "KEY_NUM_DOT"],
    }
    mapping: Dict[str, int] = {}
    for first, row in rows.items():
        for offset, key in enumerate(row):
            if key:
                mapping[key] = first + offset
    return mapping


EVISION_LED_MAP: Dict[str, int] = _build_evision_led_map()

# Firmware mode IDs (OEM list / OpenRGB enum).
EVISION_MODES: Dict[LightingMode, int] = {
    LightingMode.COLOR_WAVE: 0x01,        # Go with the stream (short wave)
    LightingMode.CLOUDS: 0x02,            # Clouds fly (long wave)
    LightingMode.WINDING_PATHS: 0x03,     # Winding paths (color wheel)
    LightingMode.SPECTRUM_CYCLE: 0x04,    # The trial of light (spectrum cycle)
    LightingMode.TRIAL_LIGHT: 0x04,
    LightingMode.BREATHING: 0x05,         # Breathing
    LightingMode.STATIC: 0x06,            # Normally on
    LightingMode.REACTIVE_RIPPLE: 0x08,   # Ripple graff
    LightingMode.REACTIVE_LINE: 0x09,     # Fast run without trace
    LightingMode.STARLIGHT: 0x0A,         # Starlight (fast)
    LightingMode.FLOWERS: 0x0B,           # Flowers blooming
    LightingMode.METEOR: 0x0C,            # Vertical rainbow wave
    LightingMode.HURRICANE: 0x0D,         # Hurricane
    LightingMode.ACCUMULATE: 0x0E,        # Accumulate
    LightingMode.DIGITAL_RAIN: 0x0F,      # Digital times (starlight slow)
    LightingMode.BOTH_WAYS: 0x10,         # Both ways (visor)
    LightingMode.VISOR: 0x10,
    LightingMode.SURMOUNT: 0x11,          # Surmount
    LightingMode.FAST_FURIOUS: 0x12,      # Fast and the Furious (rainbow circle)
    LightingMode.RAINBOW_CIRCLE: 0x12,
    LightingMode.CUSTOM_MATRIX: MODE_CUSTOM,
    LightingMode.SECTORS: MODE_CUSTOM,
    LightingMode.OFF: 0x06,               # Static with brightness 0
    LightingMode.SOUND_REACTIVE: 0x06,    # No firmware mode: static base color
}

# OEM Game Presets for Redragon K585 (from UserDengColor_0.userd)
OEM_K585_PRESETS: Dict[str, Dict] = {
    "fps": {
        "name": "FPS (First Person Shooter)",
        "mode": LightingMode.STATIC,
        "primary_color": RGBColor(255, 0, 0),       # Red for WASD & action
        "secondary_color": RGBColor(255, 255, 0),   # Yellow for numbers 1-5
        "description": "Destaca WASD, Espacio, Shift, Ctrl y números 1-5"
    },
    "mmo": {
        "name": "MMO / RPG",
        "mode": LightingMode.STATIC,
        "primary_color": RGBColor(0, 255, 0),       # Green for abilities
        "secondary_color": RGBColor(255, 0, 0),     # Red for action bar
        "description": "Destaca F1-F4, 1-6 y teclas de macro y habilidades"
    },
    "moba": {
        "name": "MOBA (League of Legends / Dota 2)",
        "mode": LightingMode.STATIC,
        "primary_color": RGBColor(255, 255, 0),     # Yellow QWER
        "secondary_color": RGBColor(255, 0, 0),     # Red DF Spells
        "description": "Destaca habilidades Q-W-E-R y hechizos D-F"
    },
    "rts": {
        "name": "RTS (Estrategia en Tiempo Real)",
        "mode": LightingMode.STATIC,
        "primary_color": RGBColor(0, 150, 255),     # Blue hotkeys
        "secondary_color": RGBColor(255, 0, 255),   # Magenta groups
        "description": "Grupos de control numérico y teclas de comando"
    },
    "matrix": {
        "name": "Matrix Rain (Lluvia Digital Verde)",
        "mode": LightingMode.DIGITAL_RAIN,
        "primary_color": RGBColor(0, 255, 65),      # Neon Matrix Green
        "secondary_color": RGBColor(0, 59, 0),
        "description": "Efecto lluvia Matrix cayendo de arriba hacia abajo"
    }
}

class EvisionKeyboardDriver(KeyboardDevice):
    """Driver for Redragon K585 DITI RGB and EVision / Sonix mechanical keyboards."""

    supports_per_key = True
    per_key_note = (
        "Color por tecla con el modo personalizado del firmware. Las macros y las "
        "teclas sin confirmar se ajustan con 'Calibrar LEDs'."
    )
    led_count = EVISION_LED_COUNT
    DRIVER_LED_MAP = EVISION_LED_MAP
    default_layout = "full_104"   # 320f:5000 resolves to the redragon_k585 module

    def __init__(
        self,
        device_id: str,
        name: str = "Redragon K585 DITI RGB",
        vendor_id: int = 0x320F,
        product_id: int = 0x5000,
        hidraw_path: Optional[str] = None,
        connection_type: ConnectionType = ConnectionType.USB_WIRED,
        serial: str = ""
    ):
        super().__init__(
            device_id=device_id,
            name=name,
            vendor_id=vendor_id,
            product_id=product_id,
            hidraw_path=hidraw_path,
            connection_type=connection_type,
            serial=serial
        )
        self.custom_label = "Teclado Gaming Redragon (42 Teclas)"
        self._probed: bool = False
        self._protocol: str = "v1"
        self._direct_slots: int = 0
        self._direct_active: bool = False
        self._custom_mode_active: bool = False

    def _compute_checksum(self, buf: bytearray) -> None:
        """16-bit little endian checksum over bytes [3..64] stored at [1..2]."""
        checksum = sum(buf[3:64]) & 0xFFFF
        buf[1] = checksum & 0xFF
        buf[2] = (checksum >> 8) & 0xFF

    def build_unlock_packet(self) -> bytearray:
        """Constructs CMD_UNLOCK (0x01) packet."""
        buf = bytearray(64)
        buf[0] = REPORT_ID
        buf[3] = CMD_UNLOCK
        self._compute_checksum(buf)
        return buf

    def build_commit_packet(self) -> bytearray:
        """Constructs CMD_COMMIT (0x02) packet."""
        buf = bytearray(64)
        buf[0] = REPORT_ID
        buf[3] = CMD_COMMIT
        self._compute_checksum(buf)
        return buf

    def build_packet(self, cmd: int, offset: int = 0, data: bytes = b"",
                     size: Optional[int] = None) -> bytearray:
        """Generic EVision packet. `size` defaults to len(data) (reads pass it explicitly)."""
        buf = bytearray(PACKET_SIZE)
        buf[0] = REPORT_ID
        buf[3] = cmd
        buf[4] = (len(data) if size is None else size) & 0xFF
        buf[5] = offset & 0xFF
        buf[6] = (offset >> 8) & 0xFF
        buf[8:8 + len(data)] = data
        self._compute_checksum(buf)
        return buf

    def build_mode_packet(
        self,
        mode: int,
        brightness: int,
        speed: int,
        direction: int,
        random_flag: int,
        color: RGBColor
    ) -> bytearray:
        """V1: write [mode, brightness, speed, direction, random, R, G, B] at offset 0."""
        return self.build_packet(CMD_WRITE_MEM, 0, bytes([
            mode & 0xFF, brightness & 0xFF, speed & 0xFF, direction & 0xFF,
            random_flag & 0xFF, color.r & 0xFF, color.g & 0xFF, color.b & 0xFF,
        ]))

    def build_custom_color_packets(self, leds: Dict[int, RGBColor]) -> List[bytearray]:
        """V1: pack {led_index: color} into CMD_WRITE_CUSTOM_COLORS (0x11) reports."""
        data = self._led_buffer(leds, EVISION_LED_COUNT)
        return [
            self.build_packet(CMD_WRITE_CUSTOM_COLORS, offset, bytes(data[offset:offset + MAX_COLOR_CHUNK]))
            for offset in range(0, len(data), MAX_COLOR_CHUNK)
        ]

    @staticmethod
    def _led_buffer(leds: Dict[int, RGBColor], count: int) -> bytearray:
        data = bytearray(count * 3)
        for idx, col in leds.items():
            if 0 <= idx < count:
                data[idx * 3] = col.r & 0xFF
                data[idx * 3 + 1] = col.g & 0xFF
                data[idx * 3 + 2] = col.b & 0xFF
        return data

    # ------------------------------------------------------------------
    # Transport: every packet waits for the controller's echo
    # ------------------------------------------------------------------
    @staticmethod
    def _wait_reply(dev, cmd: int, offset: int, timeout: float) -> Optional[bytes]:
        """
        Wait for the reply to (cmd, offset). The vendor collection shares this
        node with the NKRO keyboard reports, so other input reports are skipped.
        """
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            pkt = dev.read_input(PACKET_SIZE, remaining)
            if pkt is None:
                return None
            if (len(pkt) >= 8 and pkt[0] == REPORT_ID and pkt[3] == cmd
                    and pkt[5] == (offset & 0xFF) and pkt[6] == ((offset >> 8) & 0xFF)):
                return pkt

    def send_reports(self, packets: List[bytearray], timeout: float = 0.1) -> bool:
        """Write packets one by one, waiting for each echo (the MCU drops packets otherwise)."""
        if not node_exists(self.hidraw_path):
            return False
        try:
            with self.hw_lock, HidrawDevice(self.hidraw_path) as dev:
                for pkt in packets:
                    self._compute_checksum(pkt)
                    dev.write_output(bytes(pkt))
                    self._wait_reply(dev, pkt[3], pkt[5] | (pkt[6] << 8), timeout)
            return True
        except OSError:
            return False

    def query(self, cmd: int, offset: int = 0, data: bytes = b"", size: Optional[int] = None,
              timeout: float = 0.25) -> Optional[Tuple[int, bytes]]:
        """One request/reply. Returns (status, payload) or None if nothing answered."""
        if not node_exists(self.hidraw_path):
            return None
        try:
            with self.hw_lock, HidrawDevice(self.hidraw_path) as dev:
                dev.write_output(bytes(self.build_packet(cmd, offset, data, size)))
                pkt = self._wait_reply(dev, cmd, offset, timeout)
        except OSError:
            return None
        if pkt is None:
            return None
        n = min(pkt[4], len(pkt) - 8)
        return pkt[7], bytes(pkt[8:8 + n])

    def read_config(self, address: int, length: int) -> Optional[bytes]:
        """Read-only dump of the configuration memory (None if unsupported)."""
        out = bytearray()
        while len(out) < length:
            n = min(MAX_V2_CHUNK, length - len(out))
            reply = self.query(CMD_READ_MEM, address + len(out), size=n)
            if reply is None or reply[0] != 0 or not reply[1]:
                return bytes(out) if out else None
            out += reply[1]
        return bytes(out)

    # ------------------------------------------------------------------
    # Firmware variant
    # ------------------------------------------------------------------
    def read_capabilities(self) -> Optional[bytes]:
        reply = self.query(CMD_READ_CAPABILITIES, 0, size=7)
        if reply is None or reply[0] != 0:
            return None
        return reply[1]

    def _probe(self) -> None:
        if self._probed or not node_exists(self.hidraw_path):
            return
        caps = self.read_capabilities()
        self._probed = True
        if caps and len(caps) >= 6:
            magic = bytes(caps[:2])
            if magic in (b"\xAA\x55", b"\x55\xAA"):
                self._direct_slots = caps[5] or EVISION_LED_COUNT
            if magic == b"\xAA\x55":
                self._protocol = "v2"

    def protocol(self) -> str:
        """Where the effect parameters live: 'v1' or 'v2'."""
        self._probe()
        return self._protocol

    def has_direct(self) -> bool:
        """Live per-key colors in RAM are available."""
        self._probe()
        return self._direct_slots > 0

    @property
    def max_stream_fps(self) -> int:
        # Without the RAM path every frame is saved by the firmware: opt-in and capped low.
        return 30 if self.has_direct() else 8

    def always_streams(self) -> bool:
        return self.has_direct()

    def needs_keepalive(self) -> bool:
        return self.has_direct()

    # ------------------------------------------------------------------
    # Presets
    # ------------------------------------------------------------------
    def apply_oem_preset(self, preset_key: str) -> bool:
        """Apply an authentic OEM K585 game preset (FPS, MMO, MOBA, RTS, Matrix)."""
        if preset_key not in OEM_K585_PRESETS:
            return False

        info = OEM_K585_PRESETS[preset_key]
        # These properties write straight into the base group (single source of truth)
        self.lighting_mode = info["mode"]
        self.primary_color = info["primary_color"]
        self.secondary_color = info["secondary_color"]
        self.color_mode = ColorMode.SINGLE
        if preset_key == "matrix":
            self.speed = 100
        return self.apply_lighting()

    # ------------------------------------------------------------------
    # Per-key output
    # ------------------------------------------------------------------
    def send_led_colors(self, leds: Dict[int, RGBColor]) -> bool:
        self._ensure_valid_hidraw_path()
        if self.has_direct():
            data = self._led_buffer(leds, self._direct_slots)
            packets = [
                self.build_packet(CMD_V2_SEND_DYNAMIC, off, bytes(data[off:off + MAX_V2_CHUNK]))
                for off in range(0, len(data), MAX_V2_CHUNK)
            ]
            self._direct_active = self.send_reports(packets)
            return self._direct_active
        return self._store_custom_colors(leds)

    def _store_custom_colors(self, leds: Dict[int, RGBColor]) -> bool:
        """Mode 0x14 + its color table: survives without the app, saved by the firmware."""
        packets: List[bytearray] = []
        if not self._custom_mode_active:
            # brightness is baked into the colors; only needed once per session
            packets.append(self.build_mode_packet(
                MODE_CUSTOM, BRIGHTNESS_MAX, 3, 0, 0, RGBColor(0, 0, 0)))
        packets += self.build_custom_color_packets(leds)
        ok = self.send_reports(packets)
        self._custom_mode_active = ok
        return ok

    def end_direct(self) -> None:
        """Leave the RAM colors: the firmware shows its stored effect again."""
        if self._direct_active:
            self.query(CMD_V2_END_DYNAMIC)
            self._direct_active = False

    def on_app_exit(self) -> None:
        """Live colors die with the app, so keep the groups visible as a saved picture."""
        if self.has_direct() and self.has_active_groups() and self.per_key_usable():
            leds = self.frame_to_leds(self.render_snapshot())
            self.end_direct()
            self._store_custom_colors(leds)

    # ------------------------------------------------------------------
    # Native firmware effect (whole keyboard)
    # ------------------------------------------------------------------
    def native_params(self) -> Tuple[int, int, int, int, int, RGBColor]:
        """(mode, brightness, speed, direction, random_flag, color) for the base group."""
        base = self.get_base_group()
        mode = base.effect
        mode_val = EVISION_MODES.get(mode, EVISION_MODES[LightingMode.STATIC])
        color = base.color

        if mode == LightingMode.OFF:
            return mode_val, 0, 3, self.direction, 0, RGBColor(0, 0, 0)

        brightness = max(0, min(BRIGHTNESS_MAX, math.ceil(base.brightness / 25)))
        # Firmware speed runs backwards: 0 = fastest, 5 = slowest
        speed = max(SPEED_FASTEST, min(SPEED_SLOWEST, round((100 - base.speed) / 20)))
        if mode == LightingMode.DIGITAL_RAIN:
            speed = SPEED_FASTEST     # Matrix Rain always runs at the fastest clock

        random_flag = 0
        if mode != LightingMode.SOUND_REACTIVE:
            if base.color_mode in (ColorMode.MULTICOLOR_SIMULTANEOUS, ColorMode.RANDOM_COLORS):
                random_flag = 1
            elif base.color_mode == ColorMode.COLOR_CYCLE:
                if mode == LightingMode.STATIC:
                    mode_val = EVISION_MODES[LightingMode.SPECTRUM_CYCLE]
                else:
                    random_flag = 1
        return mode_val, brightness, speed, self.direction, random_flag, color

    def apply_native(self) -> bool:
        """Show the base group with the firmware's own effect."""
        self._ensure_valid_hidraw_path()
        self.end_direct()
        self._custom_mode_active = False
        mode, brightness, speed, direction, random_flag, color = self.native_params()

        if self.protocol() == "v2":
            return self._apply_native_v2(mode, brightness, speed, direction, random_flag, color)

        return self.send_reports(
            [self.build_mode_packet(mode, brightness, speed, direction, random_flag, color)])

    def _apply_native_v2(self, mode, brightness, speed, direction, random_flag, color) -> bool:
        self.query(CMD_UNLOCK)
        reply = self.query(CMD_READ_MEM, V2_OFFSET_CURRENT_PROFILE, size=1)
        if reply is None or reply[0] != 0 or not reply[1]:
            self.query(CMD_COMMIT)
            return False
        profile = reply[1][0]
        if profile > 2:          # repairs boards where older versions wrote over it
            profile = 0
            self.query(CMD_WRITE_MEM, V2_OFFSET_CURRENT_PROFILE, bytes([0]))
        block = bytearray(V2_MODE_BLOCK_SIZE)
        block[0:8] = bytes([mode, brightness, speed, direction, 255 if random_flag else 0,
                            color.r, color.g, color.b])
        written = self.query(CMD_WRITE_MEM, profile * V2_PROFILE_SIZE + V2_OFFSET_FIRST_PROFILE, bytes(block))
        self.query(CMD_COMMIT)
        return written is not None and written[0] == 0
