"""Every raster the story page (lab/story.html) uses, under neutral names, from one command.

Writes into lab/ (or --out DIR):
  story-face.webp       head and shoulders, LOD 0 (face units, opaque)          make_story_face.render_lod("face")
  story-face-eyes.webp  both eyes' surroundings, LOD 1 (alpha-feathered)       make_story_face.render_lod("eyes")
  story-face-eyeR.webp  the zoomed eye's surroundings, LOD 2 (alpha-feathered) make_story_face.render_lod("eyeR")
  story-iris.webp       iris and pupil with alpha                              make_story_b.iris_layer(640)
  story-conj.webp       everted tarsal conjunctiva in visible light, glint-free make_story_b.conj_layer + make_story_conj.deglint
  story-glands.webp     the glands as a soft white glow (alpha), for the IR ramp make_story_c.make_conj (its glow layer)

The drawing code lives in the variant generators; this script only calls their functions and encodes the results
with the same settings, so its output is pixel-identical to the files the page was tuned with (check with --check).
The page's other input, lab/story-data.json (eyelid profile, gland outlines and the paths of the four infrared
photographs), comes from tools/make_story.py, which needs the dataset repo; every generator here reads it.

usage: python tools/make_story_art.py [--only face,eyes,eyeR,iris,conj,glands] [--out DIR] [--check]
  --out DIR  write there instead of lab/ (to compare before replacing anything)
  --check    after writing, compare each file's decoded pixels with the one in lab/ and print the largest difference
             (needs --out: it never writes into lab/)
The head layers take about 3-4 minutes and 2-3 GB of memory; the others take seconds.
"""
import argparse, io, json, sys, time
from pathlib import Path

import numpy as np
from PIL import Image

TOOLS = Path(__file__).resolve().parent
LAB = TOOLS.parent / "lab"
sys.path.insert(0, str(TOOLS))

NAMES = {
    "face": "story-face.webp", "eyes": "story-face-eyes.webp", "eyeR": "story-face-eyeR.webp",
    "iris": "story-iris.webp", "conj": "story-conj.webp", "glands": "story-glands.webp",
}


def variant_b():
    """make_story_b parses its own command line at import time; give it an empty one."""
    argv = sys.argv
    sys.argv = [argv[0]]
    try:
        import make_story_b
    finally:
        sys.argv = argv
    return make_story_b


def webp_bytes(im, **kw):
    buf = io.BytesIO()
    im.save(buf, "WEBP", method=6, **kw)
    return buf.getvalue()


def rgba8(rgb, alpha=None):
    """make_story_b.save()'s 8-bit conversion."""
    rgb8 = (np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)
    if alpha is None:
        return Image.fromarray(rgb8, "RGB")
    a8 = (np.clip(alpha, 0, 1) * 255 + 0.5).astype(np.uint8)
    return Image.fromarray(np.dstack([rgb8, a8]), "RGBA")


def make_head(names, out):
    import make_story_face as M
    gm = M.GlobalMaps()
    for name in names:
        rgb, alpha = M.render_lod(name, gm)
        img = M.to8(rgb)
        if alpha is not None:
            img = np.dstack([img, (alpha * 255 + 0.5).astype(np.uint8)])
        Image.fromarray(img).save(out / NAMES[name], quality=M.QUALITY[name], method=6)
        print(f"  {NAMES[name]}  {img.shape[1]}x{img.shape[0]}")


def make_iris(out):
    B = variant_b()
    rgb, a = B.iris_layer(640)
    rgba8(rgb, a).save(out / NAMES["iris"], quality=84, method=6, alpha_quality=80)
    print(f"  {NAMES['iris']}")


def make_conj(out):
    from make_story_conj import deglint, QUALITY
    B = variant_b()
    g = B.Grid(108, 112, 900, 282, 2.2)
    # encoded and decoded once at variant B's settings first, exactly as the texture was tuned
    raw = Image.open(io.BytesIO(webp_bytes(rgba8(B.conj_layer(g)), quality=80, alpha_quality=80)))
    clean, n = deglint(raw)
    clean.save(out / NAMES["conj"], "WEBP", quality=QUALITY, method=6)
    print(f"  {NAMES['conj']}  ({n} glint pixels removed)")


def make_glands(out):
    import make_story_c as C
    data = json.load(open(LAB / "story-data.json", encoding="utf-8"))
    _, glow, _ = C.make_conj(data)
    Image.fromarray(glow).save(out / NAMES["glands"], quality=88, method=6)
    print(f"  {NAMES['glands']}")


def check(names, out):
    worst = 0
    for name in names:
        a = np.asarray(Image.open(out / NAMES[name]).convert("RGBA")).astype(np.int16)
        b = np.asarray(Image.open(LAB / NAMES[name]).convert("RGBA")).astype(np.int16)
        if a.shape != b.shape:
            print(f"  {NAMES[name]}: size {a.shape} vs lab/ {b.shape}")
            worst = 255
            continue
        d = int(np.abs(a - b).max())
        same = (out / NAMES[name]).read_bytes() == (LAB / NAMES[name]).read_bytes()
        print(f"  {NAMES[name]}: max pixel difference {d}{' (byte-identical)' if same else ''}")
        worst = max(worst, d)
    return worst


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", default=",".join(NAMES), help="comma separated: " + ",".join(NAMES))
    ap.add_argument("--out", default="", help="output directory (default lab/)")
    ap.add_argument("--check", action="store_true", help="compare the output with lab/ (use with --out)")
    a = ap.parse_args()
    if a.check and (not a.out or Path(a.out).resolve() == LAB.resolve()):
        ap.error("--check compares a fresh render with lab/: give it --out DIR (otherwise lab/ would be overwritten)")
    names = [n for n in a.only.split(",") if n]
    bad = [n for n in names if n not in NAMES]
    if bad:
        ap.error("unknown asset(s): " + ", ".join(bad))
    out = Path(a.out) if a.out else LAB
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    head = [n for n in names if n in ("face", "eyes", "eyeR")]
    if head:
        make_head(head, out)
    if "iris" in names:
        make_iris(out)
    if "conj" in names:
        make_conj(out)
    if "glands" in names:
        make_glands(out)
    print(f"done in {time.time() - t0:.0f} s")
    if a.check and out.resolve() != LAB.resolve():
        sys.exit(1 if check(names, out) else 0)


if __name__ == "__main__":
    main()
