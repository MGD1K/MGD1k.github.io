# MGD-1K website redesign

Branch `redesign` replaces the Nicepage template with a hand-built static site (no build step,
no framework). Preview locally:

```bash
cd MGD1k.github.io
python -m http.server 8000      # then open http://localhost:8000
```

Opening `index.html` straight from disk will not load the explorer, because browsers block
`fetch()` of the manifest on `file://`.

## What changed, and why

| Old site | New site |
|---|---|
| Template sections, one static figure each | One narrative built around the data and its human labels, with interactive figures drawn from the released files |
| Five identical "Download" buttons, two of which only opened GitHub folders | **Explore** (browse in the page) and **Download** (always a file, with format, size and SHA-256 on every button) kept separate; a large "Download the full dataset · ZIP · 153 MB" button in the hero, the nav and the download section |
| No way to look at the images without cloning | An explorer for all 1,000 images: filters, human-label overlays, every grade, shareable URLs, a zoomable viewer |
| Paper figures pasted as JPGs | Charts rebuilt from the data (grade stripes, MG ratio by grade, average gland maps, distributions); paper figures reused only where the data is not released (Fig. 6, 12, 13), recoloured to the site palette |
| 1.2 MB of template CSS/JS (Nicepage + jQuery) | About 110 KB of hand-written CSS + JS (uncompressed); thumbnails lazy-load in pages |

## Page structure

1. **Hero**: a wall of real dataset tiles; a lens reveals the hand-drawn gland masks. Big full-dataset download button.
2. **Glands 101** (`#primer`; the menu item and the hero link land on the film, `#film`): a short heading, "What is a
   meibomian gland?", over the animated explainer (`lab/story.html`) shown in place; the film and its chapters carry the
   explanation, so the section has no lede. On a computer it plays only while the pointer (or keyboard focus) is on it and eases
   to a stop when it leaves; the six chapters under it fill as it plays and the caption follows. A click opens the full
   animation at the scene the preview had reached and plays on. On touch screens, with reduced motion or Save-Data it is a
   poster (`assets/img/story-poster.webp`) that opens the full animation. The chapter texts repeat the story's captions.
3. **01 The dataset**: exploded 3-D stack of the four aligned layers (image, eyelid mask, gland mask, readings), then cohort cards (splits, age pyramid, grade distribution).
4. **02 Human labels**: one tracing redrawn gland by gland from the released masks (vector outlines, so it stays sharp; filled / outline / image only, replay), with the labelling-effort numbers beside it; why individual glands are traced (paper Fig. 13); "where glands live" (all masks averaged per lid); how the labels were produced and split (a flow with bands to scale: 1,000 → 800 traced once / 200 traced twice → revised → 752 / 189 fully graded, 48 / 11 ungradable → training / validation).
5. **03 Expert grades**: the 0–3 scale with unanimous examples and the real mean MG ratio per grade; all six readings of 941 images (with a "only disagreements" view); κ as reported; expert-vs-expert matrix; **Grade it yourself**; MG ratio by grade for all 1,000 images.
6. **04 Explore**: filterable grid (human labels on by default), viewer with zoom/pan and filled/outline labels, and a "Download these N" button that builds a ZIP of exactly the filtered images in the browser.
7. **05 Download**: full-dataset banner, per-component table with checksums, datasheet, folder layout, column dictionary, Python / PyTorch / shell snippets.
8. **06 Baselines**: the paper's models in brief, with the comparison caveats stated.
9. **07 In the news**: press coverage, with a separate `news.html` page of English summaries.
10. **08 Cite**. Project and site credit sit in the footer.

## The animated explainer

`lab/story.html` is the animated explainer, "What is a meibomian gland?". The home page previews it ("Glands 101"), and
the menu and the hero link to that preview. It is one continuous shot: a face, a zoom into one eye, the
gland openings along the lid margin, the lower lid turning out, infrared light, the human tracing, then the same view through meiboscore 0 → 3. The face and eye are
illustrations, but they are drawn around the real eyelid (from the human eyelid mask of image #778), so the infrared
photograph lands exactly on the drawing and the drawn glands become the human labels.

- **Single view.** The page never scrolls. The story is 9 scenes (face, eye and lid margin, lid turned out, infrared
  photograph, glands traced, meiboscore 0–3) joined by 8 shots. One gesture (a wheel notch or trackpad flick, a swipe,
  an arrow key or Space) plays the next shot through to the next scene, about 3–4 s, with no further scrolling; going
  back is a little faster, the dots and Home/End play the shots in between briskly, and Play walks through the whole
  story. Captions belong to scenes and cross-fade inside a shot.
- **Scene/shot model.** `P` = scene index + progress through the current shot, and `render(P)` is a pure function of `P`:
  every property (camera, blink, look-up, finger, eversion, infrared, develop, tracing) is eased over its own window of
  a shot, so each shot is one smooth film that can be shown at any moment and reversed. `window.__story` (`seek`,
  `render`, `go`, `ready`) exposes it for screenshots and tests.
- **Links and chrome.** `?scene=N` opens on scene N and `?play` plays from there (the home page uses both; the page then
  tidies its address). A pill in the top-left corner leads back to the home page (as the browser's Back when the visitor
  came from there), the last caption leads on to the explorer, and a button beside the scene dots (or F) goes full
  screen where the browser allows it, with a film-first layout.
- **Home-page preview.** `?embed` shows the film alone, takes no input of its own and talks to the home page through
  `postMessage` (`{type: "mgd-story"}`): the page sends `play` / `pause`, the film reports `ready` and its position
  (`state`: `P` and the caption showing) or `fail`. Paused, it eases to a stop wherever it is; playing, it loops. The
  page creates it once the film is half on screen and scrolling has paused, under the poster, so its start-up work and
  first drawing happen during a pause in reading rather than mid-scroll, and the first hover starts at once.
  The poster is the preview's opening frame (`tools/make_story_poster.py`).
- **Art.** The head, iris, conjunctiva and gland-glow rasters are all generated by `tools/make_story_art.py`
  (`lab/story-face*.webp`, `story-iris.webp`, `story-conj.webp`, `story-glands.webp`); it calls the drawing functions of
  the earlier variant generators (`make_story_face.py`, `make_story_b.py`, `make_story_c.py`, `make_story_conj.py`) and
  reproduces the files byte for byte. The eyes, lids, lashes and gloved fingertip are live vector geometry. Data:
  `lab/story-data.json`, made by `tools/make_story.py`. The `lab/story-a|b|c*` variants and `story-face-preview.*` are
  design explorations the page no longer uses.

## Two visual themes

- **Studio** (`index.html`, `assets/css/studio.css`) is the current design. It borrows the language of product
  pages: a full-screen hero with a spec row and paired buttons, big tight sans headlines (SF Pro on Apple devices, Inter
  elsewhere), centred two-tone section titles, alternating white / light-grey / black sections, large-radius tiles, blue
  pill actions and a nav that switches light/dark with the section beneath it. Over the hero the nav has only a soft
  shade behind it; it fills in (dark, nearly opaque) while a mouse is within 40 px of it or one of its links has
  keyboard focus, so the links stay legible over the photo wall and its lens.

## Press

`news.html` lists 39 articles and press releases about the study (July 2022 – January 2023): the GIST and
Yeouido St. Mary's releases, Yonhap, Electronic Times, Dong-A Science, Korea Economic Daily, Asia Economy, AI Times,
Ophthalmology Advisor and 25 syndicated copies, each with an English headline, a summary in our own words and a link
to the original. The home page shows a "Featured in" strip and six highlight cards.

## Design system

- **Colour carries meaning, never decoration.** Ember `#ff7a45` = human labels (gland masks,
  investigators, expert readings). Violet `#a79bff` = eyelid. Cyan `#3dd6f5` = model output.
  Meiboscore 0–3 uses a single-hue ordinal ramp (`#7a3521 → #ffdcca`), checked for monotone lightness
  and contrast. Categories without meaning (upper/lower lid, train/validation) use neutral tones.
- **One way to draw labels everywhere**: gland = ember fill with a light edge; eyelid = violet stroke with
  a faint wash; outline-only mode for precision views (`tools/overlay_style.py`).
- **Meiboscore colours** use a single-hue ramp that runs light → dark on light surfaces (`#f0996f → #682812`), checked
  for monotone lightness and contrast on white and `#f5f5f7`.
- **Type** (Studio): system SF Pro / Inter for everything, Geist Mono for file names and code.

## Files

```
index.html              the page (Studio theme)
news.html               press coverage with English summaries
assets/css/studio.css   all styles (Studio theme)
assets/js/site.js       all behaviour (explorer, viewer, charts, game, ZIP builder)
assets/data/manifest.json   per-image metadata derived from the dataset
assets/thumbs/          1,000 IR thumbnails + 1,000 label-overlay thumbnails (WebP, 320×160)
assets/img/             hero wall, anatomy layers, heatmaps, figure crops, social card
lab/                    story.html, the animated explainer
tools/                  scripts that regenerate everything above (see tools/README.md)
```

Full-resolution images and masks are not copied into this repo: the viewer and ZIP builder read
them from the dataset repo through the jsDelivr CDN (`cdn.jsdelivr.net/gh/MGD1K/MGD1k@main/…`),
falling back to `raw.githubusercontent.com`.

## Decisions for the authors

These are content or policy calls the site cannot make on its own:

1. **Licence.** Neither repository has a licence for the data, and the footer says "All Rights
   Reserved" (the repo's LICENSE file is GPL-3.0, which covers code, not data). The site says "public dataset" rather than "open". Once a licence is chosen
   (CC BY 4.0 and CC BY-NC 4.0 are common), add it to the datasheet and the JSON-LD `license` field.
2. **Privacy check.** Images keep the device's burned-in exam date/time stamp, and the numeric ID in
   file names is shared by up to four images of the same person/visit. Please confirm with the IRB
   that public release of these is covered and that the ID is not a hospital record number.
3. **Age bins.** The age pyramid reproduces the paper's Suppl. Fig. 2, which shows patients under 20
   although the stated inclusion criterion is age ≥ 20; the paper's mean ages are also internally
   inconsistent. Please check against source records.
4. **κ values.** The site shows κ as reported (0.71 / 0.54 / 0.20). Recomputed from the released grades
   (unweighted Cohen's κ, 941 images) they come out about 0.70 / 0.47 / 0.30, so the method used in the paper
   should be stated, or the site updated.
5. **Split.** The 800/200 split is by image, not by patient: most validation IDs also appear in training.
   The site says so; for new benchmarks, split by the numeric ID.
6. **Where the downloads live.** The full-dataset button is GitHub's ZIP of the dataset repo (only
   `Expore MGD1k Dataset/`; the old LFS category ZIPs were removed because the repo ZIP carried them as 1 KB
   pointers). Single components are built in the browser from the same files. Hosting a ZIP as a **GitHub Release
   asset** or on **Zenodo** (adds a citable DOI) would give a fixed, checksummed archive.
7. **Paper title.** The arXiv preprint and the journal article have different titles; the site cites
   the journal version and links both.
8. **Data hygiene for a future v1.1.** Folder names `Expore` / `Lebels`, one `.jpg` among `.JPG` files and
   the header-less CSV are kept as released; the site documents them as they are.
