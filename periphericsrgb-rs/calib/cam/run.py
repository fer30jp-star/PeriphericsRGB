#!/usr/bin/env python3
"""Light each LED slot of a keyboard alone and save a webcam frame of it.

Usage: python3 run.py [--dev /dev/video0] [--kb evision] [--start 0] [--end 86]

Frames go next to this script: base.jpg (all off), all.jpg (all white),
slot_NN.jpg (only slot NN white). The keyboard returns to its effect at the end.
"""
import argparse, json, os, shutil, socket, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
SOCK = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "periphericsrgb.sock")


def ask(req):
    s = socket.socket(socket.AF_UNIX)
    s.connect(SOCK)
    s.sendall((json.dumps(req) + "\n").encode())
    data = b""
    while not data.endswith(b"\n"):
        chunk = s.recv(65536)
        if not chunk:
            break
        data += chunk
    r = json.loads(data)
    if r.get("ok") is not True:
        raise RuntimeError(r.get("error", "error"))
    return r


def find_kb(name):
    for k in ask({"cmd": "list"})["keyboards"]:
        if name in k["info"]["id"]:
            return k["info"]["id"], int(k.get("led_slots") or 0)
    sys.exit(f"no keyboard matches {name!r}")


def paint(kb, leds):
    ask({"cmd": "paint", "kb": kb, "leds": leds})
    limit = time.time() + 45
    while ask({"cmd": "busy", "kb": kb})["busy"]:
        if time.time() > limit:
            raise RuntimeError("keyboard not answering")
        time.sleep(0.02)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev", default="/dev/video0")
    ap.add_argument("--kb", default="evision")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=0, help="exclusive; 0 = all slots")
    ap.add_argument("--settle", type=float, default=0.6, help="seconds after lighting")
    a = ap.parse_args()

    kb, slots = find_kb(a.kb)
    end = a.end or slots
    latest = os.path.join(HERE, ".latest.jpg")
    cam = subprocess.Popen(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "v4l2", "-i", a.dev,
         "-vf", "fps=8", "-q:v", "3", "-update", "1", "-y", latest],
        stdin=subprocess.DEVNULL)

    def grab(name):
        time.sleep(a.settle)
        before = os.path.getmtime(latest) if os.path.exists(latest) else 0
        t = time.time() + 3
        while time.time() < t and (not os.path.exists(latest) or os.path.getmtime(latest) <= before):
            time.sleep(0.03)
        time.sleep(0.05)
        shutil.copy(latest, os.path.join(HERE, name))

    try:
        time.sleep(3)  # camera warm-up / auto exposure
        off = ["000000"] * slots
        paint(kb, off)
        grab("base.jpg")
        paint(kb, ["ffffff"] * slots)
        grab("all.jpg")
        for i in range(a.start, end):
            leds = list(off)
            leds[i] = "ffffff"
            paint(kb, leds)
            grab(f"slot_{i:02d}.jpg")
            print(f"slot {i} ok", flush=True)
    finally:
        cam.terminate()
        try:
            ask({"cmd": "probe_end", "kb": kb})
        except Exception as e:
            print("probe_end:", e)
        if os.path.exists(latest):
            os.remove(latest)
    print("done:", HERE)


if __name__ == "__main__":
    main()
