"""
OmniRGB - Unit Tests
Verifies packet construction, checksum algorithms, and device detection.
"""

import unittest
from omnirgb.core.enums import LightingMode, RGBColor, KeyboardZone
from omnirgb.drivers.royuan import RoyuanKeyboardDriver
from omnirgb.drivers.evision import EvisionKeyboardDriver
from omnirgb.drivers.logitech import LogitechMouseDriver
from omnirgb.core.detector import PeripheralDetector

class TestOmniRGBProtocols(unittest.TestCase):

    def test_royuan_packet_and_checksum(self):
        driver = RoyuanKeyboardDriver(device_id="test_royuan")
        color = RGBColor(255, 0, 128)
        pkt = driver.build_ledparam_packet(
            mode_id=2, # Breathing
            speed_level=3,
            brightness_level=4,
            color=color,
            is_rainbow=False
        )

        self.assertEqual(len(pkt), 64)
        self.assertEqual(pkt[0], 0x07) # SET_LEDPARAM
        self.assertEqual(pkt[1], 2)    # mode
        self.assertEqual(pkt[2], 5 - 3) # wire speed = 2
        self.assertEqual(pkt[3], 4)    # brightness
        self.assertEqual(pkt[4], 0x07) # fixed flag
        self.assertEqual(pkt[5], 255)  # R
        self.assertEqual(pkt[6], 0)    # G
        self.assertEqual(pkt[7], 128)  # B

        # Checksum verification: 0xFF - (sum(pkt[:8]) & 0xFF)
        expected_cs = (0xFF - (sum(pkt[:8]) & 0xFF)) & 0xFF
        self.assertEqual(pkt[8], expected_cs)

    def test_evision_checksum_and_mode_packet(self):
        driver = EvisionKeyboardDriver(device_id="test_evision")
        color = RGBColor(0, 255, 200)
        pkt = driver.build_mode_packet(
            mode=0x06, # Static
            brightness=4,
            speed=5,
            direction=0,
            random_flag=0,
            color=color
        )

        self.assertEqual(len(pkt), 64)
        self.assertEqual(pkt[0], 0x04) # Report ID
        self.assertEqual(pkt[3], 0x06) # CMD_WRITE_MEM
        self.assertEqual(pkt[4], 16)   # Param length
        self.assertEqual(pkt[8], 0x06) # Static mode at offset 8
        self.assertEqual(pkt[9], 4)    # Brightness
        self.assertEqual(pkt[10], 5)   # Speed
        self.assertEqual(pkt[13], 0)   # R
        self.assertEqual(pkt[14], 255) # G
        self.assertEqual(pkt[15], 200) # B

        # Checksum verification: 16-bit LE sum of pkt[3..64] at [1..2]
        calc_cs = sum(pkt[3:64]) & 0xFFFF
        stored_cs = pkt[1] | (pkt[2] << 8)
        self.assertEqual(stored_cs, calc_cs)

    def test_evision_unlock_and_commit_packets(self):
        driver = EvisionKeyboardDriver(device_id="test_evision")
        unlock = driver.build_unlock_packet()
        self.assertEqual(len(unlock), 64)
        self.assertEqual(unlock[0], 0x04)
        self.assertEqual(unlock[3], 0x01) # Unlock
        self.assertEqual(unlock[1] | (unlock[2] << 8), sum(unlock[3:64]) & 0xFFFF)

        commit = driver.build_commit_packet()
        self.assertEqual(len(commit), 64)
        self.assertEqual(commit[0], 0x04)
        self.assertEqual(commit[3], 0x02) # Commit
        self.assertEqual(commit[1] | (commit[2] << 8), sum(commit[3:64]) & 0xFFFF)

    def test_logitech_hidpp_packet(self):
        driver = LogitechMouseDriver(device_id="test_mouse")
        pkt = driver.build_hidpp_packet(
            feature_index=0x06,
            function_id=0x01,
            params=bytes([0x01, 0x06, 0x40]) # 1600 DPI
        )

        self.assertEqual(len(pkt), 20)
        self.assertEqual(pkt[0], 0x11) # Long report ID
        self.assertEqual(pkt[1], 0xFF) # Device index
        self.assertEqual(pkt[2], 0x06) # Feature index
        self.assertEqual(pkt[3] >> 4, 0x01) # Function ID
        self.assertEqual(pkt[4], 0x01)
        self.assertEqual(pkt[5], 0x06)
        self.assertEqual(pkt[6], 0x40)

    def test_peripheral_detector_scopes_keyboards_and_mice(self):
        devs = PeripheralDetector.scan()
        # Ensure only keyboards and mice are returned
        for d in devs:
            self.assertIn(d.device_type, [d.device_type.KEYBOARD, d.device_type.MOUSE])

class TestNewLightingAndPresets(unittest.TestCase):

    def test_matrix_rain_mode_defined_and_mapped(self):
        from omnirgb.drivers.royuan import ROYUAN_MODES
        from omnirgb.drivers.evision import EVISION_MODES

        self.assertIn(LightingMode.DIGITAL_RAIN, ROYUAN_MODES)
        self.assertEqual(ROYUAN_MODES[LightingMode.DIGITAL_RAIN], 11)

        self.assertIn(LightingMode.DIGITAL_RAIN, EVISION_MODES)
        self.assertEqual(EVISION_MODES[LightingMode.DIGITAL_RAIN], 15)

    def test_popular_color_presets_exist(self):
        from omnirgb.core.enums import POPULAR_COLOR_PRESETS
        self.assertGreaterEqual(len(POPULAR_COLOR_PRESETS), 8)
        preset_ids = [p.id for p in POPULAR_COLOR_PRESETS]
        self.assertIn("matrix", preset_ids)
        self.assertIn("cyberpunk", preset_ids)
        self.assertIn("synthwave", preset_ids)
        self.assertIn("tokyo", preset_ids)

    def test_oem_k585_game_presets(self):
        from omnirgb.drivers.evision import OEM_K585_PRESETS
        self.assertIn("fps", OEM_K585_PRESETS)
        self.assertIn("mmo", OEM_K585_PRESETS)
        self.assertIn("moba", OEM_K585_PRESETS)
        self.assertIn("rts", OEM_K585_PRESETS)
        self.assertIn("matrix", OEM_K585_PRESETS)

    def test_color_modes_and_spectrum(self):
        from omnirgb.core.enums import ColorMode
        driver = EvisionKeyboardDriver(device_id="test_evision")
        driver.color_mode = ColorMode.SPECTRUM
        self.assertEqual(driver.color_mode, ColorMode.SPECTRUM)

if __name__ == "__main__":
    unittest.main()
