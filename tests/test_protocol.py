"""
OmniRGB - Unit Tests
Verifies packet construction, checksum algorithms, and device detection.
"""

import unittest

import _isolate  # noqa: F401
from omnirgb.core.enums import LightingMode, RGBColor, KeyboardZone, ColorMode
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
            speed=25,
            direction=0,
            random_flag=1, # Simultaneous multicolors (DengCheck)
            color=color
        )

        self.assertEqual(len(pkt), 64)
        self.assertEqual(pkt[0], 0x04) # Report ID
        self.assertEqual(pkt[3], 0x06) # CMD_WRITE_MEM
        self.assertEqual(pkt[4], 8)    # Param length (OEM authentic: 8 bytes)
        self.assertEqual(pkt[8], 0x06) # Static mode at offset 8
        self.assertEqual(pkt[9], 4)    # Brightness
        self.assertEqual(pkt[10], 25)  # Speed (authentic OEM supports up to 25)
        self.assertEqual(pkt[11], 0)   # Direction
        self.assertEqual(pkt[12], 1)   # DengCheck (simultaneous multicolor / rainbow across keys)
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
        self.assertEqual(ROYUAN_MODES[LightingMode.DIGITAL_RAIN], 17)  # Snowfall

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
        driver.color_mode = ColorMode.MULTICOLOR_SIMULTANEOUS
        self.assertEqual(driver.color_mode, ColorMode.MULTICOLOR_SIMULTANEOUS)
        self.assertEqual(driver.color_mode, ColorMode.SPECTRUM) # Backward-compatible alias

        driver.color_mode = ColorMode.COLOR_CYCLE
        self.assertEqual(driver.color_mode.value, "cycle")

        driver.color_mode = ColorMode.RANDOM_COLORS
        self.assertEqual(driver.color_mode.value, "random")

    def test_evision_dengcheck_and_turbo_speed(self):
        driver = EvisionKeyboardDriver(device_id="test_evision")
        driver.color_mode = ColorMode.MULTICOLOR_SIMULTANEOUS
        driver.speed = 100
        driver.lighting_mode = LightingMode.DIGITAL_RAIN

        # Test build_mode_packet with simultaneous multicolor & turbo speed 25
        pkt = driver.build_mode_packet(
            mode=15,
            brightness=4,
            speed=25,
            direction=0,
            random_flag=1,
            color=RGBColor(0, 255, 65)
        )
        self.assertEqual(pkt[8], 15)   # Matrix Rain mode ID
        self.assertEqual(pkt[10], 25)  # Max hardware clock speed
        self.assertEqual(pkt[12], 1)   # DengCheck = 1 (multicolor simultaneous)

    def test_royuan_multicolor_and_turbo_speed(self):
        from omnirgb.drivers.royuan import RoyuanKeyboardDriver
        driver = RoyuanKeyboardDriver(device_id="test_royuan")
        driver.color_mode = ColorMode.MULTICOLOR_SIMULTANEOUS
        driver.speed = 100
        driver.lighting_mode = LightingMode.DIGITAL_RAIN

        pkt = driver.build_ledparam_packet(
            mode_id=11,
            speed_level=4, # wire speed 1 = fastest
            brightness_level=4,
            color=RGBColor(0, 255, 65),
            is_rainbow=True
        )
        self.assertEqual(pkt[1], 11) # Matrix Rain mode
        self.assertEqual(pkt[2], 1)  # Wire speed 1 = fastest clock divider
        self.assertEqual(pkt[4], 0x08) # Rainbow / multicolor flag

    def test_matrix_rain_forces_ultra_fast_hardware_clock(self):
        """Matrix Rain must always run at the fastest hardware animation clock."""
        from omnirgb.drivers.evision import EvisionKeyboardDriver, EVISION_MODES
        from omnirgb.drivers.royuan import RoyuanKeyboardDriver, ROYUAN_MODES

        evision = EvisionKeyboardDriver(device_id="test_evision")
        evision.lighting_mode = LightingMode.DIGITAL_RAIN
        evision.speed = 10  # low user speed -> still ultra fast for Matrix
        self.assertEqual(EVISION_MODES[LightingMode.DIGITAL_RAIN], 15)

        royuan = RoyuanKeyboardDriver(device_id="test_royuan")
        royuan.lighting_mode = LightingMode.DIGITAL_RAIN
        royuan.speed = 10
        self.assertEqual(ROYUAN_MODES[LightingMode.DIGITAL_RAIN], 17)  # Snowfall

    def test_sound_reactive_mode_mapped_to_solid_on_both_drivers(self):
        from omnirgb.drivers.evision import EvisionKeyboardDriver, EVISION_MODES
        from omnirgb.drivers.royuan import RoyuanKeyboardDriver, ROYUAN_MODES

        evision = EvisionKeyboardDriver(device_id="test_evision")
        self.assertEqual(EVISION_MODES[LightingMode.SOUND_REACTIVE], 6) # Static

        royuan = RoyuanKeyboardDriver(device_id="test_royuan")
        self.assertEqual(ROYUAN_MODES[LightingMode.SOUND_REACTIVE], 1) # Static

    def test_audio_wave_bottom_to_top(self):
        """Sound reactive wave: lit band grows from bottom row towards top row."""
        from omnirgb.core.device import KeyboardDevice
        from omnirgb.core.layout import get_all_keys_in_layout, FULL_104_LAYOUT
        dev = KeyboardDevice(device_id="test_kbd", name="Test", vendor_id=0x320F, product_id=0x5000)
        dev.primary_color = RGBColor(0, 255, 65)
        dev.audio_level = 0.0
        self.assertEqual(dev.get_audio_wave_colors(0.0), {})

        expected_count = len([k for k in get_all_keys_in_layout(FULL_104_LAYOUT)])
        ordered = dev.get_ordered_key_ids_bottom_to_top()
        self.assertEqual(len(ordered), expected_count)

        colors = dev.get_audio_wave_colors(1.0)
        bottom_key = ordered[0]
        self.assertIn(bottom_key, colors)

        # At half level the bottom-most keys are lit and the top-most are not
        colors_half = dev.get_audio_wave_colors(0.5)
        self.assertIn(ordered[0], colors_half)
        self.assertNotIn(ordered[-1], colors_half)

    def test_audio_wave_intensity_is_relative_to_level(self):
        from omnirgb.core.device import KeyboardDevice
        dev = KeyboardDevice(device_id="test_kbd", name="Test", vendor_id=0x320F, product_id=0x5000)
        dev.primary_color = RGBColor(0, 255, 65)
        colors = dev.get_audio_wave_colors(0.5)
        for kid, col in colors.items():
            self.assertLessEqual(col.r, 255)
            self.assertLessEqual(col.g, int(255 * 0.5) + 1)
            self.assertLessEqual(col.b, int(65 * 0.5) + 1)

    def test_key_color_override_priority(self):
        """Explicit per-key colors (key_colors) take priority over general color."""
        from omnirgb.core.device import KeyboardDevice
        dev = KeyboardDevice(device_id="test_kbd", name="Test", vendor_id=0x320F, product_id=0x5000)
        dev.primary_color = RGBColor(255, 0, 0)
        dev.set_key_color("KEY_W", RGBColor(0, 255, 0))
        self.assertEqual(dev.get_effective_key_color("KEY_W").to_hex(), "#00FF00")
        self.assertEqual(dev.get_effective_key_color("KEY_SPACE").to_hex(), "#FF0000")

if __name__ == "__main__":
    unittest.main()
