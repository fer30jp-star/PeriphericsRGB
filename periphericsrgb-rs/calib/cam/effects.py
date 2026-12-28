#!/usr/bin/env python3
"""Record how each base effect moves on a keyboard, then restore its lighting.

Usage: python3 effects.py [--dev /dev/video0] [--kb royuan]
Frames go to frames/NN_<effect>_<s|m>_<ms>.jpg (s = blue, m = multicolor).
"""
import argparse, json, os, re, shutil, socket, subprocess, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "frames")
EFFECTS = ["Static", "Breathing", "Color Wave", "Spectrum Cycle", "Rainbow Circle", "Digital Rain", "Meteor", "Clouds",
           "Flowers", "Starlight", "Hurricane", "Sine Wave", "Fast & Furious", "Winding Paths", "Trial of Light", "Surmount",
           "Both Ways", "Accumulate", "Off"]
REACTIVE = ["Reactive Ripple", "Reactive Line", "Reactive Key"]


def ask(req):
    s = socket.socket(socket.AF_UNIX)
    s.connect(os.path.join(os.environ["XDG_RUNTIME_DIR"], "periphericsrgb.sock"))
    s.sendall((json.dumps(req) + "\n").encode())
    r = json.loads(s.makefile().readline())
    if r.get("ok") is not True:
        raise RuntimeError(r.get("error"))
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev", default="/dev/video0")
    ap.add_argument("--kb", default="royuan")
    a = ap.parse_args()
    original = ask({"cmd": "get", "kb": a.kb})["state"]
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    cam = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "v4l2", "-i", a.dev, "-vf",
                            "fps=8,scale=960:-2", "-c:v", "mjpeg", "-q:v", "4", "-f", "mjpeg", "pipe:1"],
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
    tag = {"name": None, "t": 0.0}
    seen = [0.0]

    def reader():
        buf = b""
        while chunk := cam.stdout.read1(1 << 16):
            buf += chunk
            while (e := buf.find(b"\xff\xd9")) >= 0:
                img, buf = buf[:e + 2], buf[e + 2:]
                seen[0] = time.time()
                if name := tag["name"]:
                    open(os.path.join(OUT, f"{name}_{int((seen[0] - tag['t']) * 1000):05d}.jpg"), "wb").write(img)

    threading.Thread(target=reader, daemon=True).start()

    def show(n, fx, mode, secs):
        st = json.loads(json.dumps(original))
        st["groups"][0].update(effect=fx, color="#0000FF", color_mode=mode, brightness=100, speed=70)
        ask({"cmd": "set", "kb": a.kb, "state": st})
        time.sleep(1.2)
        tag["t"] = time.time()
        tag["name"] = f"{n:02d}_{re.sub('[^A-Za-z]+', '', fx)}_{mode[0]}"
        time.sleep(secs)
        tag["name"] = None
        if time.time() - seen[0] > 2:
            raise SystemExit("camera is not delivering frames")
        err = next(k["error"] for k in ask({"cmd": "list"})["keyboards"] if a.kb in k["info"]["id"])
        print(f"{fx} {mode}: {err or 'ok'}", flush=True)

    try:
        time.sleep(3)
        for n, fx in enumerate(EFFECTS):
            show(n, fx, "single", 3.5)
            if fx != "Off":
                show(n, fx, "multicolor", 2.5)
        print(">>> PULSA TECLAS SUELTAS EN EL ROYUAN (flechas o Ctrl) durante 15 segundos <<<", flush=True)
        for n, fx in enumerate(REACTIVE, len(EFFECTS)):
            show(n, fx, "single", 4)
    finally:
        cam.terminate()
        ask({"cmd": "set", "kb": a.kb, "state": original})
    print("frames:", len(os.listdir(OUT)))


if __name__ == "__main__":
    main()
