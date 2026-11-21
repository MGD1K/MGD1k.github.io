"""Derive lab/story-conj.webp (the visible-light everted tarsal conjunctiva used by lab/story.js).

Source: lab/story-b-conj.webp (tools/make_story_b.py: pink tarsus, septal vessels, yellowish gland lobules,
registered to the glands of story-778 in world units). That texture also carries ~40 small white wet glints,
which read as glitter. deglint() removes them (bright, small, local maxima are replaced by the local median)
and this script writes a clean copy under a non-variant name. The source file is only read.

tools/make_story_art.py calls deglint() on a freshly rendered texture, so it does not need story-b-conj.webp.

usage: python tools/make_story_conj.py
"""
import os
import numpy as np
from PIL import Image, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "lab", "story-b-conj.webp")
DST = os.path.join(ROOT, "lab", "story-conj.webp")
QUALITY = 88


def deglint(im):
    """Return (clean RGB image, number of glint pixels removed)."""
    im = im.convert("RGB")
    a = np.asarray(im).astype(np.float32)
    lum = a @ np.array([0.299, 0.587, 0.114], np.float32)
    med_im = im.filter(ImageFilter.MedianFilter(31))
    med = np.asarray(med_im).astype(np.float32)
    med_l = med @ np.array([0.299, 0.587, 0.114], np.float32)
    # glints: clearly brighter than their surroundings and whitish (low saturation)
    sat = a.max(axis=2) - a.min(axis=2)
    hit = ((lum - med_l) > 7) & (sat < 120)
    mask = Image.fromarray((hit * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(2.2))
    m = (np.asarray(mask).astype(np.float32) / 255.0)[..., None]
    m = np.clip(m * 1.6, 0, 1)
    # fill with a softened median so the patch keeps the lobule's tone
    soft = np.asarray(med_im.filter(ImageFilter.GaussianBlur(2))).astype(np.float32)
    out = a * (1 - m) + soft * m
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)), int(hit.sum())


def main():
    out, n = deglint(Image.open(SRC))
    out.save(DST, "WEBP", quality=QUALITY, method=6)
    print("wrote", DST, os.path.getsize(DST), "bytes;", n, "glint pixels removed")


if __name__ == "__main__":
    main()
