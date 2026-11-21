"""Data and photographs for the story page (lab/story.html): "What is a meibomian gland?"

For four lower lids with unanimous meiboscores 0, 1, 2 and 3 it writes
  assets/img/story-<index>.webp     960 x 480 infrared crop (no date stamp, no device logo)
  assets/img/story-<index>m.webp    the same crop with the human labels drawn on (overlay_style; not used by the page,
                                    which draws the labels itself from story-data.json)
and lab/story-data.json with, in story units (the crop scaled to 1000 x 500):
  lid      the eyelid outline resampled to N points (same start and direction for every image, so outlines can morph)
  glands   one closed path per connected gland region (threshold 128)
  profile  for the first image only: the eyelid's upper and lower edge sampled across its width,
           used to animate the lower lid turning out
"""
import argparse, json, os, sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import overlay_style as style  # noqa: E402

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--dataset", default=str(ROOT.parent / "MGD1k" / "Expore MGD1k Dataset"))
ap.add_argument("--ids", default="778,150,213,567", help="manifest indices, meiboscore 0..3")
ap.add_argument("--crop", default="64,20,960,480", help="x,y,w,h in source pixels")
ap.add_argument("--n", type=int, default=180, help="points per eyelid outline")
a = ap.parse_args()
X0, Y0, W, H = (int(v) for v in a.crop.split(","))
S = 1000 / W
m = json.load(open(ROOT / "assets" / "data" / "manifest.json", encoding="utf-8"))


def chaikin(p, n=2):
    for _ in range(n):
        q = np.roll(p, -1, axis=0)
        p = np.stack([0.75 * p + 0.25 * q, 0.25 * p + 0.75 * q], axis=1).reshape(-1, 2)
    return p


def path(p):
    pts = [f"{x:.1f} {y:.1f}" for x, y in p]
    return "M" + pts[0] + " L" + " ".join(pts[1:]) + "Z"


def resample(p, n):
    """Closed polygon -> n points equally spaced by arc length, starting at the left-most point, clockwise on screen."""
    if cv2.contourArea(p.astype(np.float32).reshape(-1, 1, 2), oriented=True) > 0:   # make orientation consistent
        p = p[::-1]
    k = int(np.argmin(p[:, 0] + p[:, 1] * 1e-3))
    p = np.roll(p, -k, axis=0)
    q = np.vstack([p, p[:1]])
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]
    t = np.linspace(0, d[-1], n, endpoint=False)
    return np.c_[np.interp(t, d, q[:, 0]), np.interp(t, d, q[:, 1])]


def smooth(v, k=15):
    k = max(1, k | 1)
    pad = np.pad(v, (k // 2, k // 2), mode="edge")
    return np.convolve(pad, np.ones(k) / k, mode="valid")


out = {"units": [1000, 500], "items": []}
for n_i, i in enumerate(int(v) for v in a.ids.split(",")):
    o = m[i]
    ir = Image.open(os.path.join(a.dataset, "Original Images", o["f"])).convert("L")
    g = Image.open(os.path.join(a.dataset, "Meibomian Gland Labels", o["m"])).convert("L")
    e = Image.open(os.path.join(a.dataset, "Eyelid Lebels", o["l"])).convert("L")
    box = (X0, Y0, X0 + W, Y0 + H)
    ir, g, e = ir.crop(box), g.crop(box), e.crop(box)
    img = ROOT / "assets" / "img"
    ir.convert("RGB").save(img / f"story-{i}.webp", quality=84, method=6)
    style.overlay(ir, g, e).convert("RGB").save(img / f"story-{i}m.webp", quality=82, method=6)

    ga, ea = np.array(g) >= 128, np.array(e) >= 128
    cs, _ = cv2.findContours(ea.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    lid = max(cs, key=cv2.contourArea).reshape(-1, 2).astype(np.float64)
    lid = resample(chaikin(lid, 2), a.n) * S

    glands = []
    cs, _ = cv2.findContours(ga.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    for c in sorted(cs, key=lambda c: cv2.boundingRect(c)[0]):
        if cv2.contourArea(c) < 30:
            continue
        p = chaikin(c.reshape(-1, 2).astype(np.float32), 2)
        p = cv2.approxPolyDP(p.reshape(-1, 1, 2), 0.5, True).reshape(-1, 2) * S
        if len(p) > 2:
            glands.append(path(p))

    item = {"index": i, "file": o["f"], "grade": o["gt"], "readings": o["r"], "ratio": o["ratio"],
            "img": f"../assets/img/story-{i}.webp", "lid": [round(float(v), 1) for v in lid.ravel()], "glands": glands}

    if n_i == 0:   # upper and lower edge of the everted lid, for the eversion animation
        cols = np.where(ea.any(axis=0))[0]
        xa, xb = cols.min() + 6, cols.max() - 6
        xs = np.linspace(xa, xb, 72)
        top = np.array([np.argmax(ea[:, int(x)]) for x in xs], np.float64)
        bot = np.array([ea.shape[0] - 1 - np.argmax(ea[::-1, int(x)]) for x in xs], np.float64)
        top, bot = smooth(top, 9), smooth(bot, 9)
        bot = np.maximum(bot, top + 2)
        item["profile"] = {"x": [round(float(v * S), 1) for v in xs], "top": [round(float(v * S), 1) for v in top], "bot": [round(float(v * S), 1) for v in bot]}
    out["items"].append(item)
    print("story", i, o["f"], "grade", o["gt"], "ratio", o["ratio"], "glands", len(glands))

dst = ROOT / "lab" / "story-data.json"
dst.parent.mkdir(exist_ok=True)
dst.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
print(dst, f"{dst.stat().st_size / 1024:.0f} KB")
