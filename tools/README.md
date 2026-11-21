# Site asset pipeline

Everything under `assets/thumbs`, `assets/img` and `assets/data` is generated from the dataset
repo (`../MGD1k`) and the paper PDF. Re-run after changing any image or mask.

```bash
pip install pillow numpy openpyxl pymupdf opencv-python
python tools/build_manifest.py          # assets/data/manifest.json + 2,000 thumbnails (~4 min)
python tools/extract_paper_figures.py   # crops Fig. 6/12/13 from the PDF into tools/.cache
python tools/make_assets.py             # hero wall, anatomy layers, grade scale, figure assets
python tools/make_trace.py              # Human labels figure: trace-ir.webp + assets/data/trace.json (vector masks)
python tools/make_story.py              # lab/story.html: assets/img/story-<i>.webp (+ unused story-<i>m.webp overlays) + lab/story-data.json
python tools/make_story_art.py          # lab/story.html: every raster the page uses (~4 min, 2-3 GB)
python tools/make_story_poster.py       # home page: assets/img/story-poster.webp, the story's opening frame (needs the site served on :8765 and Playwright)
```

`make_story_art.py` writes the story page's artwork under neutral names: `lab/story-face.webp`,
`story-face-eyes.webp`, `story-face-eyeR.webp` (head in three levels of detail), `story-iris.webp`, `story-conj.webp`
(the everted lid in visible light) and `story-glands.webp` (the glands' infrared glow). It holds no drawing code of
its own: it imports and calls `make_story_face.render_lod`, `make_story_b.iris_layer` / `conj_layer`,
`make_story_conj.deglint` and `make_story_c.make_conj`, and encodes with the same settings, so the output is
byte-identical. `--out DIR --check` renders elsewhere and compares with `lab/` (`--check` refuses to run without `--out`); `--only iris,conj,glands` skips the slow
head. Run directly, `make_story_a/b/c.py` still write the `story-a|b|c-*` files of the design variants, which the page
does not use; `make_story_face.py` writes the same three head files as `make_story_art.py`, and `make_story_conj.py`
rebuilds `story-conj.webp` from `story-b-conj.webp`.

The two vectorising scripts threshold the released masks at 128, trace them with OpenCV and simplify the outlines;
their crops drop the device's date stamp and logo.

Defaults assume this layout (override with `--dataset`, `--site`, `--pdf`):

```
Meibomian_Gland/
├─ MGD1k/                 dataset repo
├─ MGD1k.github.io/       this site
└─ 2205.15543v1.pdf       paper
```

`manifest.json` fields: `i` index · `f`/`m`/`l` image, gland-mask and eyelid-mask file names ·
`eye` OD/OS · `lid` U/L · `r` six grades [E1R1, E1R2, E1R3, E2R1, E2R2, E2R3], `null` = ungradable ·
`gt` consensus · `mean` · `ug` any ungradable · `test` in the 200-image list ·
`g`/`e` gland/eyelid pixel counts · `ratio` gland∩eyelid ÷ eyelid × 100.
