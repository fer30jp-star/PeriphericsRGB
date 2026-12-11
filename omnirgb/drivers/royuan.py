"""
OmniRGB - ROYUAN keyboard driver (VID 0x3151: Epomaker, Attack Shark, Akko...).

Protocol references: sharkfin's ROYUAN protocol notes (yc500 family, per-key upload
and its timing limits) and OpenRGB's RoyuanKeyboardController. Everything below was
confirmed on a real 3151:4010 board.

All commands are 64-byte FEATURE reports without report ID on the vendor interface.
    SET_LEDPARAM 0x07: [07 mode speed brightness flags R G B ck]  (ck over bytes 0..7, at 8)
    GET_LEDPARAM 0x87: [87 00 00 00 00 00 00 ck]                  (ck over bytes 0..6, at 7)
    SET_USERPIC  0x0C: [0C 00 80 01 page 00 00 ck] + 56 RGB bytes, 7 pages, 384 bytes total
Checksum: 0xFF - (sum & 0xFF).

The per-key picture is shown by mode 13 and is stored in FLASH. Repeated uploads
stall the control endpoint until the keyboard is reconnected, so this driver enforces
a safe cadence and never rewrites a picture the keyboard already has. There is no
per-key path in RAM on this family: groups are static colors, not live animations.
"""

import hashlib
import math
import time
from typing import Optional, Dict, List
from omnirgb.core.device import KeyboardDevice, save_device_quirks
from omnirgb.core.enums import ConnectionType, LightingMode, ColorMode, RGBColor, KeyboardZone
from omnirgb.core.hidio import node_exists

CMD_SET_LEDPARAM = 0x07
CMD_GET_LEDPARAM = 0x87
CMD_SET_USERPIC = 0x0C

USERPIC_SLOTS = 128
USERPIC_BYTES = USERPIC_SLOTS * 3   # 384
USERPIC_PAGES = 7
USERPIC_PAGE_DATA = 56
USERPIC_PAGE_DELAY_S = 0.1          # slower than the ~12 ms minimum, per known-good timing
USERPIC_SETTLE_S = 2.0              # the MCU is writing flash: nothing else in the meantime
USERPIC_MIN_INTERVAL_S = 10.0       # 2 uploads per 10 s is the proven safe cadence

SPEED_LEVELS = 4                    # host 0 (slow) .. 4 (fast) -> wire 5 .. 1
BRIGHTNESS_MAX = 4

# Firmware mode IDs
MODE_OFF = 0
MODE_STATIC = 1
MODE_BREATHING = 2
MODE_SPECTRUM = 3
MODE_WAVE = 4
MODE_RIPPLE = 5
MODE_STAR_DOTS = 6
MODE_FLOW = 7
MODE_KEY_SHADOW = 8
MODE_LAYERS = 9
MODE_SINE = 10
MODE_SPRING = 11
MODE_NEON = 12
MODE_USER_PICTURE = 13
MODE_RADIANT = 14
MODE_LOOP = 15
MODE_COLOUR_GRID = 16
MODE_SNOWFALL = 17
MODE_METEOR = 18
MODE_SILENT_SNOW = 19

ROYUAN_MODES: Dict[LightingMode, int] = {
    LightingMode.STATIC: MODE_STATIC,
    LightingMode.BREATHING: MODE_BREATHING,
    LightingMode.SPECTRUM_CYCLE: MODE_SPECTRUM,
    LightingMode.COLOR_WAVE: MODE_WAVE,
    LightingMode.REACTIVE_RIPPLE: MODE_RIPPLE,
    LightingMode.STARLIGHT: MODE_STAR_DOTS,
    LightingMode.WINDING_PATHS: MODE_FLOW,
    LightingMode.TRIAL_LIGHT: MODE_KEY_SHADOW,
    LightingMode.SURMOUNT: MODE_LAYERS,
    LightingMode.ACCUMULATE: MODE_LAYERS,
    LightingMode.VISOR: MODE_SINE,
    LightingMode.BOTH_WAYS: MODE_SPRING,
    LightingMode.FLOWERS: MODE_NEON,
    LightingMode.FAST_FURIOUS: MODE_RADIANT,
    LightingMode.RAINBOW_CIRCLE: MODE_LOOP,
    LightingMode.HURRICANE: MODE_LOOP,
    LightingMode.CLOUDS: MODE_COLOUR_GRID,
    LightingMode.DIGITAL_RAIN: MODE_SNOWFALL,
    LightingMode.METEOR: MODE_METEOR,
    LightingMode.REACTIVE_LINE: MODE_SILENT_SNOW,
    LightingMode.OFF: MODE_OFF,
    LightingMode.SOUND_REACTIVE: MODE_STATIC,  # No firmware mode: static base color
    LightingMode.CUSTOM_MATRIX: MODE_USER_PICTURE,
    LightingMode.SECTORS: MODE_USER_PICTURE,
}


def _build_royuan_led_map() -> Dict[str, int]:
    """
    Key -> picture slot on Royuan boards: column-major, slot = column * 6 + row.
    Starting point from an RT100 (also 0x4010); numbering outside the main block
    changes per model.
    """
    columns = [
        ["KEY_ESC", "KEY_GRAVE", "KEY_TAB", "KEY_CAPS", "KEY_LSHIFT", "KEY_LCTRL"],
        ["KEY_F1", "KEY_1", "KEY_Q", "KEY_A", None, None],
        ["KEY_F2", "KEY_2", "KEY_W", "KEY_S", "KEY_Z", "KEY_LWIN"],
        ["KEY_F3", "KEY_3", "KEY_E", "KEY_D", "KEY_X", "KEY_LALT"],
        ["KEY_F4", "KEY_4", "KEY_R", "KEY_F", "KEY_C", None],
        ["KEY_F5", "KEY_5", "KEY_T", "KEY_G", "KEY_V", None],
        ["KEY_F6", "KEY_6", "KEY_Y", "KEY_H", "KEY_B", "KEY_SPACE"],
        ["KEY_F7", "KEY_7", "KEY_U", "KEY_J", "KEY_N", None],
        ["KEY_F8", "KEY_8", "KEY_I", "KEY_K", "KEY_M", "KEY_RALT"],
        ["KEY_F9", "KEY_9", "KEY_O", "KEY_L", "KEY_COMMA", "KEY_RWIN"],
        ["KEY_F10", "KEY_0", "KEY_P", "KEY_SEMICOLON", "KEY_DOT", "KEY_RCTRL"],
        ["KEY_F11", "KEY_MINUS", "KEY_LBRACKET", "KEY_QUOTE", "KEY_SLASH", "KEY_LEFT"],
        ["KEY_F12", "KEY_EQUAL", "KEY_RBRACKET", "KEY_BACKSLASH", "KEY_RSHIFT", "KEY_DOWN"],
        ["KEY_DEL", "KEY_BACKSPACE", "KEY_ENTER", "KEY_NUM_4", "KEY_UP", "KEY_RIGHT"],
        ["KEY_PGUP", "KEY_NUM_LOCK", "KEY_NUM_7", "KEY_NUM_5", "KEY_NUM_1", "KEY_NUM_0"],
        ["KEY_PGDN", "KEY_NUM_SLASH", "KEY_NUM_8", "KEY_NUM_6", "KEY_NUM_2", "KEY_NUM_DOT"],
        ["KEY_NUM_MINUS", "KEY_NUM_STAR", "KEY_NUM_9", "KEY_NUM_PLUS", "KEY_NUM_3", "KEY_NUM_ENTER"],
    ]
    mapping: Dict[str, int] = {}
    for c, column in enumerate(columns):
        for r, key in enumerate(column):
            if key:
                mapping[key] = c * 6 + r
    return mapping


ROYUAN_LED_MAP: Dict[str, int] = _build_royuan_led_map()


class RoyuanKeyboardDriver(KeyboardDevice):
    """Driver for ROYUAN gaming keyboards."""

    supports_per_key = True
    per_key_note = (
        "Los colores por tecla de este teclado se guardan en su memoria flash: los grupos "
        "se muestran fijos, sin animación, y cada cambio tarda unos segundos."
    )
    max_stream_fps = 0       # Flash only: never stream
    led_count = USERPIC_SLOTS
    led_probe_safe = False   # A per-LED sweep would mean over a hundred flash writes
    DRIVER_LED_MAP = ROYUAN_LED_MAP

    def __init__(
        self,
        device_id: str,
        name: str = "ROYUAN Gaming Keyboard",
        vendor_id: int = 0x3151,
        product_id: int = 0x4010,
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
        self.custom_label = "Teclado Completo (104 Teclas)"
        self._last_upload_start: float = -USERPIC_MIN_INTERVAL_S
        self._busy_until: float = 0.0            # flash write in progress
        self._picture_mode_active: bool = False

    def _calc_checksum_bit8(self, buf: bytearray) -> int:
        """Calculate ROYUAN Bit8 checksum: 0xFF - (sum(buf[0..8]) & 0xFF)."""
        s = sum(buf[:8]) & 0xFF
        return (0xFF - s) & 0xFF

    def build_ledparam_packet(
        self,
        mode_id: int,
        speed_level: int,
        brightness_level: int,
        color: RGBColor,
        is_rainbow: bool = False
    ) -> bytearray:
        """
        Builds a 64-byte feature report for SET_LEDPARAM.
        Byte 0: 0x07 (SET_LEDPARAM)
        Byte 1: mode_id
        Byte 2: speed (frame divider: 1 fastest .. 5 slowest)
        Byte 3: brightness (0..4)
        Byte 4: flags (0x07 fixed, 0x08 rainbow)
        Byte 5: Red
        Byte 6: Green
        Byte 7: Blue
        Byte 8: Checksum
        Bytes 9..63: 0x00
        """
        buf = bytearray(64)
        buf[0] = CMD_SET_LEDPARAM
        buf[1] = mode_id & 0xFF

        # speed_level: 0 (slow) .. 4 (fast). The wire value runs backwards, 5 .. 1.
        buf[2] = 5 - max(0, min(SPEED_LEVELS, speed_level))

        # Brightness 0..4
        clamped_bright = max(0, min(4, brightness_level))
        buf[3] = clamped_bright

        # Flags: 7 = fixed color, 8 = rainbow/dazzle
        flag = 0x08 if is_rainbow else 0x07
        buf[4] = flag

        # Clamped RGB
        r, g, b = color.r, color.g, color.b
        # Firmware special case: white 0xFFFFFF transmitted as 0xFAFAFA
        if (r, g, b) == (255, 255, 255):
            r, g, b = (0xFA, 0xFA, 0xFA)

        buf[5] = r
        buf[6] = g
        buf[7] = b

        buf[8] = self._calc_checksum_bit8(buf)
        return buf

    def _control_report(self):
        """Report used for commands, taken from the node's HID descriptor."""
        from omnirgb.core.hidio import read_node_reports, find_vendor_report, ReportInfo
        info = find_vendor_report(read_node_reports(self.hidraw_path or ""))
        # ROYUAN control interface: 64-byte Feature report without report ID
        return info or ReportInfo("feature", 0, 0xFFFF, 64)

    def send_feature_report(self, report_bytes: bytes) -> bool:
        """
        Send one 64-byte command to the ROYUAN lighting controller.

        The control interface (usage page 0xFFFF) ONLY declares a Feature
        report, so the command must travel as SET_REPORT(Feature) through
        HIDIOCSFEATURE. Older versions used os.write() (an Output report),
        which the firmware silently ignores: no effect was ever applied.
        """
        if not node_exists(self.hidraw_path):
            return False
        from omnirgb.core.hidio import HidrawDevice
        info = self._control_report()
        try:
            with self.hw_lock, HidrawDevice(self.hidraw_path) as dev:
                if info.kind == "feature":
                    dev.send_feature(info.report_id, bytes(report_bytes), info.size)
                else:
                    payload = bytes(report_bytes)[:info.size].ljust(info.size, b"\x00")
                    dev.write_output(bytes([info.report_id]) + payload)
                return True
        except PermissionError:
            # User hasn't run install_udev.sh yet
            return False
        except Exception as e:
            print(f"[OmniRGB][ROYUAN] send_feature_report error on {self.hidraw_path}: {e}")
            return False

    def query_ledparam(self) -> Optional[bytes]:
        """GET_LEDPARAM (0x87): current LED parameters, or None if it does not answer."""
        if not node_exists(self.hidraw_path):
            return None
        from omnirgb.core.hidio import HidrawDevice
        info = self._control_report()
        pkt = bytearray(64)
        pkt[0] = CMD_GET_LEDPARAM
        pkt[7] = (0xFF - (sum(pkt[:7]) & 0xFF)) & 0xFF   # GET uses the Bit7 checksum
        try:
            with self.hw_lock, HidrawDevice(self.hidraw_path) as dev:
                dev.send_feature(info.report_id, bytes(pkt), info.size)
                for _ in range(5):
                    time.sleep(0.05)
                    resp = dev.get_feature(info.report_id, info.size)
                    if resp and resp[0] == CMD_GET_LEDPARAM:
                        return resp
        except OSError:
            pass
        return None

    # ------------------------------------------------------------------
    # Per-key output: the user picture, stored in flash
    # ------------------------------------------------------------------
    @staticmethod
    def build_userpic_packets(leds: Dict[int, RGBColor]) -> List[bytearray]:
        data = bytearray(USERPIC_BYTES)
        for idx, col in leds.items():
            if 0 <= idx < USERPIC_SLOTS:
                data[idx * 3] = col.r & 0xFF
                data[idx * 3 + 1] = col.g & 0xFF
                data[idx * 3 + 2] = col.b & 0xFF
        packets = []
        for page in range(USERPIC_PAGES):
            buf = bytearray(64)
            buf[0] = CMD_SET_USERPIC
            buf[2] = USERPIC_BYTES & 0xFF
            buf[3] = USERPIC_BYTES >> 8
            buf[4] = page
            buf[7] = (0xFF - (sum(buf[:7]) & 0xFF)) & 0xFF
            chunk = data[page * USERPIC_PAGE_DATA:(page + 1) * USERPIC_PAGE_DATA]
            buf[8:8 + len(chunk)] = chunk
            packets.append(buf)
        return packets

    def _wait_for_flash(self) -> None:
        remaining = self._busy_until - time.monotonic()
        if remaining > 0:
            time.sleep(remaining)

    def _picture_digest(self, leds: Dict[int, RGBColor]) -> str:
        data = b"".join(bytes(leds[i].to_tuple()) if i in leds else b"\0\0\0"
                        for i in range(USERPIC_SLOTS))
        return hashlib.sha1(data).hexdigest()

    def _select_picture_mode(self) -> bool:
        ok = self.send_feature_report(bytes(self.build_ledparam_packet(
            mode_id=MODE_USER_PICTURE,
            speed_level=2,
            brightness_level=BRIGHTNESS_MAX,
            color=RGBColor(0, 200, 200),   # the firmware's own value for this mode
        )))
        self._picture_mode_active = ok
        return ok

    def send_led_colors(self, leds: Dict[int, RGBColor]) -> bool:
        """
        Store {led_index: color} as the user picture and show it. A picture identical
        to the one in flash is not rewritten: only the mode is selected if needed.
        """
        self._ensure_valid_hidraw_path()
        if not node_exists(self.hidraw_path):
            return False

        digest = self._picture_digest(leds)
        if digest == self.quirks().get("userpic_sha1"):
            self._wait_for_flash()
            return self._picture_mode_active or self._select_picture_mode()

        wait = self._last_upload_start + USERPIC_MIN_INTERVAL_S - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._wait_for_flash()
        self._last_upload_start = time.monotonic()
        for pkt in self.build_userpic_packets(leds):
            if not self.send_feature_report(bytes(pkt)):
                return False
            time.sleep(USERPIC_PAGE_DELAY_S)
        self._busy_until = time.monotonic() + USERPIC_SETTLE_S
        self.quirks()["userpic_sha1"] = digest
        save_device_quirks(self.vendor_id, self.product_id, self.quirks())
        self._wait_for_flash()
        # No redundant mode switch right after an upload: it is what stalls the endpoint.
        return self._picture_mode_active or self._select_picture_mode()

    # ------------------------------------------------------------------
    # Native firmware effect (whole keyboard)
    # ------------------------------------------------------------------
    def native_params(self):
        """(mode_id, speed_level 0..4, brightness 0..4, is_rainbow, color) for the base group."""
        base = self.get_base_group()
        mode = base.effect
        mode_id = ROYUAN_MODES.get(mode, MODE_STATIC)
        speed_level = max(0, min(SPEED_LEVELS, round(base.speed / 25)))
        if mode == LightingMode.DIGITAL_RAIN:
            speed_level = SPEED_LEVELS   # Matrix Rain always runs at the fastest clock
        brightness = max(0, min(BRIGHTNESS_MAX, math.ceil(base.brightness / 25)))

        is_rainbow = False
        if mode != LightingMode.SOUND_REACTIVE:
            if base.color_mode in (ColorMode.MULTICOLOR_SIMULTANEOUS, ColorMode.RANDOM_COLORS):
                is_rainbow = True
                if mode == LightingMode.STATIC:
                    mode_id = MODE_WAVE       # different colors at the same time
            elif base.color_mode == ColorMode.COLOR_CYCLE:
                is_rainbow = True
                if mode == LightingMode.STATIC:
                    mode_id = MODE_SPECTRUM   # all keys, color by color
        return mode_id, speed_level, brightness, is_rainbow, base.color

    def apply_native(self) -> bool:
        """Show the base group with the firmware's own effect."""
        self._ensure_valid_hidraw_path()
        self._wait_for_flash()
        self._picture_mode_active = False
        mode_id, speed_level, brightness, is_rainbow, color = self.native_params()
        packet = self.build_ledparam_packet(
            mode_id=mode_id,
            speed_level=speed_level,
            brightness_level=brightness,
            color=color,
            is_rainbow=is_rainbow
        )
        return self.send_feature_report(bytes(packet))
