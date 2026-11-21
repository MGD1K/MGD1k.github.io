"""Poster for the home page's animated explainer: the opening frame of lab/story.html, exactly as the preview shows it.

The home page (index.html, "Glands 101") shows this still until the live preview has loaded, and on touch screens,
with reduced motion or Save-Data, in place of it. Re-run it whenever the story's opening frame changes. It is sharp up
to the film's largest size (1280 CSS px) on a 1.5x screen and close to it on a 2x one.

Needs the site served locally and Playwright with Chrome:

    python -m http.server 8765            # in the site root, in another terminal
    python tools/make_story_poster.py     # [--url http://127.0.0.1:8765]

Writes assets/img/story-poster.webp (2400 x 1440).
"""
import argparse
import io
import pathlib

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
DST = ROOT / "assets" / "img" / "story-poster.webp"

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--url", default="http://127.0.0.1:8765", help="where the site is served")
args = ap.parse_args()

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome")
    page = browser.new_page(viewport={"width": 1000, "height": 600}, device_scale_factor=2.4)
    page.goto(args.url.rstrip("/") + "/lab/story.html?embed", wait_until="networkidle")
    page.wait_for_function("window.__story && window.__story.ready", timeout=20000)
    page.wait_for_timeout(700)   # the drawing's fade-in after the warm-up
    png = page.screenshot()
    browser.close()

im = Image.open(io.BytesIO(png)).convert("RGB")
im.save(DST, "WEBP", quality=82, method=6)
print(f"{DST.relative_to(ROOT)}: {im.size[0]} x {im.size[1]}, {DST.stat().st_size / 1024:.0f} KB")
