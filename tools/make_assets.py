"""Generate hero wall, anatomy layers, grade-scale examples and paper-figure derived assets."""
import json, os, random
import numpy as np
from PIL import Image, ImageFilter, ImageDraw, ImageFont
import overlay_style as style

import argparse
from pathlib import Path
_ROOT = Path(__file__).resolve().parents[1]
_ap = argparse.ArgumentParser(description=__doc__)
_ap.add_argument("--dataset", default=str(_ROOT.parent / "MGD1k" / "Expore MGD1k Dataset"), help="path to the 'Expore MGD1k Dataset' folder of the MGD1k repo")
_ap.add_argument("--site", default=str(_ROOT / "assets"), help="path to this site's assets folder")
_ap.add_argument("--crops", default=str(_ROOT / "tools" / ".cache" / "crops"), help="paper figure crops (from extract_paper_figures.py)")
_ap.add_argument("--meta", action="store_true", help="manifest only, skip thumbnails")
ARGS, _ = _ap.parse_known_args()
DS = ARGS.dataset
SITE = ARGS.site
CROPS = ARGS.crops
OUT = os.path.join(SITE, "img")
os.makedirs(OUT, exist_ok=True)

EMBER = np.array([255, 122, 69], np.float32)
VIOLET = np.array([167, 155, 255], np.float32)
CYAN = np.array([61, 214, 245], np.float32)

m = json.load(open(os.path.join(SITE, "data", "manifest.json")))


def load(o, size=None):
    ir = Image.open(os.path.join(DS, "Original Images", o["f"])).convert("L")
    g = Image.open(os.path.join(DS, "Meibomian Gland Labels", o["m"])).convert("L")
    e = Image.open(os.path.join(DS, "Eyelid Lebels", o["l"])).convert("L")
    if size:
        ir, g, e = (x.resize(size, Image.LANCZOS) for x in (ir, g, e))
    return ir, g, e


def rim(e_img, w=3):
    dil = e_img.filter(ImageFilter.MaxFilter(w * 2 + 1))
    ero = e_img.filter(ImageFilter.MinFilter(w * 2 + 1))
    return np.clip(np.array(dil, np.float32) - np.array(ero, np.float32), 0, 255) / 255.0


def composite(ir, g, e, base_gain=0.62, glow=True, rim_w=2):
    base = np.stack([np.array(ir, np.float32)] * 3, -1) * base_gain
    ga = np.array(g, np.float32)[..., None] / 255.0
    ea = rim(e, rim_w)[..., None]
    if glow:
        bloom = np.array(g.filter(ImageFilter.GaussianBlur(4)), np.float32)[..., None] / 255.0
        base = base + EMBER * 0.14 * bloom
    base = base * (1 - 0.75 * ea) + VIOLET * 0.75 * ea
    base = base * (1 - 0.8 * ga) + EMBER * 0.8 * ga
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))


def save(im, name, q=72, **kw):
    p = os.path.join(OUT, name)
    im.save(p, "WEBP", quality=q, method=6, **kw)
    print(name, im.size, os.path.getsize(p) // 1024, "KB")


# ---------------------------------------------------------------- 1. hero wall
random.seed(7)
pool = [o for o in m if o["ratio"] and o["ratio"] > 24]
random.shuffle(pool)
COLS, ROWS, TW, TH, GAP = 16, 12, 160, 80, 3
tiles = pool[: COLS * ROWS]
W = COLS * TW + (COLS - 1) * GAP
H = ROWS * TH + (ROWS - 1) * GAP
plain = Image.new("RGB", (W, H), (7, 8, 10))
glow = Image.new("RGB", (W, H), (7, 8, 10))
for k, o in enumerate(tiles):
    ir, g, e = load(o, (TW, TH))
    x = (k % COLS) * (TW + GAP)
    y = (k // COLS) * (TH + GAP)
    p = np.stack([np.array(ir, np.float32)] * 3, -1) * 0.9
    plain.paste(Image.fromarray(p.astype(np.uint8)), (x, y))
    glow.paste(composite(ir, g, e, base_gain=1.0, glow=True, rim_w=1), (x, y))
save(plain, "wall.webp", q=52)
save(glow, "wall-glow.webp", q=55)

# ---------------------------------------------------------------- 2. anatomy layers (#346)
o = m[346]
ir, g, e = load(o, (1024, 512))
save(ir.convert("RGB"), "anat-ir.webp", q=80)
ea = np.array(e, np.float32) / 255.0
rr = rim(e, 3)
lid = np.zeros((512, 1024, 4), np.float32)
lid[..., :3] = VIOLET
lid[..., 3] = np.clip(ea * 0.30 + rr * 0.95, 0, 1) * 255
save(Image.fromarray(lid.astype(np.uint8), "RGBA"), "anat-lid.webp", q=85)
ga = np.array(g, np.float32) / 255.0
mg = np.zeros((512, 1024, 4), np.float32)
mg[..., :3] = EMBER
mg[..., 3] = ga * 255
save(Image.fromarray(mg.astype(np.uint8), "RGBA"), "anat-mg.webp", q=85)

# ---------------------------------------------------------------- 3. grade scale examples (lower lids)
os.makedirs(os.path.join(OUT, "scale"), exist_ok=True)
for gid in (778, 150, 213, 567):
    o = m[gid]
    ir, g, e = load(o, (640, 320))
    ir.convert("RGB").save(os.path.join(OUT, "scale", f"{gid}.webp"), "WEBP", quality=74, method=6)
    style.overlay(ir, g, e).save(os.path.join(OUT, "scale", f"{gid}m.webp"), "WEBP", quality=74, method=6)
print("scale ok")

# ---------------------------------------------------------------- 4. human vs AI (paper Fig. 6)
for side in ("U", "L"):
    orig = Image.open(os.path.join(CROPS, f"f6_{side}_orig.png")).convert("RGB")
    inv = np.array(Image.open(os.path.join(CROPS, f"f6_{side}_inv_mg.png")).convert("RGB"), np.float32)
    dl = np.array(Image.open(os.path.join(CROPS, f"f6_{side}_dl_mg.png")).convert("RGB"), np.float32)
    hm = ((inv[..., 0] - inv[..., 2]) > 70).astype(np.uint8) * 255
    am = ((dl[..., 2] - dl[..., 0]) > 70).astype(np.uint8) * 255
    hm = Image.fromarray(hm).filter(ImageFilter.MedianFilter(3))
    am = Image.fromarray(am).filter(ImageFilter.MedianFilter(3))
    # blank the label boxes region (bottom-right), which carry no mask
    size = (1024, 512)
    orig = orig.resize(size, Image.LANCZOS)
    hm = hm.resize(size, Image.LANCZOS)
    am = am.resize(size, Image.LANCZOS)
    save(orig, f"cmp-{side}-ir.webp", q=78)
    for name, msk, col in (("human", hm, EMBER), ("ai", am, CYAN)):
        a = np.zeros((512, 1024, 4), np.float32)
        a[..., :3] = col
        a[..., 3] = np.array(msk, np.float32)
        save(Image.fromarray(a.astype(np.uint8), "RGBA"), f"cmp-{side}-{name}.webp", q=88)
    h = np.array(hm) > 127
    a_ = np.array(am) > 127
    print(side, "IoU(human, AI) =", round((h & a_).sum() / max((h | a_).sum(), 1) * 100, 1), "%")

# ---------------------------------------------------------------- 5. contour vs individual (paper Fig. 13)
def recolour_fig13(im):
    """Paper uses a yellow lid contour and red-orange glands; map them to the site's violet / ember."""
    a = np.array(im, np.float32)
    r, g_, b = a[..., 0], a[..., 1], a[..., 2]
    yellow = (r > 150) & (g_ > 130) & (b < 120) & ((r - b) > 70) & ((g_ - b) > 60)
    yl = Image.fromarray((yellow * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))
    ym = (np.array(yl, np.float32) / 255.0)[..., None]
    a = a * (1 - ym) + style.VIOLET * ym
    red = (r > 150) & ((r - g_) > 60) & ((r - b) > 80) & ~yellow
    rm = red[..., None].astype(np.float32)
    lum = (0.3 * r + 0.59 * g_ + 0.11 * b)[..., None] / 255.0
    a = a * (1 - rm) + (style.EMBER * (0.55 + 0.6 * lum)).clip(0, 255) * rm
    return Image.fromarray(a.clip(0, 255).astype(np.uint8))

for side in ("A", "N"):
    for n in ("orig", "contour", "indiv"):
        im = Image.open(os.path.join(CROPS, f"f13_{side}_{n}.png")).convert("RGB")
        im = im.crop((0, 0, im.width, 512)).resize((960, 384), Image.LANCZOS)
        if n != "orig":
            im = recolour_fig13(im)
        save(im, f"f13-{side}-{n}.webp", q=80)

# ---------------------------------------------------------------- 6. reflection removal (paper Fig. 12)
for n in ("1A", "1B", "2A", "2B"):
    im = Image.open(os.path.join(CROPS, f"f12_{n}.png")).convert("RGB")
    im = im.crop((0, 0, im.width, 204))
    save(im, f"glare-{n}.webp", q=86)

# ---------------------------------------------------------------- 7. social preview (1200x630)
def make_og(glow_img):
    h = glow_img.height; w = int(h * 1200 / 630)
    og = glow_img.crop((glow_img.width - w, 0, glow_img.width, h)).resize((1200, 630), Image.LANCZOS)
    arr = np.array(og, np.float32)
    grad = np.clip(np.linspace(1.05, 0.15, 1200), 0, 0.94)[None, :, None]
    arr = arr * (1 - grad) + np.array([8, 9, 11], np.float32) * grad
    og = Image.fromarray(arr.astype(np.uint8))
    d = ImageDraw.Draw(og)
    try:
        serif_i = ImageFont.truetype("C:/Windows/Fonts/georgiai.ttf", 60)
        sans = ImageFont.truetype("C:/Windows/Fonts/SegUIVar.ttf", 25)
        bold = ImageFont.truetype("C:/Windows/Fonts/SegUIVar.ttf", 104)
        try:
            bold.set_variation_by_axes([650])
        except Exception:
            pass
    except OSError:
        serif_i = sans = bold = ImageFont.load_default()
    d.text((70, 120), "MGD-1K", font=bold, fill=(237, 235, 232))
    d.text((74, 268), "Every meibomian gland,", font=serif_i, fill=(237, 235, 232))
    d.text((74, 338), "traced by hand.", font=serif_i, fill=(255, 122, 69))
    d.text((76, 460), "1,000 infrared meibography images", font=sans, fill=(180, 184, 191))
    d.text((76, 496), "Human gland + eyelid masks  ·  six expert meiboscores each", font=sans, fill=(180, 184, 191))
    d.text((76, 556), "mgd1k.github.io", font=sans, fill=(143, 148, 156))
    og.save(os.path.join(OUT, "og.jpg"), quality=86)
    print("og ok")
make_og(glow)


# ---------------------------------------------------------------- 8. "where glands live": average of all human masks per lid
for L in ("U", "L"):
    acc_g = np.zeros((200, 400), np.float32); acc_e = np.zeros((200, 400), np.float32); n = 0
    for o in m:
        if o["lid"] != L:
            continue
        acc_g += np.array(Image.open(os.path.join(DS, "Meibomian Gland Labels", o["m"])).convert("L").resize((400, 200), Image.BILINEAR), np.float32) / 255.0
        acc_e += np.array(Image.open(os.path.join(DS, "Eyelid Lebels", o["l"])).convert("L").resize((400, 200), Image.BILINEAR), np.float32) / 255.0
        n += 1
    pg, pe = acc_g / n, acc_e / n
    t = (pg / pg.max())[..., None]
    # ember ramp: black -> deep ember -> ember -> pale ember
    stops = np.array([[8, 9, 11], [122, 53, 33], [255, 122, 69], [255, 220, 202]], np.float32)
    x = t * 3; i0 = np.clip(np.floor(x).astype(int), 0, 2); f = x - i0
    rgb = stops[i0[..., 0]] * (1 - f) + stops[i0[..., 0] + 1] * f
    # violet iso-line where half of the eyelid masks agree
    band = (np.abs(pe - 0.5) < 0.018)[..., None].astype(np.float32)
    rgb = rgb * (1 - 0.9 * band) + style.VIOLET * 0.9 * band
    save(Image.fromarray(rgb.clip(0, 255).astype(np.uint8)).resize((800, 400), Image.BICUBIC), f"heat-{L}.webp", q=82)
    print(L, n, "peak gland probability", round(float(pg.max()), 3))

# ---------------------------------------------------------------- 9. component thumbnails for the download table (#346)
o = m[346]
ir, g, e = load(o, (240, 120))
save(ir.convert("RGB"), "comp-ir.webp", q=78)
save(style.overlay(ir, g, Image.new("L", ir.size, 0)), "comp-mg.webp", q=78)
save(style.overlay(ir, Image.new("L", ir.size, 0), e, lid_fill=0.22), "comp-lid.webp", q=78)
