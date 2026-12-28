#!/usr/bin/env python3
"""Locate each lit slot in the sweep frames and draw its number on one picture."""
import glob, json, os, re
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))


def load(p):
    return np.asarray(Image.open(p).convert("RGB").filter(ImageFilter.GaussianBlur(3)), dtype=np.float32)


base = load(os.path.join(HERE, "base.jpg"))
res = {}
for p in sorted(glob.glob(os.path.join(HERE, "slot_*.jpg"))):
    i = int(re.search(r"slot_(\d+)", p).group(1))
    d = (load(p) - base).clip(0).sum(axis=2)
    d[:440, :] = 0; d[:, 1580:] = 0
    peak = float(d.max())
    if peak < 60:
        res[i] = None
        continue
    m = d > peak * 0.5
    ys, xs = np.nonzero(m)
    w = d[m]
    res[i] = {"x": float((xs * w).sum() / w.sum()), "y": float((ys * w).sum() / w.sum()), "peak": round(peak)}

json.dump(res, open(os.path.join(HERE, "spots.json"), "w"), indent=1)
ref = os.path.join(HERE, "all.jpg")
img = Image.open(ref).convert("RGB")
dr = ImageDraw.Draw(img)
try:
    font = ImageFont.truetype("/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf", 26)
except OSError:
    font = ImageFont.load_default()
for i, s in res.items():
    if s:
        x, y = s["x"], s["y"]
        dr.ellipse((x - 6, y - 6, x + 6, y + 6), fill=(255, 0, 0))
        dr.text((x + 8, y - 30), str(i), fill=(255, 255, 0), font=font, stroke_width=2, stroke_fill=(0, 0, 0))
img.save(os.path.join(HERE, "labeled.jpg"), quality=90)
print("dark slots:", [i for i, s in res.items() if s is None])
