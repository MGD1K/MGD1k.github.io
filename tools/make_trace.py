"""Vectorise one image's human labels for the animated "gland by gland" figure in the Human labels section.

Writes
  assets/img/trace-ir.webp        960 x 480 crop of the infrared image (no date stamp, no device mark)
  assets/data/trace.json          eyelid outline + one closed path per gland, in crop pixel coordinates

The gland and eyelid paths are the released human masks (threshold 128), traced with OpenCV,
lightly smoothed (Chaikin) and simplified (Douglas-Peucker, 0.45 px). Glands are ordered left to right.
"""
import argparse, json, os
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--dataset", default=str(ROOT.parent / "MGD1k" / "Expore MGD1k Dataset"))
ap.add_argument("--index", type=int, default=346, help="manifest index of the image to vectorise")
ap.add_argument("--crop", default="128,100,960,480", help="x,y,w,h of the crop in source pixels")
args = ap.parse_args()

m = json.load(open(ROOT / "assets" / "data" / "manifest.json", encoding="utf-8"))
o = m[args.index]
x0, y0, W, H = (int(v) for v in args.crop.split(","))

ir = Image.open(os.path.join(args.dataset, "Original Images", o["f"])).convert("L")
g = np.array(Image.open(os.path.join(args.dataset, "Meibomian Gland Labels", o["m"])).convert("L"))
e = np.array(Image.open(os.path.join(args.dataset, "Eyelid Lebels", o["l"])).convert("L"))
assert ir.size == (g.shape[1], g.shape[0]) == (e.shape[1], e.shape[0])

ir.crop((x0, y0, x0 + W, y0 + H)).convert("RGB").save(ROOT / "assets" / "img" / "trace-ir.webp", quality=88, method=6)


def chaikin(p, n=2):
    for _ in range(n):
        q = np.roll(p, -1, axis=0)
        p = np.stack([0.75 * p + 0.25 * q, 0.25 * p + 0.75 * q], axis=1).reshape(-1, 2)
    return p


def to_path(cnt):
    p = cnt.reshape(-1, 2).astype(np.float32)
    # start at the top-most point so every gland is drawn from the same side
    k = int(np.argmin(p[:, 1] * 10000 + p[:, 0]))
    p = np.roll(p, -k, axis=0)
    p = chaikin(p, 2)
    p = cv2.approxPolyDP(p.reshape(-1, 1, 2), 0.45, True).reshape(-1, 2)
    p = p - np.array([x0, y0], np.float32)
    pts = [f"{a:.1f} {b:.1f}".replace(".0 ", " ").removesuffix(".0") for a, b in p]
    return "M" + pts[0] + " L" + " ".join(pts[1:]) + "Z"


def contours(mask, min_area):
    b = (mask >= 128).astype(np.uint8)
    cs, _ = cv2.findContours(b, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    out = []
    for c in cs:
        a = cv2.contourArea(c)
        if a < min_area:
            continue
        mo = cv2.moments(c)
        out.append((c, int(round(a)), mo["m10"] / mo["m00"] - x0, mo["m01"] / mo["m00"] - y0))
    return out


lid = max(contours(e, 1000), key=lambda t: t[1])
glands = sorted(contours(g, 30), key=lambda t: t[2])

data = {
    "id": o["f"],
    "lid": o["lid"],
    "crop": [x0, y0, W, H],
    "w": W, "h": H,
    "eyelid": {"d": to_path(lid[0]), "a": lid[1]},
    "glands": [{"d": to_path(c), "a": a, "cx": round(cx, 1), "cy": round(cy, 1)} for c, a, cx, cy in glands],
}
out = ROOT / "assets" / "data" / "trace.json"
out.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
print(f"{o['f']}: {len(glands)} glands, eyelid {lid[1]} px, gland px {sum(t[1] for t in glands)}; {out.stat().st_size/1024:.1f} KB")
