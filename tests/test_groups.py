"""
OmniRGB - Key Groups Unit Tests
Tests group creation, mutual key exclusivity across groups,
and the priority rule (group color takes priority over general keyboard color).
"""

import unittest
from omnirgb.core.enums import RGBColor, KeyGroup, LightingMode
from omnirgb.core.device import KeyboardDevice
from omnirgb.core.profile import ProfileManager
from omnirgb.drivers.evision import EvisionKeyboardDriver
from omnirgb.core.layout import parse_keys_from_input, get_key_display_label, normalize_key_str

class TestKeyGroups(unittest.TestCase):

    def setUp(self):
        self.keyboard = KeyboardDevice(
            device_id="test_kbd",
            name="Test Gaming Keyboard",
            vendor_id=0x320f,
            product_id=0x5000
        )
        self.keyboard.primary_color = RGBColor(255, 0, 0) # Red base

    def test_create_and_delete_group(self):
        grp = self.keyboard.create_group("WASD", RGBColor(0, 255, 0), ["KEY_W", "KEY_A", "KEY_S", "KEY_D"])
        self.assertIn(grp.id, self.keyboard.groups)
        self.assertEqual(grp.name, "WASD")
        self.assertEqual(len(grp.keys), 4)

        deleted = self.keyboard.delete_group(grp.id)
        self.assertTrue(deleted)
        self.assertNotIn(grp.id, self.keyboard.groups)

    def test_key_exclusivity_across_groups(self):
        """
        Requirements test:
        'si se crea otro [grupo], se puedan añadir otras teclas, no las mismas'
        Adding a key to Group B must automatically remove it from Group A.
        """
        grp1 = self.keyboard.create_group("Grupo 1", RGBColor(0, 255, 0), ["KEY_W", "KEY_A"])
        grp2 = self.keyboard.create_group("Grupo 2", RGBColor(0, 0, 255), ["KEY_S", "KEY_D"])

        self.assertIn("KEY_W", grp1.keys)
        self.assertNotIn("KEY_W", grp2.keys)

        # Move KEY_W to Grupo 2
        self.keyboard.add_key_to_group(grp2.id, "KEY_W")

        # KEY_W must now ONLY be in Grupo 2, removed from Grupo 1
        self.assertNotIn("KEY_W", grp1.keys, "KEY_W should have been removed from Grupo 1")
        self.assertIn("KEY_W", grp2.keys, "KEY_W should now be in Grupo 2")

    def test_group_priority_over_general_color(self):
        """
        Requirements test:
        'si por ejemplo, quisiera cambiar la configuración general del color completo,
        que se pueda, pero los grupos tienen prioridad, digamos si pongo todo el teclado rojo,
        que pueda agregar un grupo, y si al grupo de esas teclas le pongo verde,
        que siempre tengan prioridad las verdes, aunque se mantenga lo del resto'
        """
        # Keyboard general color is Red
        self.keyboard.primary_color = RGBColor(255, 0, 0)

        # Create green group for W, A, S, D
        green_color = RGBColor(0, 255, 0)
        self.keyboard.create_group("WASD", green_color, ["KEY_W", "KEY_A", "KEY_S", "KEY_D"])

        # Prioritized group keys return Green
        self.assertEqual(self.keyboard.get_effective_key_color("KEY_W"), green_color)
        self.assertEqual(self.keyboard.get_effective_key_color("KEY_A"), green_color)

        # Non-group key returns General color (Red)
        self.assertEqual(self.keyboard.get_effective_key_color("KEY_SPACE"), RGBColor(255, 0, 0))

        # CHANGE general color to Blue (0, 0, 255)
        blue_color = RGBColor(0, 0, 255)
        self.keyboard.primary_color = blue_color

        # Group keys MUST RETAIN Green priority!
        self.assertEqual(self.keyboard.get_effective_key_color("KEY_W"), green_color)
        self.assertEqual(self.keyboard.get_effective_key_color("KEY_A"), green_color)

        # Non-group key MUST reflect the new General color (Blue)
        self.assertEqual(self.keyboard.get_effective_key_color("KEY_SPACE"), blue_color)

    def test_profile_persistence_with_groups(self):
        """Test that groups are correctly stored and restored in profiles."""
        self.keyboard.create_group("WASD", RGBColor(0, 255, 128), ["KEY_W", "KEY_A", "KEY_S", "KEY_D"])
        self.keyboard.create_group("Arrows", RGBColor(255, 200, 0), ["KEY_UP", "KEY_DOWN"])

        data = {
            "name": "TestProfile",
            "devices": {
                "evision": {
                    "lighting_mode": LightingMode.STATIC.value,
                    "primary_color": "#FF0000",
                    "brightness": 100,
                    "speed": 50,
                    "groups": {gid: g.to_dict() for gid, g in self.keyboard.groups.items()}
                }
            }
        }

        # Apply profile to a new evision driver
        evision_dev = EvisionKeyboardDriver(device_id="evision_320f_5000")
        mgr = ProfileManager()
        mgr.apply_profile_to_devices(data, [evision_dev])

        # Verify groups were restored
        self.assertEqual(len(evision_dev.groups), 2)
        wasd_grp = next((g for g in evision_dev.groups.values() if g.name == "WASD"), None)
        self.assertIsNotNone(wasd_grp)
        self.assertIn("KEY_W", wasd_grp.keys)
        self.assertEqual(wasd_grp.color.to_hex(), "#00FF80")

        # Verify effective color priority on restored device
        self.assertEqual(evision_dev.get_effective_key_color("KEY_W"), RGBColor.from_hex("#00FF80"))
        self.assertEqual(evision_dev.get_effective_key_color("KEY_SPACE"), RGBColor(255, 0, 0))

    def test_parse_typed_keys_input(self):
        """Test parsing strings of keys typed by user into standard identifiers."""
        self.assertEqual(
            parse_keys_from_input("asdw"),
            ["KEY_A", "KEY_S", "KEY_D", "KEY_W"]
        )
        self.assertEqual(
            parse_keys_from_input("w, a, s, d"),
            ["KEY_W", "KEY_A", "KEY_S", "KEY_D"]
        )
        self.assertEqual(
            parse_keys_from_input("1234"),
            ["KEY_1", "KEY_2", "KEY_3", "KEY_4"]
        )
        self.assertEqual(
            parse_keys_from_input("space"),
            ["KEY_SPACE"]
        )

    def test_typed_keys_exclusivity_across_groups(self):
        """
        Test that typing keys into a second group automatically removes any duplicate keys
        from previous groups.
        """
        # User types 'asdw' into Grupo 1
        keys_grp1 = parse_keys_from_input("asdw")
        grp1 = self.keyboard.create_group("Grupo 1", RGBColor(0, 255, 0), keys_grp1)
        self.assertEqual(grp1.keys, ["KEY_A", "KEY_S", "KEY_D", "KEY_W"])

        # User creates Grupo 2 and types 'w e r'
        grp2 = self.keyboard.create_group("Grupo 2", RGBColor(0, 0, 255), [])
        keys_grp2 = parse_keys_from_input("w e r")
        for k in keys_grp2:
            self.keyboard.add_key_to_group(grp2.id, k)

        # KEY_W must have been removed from Grupo 1 and only exist in Grupo 2
        self.assertNotIn("KEY_W", grp1.keys)
        self.assertEqual(grp1.keys, ["KEY_A", "KEY_S", "KEY_D"])
        self.assertIn("KEY_W", grp2.keys)
        self.assertEqual(grp2.keys, ["KEY_W", "KEY_E", "KEY_R"])

if __name__ == "__main__":
    unittest.main()
