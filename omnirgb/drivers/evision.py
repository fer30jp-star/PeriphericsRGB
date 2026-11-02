"""
OmniRGB - Redragon K585 DITI / EVision RGB Keyboard Driver
Reverse-engineered from OEM software (New_version-Redragon_K585RGB_Keyboard.exe).
Controls 42-key mechanical gaming keypad and Sonix SN32/EVision MCU devices (VID 0x320F).
"""

import os
import select
from typing import Optional, Dict, List
from omnirgb.core.device import KeyboardDevice
from omnirgb.core.enums import (
    ConnectionType, LightingMode, ColorMode, RGBColor, KeyboardZone
)

REPORT_ID = 0x04

CMD_UNLOCK = 0x01
CMD_COMMIT = 0x02
CMD_READ_MEM = 0x05
CMD_WRITE_MEM = 0x06

# Authentic OEM K585 Lighting Modes (from Main.ini / firmware)
EVISION_MODES: Dict[LightingMode, int] = {
    LightingMode.COLOR_WAVE: 1,       # Go with the stream (随波逐流)
    LightingMode.CLOUDS: 2,           # Clouds fly (彩云纷飞)
    LightingMode.WINDING_PATHS: 3,    # Winding paths (峰回路转)
    LightingMode.TRIAL_LIGHT: 4,      # Trial of light (光之审判)
    LightingMode.BREATHING: 5,        # Breathing (呼吸)
    LightingMode.STATIC: 6,           # Normally on / Static (常亮)
    LightingMode.REACTIVE_RIPPLE: 8,  # Ripple graff (泛起涟漪)
    LightingMode.REACTIVE_LINE: 9,    # Fast run without trace (奔逸绝尘)
    LightingMode.STARLIGHT: 10,       # Starlight (繁星点点)
    LightingMode.FLOWERS: 11,         # Flowers blooming (百花争艳)
    LightingMode.METEOR: 12,          # Swift action / Meteor (流星赶月)
    LightingMode.HURRICANE: 13,       # Hurricane (大鹏展翅)
    LightingMode.ACCUMULATE: 14,      # Accumulate (厚积薄发)
    LightingMode.DIGITAL_RAIN: 15,    # Digital Times / Matrix Rain (落雨纷纷)
    LightingMode.BOTH_WAYS: 16,       # Both ways (左右逢缘)
    LightingMode.SURMOUNT: 17,        # Surmount (众志成城)
    LightingMode.FAST_FURIOUS: 18,    # Fast and the Furious (速度激情)
    LightingMode.SPECTRUM_CYCLE: 1,   # Rainbow stream
    LightingMode.RAINBOW_CIRCLE: 1,   # Rainbow stream
    LightingMode.CUSTOM_MATRIX: 20,   # Coastal / Custom Per-Key (指点江山)
    LightingMode.SECTORS: 20,
    LightingMode.OFF: 6,              # Static with brightness 0
    LightingMode.SOUND_REACTIVE: 6,   # Sound Reactive -> expressed as Static w/ audio-driven brightness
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
        Builds parameter packet to write mode settings into device memory at address 0.
        Authentic K585 memory layout:
        buf[0] = 0x04 (Report ID)
        buf[3] = 0x06 (CMD_WRITE_MEM)
        buf[4] = 8    (Length: 8 data bytes)
        buf[5] = 0x00 (Addr Low)
        buf[6] = 0x00 (Addr High)
        buf[7] = 0x00 (Reserved)
        buf[8]  = Mode ID (1..20)
        buf[9]  = Brightness level (0..4)
        buf[10] = Speed level (0..25)
        buf[11] = Direction (0..1)
        buf[12] = DengCheck (0 = fixed color / cycle, 1 = simultaneous multicolor / rainbow across keys)
        buf[13] = Color Red (0..255)
        buf[14] = Color Green (0..255)
        buf[15] = Color Blue (0..255)
        """
        buf = bytearray(64)
        buf[0] = REPORT_ID
        buf[3] = CMD_WRITE_MEM
        buf[4] = 8
        buf[5] = 0x00
        buf[6] = 0x00
        buf[7] = 0x00

        buf[8] = mode & 0xFF
        buf[9] = brightness & 0xFF
        buf[10] = speed & 0xFF
        buf[11] = direction & 0xFF
        buf[12] = random_flag & 0xFF

        buf[13] = color.r & 0xFF
        buf[14] = color.g & 0xFF
        buf[15] = color.b & 0xFF

        self._compute_checksum(buf)
        return buf

    def send_reports(self, packets: List[bytearray]) -> bool:
        """
        Write reports to the EVision hidraw node using transceive protocol.
        Sends Unlock -> Writes -> Commit with response reading.
        """
        if not self.hidraw_path or not os.path.exists(self.hidraw_path):
            return False

        try:
            fd = os.open(self.hidraw_path, os.O_RDWR)
            try:
                for pkt in packets:
                    self._compute_checksum(pkt)
                    os.write(fd, pkt)
                    # Non-blocking check for ACK from controller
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

    def apply_oem_preset(self, preset_key: str) -> bool:
        """Apply an authentic OEM K585 game preset (FPS, MMO, MOBA, RTS, Matrix)."""
        if preset_key not in OEM_K585_PRESETS:
            return False

        info = OEM_K585_PRESETS[preset_key]
        self.lighting_mode = info["mode"]
        self.primary_color = info["primary_color"]
        self.secondary_color = info["secondary_color"]
        # Keep the base group in sync so apply_lighting() resolves the preset
        base = self.get_base_group()
        base.effect = info["mode"]
        base.color = info["primary_color"]
        if preset_key == "matrix":
            base.speed = 100
        return self.apply_lighting()

    def apply_lighting(self, target_group_id: Optional[str] = None) -> bool:
        """
        Apply lighting configuration to Redragon K585 DITI keyboard.
        Sends: UNLOCK -> WRITE PARAMETERS -> COMMIT.
        """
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

        mode_val = EVISION_MODES.get(mode, 6)

        # Scale brightness 0..4 (0=off, 4=max)
        if mode == LightingMode.OFF:
            bright_val = 0
            color = RGBColor(0, 0, 0)
        else:
            bright_val = max(0, min(4, int(bright / 25)))

        # Scale speed to hardware range 1..25 (25 is ultra-fast hardware maximum)
        # Give extra boost when speed is high or in Matrix Rain mode
        speed_val = max(1, min(25, int(round(speed * 0.25))))
        if speed >= 75:
            speed_val = 25
        elif speed >= 50:
            speed_val = max(18, speed_val)
        if mode == LightingMode.DIGITAL_RAIN:
            speed_val = 25 # Matrix Rain always runs at the ultra-fast hardware clock

        # Sound Reactive (audio): color and brightness are driven by the live
        # sound level (0.0 - 1.0) captured from the microphone / audio input.
        if mode == LightingMode.SOUND_REACTIVE:
            level = max(0.0, min(1.0, float(self.audio_level)))
            color = RGBColor(
                r=int(self.primary_color.r * level),
                g=int(self.primary_color.g * level),
                b=int(self.primary_color.b * level),
            )
            bright_val = max(0, min(4, int(round(level * (bright / 25.0)))))

        # Determine DengCheck (Multicolor simultaneous vs single color / cycle)
        if mode == LightingMode.SOUND_REACTIVE:
            random_flag = 0
        elif self.color_mode in [ColorMode.MULTICOLOR_SIMULTANEOUS, ColorMode.RANDOM_COLORS]:
            random_flag = 1 # Simultaneous different colors across keys
            if mode == LightingMode.STATIC:
                mode_val = 1 # Wave in multicolor mode
        elif self.color_mode == ColorMode.COLOR_CYCLE:
            random_flag = 0 # Monochromatic synchronized color cycle
            if mode == LightingMode.STATIC:
                mode_val = 1 # Wave/cycle synchronized
        else: # ColorMode.SINGLE or ColorMode.DUAL_PALETTE
            random_flag = 0
            # If mode is explicitly a rainbow effect, enable multicolor
            if mode in [LightingMode.COLOR_WAVE, LightingMode.RAINBOW_CIRCLE]:
                random_flag = 1

        # Construct full transaction sequence
        unlock_pkt = self.build_unlock_packet()
        mode_pkt = self.build_mode_packet(
            mode=mode_val,
            brightness=bright_val,
            speed=speed_val,
            direction=self.direction,
            random_flag=random_flag,
            color=color
        )
        commit_pkt = self.build_commit_packet()

        return self.send_reports([unlock_pkt, mode_pkt, commit_pkt])
