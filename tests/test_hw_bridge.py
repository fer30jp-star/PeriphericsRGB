"""
OmniRGB - hw_bridge tests: the limits it enforces, and a full round trip with the
real drivers talking to the real bridge loop (fake device nodes, no hardware).
"""

import importlib.util
import os
import tempfile
import threading
import time
import unittest
from unittest import mock

import _isolate  # noqa: F401
from omnirgb.core import hidio
from omnirgb.core.enums import LightingMode, RGBColor
from omnirgb.drivers.evision import EvisionKeyboardDriver, CMD_WRITE_MEM
from omnirgb.drivers.royuan import RoyuanKeyboardDriver

_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "hw_bridge.py")
_spec = importlib.util.spec_from_file_location("hw_bridge", _path)
bridge = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bridge)

ROYUAN = bridge.ALLOWED[0x3151]
EVISION = bridge.ALLOWED[0x320F]


def packet(byte_index, value):
    data = bytearray(64)
    data[byte_index] = value
    return bytes(data)


class FakeNode:
    def __init__(self, rule, report_id=0):
        self.rule = rule
        self.report_id = report_id
        self.sent = []
        self.inbox = []

    def send_feature(self, payload):
        self.sent.append(bytes(payload))

    def get_feature(self):
        return bytes([0x87, 1, 3, 4, 7, 9, 9, 9]).ljust(64, b"\x00")

    def write_output(self, report):
        self.sent.append(bytes(report))
        # The controller echoes the header. A keystroke arrives first.
        echo = bytearray(report)
        self.inbox = [bytes([0x01, 0, 0, 0x1A] + [0] * 60), bytes(echo)]

    def read_reply(self, timeout):
        while self.inbox:
            report = self.inbox.pop(0)
            if bridge.vendor_reply(report, self.report_id):
                return report
        return None


class TestBridgeLimits(unittest.TestCase):

    def test_only_listed_lighting_commands(self):
        for cmd in (0x07, 0x87, 0x0C, 0x8F):
            self.assertTrue(bridge.command_allowed(ROYUAN, packet(0, cmd)))
        for cmd in (0x01, 0x05, 0x06, 0x11, 0x12):
            self.assertTrue(bridge.command_allowed(EVISION, packet(3, cmd)))
        # Anything else (keymaps, macros, firmware...) is refused
        # The documented destructive opcodes must stay out: 0x7F/0x30 boot entry, 0xAC/0x2C erase
        for cmd in (0x00, 0x02, 0x09, 0x0A, 0x18, 0x7F, 0x30, 0xAC, 0x2C, 0xF6, 0xFF):
            self.assertFalse(bridge.command_allowed(ROYUAN, packet(0, cmd)), hex(cmd))
        for cmd in (0x00, 0x04, 0x07, 0x20, 0xF0, 0xFF):
            self.assertFalse(bridge.command_allowed(EVISION, packet(3, cmd)), hex(cmd))

    def test_wrong_size_is_refused(self):
        self.assertFalse(bridge.command_allowed(ROYUAN, bytes([0x07] * 10)))

    def test_keystrokes_never_leave_the_bridge(self):
        key_report = bytes([0x01, 0, 0, 0x1A] + [0] * 60)
        self.assertFalse(bridge.vendor_reply(key_report, 4))
        self.assertTrue(bridge.vendor_reply(bytes([0x04] + [0] * 63), 4))
        # A node without vendor input reports returns nothing at all
        self.assertFalse(bridge.vendor_reply(key_report, 0))

    def test_unknown_node_and_wrong_op_are_refused(self):
        node = FakeNode(ROYUAN)
        nodes = {"/dev/hidraw10": node}
        self.assertFalse(bridge.handle({"op": "send_feature", "node": "/dev/hidraw3",
                                        "data": packet(0, 0x07).hex()}, nodes)["ok"])
        self.assertFalse(bridge.handle({"op": "write_output", "node": "/dev/hidraw10",
                                        "data": packet(0, 0x07).hex()}, nodes)["ok"])
        self.assertFalse(bridge.handle({"op": "send_feature", "node": "/dev/hidraw10",
                                        "data": packet(0, 0xF6).hex()}, nodes)["ok"])
        self.assertFalse(bridge.handle({"op": "shell", "node": "/dev/hidraw10"}, nodes)["ok"])
        self.assertEqual(node.sent, [])

    def test_real_descriptors_select_only_the_lighting_node(self):
        royuan = bytes.fromhex("06ffff0902a10109021580257f95407508b102c0")
        self.assertIn(("feature", 0, 0xFFFF, 64), bridge.parse_descriptor(royuan))


class TestRoundTrip(unittest.TestCase):
    """Real drivers -> hidio client -> request files -> bridge loop -> fake nodes."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.royuan_node = FakeNode(ROYUAN)
        self.evision_node = FakeNode(EVISION, report_id=4)
        self.nodes = {"/dev/hidraw10": self.royuan_node, "/dev/hidraw13": self.evision_node}
        self.stop = threading.Event()

        def loop():
            while not self.stop.is_set():
                bridge.serve_once(self.tmp.name, self.nodes)
                time.sleep(0.0005)
        self.thread = threading.Thread(target=loop, daemon=True)
        self.thread.start()
        self.env = mock.patch.dict(os.environ, {hidio.BRIDGE_ENV: self.tmp.name})
        self.env.start()
        self.exists = mock.patch("omnirgb.core.hidio.node_exists", return_value=True)
        self.exists.start()
        for mod in ("omnirgb.drivers.evision.node_exists", "omnirgb.drivers.royuan.node_exists"):
            p = mock.patch(mod, return_value=True)
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.stop.set()
        self.thread.join(1)
        self.exists.stop()
        self.env.stop()
        self.tmp.cleanup()

    def test_royuan_native_and_query(self):
        kbd = RoyuanKeyboardDriver(device_id="r", hidraw_path="/dev/hidraw10")
        kbd._ensure_valid_hidraw_path = lambda *a, **k: None
        kbd.lighting_mode = LightingMode.BREATHING
        with mock.patch("omnirgb.core.hidio.read_node_reports", return_value=[]):
            self.assertTrue(kbd.apply_native())
            self.assertEqual(self.royuan_node.sent[-1][:2], bytes([0x07, 0x02]))
            self.assertEqual(kbd.query_ledparam()[0], 0x87)

    def test_evision_reply_passes_keystroke_does_not(self):
        kbd = EvisionKeyboardDriver(device_id="e", hidraw_path="/dev/hidraw13")
        reply = kbd.query(CMD_WRITE_MEM, 0, bytes([1, 2, 3]))
        self.assertIsNotNone(reply)
        self.assertEqual(self.evision_node.sent[-1][3], CMD_WRITE_MEM)
        self.assertEqual(self.evision_node.inbox, [])    # the key report was consumed and dropped

    def test_refused_command_fails_cleanly(self):
        kbd = EvisionKeyboardDriver(device_id="e", hidraw_path="/dev/hidraw13")
        self.assertIsNone(kbd.query(0x7F))
        self.assertEqual(self.evision_node.sent, [])

    def test_no_bridge_running_fails_cleanly(self):
        self.stop.set()
        self.thread.join(1)
        kbd = RoyuanKeyboardDriver(device_id="r", hidraw_path="/dev/hidraw10")
        with mock.patch("omnirgb.core.hidio._bridge_call", side_effect=OSError("no bridge")), \
                mock.patch("omnirgb.core.hidio.read_node_reports", return_value=[]):
            self.assertFalse(kbd.send_feature_report(bytes(64)))


if __name__ == "__main__":
    unittest.main()
