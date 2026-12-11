#!/usr/bin/env python3
"""
OmniRGB - HID diagnostic tool

    python3 scripts/diag_hid.py                 # read-only: interfaces + ROYUAN LED params
    python3 scripts/diag_hid.py --royuan-test   # also sets ROYUAN to static red, then restores it

Also dumps (read-only) the first 0xC0 bytes of the EVision configuration memory.

Read-only by default: it only parses descriptors and asks the ROYUAN for its
current LED parameters (GET_LEDPARAM 0x87).
"""

import argparse
import glob
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

from omnirgb.core.hidio import HidrawDevice, read_node_reports, find_vendor_report, node_writable  # noqa: E402

KNOWN = {0x3151: "ROYUAN", 0x320F: "EVision/Redragon"}


def hexs(b: bytes, n: int = 24) -> str:
    return " ".join(f"{x:02x}" for x in b[:n])


def royuan_packet(cmd: int, body=b"") -> bytes:
    buf = bytearray(64)
    buf[0] = cmd
    buf[1:1 + len(body)] = body
    buf[8] = (0xFF - (sum(buf[:8]) & 0xFF)) & 0xFF
    return bytes(buf)


def list_nodes():
    nodes = []
    for p in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        props = {}
        try:
            with open(os.path.join(p, "device", "uevent")) as f:
                for line in f:
                    if "=" in line:
                        k, v = line.strip().split("=", 1)
                        props[k] = v
        except OSError:
            continue
        parts = props.get("HID_ID", "0:0:0").split(":")
        vid, pid = int(parts[1], 16), int(parts[2], 16)
        if vid in KNOWN:
            nodes.append((f"/dev/{os.path.basename(p)}", vid, pid, props.get("HID_NAME", "")))
    return nodes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--royuan-test", action="store_true", help="Poner el ROYUAN en rojo estático 4 s y restaurar")
    args = ap.parse_args()

    royuan_ctrl = None
    evision_ctrl = None
    for node, vid, pid, name in list_nodes():
        reports = read_node_reports(node)
        access = "rw" if node_writable(node) else "SIN PERMISO"
        print(f"{node}  {vid:04x}:{pid:04x}  {name}  [{access}]")
        for r in reports:
            print(f"    {r.kind:7s} id={r.report_id:<3d} page=0x{r.usage_page:04x} bytes={r.size}")
        vr = find_vendor_report(reports)
        if vr:
            print(f"    -> interfaz de control: {vr.kind} report id={vr.report_id} ({vr.size} bytes)")
            if vid == 0x3151 and vr.kind == "feature":
                royuan_ctrl = (node, vr)
            if vid == 0x320F and vr.usage_page == 0xFF1C:
                evision_ctrl = (node, vid, pid)

    if evision_ctrl:
        from omnirgb.drivers.evision import EvisionKeyboardDriver
        node, vid, pid = evision_ctrl
        ev = EvisionKeyboardDriver(device_id="diag", vendor_id=vid, product_id=pid, hidraw_path=node)
        print(f"\n== EVision {node}: memoria de configuración 0x00-0xBF (solo lectura) ==")
        mem = ev.read_config(0x00, 0xC0)
        if not mem:
            print("sin respuesta al comando de lectura (0x05)")
        else:
            for off in range(0, len(mem), 16):
                print(f"  {off:04x}: {hexs(mem[off:off + 16], 16)}")

    if not royuan_ctrl:
        print("\nNo se encontró la interfaz de control del ROYUAN.")
        return
    node, vr = royuan_ctrl
    print(f"\n== ROYUAN {node}: GET_LEDPARAM (0x87) por Feature Report ==")
    with HidrawDevice(node) as dev:
        dev.send_feature(vr.report_id, royuan_packet(0x87), vr.size)
        time.sleep(0.05)
        resp = dev.get_feature(vr.report_id, vr.size)
        print("respuesta:", hexs(resp))
        saved = resp

        if args.royuan_test:
            print("\n== SET_LEDPARAM: rojo estático (4 s) ==")
            # mode=1 static, wire speed 3, brightness 4, flag 0x07 fixed color, RGB
            dev.send_feature(vr.report_id, royuan_packet(0x07, bytes([1, 3, 4, 0x07, 255, 0, 0])), vr.size)
            time.sleep(0.05)
            dev.send_feature(vr.report_id, royuan_packet(0x87), vr.size)
            time.sleep(0.05)
            print("leído tras el cambio:", hexs(dev.get_feature(vr.report_id, vr.size)))
            time.sleep(4)
            if saved and saved[0] == 0x87:
                print("restaurando parámetros previos:", hexs(saved[1:8]))
                dev.send_feature(vr.report_id, royuan_packet(0x07, saved[1:8]), vr.size)


if __name__ == "__main__":
    main()
