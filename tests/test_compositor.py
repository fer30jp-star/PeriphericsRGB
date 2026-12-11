"""
OmniRGB - Compositor / per-key output tests

Covers the core requirement of key groups:
  * every group renders its OWN effect, independent from the base effect;
  * groups always have priority over the base (whole keyboard) effect;
  * the hardware is driven per key when the driver supports it.
"""

import tempfile
import unittest
from unittest import mock

import _isolate  # noqa: F401  (must run before the omnirgb defaults are used)

from omnirgb.core.device import KeyboardDevice
from omnirgb.core.effects import EffectParams, render_effect, layout_geometry
from omnirgb.core.enums import ColorMode, LightingMode, RGBColor
from omnirgb.core.layout import FULL_104_LAYOUT, COMPACT_60_LAYOUT
from omnirgb.core.profile import ProfileManager
from omnirgb.drivers.evision import (
    EvisionKeyboardDriver, EVISION_LED_MAP, CMD_WRITE_CUSTOM_COLORS, MODE_CUSTOM,
    CMD_UNLOCK, CMD_COMMIT, CMD_WRITE_MEM, CMD_READ_MEM, EVISION_MODES,
)
from omnirgb.drivers.royuan import (
    RoyuanKeyboardDriver, ROYUAN_LED_MAP, ROYUAN_MODES, USERPIC_SLOTS, MODE_STATIC,
    MODE_WAVE, MODE_SPECTRUM, MODE_SNOWFALL, MODE_USER_PICTURE,
)

WASD = ["KEY_W", "KEY_A", "KEY_S", "KEY_D"]
RED = RGBColor(255, 0, 0)
GREEN = RGBColor(0, 255, 0)
BLACK = RGBColor(0, 0, 0)


def make_kbd(cls=KeyboardDevice, **kw):
    if cls is KeyboardDevice:
        return KeyboardDevice(device_id="test_kbd", name="Test", vendor_id=0x1, product_id=0x2)
    return cls(device_id=kw.get("device_id", "test_dev"))


class TestBaseGroupIsSingleSourceOfTruth(unittest.TestCase):

    def test_flat_properties_proxy_base_group(self):
        kbd = make_kbd()
        kbd.primary_color = RED
        kbd.lighting_mode = LightingMode.BREATHING
        kbd.speed = 77
        kbd.brightness = 33
        kbd.color_mode = ColorMode.DUAL_PALETTE
        base = kbd.get_base_group()
        self.assertEqual(base.color, RED)
        self.assertEqual(base.effect, LightingMode.BREATHING)
        self.assertEqual(base.speed, 77)
        self.assertEqual(base.brightness, 33)
        self.assertEqual(base.color_mode, ColorMode.DUAL_PALETTE)

        base.color = GREEN
        self.assertEqual(kbd.primary_color, GREEN)


class TestCompositorPriority(unittest.TestCase):

    def setUp(self):
        self.kbd = make_kbd()
        self.kbd.primary_color = RED
        self.kbd.lighting_mode = LightingMode.STATIC
        self.grp = self.kbd.create_group("WASD", GREEN, WASD)

    def test_static_group_priority(self):
        frame = self.kbd.render_frame(0.0)
        for k in WASD:
            self.assertEqual(frame[k], GREEN)
        self.assertEqual(frame["KEY_SPACE"], RED)
        self.assertEqual(frame["KEY_Q"], RED)

    def test_group_effect_is_independent_from_base(self):
        # Base runs a wave, the group breathes. At t=0 breathing is at its minimum
        # (black) while the base wave keeps its own pattern.
        self.kbd.lighting_mode = LightingMode.COLOR_WAVE
        self.kbd.color_mode = ColorMode.MULTICOLOR_SIMULTANEOUS
        self.grp.effect = LightingMode.BREATHING

        frame0 = self.kbd.render_frame(0.0)
        for k in WASD:
            self.assertEqual(frame0[k], BLACK)
        self.assertNotEqual(frame0["KEY_SPACE"], BLACK)

        # Half a breathing period later the group is at full green
        period = 1.0 / (EffectParams.from_group(self.grp).rate * 0.5)
        frame_peak = self.kbd.render_frame(period / 2)
        for k in WASD:
            self.assertEqual(frame_peak[k], GREEN)

    def test_changing_base_does_not_touch_group_keys(self):
        before = {k: self.kbd.render_frame(1.234)[k] for k in WASD}
        self.kbd.lighting_mode = LightingMode.DIGITAL_RAIN
        self.kbd.primary_color = RGBColor(0, 0, 255)
        self.kbd.speed = 100
        after = {k: self.kbd.render_frame(1.234)[k] for k in WASD}
        self.assertEqual(before, after)

    def test_group_brightness_is_independent(self):
        self.grp.brightness = 50
        frame = self.kbd.render_frame(0.0)
        self.assertEqual(frame["KEY_W"], RGBColor(0, 127, 0))
        self.assertEqual(frame["KEY_SPACE"], RED)

    def test_key_override_beats_group(self):
        self.kbd.set_key_color("KEY_W", RGBColor(1, 2, 3))
        self.assertEqual(self.kbd.render_frame(0.0)["KEY_W"], RGBColor(1, 2, 3))

    def test_off_group_inside_lit_keyboard(self):
        self.grp.effect = LightingMode.OFF
        frame = self.kbd.render_frame(0.5)
        self.assertEqual(frame["KEY_W"], BLACK)
        self.assertEqual(frame["KEY_SPACE"], RED)

    def test_deleting_group_returns_keys_to_base(self):
        self.kbd.delete_group(self.grp.id)
        self.assertEqual(self.kbd.render_frame(0.0)["KEY_W"], RED)


class TestEffectsRenderSafely(unittest.TestCase):

    def test_every_effect_and_color_mode_renders_valid_colors(self):
        keys = layout_geometry(FULL_104_LAYOUT)
        for eff in LightingMode:
            for cm in ColorMode:
                p = EffectParams(effect=eff, color=GREEN, color_mode=cm, speed=60, brightness=80)
                for t in (0.0, 0.37, 5.0):
                    out = render_effect(p, keys, t, audio_level=0.6)
                    self.assertEqual(len(out), len(keys), f"{eff} {cm}")
                    for c in out.values():
                        for v in (c.r, c.g, c.b):
                            self.assertTrue(0 <= v <= 255, f"{eff} {cm} {c}")

    def test_compact_layout_geometry(self):
        keys = layout_geometry(COMPACT_60_LAYOUT)
        self.assertTrue(all(0.0 <= k.x <= 1.0 and 0.0 <= k.y <= 1.0 for k in keys))

    def test_sound_reactive_fills_bottom_up(self):
        keys = layout_geometry(FULL_104_LAYOUT)
        p = EffectParams(effect=LightingMode.SOUND_REACTIVE, color=GREEN)
        out = render_effect(p, keys, 0.0, audio_level=0.3)
        self.assertNotEqual(out["KEY_SPACE"], BLACK)   # bottom row lit
        self.assertEqual(out["KEY_ESC"], BLACK)        # top row dark
        silent = render_effect(p, keys, 0.0, audio_level=0.0)
        self.assertTrue(all(c == BLACK for c in silent.values()))


class TestHardwareStrategy(unittest.TestCase):

    def test_native_without_groups(self):
        self.assertEqual(make_kbd(EvisionKeyboardDriver).hardware_strategy(), "native")
        self.assertEqual(make_kbd(RoyuanKeyboardDriver).hardware_strategy(), "native")

    def test_empty_group_stays_native(self):
        kbd = make_kbd(EvisionKeyboardDriver)
        kbd.create_group("Vacío", GREEN)
        self.assertEqual(kbd.hardware_strategy(), "native")

    def test_evision_groups_use_per_key(self):
        kbd = make_kbd(EvisionKeyboardDriver)
        grp = kbd.create_group("WASD", GREEN, WASD)
        self.assertEqual(kbd.hardware_strategy(), "per_key_snapshot")
        grp.effect = LightingMode.BREATHING
        kbd.stream_enabled = True
        self.assertEqual(kbd.hardware_strategy(), "per_key_stream")
        grp.effect = LightingMode.STATIC          # nothing animated -> snapshot suffices
        self.assertEqual(kbd.hardware_strategy(), "per_key_snapshot")

    def test_royuan_groups_use_per_key(self):
        kbd = make_kbd(RoyuanKeyboardDriver)
        kbd.create_group("WASD", GREEN, WASD)
        self.assertEqual(kbd.hardware_strategy(), "per_key_snapshot")

    def test_hardware_test_can_rule_out_per_key(self):
        kbd = make_kbd(RoyuanKeyboardDriver)
        kbd.create_group("WASD", GREEN, WASD)
        kbd._quirks = {"perkey": None}
        self.assertEqual(kbd.hardware_strategy(), "preview_only")
        sent = []
        kbd.send_feature_report = lambda b: sent.append(bytes(b)) or True
        kbd._ensure_valid_hidraw_path = lambda *a, **k: None
        kbd.apply_lighting()
        self.assertEqual(sent[0][0], 0x07)          # native effect, no per-key upload

    def test_driver_without_protocol_stays_preview_only(self):
        kbd = make_kbd()
        kbd.create_group("WASD", GREEN, WASD)
        self.assertEqual(kbd.hardware_strategy(), "preview_only")


class TestEvisionPerKeyProtocol(unittest.TestCase):

    def test_led_map_matches_oem_presets(self):
        # Indices taken from the per-key FPS/MOBA/RTS tables of the OEM software
        expected = {
            "KEY_W": 44, "KEY_A": 64, "KEY_S": 65, "KEY_D": 66, "KEY_R": 46,
            "KEY_Q": 43, "KEY_E": 45, "KEY_B": 90, "KEY_ENTER": 76,
            "KEY_1": 22, "KEY_5": 26, "KEY_0": 31,
            "KEY_LSHIFT": 84, "KEY_LCTRL": 105, "KEY_LALT": 107,
        }
        for key, idx in expected.items():
            self.assertEqual(EVISION_LED_MAP[key], idx, key)
        self.assertEqual(len(set(EVISION_LED_MAP.values())), len(EVISION_LED_MAP))

    def test_custom_color_packets(self):
        kbd = make_kbd(EvisionKeyboardDriver)
        pkts = kbd.build_custom_color_packets({44: RGBColor(10, 20, 30)})
        self.assertEqual(len(pkts), 7)                       # 126 LEDs * 3 / 54
        for i, pkt in enumerate(pkts):
            self.assertEqual(len(pkt), 64)
            self.assertEqual(pkt[0], 0x04)
            self.assertEqual(pkt[3], CMD_WRITE_CUSTOM_COLORS)
            self.assertEqual(pkt[4], 54)
            self.assertEqual(pkt[5] | (pkt[6] << 8), i * 54)
            self.assertEqual(pkt[1] | (pkt[2] << 8), sum(pkt[3:64]) & 0xFFFF)
        # LED 44 -> byte offset 132 -> packet 2, data position 132 - 108 = 24
        self.assertEqual(tuple(pkts[2][8 + 24:8 + 27]), (10, 20, 30))

    def test_apply_with_groups_selects_custom_mode_then_writes_colors(self):
        # Same order as OpenRGB's V1 controller for 320F:5000: mode first, no begin/end.
        kbd = make_kbd(EvisionKeyboardDriver)
        kbd.layout_id = "full_104"            # generic 320F:5000 board
        kbd.primary_color = RED
        kbd.create_group("WASD", GREEN, WASD)
        sent = []
        kbd.send_reports = lambda packets: sent.extend(packets) or True
        kbd._ensure_valid_hidraw_path = lambda *a, **k: None

        self.assertTrue(kbd.apply_lighting())
        self.assertEqual(sent[0][3], CMD_WRITE_MEM)
        self.assertEqual(sent[0][8], MODE_CUSTOM)
        self.assertFalse(any(p[3] in (CMD_UNLOCK, CMD_COMMIT) for p in sent))

        data = bytearray()
        for p in sent:
            if p[3] == CMD_WRITE_CUSTOM_COLORS:
                data += p[8:8 + p[4]]
        self.assertEqual(len(data), 378)
        w, space = EVISION_LED_MAP["KEY_W"], EVISION_LED_MAP["KEY_SPACE"]
        self.assertEqual(tuple(data[w * 3:w * 3 + 3]), (0, 255, 0))
        self.assertEqual(tuple(data[space * 3:space * 3 + 3]), (255, 0, 0))

        # Later frames do not rewrite the mode (it is saved by the firmware)
        sent.clear()
        kbd.apply_lighting()
        self.assertFalse(any(p[3] == CMD_WRITE_MEM for p in sent))

    def test_apply_without_groups_uses_native_mode(self):
        kbd = make_kbd(EvisionKeyboardDriver)
        kbd.lighting_mode = LightingMode.BREATHING
        sent = []
        kbd.send_reports = lambda packets: sent.extend(packets) or True
        kbd._ensure_valid_hidraw_path = lambda *a, **k: None
        kbd.apply_lighting()
        self.assertEqual(len(sent), 1)
        self.assertFalse(any(p[3] == CMD_WRITE_CUSTOM_COLORS for p in sent))
        self.assertEqual(sent[0][8], 5)  # native Breathing id

    def test_unknown_leds_get_background_color(self):
        kbd = make_kbd(EvisionKeyboardDriver)
        kbd.layout_id = "full_104"
        kbd.primary_color = RED
        kbd.create_group("WASD", GREEN, WASD)
        captured = {}
        kbd.send_led_colors = lambda leds: captured.update(leds) or True
        kbd.send_key_colors(kbd.render_frame(0.0))
        self.assertEqual(captured[EVISION_LED_MAP["KEY_W"]], GREEN)
        self.assertEqual(captured[125], RED)          # no key mapped: not left dark
        self.assertEqual(len(captured), kbd.led_count)


class TestEvisionNativeParams(unittest.TestCase):

    def setUp(self):
        self.kbd = make_kbd(EvisionKeyboardDriver)
        self.kbd.primary_color = RED

    def test_speed_uses_real_firmware_range_backwards(self):
        for slider, wire in ((100, 0), (80, 1), (60, 2), (40, 3), (20, 4), (0, 5)):
            self.kbd.speed = slider
            self.assertEqual(self.kbd.native_params()[2], wire, slider)

    def test_brightness_range(self):
        for slider, wire in ((100, 4), (75, 3), (50, 2), (25, 1), (1, 1), (0, 0)):
            self.kbd.brightness = slider
            self.assertEqual(self.kbd.native_params()[1], wire, slider)

    def test_selected_effect_is_never_replaced(self):
        self.kbd.color_mode = ColorMode.SINGLE
        for eff, fw in EVISION_MODES.items():
            self.kbd.lighting_mode = eff
            mode, _b, _s, _d, random_flag, _c = self.kbd.native_params()
            self.assertEqual(mode, fw, eff)
            self.assertEqual(random_flag, 0, f"{eff}: single color must use the chosen color")

    def test_every_listed_effect_has_a_firmware_mode(self):
        from omnirgb.gui.widgets.groups_effects_panel import AVAILABLE_EFFECTS
        for _name, eff in AVAILABLE_EFFECTS:
            self.assertIn(eff, EVISION_MODES)
            self.assertIn(eff, ROYUAN_MODES)

    def test_color_modes(self):
        self.kbd.lighting_mode = LightingMode.STATIC
        self.kbd.color_mode = ColorMode.MULTICOLOR_SIMULTANEOUS
        mode, *_rest = self.kbd.native_params()
        self.assertEqual(mode, 0x06)                  # static stays static
        self.assertEqual(self.kbd.native_params()[4], 1)
        self.kbd.color_mode = ColorMode.COLOR_CYCLE
        self.assertEqual(self.kbd.native_params()[0], 0x04)

    def test_off_blacks_out(self):
        self.kbd.lighting_mode = LightingMode.OFF
        mode, brightness, *_r, color = self.kbd.native_params()
        self.assertEqual((brightness, color), (0, BLACK))


class TestEvisionV2(unittest.TestCase):

    def make_v2(self, profile=1):
        kbd = make_kbd(EvisionKeyboardDriver)
        kbd._probed, kbd._protocol, kbd._direct_slots = True, "v2", 126
        kbd._ensure_valid_hidraw_path = lambda *a, **k: None
        calls = []

        def fake_query(cmd, offset=0, data=b"", size=None, timeout=0.25):
            calls.append((cmd, offset, bytes(data)))
            if cmd == CMD_READ_MEM:
                return 0, bytes([profile])
            return 0, b""
        kbd.query = fake_query
        return kbd, calls

    def test_mode_is_written_to_active_profile(self):
        kbd, calls = self.make_v2(profile=1)
        kbd.lighting_mode = LightingMode.BREATHING
        kbd.primary_color = RED
        self.assertTrue(kbd.apply_native())
        writes = [c for c in calls if c[0] == CMD_WRITE_MEM]
        self.assertEqual(len(writes), 1)
        self.assertEqual(writes[0][1], 0x41)
        self.assertEqual(writes[0][2][:8], bytes([5, 4, 2, 0, 0, 255, 0, 0]))
        self.assertEqual(len(writes[0][2]), 18)

    def test_invalid_profile_is_repaired(self):
        kbd, calls = self.make_v2(profile=15)
        kbd.apply_native()
        writes = [c for c in calls if c[0] == CMD_WRITE_MEM]
        self.assertEqual(writes[0][:2], (CMD_WRITE_MEM, 0))     # profile byte reset
        self.assertEqual(writes[0][2], b"\x00")
        self.assertEqual(writes[1][1], 0x01)


class TestEvisionDirectColors(unittest.TestCase):
    """The K585 keeps V1 parameters but also takes live colors in RAM (0x12/0x13)."""

    def make_k585(self, caps=bytes.fromhex("55aaff020f3200")):
        kbd = make_kbd(EvisionKeyboardDriver)
        kbd.hidraw_path = "/dev/fake"
        kbd._ensure_valid_hidraw_path = lambda *a, **k: None
        queries = []

        def fake_query(cmd, offset=0, data=b"", size=None, timeout=0.25):
            queries.append(cmd)
            return (0, caps) if cmd == 0x03 else (0, b"")
        kbd.query = fake_query
        patcher = mock.patch("omnirgb.drivers.evision.node_exists", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        sent = []
        kbd.send_reports = lambda packets: sent.extend(packets) or True
        return kbd, queries, sent

    def test_capabilities_of_a_real_k585(self):
        kbd, _q, _s = self.make_k585()
        self.assertEqual(kbd.protocol(), "v1")       # parameters stay at offset 0
        self.assertTrue(kbd.has_direct())
        self.assertEqual(kbd._direct_slots, 50)
        self.assertEqual(kbd.max_stream_fps, 30)

    def test_board_without_capabilities_has_no_direct(self):
        kbd, _q, _s = self.make_k585(caps=b"")
        self.assertEqual(kbd.protocol(), "v1")
        self.assertFalse(kbd.has_direct())
        self.assertEqual(kbd.max_stream_fps, 8)

    def test_groups_stream_in_ram_without_touching_the_saved_effect(self):
        kbd, _q, sent = self.make_k585()
        kbd.create_group("WASD", GREEN, ["KEY_Q"])
        self.assertEqual(kbd.hardware_strategy(), "per_key_stream")
        kbd.send_led_colors({10: GREEN})
        self.assertEqual({p[3] for p in sent}, {0x12})       # no mode write, no 0x11
        self.assertEqual(len(sent), 3)                       # 150 bytes in 56-byte reports
        self.assertEqual(tuple(sent[0][8 + 30:8 + 33]), (0, 255, 0))

    def test_native_effect_leaves_ram_mode_first(self):
        kbd, queries, sent = self.make_k585()
        kbd.send_led_colors({0: GREEN})
        sent.clear()
        queries.clear()
        kbd.apply_native()
        self.assertEqual(queries, [0x13])
        self.assertEqual(sent[0][3], CMD_WRITE_MEM)

    def test_groups_survive_closing_the_app_as_a_saved_picture(self):
        kbd, queries, sent = self.make_k585()
        kbd.create_group("Q", GREEN, ["KEY_Q"])
        kbd.send_led_colors({0: GREEN})
        sent.clear()
        kbd.on_app_exit()
        self.assertIn(0x13, queries)
        self.assertEqual(sent[0][3], CMD_WRITE_MEM)
        self.assertEqual(sent[0][8], MODE_CUSTOM)
        self.assertEqual({p[3] for p in sent[1:]}, {CMD_WRITE_CUSTOM_COLORS})


class TestSnapshotRendering(unittest.TestCase):

    def test_animated_group_shows_its_color_instead_of_a_random_instant(self):
        kbd = make_kbd()
        kbd.primary_color = RED
        kbd.lighting_mode = LightingMode.BREATHING          # black at t=0
        kbd.create_group("WASD", GREEN, WASD, effect=LightingMode.BREATHING)
        self.assertEqual(kbd.render_frame(0.0)["KEY_W"], BLACK)
        still = kbd.render_snapshot()
        self.assertEqual(still["KEY_W"], GREEN)
        self.assertEqual(still["KEY_SPACE"], RED)

    def test_snapshot_is_deterministic(self):
        kbd = make_kbd()
        kbd.lighting_mode = LightingMode.COLOR_WAVE
        kbd.color_mode = ColorMode.MULTICOLOR_SIMULTANEOUS
        self.assertEqual(kbd.render_snapshot(), kbd.render_snapshot())


class TestEvisionReplyMatching(unittest.TestCase):

    def test_keyboard_reports_are_skipped_while_waiting(self):
        reply = bytearray(64)
        reply[0], reply[3], reply[5] = 0x04, CMD_WRITE_MEM, 0x10

        class FakeDev:
            queue = [bytes([0x01] + [0] * 63), bytes(reply)]     # NKRO key report, then reply

            def read_input(self, size, timeout):
                return self.queue.pop(0) if self.queue else None

        dev = FakeDev()
        got = EvisionKeyboardDriver._wait_reply(dev, CMD_WRITE_MEM, 0x10, 0.2)
        self.assertEqual(got[3], CMD_WRITE_MEM)
        self.assertIsNone(EvisionKeyboardDriver._wait_reply(dev, CMD_WRITE_MEM, 0x10, 0.01))


class TestRoyuanPerKey(unittest.TestCase):

    def make(self):
        kbd = make_kbd(RoyuanKeyboardDriver)
        kbd.hidraw_path = "/dev/fake"
        kbd._ensure_valid_hidraw_path = lambda *a, **k: None
        for name, target in (("exists", "omnirgb.drivers.royuan.node_exists"),
                             ("sleep", "omnirgb.drivers.royuan.time.sleep")):
            patcher = mock.patch(target, return_value=True)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)
        sent = []
        kbd.send_feature_report = lambda b: sent.append(bytes(b)) or True
        return kbd, sent

    def test_led_map_is_column_major(self):
        m = ROYUAN_LED_MAP
        self.assertEqual((m["KEY_ESC"], m["KEY_GRAVE"], m["KEY_LCTRL"]), (0, 1, 5))
        self.assertEqual((m["KEY_W"], m["KEY_A"], m["KEY_S"], m["KEY_D"]), (14, 9, 15, 21))
        self.assertEqual(len(set(m.values())), len(m))
        self.assertTrue(all(0 <= v < USERPIC_SLOTS for v in m.values()))

    def test_userpic_packets_match_the_format_confirmed_on_hardware(self):
        pkts = RoyuanKeyboardDriver.build_userpic_packets({14: RGBColor(1, 2, 3), 127: RGBColor(4, 5, 6)})
        self.assertEqual(len(pkts), 7)
        self.assertEqual(bytes(pkts[0][:8]).hex(), "0c00800100000072")   # as sent to a real 3151:4010
        self.assertEqual(bytes(pkts[6][:8]).hex(), "0c0080010600006c")
        self.assertEqual(tuple(pkts[0][8 + 42:8 + 45]), (1, 2, 3))
        self.assertEqual(tuple(pkts[6][8 + 45:8 + 48]), (4, 5, 6))       # 381 - 6*56

    def test_groups_upload_picture_then_select_mode_13(self):
        kbd, sent = self.make()
        kbd.primary_color = RED
        kbd.create_group("WASD", GREEN, WASD)
        self.assertEqual(kbd.hardware_strategy(), "per_key_snapshot")
        self.assertTrue(kbd.apply_lighting())
        self.assertEqual([p[0] for p in sent], [0x0C] * 7 + [0x07])
        self.assertEqual(sent[-1][1], MODE_USER_PICTURE)
        data = b"".join(p[8:64] for p in sent[:7])
        w, q = ROYUAN_LED_MAP["KEY_W"], ROYUAN_LED_MAP["KEY_Q"]
        self.assertEqual(tuple(data[w * 3:w * 3 + 3]), (0, 255, 0))
        self.assertEqual(tuple(data[q * 3:q * 3 + 3]), (255, 0, 0))

    def test_same_picture_is_never_written_to_flash_twice(self):
        kbd, sent = self.make()
        kbd.create_group("WASD", GREEN, WASD)
        kbd.apply_lighting()
        sent.clear()
        kbd.apply_lighting()
        self.assertEqual(sent, [])
        # ... not even by the next run of the app
        again = make_kbd(RoyuanKeyboardDriver)
        again.hidraw_path = "/dev/fake"
        again._ensure_valid_hidraw_path = lambda *a, **k: None
        again.send_feature_report = lambda b: sent.append(bytes(b)) or True
        again.create_group("WASD", GREEN, WASD)
        again.primary_color = kbd.primary_color
        again.apply_lighting()
        self.assertEqual([p[0] for p in sent], [0x07])     # only selects the mode

    def test_new_picture_respects_the_safe_cadence(self):
        kbd, sent = self.make()
        kbd.create_group("WASD", GREEN, WASD)
        kbd.apply_lighting()
        self.sleep.reset_mock()
        kbd.primary_color = RGBColor(1, 2, 200)
        sent.clear()
        kbd.apply_lighting()
        waits = [c.args[0] for c in self.sleep.call_args_list]
        self.assertGreater(waits[0], 5.0)                  # waited before starting again
        self.assertEqual(waits.count(0.1), 7)              # pages 100 ms apart
        self.assertEqual([p[0] for p in sent], [0x0C] * 7) # mode already selected: no switch

    def test_no_streaming_and_no_led_sweep(self):
        kbd, _sent = self.make()
        self.assertEqual(kbd.max_stream_fps, 0)
        self.assertFalse(kbd.led_probe_safe)
        kbd.stream_enabled = True
        kbd.create_group("WASD", GREEN, WASD, effect=LightingMode.BREATHING)
        self.assertEqual(kbd.hardware_strategy(), "per_key_snapshot")


class TestRoyuanNativeParams(unittest.TestCase):

    def setUp(self):
        self.kbd = make_kbd(RoyuanKeyboardDriver)
        self.kbd.primary_color = RED

    def test_effects_map_to_real_firmware_ids(self):
        for effect, wire in ((LightingMode.DIGITAL_RAIN, MODE_SNOWFALL), (LightingMode.COLOR_WAVE, MODE_WAVE),
                             (LightingMode.SPECTRUM_CYCLE, MODE_SPECTRUM)):
            self.kbd.lighting_mode = effect
            self.assertEqual(self.kbd.native_params()[0], wire)

    def test_color_cycle_does_not_replace_other_effects(self):
        self.kbd.color_mode = ColorMode.COLOR_CYCLE
        self.kbd.lighting_mode = LightingMode.BREATHING
        self.assertEqual(self.kbd.native_params()[0], 0x02)
        self.kbd.lighting_mode = LightingMode.STATIC
        self.assertEqual(self.kbd.native_params()[0], MODE_SPECTRUM)

    def test_single_color_static(self):
        self.kbd.color_mode = ColorMode.SINGLE
        self.kbd.lighting_mode = LightingMode.STATIC
        self.assertEqual(self.kbd.native_params()[0], MODE_STATIC)
        self.assertFalse(self.kbd.native_params()[3])

    def test_speed_runs_backwards_on_the_wire(self):
        for slider, wire in ((100, 1), (75, 2), (50, 3), (25, 4), (0, 5)):
            self.kbd.speed = slider
            _mode, level, _b, _r, _c = self.kbd.native_params()
            self.assertEqual(self.kbd.build_ledparam_packet(0x02, level, 4, RED)[2], wire, slider)


class TestProfilesPersistGroupSettings(unittest.TestCase):

    def test_roundtrip_with_group_effects(self):
        with tempfile.TemporaryDirectory() as tmp:
            mgr = ProfileManager(profiles_dir=tmp)
            src = make_kbd(EvisionKeyboardDriver, device_id="evision_320f_5000")
            src.primary_color = RED
            src.lighting_mode = LightingMode.COLOR_WAVE
            src.color_mode = ColorMode.MULTICOLOR_SIMULTANEOUS
            grp = src.create_group("WASD", GREEN, WASD, effect=LightingMode.BREATHING)
            grp.speed, grp.brightness = 80, 40
            grp.color_mode = ColorMode.DUAL_PALETTE
            grp.secondary_color = RGBColor(1, 2, 3)
            src.layout_name = "compact"
            self.assertTrue(mgr.save_devices_to_profile("T", [src]))

            dst = make_kbd(EvisionKeyboardDriver, device_id="evision_320f_5000")
            mgr.apply_profile_to_devices(mgr.load_profile("T"), [dst], push_to_hardware=False)
            self.assertEqual(dst.primary_color, RED)
            self.assertEqual(dst.lighting_mode, LightingMode.COLOR_WAVE)
            self.assertEqual(dst.color_mode, ColorMode.MULTICOLOR_SIMULTANEOUS)
            self.assertEqual(dst.layout_id, "compact_60")
            g2 = next(g for g in dst.custom_groups() if g.name == "WASD")
            self.assertEqual((g2.effect, g2.speed, g2.brightness), (LightingMode.BREATHING, 80, 40))
            self.assertEqual(g2.color_mode, ColorMode.DUAL_PALETTE)
            self.assertEqual(g2.secondary_color, RGBColor(1, 2, 3))
            self.assertEqual(dst.render_frame(2.0), src.render_frame(2.0))

    def test_legacy_profile_without_base_group(self):
        with tempfile.TemporaryDirectory() as tmp:
            mgr = ProfileManager(profiles_dir=tmp)
            dst = make_kbd(EvisionKeyboardDriver, device_id="evision_320f_5000")
            data = {"devices": {"evision": {
                "lighting_mode": "Breathing", "primary_color": "#123456", "speed": 10,
                "groups": {"g1": {"id": "g1", "name": "W", "color": "#00FF00", "keys": ["KEY_W"]}},
            }}}
            mgr.apply_profile_to_devices(data, [dst], push_to_hardware=False)
            self.assertEqual(dst.primary_color.to_hex(), "#123456")
            self.assertEqual(dst.lighting_mode, LightingMode.BREATHING)
            self.assertEqual(dst.speed, 10)
            self.assertEqual(dst.render_frame(0.0)["KEY_W"], GREEN)


if __name__ == "__main__":
    unittest.main()
