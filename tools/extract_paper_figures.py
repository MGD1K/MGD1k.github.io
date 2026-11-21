"""Extract the paper figures the site re-uses (Fig. 6, 12, 13) into tools/.cache/crops.

Usage:  python tools/extract_paper_figures.py --pdf ../2205.15543v1.pdf
"""
import argparse
from pathlib import Path
import pymupdf
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--pdf", default=str(ROOT.parent / "2205.15543v1.pdf"))
ap.add_argument("--out", default=str(ROOT / "tools" / ".cache" / "crops"))
a = ap.parse_args()
out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
doc = pymupdf.open(a.pdf)

def page_image(page_no, idx):
    xref = doc[page_no - 1].get_images(full=True)[idx][0]
    pm = pymupdf.Pixmap(doc, xref)
    if pm.n - pm.alpha > 3: pm = pymupdf.Pixmap(pymupdf.csRGB, pm)
    if pm.alpha: pm = pymupdf.Pixmap(pm, 0)
    return Image.frombytes("RGB", (pm.width, pm.height), pm.samples)

f6, f12, f13 = page_image(6, 2), page_image(8, 2), page_image(9, 0)   # arXiv v1 layout
rows6 = [(165, 805), (818, 1458), (1472, 2113), (2126, 2766), (2780, 3421)]
for (y0, y1), n in zip(rows6, ["orig", "inv_mg", "dl_mg", "inv_lid", "dl_lid"]):
    for side, (x0, x1) in (("U", (210, 1491)), ("L", (1505, 2785))):
        f6.crop((x0, y0, x1, y1)).save(out / f"f6_{side}_{n}.png")
for (y0, y1), n in zip([(165, 805), (818, 1458), (1472, 2113)], ["orig", "contour", "indiv"]):
    for side, (x0, x1) in (("A", (142, 1423)), ("N", (1437, 2717))):
        f13.crop((x0, y0, x1, y1)).save(out / f"f13_{side}_{n}.png")
for n, box in {"1A": (8, 0, 655, 268), "1B": (662, 0, 1308, 268), "2A": (8, 277, 655, 546), "2B": (662, 277, 1308, 546)}.items():
    f12.crop(box).save(out / f"f12_{n}.png")
print("crops written to", out)
