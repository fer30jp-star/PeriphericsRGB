"""
OmniRGB - Low-level hidraw transport

HID devices accept data through different report TYPES, and sending the wrong
type is silently ignored by the firmware:

* Output report  -> os.write() on /dev/hidrawN (interrupt OUT / SET_REPORT Output)
* Feature report -> ioctl(HIDIOCSFEATURE) (control transfer SET_REPORT Feature)

Example: the ROYUAN control interface (usage page 0xFFFF) only declares a
64-byte FEATURE report without report ID. Writing to it with os.write() (what
older versions did) never reaches the lighting controller, which is why no
effect was applied on that keyboard.

This module also parses report descriptors so drivers can pick the right node
and the right transfer type automatically instead of hard-coding it.
"""

import fcntl
import json
import os
import select
import time
from dataclasses import dataclass
from typing import List, Optional


# ----------------------------------------------------------------------------
# ioctl numbers (linux/hidraw.h)
# ----------------------------------------------------------------------------
def _ioc(direction: int, type_: int, nr: int, size: int) -> int:
    return (direction << 30) | (size << 16) | (type_ << 8) | nr


_IOC_WRITE_READ = 3


def HIDIOCSFEATURE(length: int) -> int:
    return _ioc(_IOC_WRITE_READ, ord("H"), 0x06, length)


def HIDIOCGFEATURE(length: int) -> int:
    return _ioc(_IOC_WRITE_READ, ord("H"), 0x07, length)


# ----------------------------------------------------------------------------
# Report descriptor parsing
# ----------------------------------------------------------------------------
@dataclass(frozen=True)
class ReportInfo:
    kind: str          # "input" | "output" | "feature"
    report_id: int     # 0 = device does not use report IDs
    usage_page: int
    size: int          # payload bytes (without the report ID byte)


def parse_report_descriptor(data: bytes) -> List[ReportInfo]:
    """Return the reports declared in a raw HID report descriptor (sizes aggregated)."""
    usage_page = 0
    report_id = 0
    report_size = 0
    report_count = 0
    stack = []
    totals = {}
    order = []
    i = 0
    while i < len(data):
        b0 = data[i]
        size = b0 & 0x03
        size = 4 if size == 3 else size
        btype = (b0 >> 2) & 0x03
        tag = (b0 >> 4) & 0x0F
        val = int.from_bytes(data[i + 1:i + 1 + size], "little")
        i += 1 + size

        if btype == 1:                         # Global items
            if tag == 0:
                usage_page = val
            elif tag == 7:
                report_size = val
            elif tag == 8:
                report_id = val
            elif tag == 9:
                report_count = val
            elif tag == 10:
                stack.append((usage_page, report_id, report_size, report_count))
            elif tag == 11 and stack:
                usage_page, report_id, report_size, report_count = stack.pop()
        elif btype == 0 and tag in (8, 9, 11):  # Main: Input / Output / Feature
            kind = {8: "input", 9: "output", 11: "feature"}[tag]
            key = (kind, report_id, usage_page)
            if key not in totals:
                order.append(key)
                totals[key] = 0
            totals[key] += report_size * report_count

    return [ReportInfo(k, rid, up, (totals[(k, rid, up)] + 7) // 8) for (k, rid, up) in order]


def read_node_reports(node: str) -> List[ReportInfo]:
    """Reports of /dev/hidrawN, read from sysfs (no device access needed)."""
    name = os.path.basename(node)
    path = f"/sys/class/hidraw/{name}/device/report_descriptor"
    try:
        with open(path, "rb") as f:
            return parse_report_descriptor(f.read())
    except OSError:
        return []


def find_vendor_report(reports: List[ReportInfo], kinds=("feature", "output"),
                       min_size: int = 32) -> Optional[ReportInfo]:
    """First vendor-defined (usage page >= 0xFF00) report usable for commands."""
    for kind in kinds:
        for r in reports:
            if r.kind == kind and r.usage_page >= 0xFF00 and r.size >= min_size:
                return r
    return None


# ----------------------------------------------------------------------------
# Transport
# ----------------------------------------------------------------------------
BRIDGE_ENV = "OMNIRGB_HW_BRIDGE"   # Folder of a running scripts/hw_bridge.py


def bridge_dir() -> Optional[str]:
    return os.environ.get(BRIDGE_ENV) or None


def node_exists(path: Optional[str]) -> bool:
    """The hidraw node can be reached (directly, or through the bridge)."""
    if not path:
        return False
    if bridge_dir():
        return os.path.exists(f"/sys/class/hidraw/{os.path.basename(path)}")
    return os.path.exists(path)


def node_writable(path: Optional[str]) -> bool:
    if not node_exists(path):
        return False
    return bool(bridge_dir()) or os.access(path, os.W_OK)


def _bridge_call(request: dict, timeout: float = 3.0) -> dict:
    """One request to the bridge: atomic request file, then wait for its response file."""
    folder = bridge_dir()
    name = f"{time.time_ns():020d}-{os.getpid()}.json"
    tmp = os.path.join(folder, f"tmp-{name}")
    with open(tmp, "w") as f:
        json.dump(request, f)
    os.rename(tmp, os.path.join(folder, f"req-{name}"))

    resp_path = os.path.join(folder, f"resp-{name}")
    deadline = time.monotonic() + timeout
    while not os.path.exists(resp_path):
        if time.monotonic() > deadline:
            raise OSError("hw_bridge no responde (¿está corriendo en Konsole?)")
        time.sleep(0.0005)
    with open(resp_path) as f:
        response = json.load(f)
    os.unlink(resp_path)
    if not response.get("ok"):
        raise OSError(f"hw_bridge: {response.get('error')}")
    return response


class HidrawDevice:
    """
    Context manager around /dev/hidrawN. With OMNIRGB_HW_BRIDGE set, the same calls
    go through scripts/hw_bridge.py instead (for code running without device access).
    """

    def __init__(self, path: str):
        self.path = path
        self.fd: Optional[int] = None
        self.bridged = bool(bridge_dir())

    def __enter__(self) -> "HidrawDevice":
        if not self.bridged:
            self.fd = os.open(self.path, os.O_RDWR | os.O_NONBLOCK)
        return self

    def __exit__(self, *exc):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def send_feature(self, report_id: int, payload: bytes, size: int) -> int:
        """SET_REPORT(Feature). `payload` is padded/truncated to `size` bytes."""
        data = bytes(payload[:size]).ljust(size, b"\x00")
        if self.bridged:
            _bridge_call({"op": "send_feature", "node": self.path, "data": data.hex()})
            return len(data) + 1
        buf = bytearray([report_id & 0xFF]) + data
        return fcntl.ioctl(self.fd, HIDIOCSFEATURE(len(buf)), buf)

    def get_feature(self, report_id: int, size: int) -> bytes:
        """GET_REPORT(Feature). Returns the payload (without the report ID byte)."""
        if self.bridged:
            return bytes.fromhex(_bridge_call({"op": "get_feature", "node": self.path})["data"])
        buf = bytearray([report_id & 0xFF]) + bytearray(size)
        n = fcntl.ioctl(self.fd, HIDIOCGFEATURE(len(buf)), buf, True)
        n = n if isinstance(n, int) and n > 0 else len(buf)
        return bytes(buf[1:n])

    def write_output(self, report: bytes) -> int:
        """Output report. `report` must start with the report ID (0 if unused)."""
        if self.bridged:
            _bridge_call({"op": "write_output", "node": self.path, "data": bytes(report).hex()})
            return len(report)
        return os.write(self.fd, bytes(report))

    def read_input(self, size: int = 64, timeout: float = 0.05) -> Optional[bytes]:
        if self.bridged:
            resp = _bridge_call({"op": "read_reply", "node": self.path, "timeout": timeout},
                                timeout=timeout + 3.0)
            return bytes.fromhex(resp["data"]) if resp.get("data") else None
        r, _, _ = select.select([self.fd], [], [], timeout)
        if not r:
            return None
        try:
            return os.read(self.fd, size)
        except BlockingIOError:
            return None
