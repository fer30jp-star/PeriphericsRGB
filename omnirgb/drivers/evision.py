"""
OmniRGB - EVision / Sonix RGB Keyboard Driver
Implements 64-byte Output Reports for EVision / Sonix MCU keyboards (VID 0x320F).
Supports Redragon, E-Element, MageGee, Tecware, and Sonix SN32 based boards.
"""

import os
import struct
from typing import Optional, Dict, List
from omnirgb.core.device import KeyboardDevice
from omnirgb.core.enums import ConnectionType, LightingMode, RGBColor, KeyboardZone

REPORT_ID = 0x04

CMD_BEGIN = 0x01
CMD_END = 0x02
CMD_SET_PARAMETER = 0x06
CMD_READ_CUSTOM_DATA = 0x10
CMD_WRITE_CUSTOM_DATA = 0x11

PARAM_MODE = 0x00
PARAM_BRIGHTNESS = 0x01
PARAM_SPEED = 0x02
PARAM_DIRECTION = 0x03
PARAM_RANDOM_FLAG = 0x04
PARAM_COLOR = 0x05

# EVision mode numbers
EVISION_MODES: Dict[LightingMode, int] = {
    LightingMode.STATIC: 0x06,
    LightingMode.BREATHING: 0x01,
    LightingMode.COLOR_WAVE: 0x02,
    LightingMode.REACTIVE_RIPPLE: 0x08,
    LightingMode.REACTIVE_LINE: 0x09,
    LightingMode.STARLIGHT: 0x0A,
    LightingMode.SPECTRUM_CYCLE: 0x0B,
    LightingMode.HURRICANE: 0x0D,
    LightingMode.VISOR: 0x10,
    LightingMode.RAINBOW_CIRCLE: 0x12,
    LightingMode.CUSTOM_MATRIX: 0x14,
    LightingMode.SECTORS: 0x14,
    LightingMode.OFF: 0x06,
}

class EvisionKeyboardDriver(KeyboardDevice):
    """Driver for EVision / Redragon mechanical keyboards."""

    def __init__(
        self,
        device_id: str,
        name: str = "Evision RGB Keyboard",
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
        self.custom_label = "Teclado de Escribir"

    def _compute_checksum(self, buf: bytearray):
        """16-bit little endian checksum over bytes [3..64] stored at [1..2]."""
        checksum = sum(buf[3:64]) & 0xFFFF
        buf[1] = checksum & 0xFF
        buf[2] = (checksum >> 8) & 0xFF

    def build_mode_packet(
        self,
        mode: int,
        brightness: int,
        speed: int,
        direction: int,
        random_flag: int,
        color: RGBColor
    ) -> bytearray:
        """
        Builds parameter packet to set keyboard mode.
        buf[0] = 0x04 (Report ID)
        buf[3] = 0x06 (CMD_SET_PARAMETER)
        buf[4] = 8    (param data length)
        buf[5] = 0    (param start index)
        buf[6..13] = [mode, brightness, speed, direction, random, r, g, b]
        """
        buf = bytearray(64)
        buf[0] = REPORT_ID
        buf[3] = CMD_SET_PARAMETER
        buf[4] = 8
        buf[5] = 0

        buf[6] = mode & 0xFF
        buf[7] = brightness & 0xFF
        buf[8] = speed & 0xFF
        buf[9] = direction & 0xFF
        buf[10] = random_flag & 0xFF
        buf[11] = color.r & 0xFF
        buf[12] = color.g & 0xFF
        buf[13] = color.b & 0xFF

        self._compute_checksum(buf)
        return buf

    def build_custom_color_packets(self, color_matrix: List[RGBColor]) -> List[bytearray]:
        """
        Split custom LED color matrix (e.g. 104 keys) into 54-byte chunks.
        Preceded by CMD_BEGIN and followed by CMD_END.
        """
        packets = []

        # 1. CMD_BEGIN packet
        begin_pkt = bytearray(64)
        begin_pkt[0] = REPORT_ID
        begin_pkt[1] = CMD_BEGIN
        begin_pkt[2] = 0x00
        begin_pkt[3] = CMD_BEGIN
        packets.append(begin_pkt)

        # 2. Build flat RGB data
        raw_data = bytearray()
        for c in color_matrix:
            raw_data.extend([c.r, c.g, c.b])

        # 3. Chunk into 54-byte packets (0x36)
        max_chunk = 54
        offset = 0
        while offset < len(raw_data):
            chunk = raw_data[offset:offset + max_chunk]
            pkt = bytearray(64)
            pkt[0] = REPORT_ID
            pkt[3] = CMD_WRITE_CUSTOM_DATA
            pkt[4] = len(chunk)
            pkt[5] = offset & 0xFF
            pkt[6] = (offset >> 8) & 0xFF
            pkt[8:8 + len(chunk)] = chunk
            self._compute_checksum(pkt)
            packets.append(pkt)
            offset += len(chunk)

        # 4. CMD_END packet
        end_pkt = bytearray(64)
        end_pkt[0] = REPORT_ID
        end_pkt[1] = CMD_END
        end_pkt[2] = 0x00
        end_pkt[3] = CMD_END
        packets.append(end_pkt)

        return packets

    def send_reports(self, packets: List[bytearray]) -> bool:
        """Write reports to the EVision hidraw node."""
        if not self.hidraw_path:
            return False

        try:
            with open(self.hidraw_path, "wb", buffering=0) as f:
                for pkt in packets:
                    f.write(bytes(pkt))
            return True
        except PermissionError:
            return False
        except Exception:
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
        """Apply lighting configuration to EVision keyboard."""
        self._ensure_valid_hidraw_path()

        target_group = None
        if target_group_id and target_group_id in self.groups:
            target_group = self.groups[target_group_id]
        elif target_group_id == "base_group":
            target_group = self.get_base_group()
        else:
            base = self.get_base_group()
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

        mode_val = EVISION_MODES.get(mode, 0x06)
        bright_val = max(0, min(4, int(bright / 25)))
        speed_val = max(0, min(10, int(speed / 10)))
        random_flag = 1 if mode in [
            LightingMode.COLOR_WAVE,
            LightingMode.SPECTRUM_CYCLE,
            LightingMode.RAINBOW_CIRCLE
        ] else 0

        pkt = self.build_mode_packet(
            mode=mode_val,
            brightness=bright_val,
            speed=speed_val,
            direction=self.direction,
            random_flag=random_flag,
            color=color
        )
        return self.send_reports([pkt])
