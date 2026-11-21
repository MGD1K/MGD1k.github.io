"""Build web assets for the MGD-1K site from the local dataset clone.

Outputs (into <site>/assets):
  thumbs/{id}.webp      original IR thumbnail (400x200)
  thumbs/{id}m.webp     same thumbnail with gland (ember) + eyelid (cyan rim) overlay
  data/manifest.json    per-image metadata
"""
import json, os, re, sys, csv
import numpy as np
from PIL import Image, ImageFilter
import openpyxl
import overlay_style as style

import argparse
from pathlib import Path
_ROOT = Path(__file__).resolve().parents[1]
_ap = argparse.ArgumentParser(description=__doc__)
_ap.add_argument("--dataset", default=str(_ROOT.parent / "MGD1k" / "Expore MGD1k Dataset"), help="path to the 'Expore MGD1k Dataset' folder of the MGD1k repo")
_ap.add_argument("--site", default=str(_ROOT / "assets"), help="path to this site's assets folder")
_ap.add_argument("--crops", default=str(_ROOT / "tools" / ".cache" / "crops"), help="paper figure crops (from extract_paper_figures.py)")
_ap.add_argument("--meta", action="store_true", help="manifest only, skip thumbnails")
_ap.add_argument("--overlays-only", action="store_true", help="only regenerate the label-overlay thumbnails")
ARGS, _ = _ap.parse_known_args()
DS = ARGS.dataset
SITE = ARGS.site
TW, TH = 320, 160

EMBER = np.array([255, 107, 61], np.float32)
CYAN = np.array([167, 155, 255], np.float32)  # violet eyelid rim (cyan is reserved for AI)

orig_dir = os.path.join(DS, "Original Images")
mg_dir = os.path.join(DS, "Meibomian Gland Labels")
lid_dir = os.path.join(DS, "Eyelid Lebels")

origs = {os.path.splitext(f)[0]: f for f in os.listdir(orig_dir)}
mgs = {os.path.splitext(f)[0]: f for f in os.listdir(mg_dir)}
lids = {os.path.splitext(f)[0]: f for f in os.listdir(lid_dir)}

wb = openpyxl.load_workbook(os.path.join(DS, "Graded Meiboscore/6 Round Meiboscore by MGD Experts.xlsx"), data_only=True)
ws = wb["Main"]
scores = {}
for r in ws.iter_rows(min_row=2, values_only=True):
    stem = os.path.splitext(r[1])[0]
    if stem in scores:  # the sheet lists one image twice; 2nd row belongs to the "_001" duplicate file
        stem = stem + "_001"
    scores[stem] = (list(r[2:8]), r[8])
test = set(os.path.splitext(x)[0] for x in open(os.path.join(DS, "Graded Meiboscore/200 test Images used for Meiboscore Classification.txt")).read().split())

stems = sorted(origs, key=lambda s: (s.split("_")[1], s.split("_")[2], int(re.findall(r"IR_(\d+)", s)[0])))
print(len(stems), len(mgs), len(lids), len(scores))
missing = [s for s in stems if s not in mgs or s not in lids or s not in scores]
print("missing", missing)

def rim(mask_bool):
    im = Image.fromarray((mask_bool * 255).astype(np.uint8))
    dil = np.array(im.filter(ImageFilter.MaxFilter(5))) > 127
    ero = np.array(im.filter(ImageFilter.MinFilter(5))) > 127
    return dil & ~ero

out = []
os.makedirs(os.path.join(SITE, "thumbs"), exist_ok=True)
os.makedirs(os.path.join(SITE, "data"), exist_ok=True)
only_meta = ARGS.meta
for i, s in enumerate(stems):
    parts = s.split("_")
    eye, lid = parts[1], parts[2]
    rounds, gt = scores[s]
    g = np.array(Image.open(os.path.join(mg_dir, mgs[s])).convert("L")) > 127
    e = np.array(Image.open(os.path.join(lid_dir, lids[s])).convert("L")) > 127
    gpx = int(g.sum()); epx = int(e.sum()); inside = int((g & e).sum())
    ratio = round(100.0 * inside / epx, 2) if epx else None
    valid = [v for v in rounds if isinstance(v, int)]
    mean = round(sum(valid) / len(valid), 3) if valid else None
    rec = {
        "i": i, "f": origs[s], "m": mgs[s], "l": lids[s], "eye": eye, "lid": "U" if lid == "UPPER" else "L",
        "r": [v if isinstance(v, int) else None for v in rounds], "gt": gt, "mean": mean,
        "ug": len(valid) < 6, "test": s in test, "g": gpx, "e": epx, "ratio": ratio,
    }
    out.append(rec)
    if only_meta:
        continue
    im = Image.open(os.path.join(orig_dir, origs[s])).convert("L")
    small = im.resize((TW, TH), Image.LANCZOS)
    if not ARGS.overlays_only:
        small.convert("RGB").save(os.path.join(SITE, "thumbs", f"{i}.webp"), "WEBP", quality=58, method=6)
    # overlay thumbnail, in the site-wide human-label style (tools/overlay_style.py)
    gs = Image.fromarray((g * 255).astype(np.uint8)).resize((TW, TH), Image.LANCZOS)
    es = Image.fromarray((e * 255).astype(np.uint8)).resize((TW, TH), Image.LANCZOS)
    style.overlay(small, gs, es).save(os.path.join(SITE, "thumbs", f"{i}m.webp"), "WEBP", quality=62, method=6)
    if i % 100 == 0:
        print(i, s)

with open(os.path.join(SITE, "data", "manifest.json"), "w") as fh:
    json.dump(out, fh, separators=(",", ":"))

# summary stats for sanity
import statistics as st
for L in "UL":
    rs = [o["ratio"] for o in out if o["lid"] == L and o["ratio"] is not None]
    print(L, len(rs), "mean ratio", round(st.mean(rs), 2), "sd", round(st.pstdev(rs), 2))
for k in range(4):
    for L in "UL":
        rs = [o["ratio"] for o in out if o["lid"] == L and o["gt"] == k]
        if rs:
            print("gt", k, L, len(rs), round(st.mean(rs), 2))
print("eyes", {e: sum(1 for o in out if o["eye"] == e) for e in ("OD", "OS")})
print("ug", sum(o["ug"] for o in out), "test", sum(o["test"] for o in out))
