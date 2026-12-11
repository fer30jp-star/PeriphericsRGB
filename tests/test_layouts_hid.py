"""
OmniRGB - Modular layouts & HID transport tests
"""

import os
import tempfile
import unittest
from unittest import mock

import _isolate  # noqa: F401
import omnirgb.core.device as device_mod
from omnirgb.core.enums import RGBColor
from omnirgb.core.hidio import (
    HIDIOCSFEATURE, find_vendor_report, parse_report_descriptor,
)
from omnirgb.core.layout import (
    default_layout_for, get_layout, list_layouts, normalize_key_str, parse_layout_json,
)
from omnirgb.drivers.evision import EvisionKeyboardDriver
from omnirgb.drivers.royuan import RoyuanKeyboardDriver



class TestLayoutRegistry(unittest.TestCase):

    def test_builtin_and_module_layouts(self):
        ids = {l.id for l in list_layouts()}
        self.assertTrue({"full_104", "compact_60", "redragon_k585"} <= ids)
        self.assertEqual(get_layout("full").id, "full_104")        # legacy ids
        self.assertEqual(get_layout("compact").id, "compact_60")
        self.assertEqual(get_layout("nope").id, "full_104")

    def test_k585_module(self):
        k585 = get_layout("redragon_k585")
        keys = k585.key_ids()
        self.assertEqual(len(keys), 42)
        self.assertEqual(len(set(keys)), 42)
        for k in ("KEY_ESC", "KEY_F5", "KEY_6", "KEY_T", "KEY_G", "KEY_B", "KEY_SPACE", "KEY_G7"):
            self.assertIn(k, keys)
        self.assertNotIn("KEY_F6", keys)
        self.assertNotIn("KEY_Y", keys)
        self.assertNotIn("KEY_LWIN", keys)               # the K585 has no Win key
        # Its own numbering, confirmed on a real board: not the OEM table, not full_104
        self.assertEqual(k585.led_count, 50)
        self.assertTrue(k585.leds_exclusive)
        self.assertEqual((k585.leds["KEY_ESC"], k585.leds["KEY_LCTRL"], k585.leds["KEY_Q"], k585.leds["KEY_A"]),
                         (0, 5, 10, 11))
        self.assertEqual(len(set(k585.leds.values())), len(k585.leds))
        self.assertTrue(all(v < k585.led_count for v in k585.leds.values()))
        self.assertEqual(default_layout_for(0x320F, 0x5000), "redragon_k585")
        self.assertIsNone(default_layout_for(0x3151, 0x4010))
        self.assertEqual(normalize_key_str("g3"), "KEY_G3")

    def test_devices_pick_their_layout_module(self):
        self.assertEqual(EvisionKeyboardDriver(device_id="e").layout_id, "redragon_k585")
        self.assertEqual(RoyuanKeyboardDriver(device_id="r").layout_id, "full_104")
        ev = EvisionKeyboardDriver(device_id="e")
        self.assertEqual(len(ev.render_frame(0.0)), 42)   # renders only physical keys

    def test_custom_json_layout(self):
        lay = parse_layout_json({
            "id": "mini", "name": "Mini",
            "rows": [["KEY_W", {"gap": 1}, {"id": "KEY_X1", "label": "X1", "w": 2}]],
            "leds": {"KEY_W": 3, "KEY_X1": None},
        })
        self.assertEqual(lay.key_ids(), ["KEY_W", "KEY_X1"])
        self.assertEqual(lay.leds, {"KEY_W": 3})
        self.assertEqual(lay.rows[0][2].width, 2.0)


class TestLedMapLayers(unittest.TestCase):

    def test_calibration_overrides_layout_per_layout_id(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(device_mod, "LEDMAPS_DIR", tmp):
            ev = EvisionKeyboardDriver(device_id="e")
            self.assertNotIn("KEY_W", ev.led_index_map())   # exclusive map: no generic W=44
            device_mod.save_calibrated_led_map(ev.vendor_id, ev.product_id,
                                               {"KEY_W": 14, "KEY_G1": 13}, "redragon_k585")
            m = ev.led_index_map()
            self.assertEqual((m["KEY_W"], m["KEY_G1"], m["KEY_A"]), (14, 13, 11))
            ev.layout_id = "full_104"                      # other layout: not affected
            self.assertEqual(ev.led_index_map()["KEY_W"], 44)
            self.assertTrue(os.path.exists(os.path.join(tmp, "320f_5000_redragon_k585.json")))


class TestHidTransport(unittest.TestCase):

    def test_parse_real_descriptors(self):
        # ROYUAN control interface: vendor page 0xFFFF, 64-byte Feature, no report ID
        # (exact bytes of the user's ROYUAN 3151:4010 hidraw10 descriptor)
        royuan = bytes.fromhex("06ffff0902a10109021580257f95407508b102c0")
        reps = parse_report_descriptor(royuan)
        ctl = find_vendor_report(reps)
        self.assertEqual((ctl.kind, ctl.report_id, ctl.usage_page, ctl.size), ("feature", 0, 0xFFFF, 64))
        # EVision control: vendor page 0xFF1C, Output report ID 4 (63 bytes)
        evision = bytes([0x06, 0x1C, 0xFF, 0x09, 0x92, 0xA1, 0x01, 0x85, 0x04, 0x09, 0x00,
                         0x15, 0x00, 0x26, 0xFF, 0x00, 0x75, 0x08, 0x95, 0x3F, 0x91, 0x00,
                         0x09, 0x00, 0x81, 0x00, 0xC0])
        ctl = find_vendor_report(parse_report_descriptor(evision))
        self.assertEqual((ctl.kind, ctl.report_id, ctl.size), ("output", 4, 63))

    def test_ioctl_number(self):
        # _IOC(_IOC_READ|_IOC_WRITE, 'H', 0x06, 65) from linux/hidraw.h
        self.assertEqual(HIDIOCSFEATURE(65), 0xC0414806)

    def test_royuan_sends_feature_report_not_output(self):
        kbd = RoyuanKeyboardDriver(device_id="r", hidraw_path="/dev/hidraw_fake")
        calls = []

        class FakeDev:
            def __init__(self, path): pass
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def send_feature(self, rid, payload, size): calls.append(("feature", rid, bytes(payload), size))
            def write_output(self, data): calls.append(("output", data))

        with mock.patch("os.path.exists", return_value=True), \
                mock.patch("omnirgb.core.hidio.HidrawDevice", FakeDev), \
                mock.patch("omnirgb.core.hidio.read_node_reports", return_value=[]):
            pkt = kbd.build_ledparam_packet(1, 2, 4, RGBColor(255, 0, 0))
            self.assertTrue(kbd.send_feature_report(bytes(pkt)))
        self.assertEqual(len(calls), 1)
        kind, rid, payload, size = calls[0]
        self.assertEqual((kind, rid, size), ("feature", 0, 64))
        self.assertEqual(payload[0], 0x07)       # SET_LEDPARAM is the first data byte


if __name__ == "__main__":
    unittest.main()
