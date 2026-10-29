"""
OmniRGB - Logitech Gaming Mouse Driver
Implements Logitech HID++ 2.0 / 4.5 and Linux sysfs integration for G-series mice.
Specialized for Logitech G502 X LIGHTSPEED, G502 Hero, G Pro, and related models.
"""

import os
import glob
from typing import Optional, List, Dict, Any
from omnirgb.core.device import MouseDevice
from omnirgb.core.enums import (
    ConnectionType, LightingMode, RGBColor,
    DpiStage, MouseCapabilities
)

# HID++ 2.0 Long Report ID
REPORT_ID_LONG = 0x11
DEVICE_INDEX_DEFAULT = 0xFF

# Well-known HID++ Feature IDs
FEATURE_ROOT = 0x0000
FEATURE_FEATURE_SET = 0x0001
FEATURE_DEVICE_INFO = 0x0003
FEATURE_BATTERY_STATUS = 0x1000
FEATURE_UNIFIED_BATTERY = 0x1004
FEATURE_ADJUSTABLE_DPI = 0x2201
FEATURE_REPORT_RATE = 0x8060
FEATURE_RGB_EFFECTS = 0x8070

class LogitechMouseDriver(MouseDevice):
    """Driver for Logitech G-series gaming mice."""

    def __init__(
        self,
        device_id: str,
        name: str = "Logitech G502 X LIGHTSPEED",
        vendor_id: int = 0x046D,
        product_id: int = 0x409F,
        hidraw_path: Optional[str] = None,
        connection_type: ConnectionType = ConnectionType.WIRELESS_DONGLE,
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
        self.custom_label = "Ratón Inalámbrico Gaming"
        self.capabilities = MouseCapabilities(
            has_rgb=True,
            supports_dpi=True,
            min_dpi=100,
            max_dpi=25600,
            dpi_step=50,
            supports_polling_rate=True,
            polling_rates=[125, 250, 500, 1000],
            supports_battery_report=True,
            has_onboard_profiles=True,
            num_zones=1
        )

        # Default G502 X DPI stages
        self.dpi_stages = [
            DpiStage(stage_id=0, dpi=400, is_active=False),
            DpiStage(stage_id=1, dpi=800, is_active=False),
            DpiStage(stage_id=2, dpi=1600, is_active=True),
            DpiStage(stage_id=3, dpi=3200, is_active=False),
            DpiStage(stage_id=4, dpi=6400, is_active=False),
        ]
        self.current_dpi = 1600
        self.sniper_dpi = 400
        self.polling_rate = 1000

        # Discover sysfs power supply for real-time battery
        self._find_power_supply()
        self.refresh_battery()

    def _find_power_supply(self):
        """Locate /sys/class/power_supply/hidpp_battery_* corresponding to this device."""
        for ps in glob.glob("/sys/class/power_supply/hidpp_battery_*"):
            self.power_supply_path = ps
            break

    def refresh_battery(self) -> Optional[int]:
        """Fetch battery percentage and charging status from Linux kernel power_supply."""
        if not self.power_supply_path or not os.path.exists(self.power_supply_path):
            self._find_power_supply()

        if self.power_supply_path and os.path.exists(self.power_supply_path):
            cap_file = os.path.join(self.power_supply_path, "capacity")
            status_file = os.path.join(self.power_supply_path, "status")
            try:
                if os.path.exists(cap_file):
                    with open(cap_file, "r") as f:
                        self.battery_percent = int(f.read().strip())
                if os.path.exists(status_file):
                    with open(status_file, "r") as f:
                        raw_status = f.read().strip()
                        if raw_status in ["Unknown", ""]:
                            self.battery_status = "Inalámbrico (En uso)"
                        else:
                            self.battery_status = raw_status
                return self.battery_percent
            except Exception:
                pass
        return self.battery_percent

    def build_hidpp_packet(
        self,
        feature_index: int,
        function_id: int,
        params: bytes = b""
    ) -> bytearray:
        """
        Builds a 20-byte Logitech HID++ 2.0 Long Report.
        buf[0] = 0x11 (Long Report)
        buf[1] = Device Index (0xFF for direct)
        buf[2] = Feature Index
        buf[3] = (function_id << 4) | software_id
        buf[4..19] = parameters
        """
        buf = bytearray(20)
        buf[0] = REPORT_ID_LONG
        buf[1] = DEVICE_INDEX_DEFAULT
        buf[2] = feature_index & 0xFF
        buf[3] = ((function_id & 0x0F) << 4) | 0x01

        if params:
            buf[4:4 + len(params)] = params[:16]

        return buf

    def send_hidpp(self, packet: bytearray) -> bool:
        """Send HID++ packet to mouse node."""
        if not self.hidraw_path:
            return False

        try:
            with open(self.hidraw_path, "wb", buffering=0) as f:
                f.write(bytes(packet))
            return True
        except PermissionError:
            return False
        except Exception:
            return False

    def apply_dpi(self) -> bool:
        """Apply active DPI to G502 X via HID++ or software curve."""
        # HID++ Adjustable DPI feature write
        # High byte and Low byte of DPI
        dpi_high = (self.current_dpi >> 8) & 0xFF
        dpi_low = self.current_dpi & 0xFF
        pkt = self.build_hidpp_packet(
            feature_index=0x06, # Typically resolved AdjustableDPI feature index
            function_id=0x01,   # setDpi
            params=bytes([0x01, dpi_high, dpi_low]) # Sensor 1, DPI
        )
        self.send_hidpp(pkt)
        return True

    def apply_polling_rate(self) -> bool:
        """Apply polling rate (125, 250, 500, 1000 Hz)."""
        rate_ms = {
            1000: 1,
            500: 2,
            250: 4,
            125: 8
        }.get(self.polling_rate, 1)

        pkt = self.build_hidpp_packet(
            feature_index=0x07, # ReportRate feature index
            function_id=0x01,   # setReportRate
            params=bytes([rate_ms])
        )
        self.send_hidpp(pkt)
        return True

    def apply_lighting(self) -> bool:
        """Apply LED / RGB mode to Logitech mouse."""
        # Mode codes for Logitech HID++ RGB
        mode_code = 0x01 # Static
        if self.lighting_mode == LightingMode.BREATHING:
            mode_code = 0x02
        elif self.lighting_mode in [LightingMode.COLOR_WAVE, LightingMode.SPECTRUM_CYCLE]:
            mode_code = 0x03
        elif self.lighting_mode == LightingMode.OFF:
            mode_code = 0x00

        speed_ms_high = 0x03
        speed_ms_low = 0xE8 # 1000ms

        pkt = self.build_hidpp_packet(
            feature_index=0x08, # RGB Effects feature index
            function_id=0x01,   # setRgbEffect
            params=bytes([
                0x00, # Zone 0 (Primary / Logo / Strip)
                mode_code,
                self.primary_color.r,
                self.primary_color.g,
                self.primary_color.b,
                speed_ms_high,
                speed_ms_low,
                int(self.brightness)
            ])
        )
        self.send_hidpp(pkt)
        return True
