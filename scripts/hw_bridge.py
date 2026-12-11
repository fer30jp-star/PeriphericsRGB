#!/usr/bin/env python3
"""
OmniRGB - Temporary, narrow bridge to the keyboards' lighting interfaces.

Why: the Claude desktop app runs inside a container without /dev/hidraw*. Run this
from a normal terminal (Konsole) to let code inside the container send LIGHTING
commands to the two keyboards, through request files in a folder. Ctrl-C revokes it.

What it can do, enforced here and nowhere else:
  * Only the vendor lighting interface of VID 3151 (ROYUAN) and VID 320F (EVision).
  * Only the lighting commands listed in ALLOWED (no firmware, keymap or macro ones).
  * It never returns keystrokes: the EVision lighting node also carries the keyboard's
    input reports, and only vendor replies (report ID 4) are ever passed on.
  * It stops by itself after --hours (default 2).

It has no shell, eval or dynamic import, uses only the standard library, and does not
import any other project file, so this file is all there is to review.
"""

import argparse
import fcntl
import glob
import json
import os
import select
import sys
import time

PACKET_SIZE = 64
MAX_REQUEST_BYTES = 4096
MAX_READ_TIMEOUT = 2.0

# VID -> interface and commands the bridge accepts
ALLOWED = {
    0x3151: {
        "name": "ROYUAN",
        "usage_page": 0xFFFF,
        "kind": "feature",
        "command_byte": 0,
        # SET_LEDPARAM, GET_LEDPARAM, user picture, identify (read only)
        "commands": {0x07, 0x87, 0x0C, 0x8F},
    },
    0x320F: {
        "name": "EVision/Redragon",
        "usage_page": 0xFF1C,
        "kind": "output",
        "command_byte": 3,
        # begin, end, capabilities, read/write config, custom colors V2/V1, dynamic colors
        "commands": {0x01, 0x02, 0x03, 0x05, 0x06, 0x0A, 0x0B, 0x10, 0x11, 0x12, 0x13},
    },
}


# -----------------------------------------------------------------------------
# Rules (pure functions)
# -----------------------------------------------------------------------------
def command_allowed(rule, payload):
    """payload = what goes on the wire after the feature report ID / including the output ID."""
    if len(payload) != PACKET_SIZE:
        return False
    return payload[rule["command_byte"]] in rule["commands"]


def vendor_reply(report, report_id):
    """Only vendor replies leave the bridge. Keyboard input reports are dropped unread."""
    return bool(report_id) and len(report) > 0 and report[0] == report_id


def parse_descriptor(data):
    """[(kind, report_id, usage_page, bytes)] from a raw HID report descriptor."""
    page = rid = size = count = i = 0
    stack, totals = [], {}
    while i < len(data):
        b0 = data[i]
        n = 4 if b0 & 3 == 3 else b0 & 3
        btype, tag = (b0 >> 2) & 3, (b0 >> 4) & 0xF
        val = int.from_bytes(data[i + 1:i + 1 + n], "little")
        i += 1 + n
        if btype == 1:
            if tag == 0:
                page = val
            elif tag == 7:
                size = val
            elif tag == 8:
                rid = val
            elif tag == 9:
                count = val
            elif tag == 10:
                stack.append((page, rid, size, count))
            elif tag == 11 and stack:
                page, rid, size, count = stack.pop()
        elif btype == 0 and tag in (8, 9, 11):
            key = ({8: "input", 9: "output", 11: "feature"}[tag], rid, page)
            totals[key] = totals.get(key, 0) + size * count
    return [(k, r, p, (bits + 7) // 8) for (k, r, p), bits in totals.items()]


# -----------------------------------------------------------------------------
# Device nodes
# -----------------------------------------------------------------------------
def ioc_feature(nr, length):
    return (3 << 30) | (length << 16) | (ord("H") << 8) | nr


class Node:
    def __init__(self, path, rule, report_id):
        self.path = path
        self.rule = rule
        self.report_id = report_id
        self.fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)

    def _drain(self):
        while select.select([self.fd], [], [], 0)[0]:
            try:
                os.read(self.fd, PACKET_SIZE + 1)
            except BlockingIOError:
                return

    def send_feature(self, payload):
        buf = bytearray([self.report_id]) + bytearray(payload)
        fcntl.ioctl(self.fd, ioc_feature(0x06, len(buf)), buf)

    def get_feature(self):
        buf = bytearray([self.report_id]) + bytearray(PACKET_SIZE)
        fcntl.ioctl(self.fd, ioc_feature(0x07, len(buf)), buf, True)
        return bytes(buf[1:])

    def write_output(self, report):
        self._drain()             # stale replies and keystrokes are discarded unread
        os.write(self.fd, report)

    def read_reply(self, timeout):
        deadline = time.monotonic() + timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([self.fd], [], [], left)[0]:
                return None
            try:
                report = os.read(self.fd, PACKET_SIZE + 1)
            except BlockingIOError:
                continue
            if vendor_reply(report, self.report_id):
                return report


def find_nodes():
    nodes = {}
    for sys_path in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            with open(os.path.join(sys_path, "device", "uevent"), errors="ignore") as f:
                props = dict(line.strip().split("=", 1) for line in f if "=" in line)
            vid = int(props.get("HID_ID", "0:0:0").split(":")[1], 16)
            rule = ALLOWED.get(vid)
            if not rule:
                continue
            with open(os.path.join(sys_path, "device", "report_descriptor"), "rb") as f:
                reports = parse_descriptor(f.read())
        except (OSError, ValueError, IndexError):
            continue
        for kind, rid, page, size in reports:
            if kind == rule["kind"] and page == rule["usage_page"] and size >= PACKET_SIZE - 1:
                path = "/dev/" + os.path.basename(sys_path)
                nodes[path] = Node(path, rule, rid)
                break
    return nodes


# -----------------------------------------------------------------------------
# Request handling
# -----------------------------------------------------------------------------
def handle(request, nodes):
    node = nodes.get(request.get("node"))
    if node is None:
        return {"ok": False, "error": "node not allowed"}
    op = request.get("op")
    rule = node.rule

    if op in ("send_feature", "write_output"):
        data = bytes.fromhex(request.get("data", ""))
        if rule["kind"] != ("feature" if op == "send_feature" else "output"):
            return {"ok": False, "error": f"{op} not allowed on this node"}
        if not command_allowed(rule, data):
            return {"ok": False, "error": "command not allowed"}
        log(node, op, data)
        if op == "send_feature":
            node.send_feature(data)
        else:
            node.write_output(data)
        return {"ok": True}

    if op == "get_feature":
        if rule["kind"] != "feature":
            return {"ok": False, "error": "get_feature not allowed on this node"}
        return {"ok": True, "data": node.get_feature().hex()}

    if op == "read_reply":
        timeout = min(MAX_READ_TIMEOUT, max(0.0, float(request.get("timeout", 0.1))))
        report = node.read_reply(timeout)
        return {"ok": True, "data": report.hex() if report else None}

    return {"ok": False, "error": "unknown op"}


def log(node, op, data):
    print(f"{time.strftime('%H:%M:%S')} {node.rule['name']:<17} {op:<13} {data[:16].hex(' ')}", flush=True)


def write_response(queue_dir, req_name, response):
    resp_name = "resp-" + req_name[len("req-"):]
    tmp = os.path.join(queue_dir, resp_name + ".tmp")
    with open(tmp, "w") as f:
        json.dump(response, f)
    os.rename(tmp, os.path.join(queue_dir, resp_name))


def serve_once(queue_dir, nodes):
    """Process the pending requests. Returns how many were handled."""
    names = sorted(n for n in os.listdir(queue_dir) if n.startswith("req-") and n.endswith(".json"))
    for name in names:
        path = os.path.join(queue_dir, name)
        try:
            if os.path.getsize(path) > MAX_REQUEST_BYTES:
                raise ValueError("request too large")
            with open(path) as f:
                request = json.load(f)
            response = handle(request, nodes)
        except Exception as exc:     # a bad request must never stop the bridge
            response = {"ok": False, "error": str(exc)}
        try:
            os.unlink(path)
        except OSError:
            pass
        write_response(queue_dir, name, response)
    return len(names)


def main():
    default_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), ".hw_bridge")
    ap = argparse.ArgumentParser(description="Puente acotado a la iluminación de los teclados")
    ap.add_argument("--hours", type=float, default=2.0, help="Se detiene solo después de este tiempo")
    ap.add_argument("--dir", default=default_dir, help="Carpeta de peticiones")
    args = ap.parse_args()

    if not os.path.isdir("/sys/class/hidraw") or not glob.glob("/dev/hidraw*"):
        sys.exit("❌ No se ven /dev/hidraw*: ejecuta esto en Konsole, no en la terminal de la app de Claude.")
    try:
        nodes = find_nodes()
    except PermissionError as exc:
        sys.exit(f"❌ Sin permiso ({exc}). Ejecuta: sudo ./scripts/install_udev.sh")
    if not nodes:
        sys.exit("❌ No encontré la interfaz de iluminación de ningún teclado compatible.")

    os.makedirs(args.dir, mode=0o700, exist_ok=True)
    for name in os.listdir(args.dir):
        if name.startswith(("req-", "resp-")):
            os.unlink(os.path.join(args.dir, name))

    print("🔌 Puente de iluminación activo. Ctrl-C para revocar el acceso.")
    for path, node in nodes.items():
        print(f"   {node.rule['name']}: {path}")
    print(f"   Se detiene solo en {args.hours:g} h. Aquí se muestra cada comando enviado:\n", flush=True)

    deadline = time.monotonic() + args.hours * 3600
    last_activity = time.monotonic()
    try:
        while time.monotonic() < deadline:
            if serve_once(args.dir, nodes):
                last_activity = time.monotonic()
            time.sleep(0.001 if time.monotonic() - last_activity < 5 else 0.02)
    except KeyboardInterrupt:
        pass
    print("\n🔒 Puente cerrado: acceso revocado.")


if __name__ == "__main__":
    main()
