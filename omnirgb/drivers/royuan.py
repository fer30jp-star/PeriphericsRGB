"""
OmniRGB - ROYUAN Keyboard Driver
Implements 64-byte HID feature reports for ROYUAN MCU boards (VID 0x3151).
Supports Epomaker, Attack Shark, RK, Xinmeng, Akko, and white-label mechanical keyboards.
"""

import os
import select
import struct
from typing import Optional, Dict
from omnirgb.core.device import KeyboardDevice
from omnirgb.core.enums import ConnectionType, LightingMode, ColorMode, RGBColor, KeyboardZone

CMD_SET_LEDPARAM = 0x07
CMD_GET_LEDPARAM = 0x87
CMD_SET_USERPIC = 0x0C
CMD_SET_PROFILE = 0x05

# Mode mapping to ROYUAN firmware LED mode IDs
ROYUAN_MODES: Dict[LightingMode, int] = {
    LightingMode.STATIC: 1,
    LightingMode.BREATHING: 2,
    LightingMode.COLOR_WAVE: 3,
    LightingMode.SPECTRUM_CYCLE: 4,
    LightingMode.REACTIVE_RIPPLE: 5,
    LightingMode.REACTIVE_LINE: 6,
    LightingMode.STARLIGHT: 7,
    LightingMode.HURRICANE: 8,
    LightingMode.VISOR: 9,
    LightingMode.RAINBOW_CIRCLE: 10,
    LightingMode.DIGITAL_RAIN: 11,  # Digital Rain / Matrix
    LightingMode.METEOR: 12,        # Meteor / Shooting star
    LightingMode.CLOUDS: 3,
    LightingMode.FLOWERS: 8,
    LightingMode.ACCUMULATE: 2,
    LightingMode.SURMOUNT: 9,
    LightingMode.BOTH_WAYS: 10,
    LightingMode.WINDING_PATHS: 3,
    LightingMode.TRIAL_LIGHT: 6,
    LightingMode.FAST_FURIOUS: 5,
    LightingMode.CUSTOM_MATRIX: 13, # User picture / per-key custom matrix
    LightingMode.SECTORS: 13,
    LightingMode.OFF: 0,
    LightingMode.SOUND_REACTIVE: 1,  # Sound Reactive -> expressed as Static w/ audio-driven brightness
}

class RoyuanKeyboardDriver(KeyboardDevice):
    """Driver for ROYUAN gaming keyboards."""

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
        Byte 2: speed (wire divider 1..5)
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

        # Wire speed runs 1..5 (5 is slowest, 1 fastest)
        # speed_level input is 0..4 (0 slow, 4 fast)
        clamped_speed = max(0, min(4, speed_level))
        buf[2] = 5 - clamped_speed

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

    def send_feature_report(self, report_bytes: bytes) -> bool:
        """Send a 64-byte feature report to the device via hidraw or hidapi."""
        if not self.hidraw_path:
            return False

        try:
            fd = os.open(self.hidraw_path, os.O_RDWR)
            try:
                os.write(fd, bytes(report_bytes))
                # Non blocking check for ACK from controller
                r, _, _ = select.select([fd], [], [], 0.05)
                if r:
                    try:
                        os.read(fd, 64)
                    except Exception:
                        pass
                return True
            finally:
                os.close(fd)
        except PermissionError:
            # User hasn't run install_udev.sh yet
            return False
        except Exception as e:
            import traceback
            print(f"[OmniRGB][ROYuan] send_feature_report error on {self.hidraw_path}: {e}")
            traceback.print_exc()
            return False

    def _ensure_valid_hidraw_path(self):
        """Auto-rebind to active hidraw endpoint if device re-enumerated."""
        if not self.hidraw_path or not os.path.exists(self.hidraw_path):
            from omnirgb.core.detector import PeripheralDetector
            for d in PeripheralDetector.scan():
                if d.vendor_id == self.vendor_id and d.product_id == self.product_id:
                    self.hidraw_path = d.hidraw_path
                    break

    def apply_lighting(self, target_group_id: Optional[str] = None) -> bool:
        """Apply lighting configuration to ROYUAN keyboard."""
        self._ensure_valid_hidraw_path()

        target_group = None
        if target_group_id and target_group_id in self.groups:
            target_group = self.groups[target_group_id]
        elif target_group_id == "base_group":
            target_group = self.get_base_group()
        else:
            # Check if any custom group is selected or fall back to base group
            base = self.get_base_group()
            custom_groups = [g for g in self.groups.values() if not g.is_base and g.keys]
            # If a custom group is explicitly marked or present, use base or custom as appropriate
            target_group = base

        if target_group:
            mode = target_group.effect
            color = target_group.color
            bright = target_group.brightness
            speed = target_group.speed
        else:
            mode = self.lighting_mode
            color = self.primary_color
            bright = self.brightness
            speed = self.speed

        mode_id = ROYUAN_MODES.get(mode, 1)

        # Speed scaling: ROYUAN wire speed 1 (fastest) to 5 (slowest)
        # speed_idx 4 produces wire speed 1
        if mode == LightingMode.DIGITAL_RAIN:
            speed_idx = 4 # Matrix Rain: max animation clock on ROYUAN
        else:
            speed_idx = max(0, min(4, int(speed / 25)))
            if speed >= 70:
                speed_idx = 4 # Maximum animation clock for high speed

        bright_idx = max(0, min(4, int(bright / 25)))

        # Sound Reactive (audio): color and brightness are driven by the live
        # sound level (0.0 - 1.0) captured from the microphone / audio input.
        if mode == LightingMode.SOUND_REACTIVE:
            level = max(0.0, min(1.0, float(self.audio_level)))
            color = RGBColor(
                r=int(self.primary_color.r * level),
                g=int(self.primary_color.g * level),
                b=int(self.primary_color.b * level),
            )
            bright_idx = max(0, min(4, int(round(level * (bright / 25.0)))))

        # Color mode handling
        if mode == LightingMode.SOUND_REACTIVE:
            is_rainbow = False
        elif self.color_mode in [ColorMode.MULTICOLOR_SIMULTANEOUS, ColorMode.RANDOM_COLORS]:
            is_rainbow = True
            if mode == LightingMode.STATIC:
                mode_id = 3 # Color wave for simultaneous multicolor
        elif self.color_mode == ColorMode.COLOR_CYCLE:
            is_rainbow = True
            mode_id = 4 # Mode 4 = Spectrum cycle (synchronized color-by-color across entire keyboard)
        elif self.color_mode == ColorMode.SINGLE:
            is_rainbow = False
            # When user selects single color, prevent forcing rainbow unless mode strictly requires it
        else: # DUAL_PALETTE
            is_rainbow = False

        if mode in [LightingMode.COLOR_WAVE, LightingMode.SPECTRUM_CYCLE, LightingMode.RAINBOW_CIRCLE]:
            if self.color_mode != ColorMode.SINGLE:
                is_rainbow = True

        packet = self.build_ledparam_packet(
            mode_id=mode_id,
            speed_level=speed_idx,
            brightness_level=bright_idx,
            color=color,
            is_rainbow=is_rainbow
        )
        return self.send_feature_report(bytes(packet))
