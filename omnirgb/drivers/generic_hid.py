"""
OmniRGB - Generic HID Keyboard & Mouse Driver
Fallback driver for unbranded or standard HID keyboards and mice.
"""

from typing import Optional
from omnirgb.core.device import KeyboardDevice, MouseDevice
from omnirgb.core.enums import ConnectionType, LightingMode, RGBColor

class GenericHIDKeyboard(KeyboardDevice):
    """Fallback driver for generic RGB keyboards."""

    def __init__(
        self,
        device_id: str,
        name: str = "Generic HID Keyboard",
        vendor_id: int = 0x0000,
        product_id: int = 0x0000,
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
        self.custom_label = "Teclado Genérico"

    def apply_native(self) -> bool:
        # Software representation only (no known protocol)
        return True


class GenericHIDMouse(MouseDevice):
    """Fallback driver for generic gaming mice."""

    def __init__(
        self,
        device_id: str,
        name: str = "Generic HID Mouse",
        vendor_id: int = 0x0000,
        product_id: int = 0x0000,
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
        self.custom_label = "Ratón Genérico"

    def apply_dpi(self) -> bool:
        return True

    def apply_polling_rate(self) -> bool:
        return True

    def apply_lighting(self) -> bool:
        return True
