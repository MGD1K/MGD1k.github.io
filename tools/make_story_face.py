"""Head rasters for the story page: drop-in replacements for variant C's three head images.

Writes into lab/ (registered in face units; lab/story.js ART.*.box must match the LOD table below):
  story-face.webp       head and shoulders, 2.6 px per face unit, opaque        (replaces story-c-face.webp)
  story-face-eyes.webp  both eyes' surroundings, 6 px per unit, alpha-feathered (replaces story-c-eyes.webp)
  story-face-eyeR.webp  the right-hand eye's surroundings, 18 px/unit, feathered (sharp at the eye on 2x screens)

Face units: x to the right, y down, origin on the face's centre line at eye level. The right-hand eye is
centred at (55, 0) and is 56 units wide (about 30 mm, so 1 unit is about 0.54 mm). The page draws live
vector eyes on top of these rasters, so the eye openings here are painted as closed upper-lid skin.

Proportions: the skull top is at y = -208 and the chin at y = +188, so the eye line sits at half the head
height; the eye width equals the inter-canthal distance (fixed by the vector eyes), the mouth corners sit
under the medial irises (x = +-45), the neck is about two thirds of the face width and the trapezius line
flares out just below the jaw angle.

How it is built (all procedural, numpy + OpenCV + scipy):
  * Head form: the head outline is inflated with a screened Poisson solve (z ~ phi^gamma, with the lower
    face pushed forward), which gives a skull, cheeks, jaw and a rounded chin with smooth normals
    everywhere (no seam along the medial axis, unlike a per-row width profile), then soft anatomical
    features are added on top (orbits, closed lids, a low crease with a fold that fades toward the canthi,
    lower-lid roll, tear trough, nose with a rounded dorsum, alae and nostrils, diagonal cheekbones, a
    shallow nasolabial transition, philtrum, lips, mentolabial sulcus, chin). Curves use exact
    point-to-segment distances with C1 tapers at their ends (no rasterisation ripples, no end creases).
  * Light: a soft key from the upper left, a cool fill from the right, a warm rim from behind on the
    right, sky and ambient occlusion. Cast shadows come from a height-field ray march on one global map
    (so every level of detail agrees) and are softened like an area light. Subsurface scattering is
    approximated by blurring the key irradiance more in red than in green and blue, plus a warm
    terminator term. Skin specular is weak, broad and broken up by an oiliness map. ACES tone curve.
  * Hair: about 10,000 strands interpolated between face-framing and silhouette guide curves, grouped in
    clumps with shared waves, converging tips and layered lengths, lit per strand with a Kajiya-Kay model
    on one continuous shell (so the two sides of the parting are lit by the same light), roots crossing
    an off-centre parting, a darker back layer, flyaways and baby hairs.
  * Brows: individual tapered hairs on a natural brow shape (herringbone growth), drawn super-sampled so
    their density is the same at every level of detail.

usage: python tools/make_story_face.py [--preview DIR] [--only face,eyes,eyeR] [--scale 0.5]   (scale 1 writes lab/)
"""
import argparse, math, time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
import scipy.sparse as sp
import scipy.sparse.linalg as spla
from scipy.ndimage import map_coordinates

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "lab"
EYE = (55.0, 0.0)
EW = 56.0

# LOD placements in face units: x0, y0, x1, y1, pixels per unit (lab/story.js ART.*.box must match)
LOD = {
    "face": (-560, -560, 560, 620, 2.6),
    "eyes": (-150, -112, 150, 206, 6.0),
    "eyeR": (-2, -58, 112, 54, 18.0),     # tighter than variant C's box, at 1.5x its density: sharp on 2x screens at the eye
}
FEATHER = {"face": 0, "eyes": 9, "eyeR": 7}
OUTNAME = {"face": "story-face.webp", "eyes": "story-face-eyes.webp", "eyeR": "story-face-eyeR.webp"}
QUALITY = {"face": 86, "eyes": 84, "eyeR": 86}
PAD = 34.0


# ------------------------------------------------------------------ small helpers
def lin(c):
    c = np.asarray(c, np.float32) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).astype(np.float32)


def to8(x):
    x = np.clip(x, 0, 1)
    s = np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(x, 1 / 2.4) - 0.055)
    return np.clip(s * 255 + 0.5, 0, 255).astype(np.uint8)


def srgb_f(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(x, 1 / 2.4) - 0.055)


def sst(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def G(X, Y, cx, cy, sx, sy, rot=0.0):
    dx, dy = X - cx, Y - cy
    if rot:
        c, s = math.cos(rot), math.sin(rot)
        dx, dy = c * dx + s * dy, -s * dx + c * dy
    return np.exp(-0.5 * ((dx / sx) ** 2 + (dy / sy) ** 2)).astype(np.float32)


def spline(pts, n=20):
    """Catmull-Rom through pts -> dense polyline."""
    P = np.asarray(pts, np.float64)
    P = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1:i + 3]
        for t in np.linspace(0, 1, n, endpoint=False):
            t2, t3 = t * t, t * t * t
            out.append(0.5 * (2 * p1 + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(P[-2])
    return np.array(out)


def mirror(pts):
    return [(-x, y) for x, y in pts]


def resample(P, n):
    P = np.asarray(P, np.float64)
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
    t = np.linspace(0, d[-1], n)
    return np.c_[np.interp(t, d, P[:, 0]), np.interp(t, d, P[:, 1])]


F32 = lambda v: np.asarray(v, np.float32)
RNG = np.random.default_rng(20261121)
LATTICE = RNG.random((512, 512)).astype(np.float32)


def vnoise(X, Y, scale, seed=0):
    x = X / scale + seed * 37.17
    y = Y / scale + seed * 91.31
    xi, yi = np.floor(x), np.floor(y)
    xf, yf = (x - xi).astype(np.float32), (y - yi).astype(np.float32)
    xi, yi = xi.astype(np.int64) % 512, yi.astype(np.int64) % 512
    x1, y1 = (xi + 1) % 512, (yi + 1) % 512
    u = xf * xf * xf * (xf * (xf * 6 - 15) + 10)       # quintic fade: no lattice creases in the shading
    v = yf * yf * yf * (yf * (yf * 6 - 15) + 10)
    a, b, c, d = LATTICE[yi, xi], LATTICE[yi, x1], LATTICE[y1, xi], LATTICE[y1, x1]
    return (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v


def fbm(g, scale, octaves, seed=0, gain=0.5):
    """Band-limited fBm in face units: octaves finer than ~2 px fade out, so every LOD agrees."""
    tot = np.zeros_like(g.X)
    amp, s, norm = 1.0, scale, 0.0
    for o in range(octaves):
        w = float(np.clip((s * g.ppu - 1.2) / 1.6, 0, 1))
        if w > 0:
            tot += amp * w * (vnoise(g.X, g.Y, s, seed + o) - 0.5)
        norm += amp
        amp *= gain
        s *= 0.5
    return tot / norm


class Grid:
    def __init__(s, x0, y0, x1, y1, ppu, pad=0.0):
        s.ppu, s.pad = ppu, pad
        s.x0, s.y0 = x0 - pad, y0 - pad
        s.W = int(round((x1 - x0 + 2 * pad) * ppu))
        s.H = int(round((y1 - y0 + 2 * pad) * ppu))
        s._xy = None

    @classmethod
    def window(cls, g, fx0, fy0, fx1, fy1):
        """a pixel-aligned sub-grid of g covering at least the face-unit box (clipped to g)"""
        c0 = max(0, int(math.floor((fx0 - g.x0) * g.ppu)))
        r0 = max(0, int(math.floor((fy0 - g.y0) * g.ppu)))
        c1 = min(g.W, int(math.ceil((fx1 - g.x0) * g.ppu)))
        r1 = min(g.H, int(math.ceil((fy1 - g.y0) * g.ppu)))
        w = cls.__new__(cls)
        w.ppu, w.pad = g.ppu, 0.0
        w.x0, w.y0 = g.x0 + c0 / g.ppu, g.y0 + r0 / g.ppu
        w.W, w.H = c1 - c0, r1 - r0
        w._xy = None
        return w, (r0, r1, c0, c1)

    @property
    def X(s):
        if s._xy is None:
            xs = s.x0 + (np.arange(s.W, dtype=np.float32) + 0.5) / s.ppu
            ys = s.y0 + (np.arange(s.H, dtype=np.float32) + 0.5) / s.ppu
            s._xy = np.meshgrid(xs, ys)
        return s._xy[0]

    @property
    def Y(s):
        s.X
        return s._xy[1]

    def px(s, pts):
        return (np.asarray(pts, np.float64) - [s.x0, s.y0]) * s.ppu - 0.5

    def ipts(s, pts, ss=1):
        return np.round(((np.asarray(pts, np.float64) - [s.x0, s.y0]) * s.ppu * ss - 0.5) * 16).astype(np.int32)

    def blur(s, a, sigma_fu):
        k = sigma_fu * s.ppu
        if k < 0.3:
            return a
        return cv2.GaussianBlur(a, (0, 0), k, borderType=cv2.BORDER_REPLICATE)


def poly_mask(g, pts, soft=0.0):
    m = np.zeros((g.H, g.W), np.uint8)
    cv2.fillPoly(m, [g.ipts(pts)], 255, cv2.LINE_AA, shift=4)
    m = m.astype(np.float32) / 255
    return g.blur(m, soft) if soft else m


def sdf(g, pts):
    inside = (poly_mask(g, pts) > 0.5).astype(np.uint8)
    di = cv2.distanceTransform(inside, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    do = cv2.distanceTransform(1 - inside, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    return ((di - do) / g.ppu).astype(np.float32)


def seg_dist(g, pts, reach=30.0):
    """exact distance from every pixel to a polyline (within reach), plus the arclength parameter u (0..1) of
    the closest point and the side (-1 left of / +1 right of the direction of travel, i.e. above/below for a
    left-to-right curve in y-down coordinates)"""
    P = np.asarray(pts, np.float64)
    D = np.full((g.H, g.W), 1e4, np.float32)
    U = np.zeros((g.H, g.W), np.float32)
    Sg = np.zeros((g.H, g.W), np.float32)
    lo, hi = P.min(0) - reach, P.max(0) + reach
    w, (r0, r1, c0, c1) = Grid.window(g, lo[0], lo[1], hi[0], hi[1])
    if w.W <= 0 or w.H <= 0:
        return D, U, Sg
    X, Y = w.X, w.Y
    seg = np.diff(P, axis=0)
    sl = np.hypot(seg[:, 0], seg[:, 1])
    cum = np.r_[0, np.cumsum(sl)]
    tot = max(cum[-1], 1e-6)
    best = np.full(X.shape, np.inf, np.float32)
    bu = np.zeros(X.shape, np.float32)
    bs = np.zeros(X.shape, np.float32)
    for i in range(len(seg)):
        if sl[i] < 1e-9:
            continue
        ax, ay = P[i]
        dx, dy = seg[i]
        t = np.clip(((X - ax) * dx + (Y - ay) * dy) / (sl[i] ** 2), 0, 1)
        qx = X - ax - t * dx
        qy = Y - ay - t * dy
        d2 = qx * qx + qy * qy
        m = d2 < best
        best = np.where(m, d2, best)
        bu = np.where(m, (cum[i] + t * sl[i]) / tot, bu)
        bs = np.where(m, np.sign(dx * qy - dy * qx), bs)
    D[r0:r1, c0:c1] = np.sqrt(best)
    U[r0:r1, c0:c1] = bu
    Sg[r0:r1, c0:c1] = bs
    return D, U, Sg


def cdist(g, pts, reach=30.0):
    return seg_dist(g, pts, reach)[0]


def ends(u, t):
    """C1 fade toward both ends of a curve (u in 0..1); t is the fraction faded at each end"""
    return sst(0, t, u) * sst(1, 1 - t, u)


def groove(g, pts, depth, sigma, n=6, taper=0.0):
    d, u, _ = seg_dist(g, spline(pts, n), 5 * sigma)
    w = ends(u, 0.12 + 0.3 * taper) if taper else 1.0
    return -depth * np.exp(-0.5 * (d / sigma) ** 2) * w


def ridge_line(g, pts, height, sigma, n=16):
    return -groove(g, pts, height, sigma, n)


def sample(m, box, ppu, X, Y, interp=cv2.INTER_LINEAR, border=0.0):
    """sample a global map m (covering box at ppu) at face coordinates X, Y"""
    mx = ((X - box[0]) * ppu - 0.5).astype(np.float32)
    my = ((Y - box[1]) * ppu - 0.5).astype(np.float32)
    return cv2.remap(m.astype(np.float32), mx, my, interp, borderMode=cv2.BORDER_CONSTANT, borderValue=border)


def sample_pts(m, box, ppu, P, order=1):
    c = (P[:, 0] - box[0]) * ppu - 0.5
    r = (P[:, 1] - box[1]) * ppu - 0.5
    return map_coordinates(m, [r, c], order=order, mode="nearest")


def aces(x, k=0.55):
    """film-like shoulder only: linear below k (keeps skin midtones saturated), soft roll-off above"""
    x = np.maximum(x, 0)
    return np.where(x < k, x, k + (1 - k) * (1 - np.exp(-(x - k) / (1 - k)))).astype(np.float32)


# ------------------------------------------------------------------ the head: shapes in face units
# skin outline of the head (right half, top to chin); the eye line is at half the head height
HEAD_R = [(0, -208), (36, -205), (70, -195), (98, -178), (118, -155), (131, -127), (137, -96), (138.5, -64), (137, -36),
          (133, -12), (128.5, 8), (125.5, 26), (122, 46), (117, 66), (110, 86), (101.5, 105), (92, 121.5), (81, 136), (69, 149),
          (56, 160), (43.5, 170), (31, 178.2), (19, 183.8), (7.5, 187.5), (0, 188.4)]
_HR = spline(HEAD_R, 10)
HEAD_POLY = [tuple(q) for q in _HR] + mirror([tuple(q) for q in _HR[::-1]])[1:-1]

# neck and shoulders: half width by y
BODY = [(125, 77), (160, 75.5), (184, 76.5), (201, 81.5), (215, 96), (229, 118), (243, 148), (259, 185), (278, 225),
        (302, 262), (336, 296), (390, 322), (470, 342), (640, 356)]
BODY_S = spline(BODY, 24)


def body_hw(Y):
    return np.interp(Y, BODY_S[:, 0], BODY_S[:, 1], left=0, right=356).astype(np.float32)


def neckline_y(X):
    AX = np.abs(X)
    return np.where(AX < 116, 246 + 29 * np.clip(1 - (AX / 116) ** 2, 0, 1) ** 0.85, 246 - 0.12 * (AX - 116)).astype(np.float32)


# the upper-lid crease (fold) and lower-lid lines of the right-hand eye
CREASE = [(29, -8.5), (33, -15.5), (40, -21.5), (48, -24.8), (56, -25.6), (64, -24.4), (72, -20.6), (79, -14.8), (85, -8), (89, -2.5)]
LLID = [(30, 3.6), (42, 5.9), (55, 6.8), (68, 6.2), (81, 3.9)]
TEAR = [(27, 8), (37, 14.5), (51, 19.5), (67, 20.8), (84, 16.5), (96, 9)]
CROWS = [[(90, -2 + k * 4.2), (97, -4 + k * 6.2), (104, -6 + k * 8.0)] for k in range(-1, 3)]
LOWER_LINES = [[(33 + k, 8.5 + k * 2.6), (45, 10.8 + k * 3.0), (58, 11.8 + k * 3.2), (71, 11.0 + k * 3.0), (82 - k, 8.2 + k * 2.6)] for k in range(4)]
DORSUM_H = spline([(-50, 0.0), (-40, 0.6), (-28, 3.6), (-12, 5.4), (6, 7.6), (24, 10.0), (40, 12.6), (52, 13.4), (61, 8.0), (68, 1.5), (74, 0.0)], 16)
DORSUM_W = spline([(-50, 8.0), (-28, 6.0), (-12, 6.0), (6, 6.6), (24, 7.4), (40, 8.4), (52, 9.2), (62, 9.5), (74, 9.5)], 16)
NASOLABIAL = [(24, 62), (29.5, 75), (35.5, 88), (41.5, 101), (47.5, 113)]

# brows (right brow; the left one is mirrored with a small offset)
BROW_C = [(21, -45.5), (30, -49.5), (42, -53.5), (55, -56.6), (67, -58.0), (78, -57.4), (88, -54.6), (97, -50.2), (104, -45.6)]
BROW_TH = [(21, 11.5), (30, 10.5), (42, 9.4), (55, 8.4), (67, 7.6), (78, 6.6), (88, 5.2), (97, 3.8), (104, 2.2)]

EAR_R = [tuple(q) for q in spline([(126, -38), (131, -43.5), (138, -43), (144, -37), (147.5, -25), (148.5, -9), (148, 8), (146.5, 24), (143.5, 38),
         (140, 49), (137, 58), (133, 65), (128, 68.5), (124, 66), (122.5, 57), (123, 42), (124, 22), (124.5, 2), (124.5, -18), (125, -32), (126, -38)], 8)]

# hair guides (face units). Inner = the face-framing edge, outer = the silhouette; strands interpolate.
PART_X = -13.0
GR_IN = [(PART_X, -150), (8, -147.5), (34, -142.5), (60, -131), (82, -114), (97, -93), (107, -70), (114, -45), (118.5, -20),
         (121, 6), (122.5, 36), (124.5, 66), (130, 96), (137, 126), (144.5, 156), (149, 186), (153, 216), (156.5, 246), (159, 276)]
GR_OUT = [(PART_X, -230), (22, -228.5), (58, -219), (92, -204), (121, -181), (143, -150), (158, -112), (166.5, -70), (170, -28),
          (168, 14), (169.5, 60), (171, 106), (173, 152), (176, 198), (179.5, 244), (183.5, 290), (187.5, 336), (191, 382)]
GL_IN = [(PART_X, -150), (-36, -148), (-62, -141), (-86, -124), (-102, -103), (-112, -79), (-118, -54), (-124, -30),
         (-135, -6), (-145, 16), (-150, 44), (-152, 74), (-153, 104), (-154.5, 134), (-156.5, 164), (-159, 194), (-161.5, 224),
         (-163.5, 254), (-165, 284)]
GL_OUT = [(PART_X, -229), (-44, -225), (-78, -209), (-108, -189), (-131, -161), (-147, -126), (-156.5, -86), (-161.5, -44),
          (-164, 0), (-165.5, 46), (-166.5, 92), (-168, 138), (-170.5, 184), (-174, 230), (-178, 276), (-182, 322), (-186, 368)]
# back layer (behind the neck): inner guides
GBR_IN = [(8, -205), (52, -180), (84, -130), (98, -60), (101, 20), (98, 100), (97, 180), (101, 260), (106, 340), (110, 420)]
GBL_IN = mirror(GBR_IN)
HAIR_SIL = [tuple(p) for p in np.r_[resample(spline(GL_OUT[::-1], 10), 140), resample(spline(GR_OUT, 10), 140)]] + [(160, 430), (-160, 430)]

# key, fill, rim lights (camera space: x right, y down, z toward the viewer)
L_KEY = F32([-0.47, -0.45, 0.76]); L_KEY /= np.linalg.norm(L_KEY)
L_FILL = F32([0.62, -0.08, 0.78]); L_FILL /= np.linalg.norm(L_FILL)
L_RIM = F32([0.80, -0.30, -0.52]); L_RIM /= np.linalg.norm(L_RIM)
H_KEY = L_KEY + F32([0, 0, 1]); H_KEY /= np.linalg.norm(H_KEY)
EXPOSURE = 0.75


def lips():
    xs = np.linspace(-45, 45, 121)
    ax = np.abs(xs)
    corner = 105.9 - 0.45 * sst(-20, 20, xs)                             # the right corner sits a touch higher (no step at the midline)
    wob = (1 - (xs / 45) ** 2)                                           # and the lips are not quite a mirror image
    ys = corner + 1.5 * np.exp(-(xs / 9) ** 2) + 0.4 * (1 - (xs / 45) ** 2)
    yu = 93.6 + 2.0 * np.exp(-(xs / 3.3) ** 2) - 0.25 * np.exp(-((ax - 8) / 3) ** 2) + (corner - 93.6) * sst(9, 45, ax) ** 1.45 + 0.22 * np.sin(xs * 0.23 + 2.1) * wob
    yl = corner + 18.0 * np.clip(1 - (xs / 45) ** 2, 0, 1) ** 0.6 + 0.45 * np.sin(xs * 0.17 + 0.9) * wob
    stom = np.c_[xs, ys]
    upper = np.r_[np.c_[xs, yu], np.c_[xs[::-1], ys[::-1]]]
    lower = np.r_[np.c_[xs, ys], np.c_[xs[::-1], yl[::-1]]]
    return stom, upper, lower, xs, yu, ys, yl


# ------------------------------------------------------------------ global maps (computed once, shared by every LOD)
def screened_inflate(poly, box, ppu, K=60.0):
    """phi with -lap(phi) + K (1-m) phi = m on a box (m = anti-aliased polygon mask): a Poisson inflation whose
    boundary follows the smooth outline; returns phi normalised to max 1"""
    x0, y0, x1, y1 = box
    W, H = int(round((x1 - x0) * ppu)), int(round((y1 - y0) * ppu))
    m = np.zeros((H, W), np.uint8)
    pts = np.round(((np.asarray(poly) - [x0, y0]) * ppu - 0.5) * 16).astype(np.int32)
    cv2.fillPoly(m, [pts], 255, cv2.LINE_AA, shift=4)
    m = m.astype(np.float64).ravel() / 255
    n = W * H
    h2 = 1.0 / ppu ** 2
    idx = np.arange(n).reshape(H, W)
    rows, cols, vals = [np.arange(n)], [np.arange(n)], [np.full(n, 4.0) + K * h2 * (1 - m)]
    for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        a = idx[max(0, -dy):H - max(0, dy), max(0, -dx):W - max(0, dx)].ravel()
        b = idx[max(0, dy):H + min(0, dy), max(0, dx):W + min(0, dx)].ravel()
        rows.append(a); cols.append(b); vals.append(np.full(len(a), -1.0))
    A = sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n))
    phi = spla.spsolve(A.tocsc(), m * h2).reshape(H, W)
    phi = np.clip(phi, 0, None)
    return (phi / phi.max()).astype(np.float32)


class GlobalMaps:
    BOX = (-250.0, -290.0, 250.0, 380.0)
    PPU = 2.0

    def __init__(self):
        t0 = time.time()
        ib = (-160.0, -230.0, 160.0, 220.0)
        self.head_box, self.head_ppu = ib, 1.0
        phi = screened_inflate(HEAD_POLY, ib, 1.0)
        # upsample, smooth, and turn into a depth map at 4 px per unit (smooth normals at every LOD)
        up = 4
        phi = cv2.resize(phi, (phi.shape[1] * up, phi.shape[0] * up), interpolation=cv2.INTER_CUBIC)
        phi = np.clip(cv2.GaussianBlur(phi, (0, 0), 1.3 * up), 0, 1)
        yy = ib[1] + (np.arange(phi.shape[0], dtype=np.float32) + 0.5) / up
        gam = (0.43 - 0.055 * sst(60, 162, yy))[:, None]
        scl = (1 + 0.45 * sst(80, 177, yy))[:, None]
        self.head_z = (120.0 * phi ** gam * scl).astype(np.float32)
        self.head_ppu = float(up)
        hb = (-215.0, -250.0, 215.0, 440.0)
        self.hair_box, self.hair_ppu = hb, 1.0
        hp = screened_inflate(HAIR_SIL, hb, 1.0, K=30.0)
        self.hair_phi = cv2.GaussianBlur(hp, (0, 0), 2.0)
        # shell normals of the hair mass (for strand shading): z = Zh * phi^0.5
        zh = 150 * np.sqrt(np.clip(self.hair_phi, 0, 1))
        gy, gx = np.gradient(zh, 1.0)
        nz = 1 / np.sqrt(gx ** 2 + gy ** 2 + 1)
        self.hair_n = (-gx * nz, -gy * nz, nz)
        print(f"  inflation {time.time() - t0:.1f}s")
        # shading maps on a global grid (every LOD samples these, so cast shadows and big AO agree)
        g = Grid(*self.BOX, self.PPU)
        self.g = g
        S = Surfaces(g, self, coarse=True)
        zsh = S.zsh
        lxy = math.hypot(L_KEY[0], L_KEY[1])
        dx, dy, rise = L_KEY[0] / lxy, L_KEY[1] / lxy, L_KEY[2] / lxy
        occ = np.zeros_like(zsh)
        padn = 200
        zp = cv2.copyMakeBorder(zsh, padn, padn, padn, padn, cv2.BORDER_REPLICATE)
        for k in range(1, 110):
            t = k * 0.75
            ox, oy = dx * t * g.ppu, dy * t * g.ppu
            M = np.float32([[1, 0, ox], [0, 1, oy]])
            sh = cv2.warpAffine(zp, M, (zp.shape[1], zp.shape[0]), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                borderMode=cv2.BORDER_REPLICATE)[padn:-padn, padn:-padn]
            occ = np.maximum(occ, (sh - zsh - t * rise) / (1.0 + 0.10 * t))
        sh = 1 - sst(0.0, 3.0, occ)
        self.shadow = g.blur(sh.astype(np.float32), 2.2)
        self.ao_big = np.clip(1 - 0.030 * np.clip(g.blur(zsh, 9) - zsh, 0, None) - 0.05 * np.clip(g.blur(zsh, 3.5) - zsh, 0, None), 0.25, 1).astype(np.float32)
        self.face_prox = g.blur(S.face_m * S.inner, 7.0)
        self.neck_prox = g.blur(S.face_m + S.neck_m, 10.0)
        print(f"  global maps {time.time() - t0:.1f}s")

    def s(self, name, X, Y, border=1.0):
        return sample(getattr(self, name), self.BOX, self.PPU, X, Y, border=border)


# ------------------------------------------------------------------ surfaces (height fields and masks) on a grid
class Surfaces:
    def __init__(S, g, GM, coarse=False):
        X, Y = g.X, g.Y
        AX = np.abs(X)
        ppu = g.ppu
        det = lambda s: float(np.clip((s * ppu - 1.6) / 2.0, 0, 1))
        S.det = det
        # ---------- masks
        S.face_m = poly_mask(g, HEAD_POLY)
        bw = body_hw(Y)
        S.body_m = sst(-0.6, 0.6, bw - AX) * sst(126, 134, Y)
        S.cloth_m = S.body_m * sst(-0.5, 0.5, Y - neckline_y(X))
        S.neck_m = S.body_m * (1 - S.cloth_m)
        S.ear_m = np.maximum(poly_mask(g, EAR_R), poly_mask(g, mirror(EAR_R)))

        # ---------- head height: inflated outline + features
        z = np.maximum(sample(GM.head_z, GM.head_box, GM.head_ppu, X, Y, cv2.INTER_CUBIC, 0.0), 0)
        z += 3.5 * (G(X, Y, 44, -112, 34, 30) + G(X, Y, -44, -112, 34, 30))      # frontal eminences
        z += -1.2 * G(X, Y, 0, -38, 9, 9)                                            # glabella
        z += 6.0 * G(X, Y, 0, 100, 40, 27)                                           # the dental arch under the lips
        for sx in (1, -1):
            ex = sx * EYE[0]
            flip = (lambda P: P) if sx > 0 else mirror
            by = -1.0 if sx < 0 else 0.0          # the left brow sits a little higher
            z += 6.0 * G(X, Y, sx * 56, -48 + by, 34, 10.5)                         # supraorbital ridge
            z += -2.6 * G(X, Y, sx * 58, -35, 22, 6)                                 # upper-lid sulcus (soft)
            z += -11.0 * G(X, Y, ex, -5, 30, 19)                                     # orbit
            z += 7.2 * G(X, Y, sx * 54, -3.5, 21.5, 12.5)                            # globe under the closed lid
            z += -2.0 * G(X, Y, sx * 24, -1, 5, 5)                                   # medial canthus
            z += -3.2 * G(X, Y, sx * 29, -16, 7, 11)                                 # the deep inner corner of the orbit
            # the fold: skin above the crease rolls slightly over it (a soft roll and a fine shadowed line),
            # fading out toward both canthi along the curve
            cpts = spline(CREASE if sx > 0 else [(-x, y) for x, y in CREASE[::-1]], 6)
            d, u, sg = seg_dist(g, cpts, 16)
            ds = -d * sg                                         # > 0 above the crease
            wc = ends(u, 0.35)
            z += wc * (1.1 * np.exp(-0.5 * ((ds - 2.6) / 2.4) ** 2) * sst(-0.9, 0.9, ds) - 0.42 * np.exp(-0.5 * (d / 0.75) ** 2))
            lpts = spline(LLID if sx > 0 else [(-x, y) for x, y in LLID[::-1]], 6)
            d, u, _ = seg_dist(g, lpts, 12)
            z += 1.6 * np.exp(-0.5 * (d / 2.3) ** 2) * ends(u, 0.3)
            z += groove(g, flip(TEAR), 1.15, 3.8, taper=0.6)
            # cheeks
            z += 8.5 * G(X, Y, sx * 77, 22, 27, 14, sx * 0.5)                         # malar eminence (runs down toward the nose)
            z += 5.0 * G(X, Y, sx * 60, 62, 25, 24) * (1.04 if sx > 0 else 0.97)     # midface fullness
            z += -4.0 * G(X, Y, sx * 94, 70, 13, 24, sx * 0.35)                       # under the cheekbone
            z += -4.0 * G(X, Y, sx * 121, -44, 11, 26)                               # temple
            z += groove(g, flip(NASOLABIAL), 0.45, 3.6, taper=0.7)
            d, u, _ = seg_dist(g, spline([(x + sx * 6.5, y - 1) for x, y in flip(NASOLABIAL)], 6), 25)
            z += 1.5 * np.exp(-0.5 * (d / 5.5) ** 2) * ends(u, 0.3)
            if det(0.5) > 0 and not coarse:
                for L in LOWER_LINES:
                    z += det(0.5) * groove(g, flip(L), 0.055, 0.5, taper=0.8)
                for L in CROWS:
                    z += det(0.5) * groove(g, flip(L), 0.05, 0.55, taper=0.8)
                rg = np.random.default_rng(91 if sx > 0 else 92)
                for k in range(14):                                       # fine crinkles on the upper lid
                    x0 = rg.uniform(34, 80); y0 = -17 - rg.uniform(0, 7) + 0.004 * (x0 - 55) ** 2
                    ln = [(x0 - 4, y0 + rg.normal(0, 0.4)), (x0, y0), (x0 + 4, y0 + rg.normal(0, 0.4))]
                    z += det(0.5) * groove(g, flip(ln), 0.03, 0.4, taper=1.0)
            # nose: alae, alar groove, nostrils
            z += 3.4 * G(X, Y, sx * 17.0, 60.0, 6.0, 7.0)
            z += groove(g, flip([(12, 51), (19, 51.4), (23.8, 55), (25.3, 60.2), (23.6, 65.4), (19, 68.4)]), 2.4, 1.45, taper=0.35)
            z += -2.0 * G(X, Y, sx * 8.6 + 0.3, 67.1, 3.4, 1.25, sx * 0.45)
            z += 0.95 * G(X, Y, sx * 5.2, 84, 2.1, 8.5)                              # philtral columns
        # nose dorsum: a rounded ridge whose height and width grow toward the tip
        hY = np.interp(Y, DORSUM_H[:, 0], DORSUM_H[:, 1], left=0, right=0).astype(np.float32)
        wY = np.interp(Y, DORSUM_W[:, 0], DORSUM_W[:, 1]).astype(np.float32)
        z += hY * np.exp(-0.5 * ((X - 0.15 * sst(-20, 55, Y)) / wY) ** 2)
        z += 3.6 * G(X, Y, 0, 50, 15, 11)                                            # broader base of the nose
        z += 5.0 * G(X, Y, 0.5, 55.5, 7.0, 6.6) - 0.6 * G(X, Y, 0, 45, 6, 3.5)       # tip lobule, supratip break
        z += 0.9 * G(X, Y, 0.2, 65.5, 2.2, 3.0) - 1.6 * G(X, Y, 0, 70.6, 9, 2.6)     # columella, subnasale
        z += -0.5 * G(X, Y, 0, 82.5, 2.3, 8)                                         # philtral groove
        # lips
        stom, upl, lol, xs_, yu_l, ys_l, yl_l = lips()
        S.sd_u, S.sd_l = sdf(g, upl), sdf(g, lol)
        yu_ = np.interp(X, xs_, yu_l); ys_ = np.interp(X, xs_, ys_l); yl_ = np.interp(X, xs_, yl_l)
        tu = np.clip((Y - yu_) / np.maximum(ys_ - yu_, 0.5), 0, 1)
        tl = np.clip((Y - ys_) / np.maximum(yl_ - ys_, 0.5), 0, 1)
        S.tu, S.tl = tu, tl
        lipx = sst(46, 37, AX)
        z += sst(-1.3, 2.1, S.sd_u) * (2.9 * (1 - tu) ** 0.75) * lipx + sst(-2.0, 2.6, S.sd_l) * (4.2 * np.sin(np.pi * np.clip(tl, 0, 1) ** 0.8)) * lipx
        z += 0.32 * np.exp(-0.5 * (S.sd_u / 0.95) ** 2) * (Y < ys_ - 1)              # the white roll of the upper border
        z += -2.4 * np.exp(-0.5 * (cdist(g, stom, 6) / 0.75) ** 2) * sst(47, 41, AX)
        for sx in (1, -1):
            z += -1.5 * G(X, Y, sx * 45.5, 106 - 0.45 * (sx > 0), 2.4, 2.2)         # commissures
            z += 1.0 * G(X, Y, sx * 50, 104, 4, 5)                                    # modiolus
        z += -2.1 * np.exp(-0.5 * ((Y - (135.5 + 0.004 * X ** 2)) / 4.4) ** 2) * np.exp(-0.5 * (X / 24) ** 2)   # mentolabial sulcus
        z += 8.0 * G(X, Y, 0, 159, 24, 16) + 1.6 * G(X, Y, 0, 171, 15, 8)            # chin
        S.zface = z * S.face_m
        S.stom = stom

        # ---------- neck and shoulders
        zn = 56 * np.sqrt(np.clip(1 - (X / np.maximum(bw, 1)) ** 2, 0, 1)) - 12 + 0.05 * np.clip(Y - 250, 0, None)
        zn += 2.2 * np.exp(-0.5 * (cdist(g, [(70, 172), (48, 220), (16, 284)]) / 7.5) ** 2)       # sternocleidomastoids
        zn += 2.2 * np.exp(-0.5 * (cdist(g, [(-70, 172), (-48, 220), (-16, 284)]) / 7.5) ** 2)
        zn += -3.0 * G(X, Y, 0, 287, 10, 9)
        S.zneck = zn * S.body_m

        # ---------- ears (seen nearly edge-on, turned toward the camera a little)
        ear_sd = np.maximum(sdf(g, EAR_R), sdf(g, mirror(EAR_R)))
        ez = 16 + 2.0 * sst(0, 3, ear_sd)
        ez += 2.6 * np.exp(-0.5 * ((ear_sd - 1.7) / 1.1) ** 2) * sst(52, 40, Y)                     # helix rim
        ez += -1.8 * np.exp(-0.5 * ((ear_sd - 4.2) / 1.3) ** 2) * sst(48, 30, Y) * sst(-36, -26, Y)  # scapha
        for sx in (1, -1):
            ez += -6.5 * G(X, Y, sx * 129, 16, 4.8, 13) - 2.5 * G(X, Y, sx * 130, -14, 4, 9)        # concha, fossa
            ez += 1.6 * np.exp(-0.5 * (cdist(g, spline([(sx * 136, -30), (sx * 137, -10), (sx * 135, 12), (sx * 133, 34)], 10), 8) / 1.4) ** 2)
            ez += 1.4 * G(X, Y, sx * 125.5, 26, 2.2, 4)                                              # tragus
            ez += 2.0 * G(X, Y, sx * 129, 58, 5, 6)                                                  # lobe
        S.zear = ez * S.ear_m
        S.ear_sd = ear_sd

        # ---------- hair shell (front layer) height, for shadows only
        hphi = sample(GM.hair_phi, GM.hair_box, GM.hair_ppu, X, Y, cv2.INTER_LINEAR, 0.0)
        S.hair_sil = sst(0.004, 0.03, hphi)
        S.zall = np.maximum(np.maximum(S.zface, S.zneck - (1 - S.body_m) * 60), S.zear * (S.ear_m > 0.5))
        inner = poly_mask(g, hair_inner_poly(), 0.0) if coarse else None
        S.inner = inner
        if coarse:
            front = g.blur((1 - inner) * S.hair_sil, 3.0)
            zh = np.maximum(S.zall, 0) + 9 * front
            S.zsh = np.maximum(S.zall, zh * (front > 0.25))


def hair_inner_poly():
    """the region inside the face-framing hair edge (skin shows here); used for shadows and the hairline"""
    R = resample(spline(GR_IN, 10), 120)
    L = resample(spline(GL_IN, 10), 120)
    return [tuple(p) for p in np.r_[L[::-1], R]] + [(160, 300), (-165, 300)]


# ------------------------------------------------------------------ hair strands
NG = 90


def part_zig(y):
    return 1.1 * np.sin(y * 0.33 + 0.7) + 0.6 * np.sin(y * 0.91)


def _strand_set(rng, gin, gout, count, kind, side, nclump):
    A_ = resample(spline(gin, 10), NG)
    B_ = resample(spline(gout, 10), NG)
    v = np.linspace(0, 1, NG)
    cl = []
    for c in range(nclump):
        r = np.random.default_rng(rng.integers(1 << 30))
        cl.append(dict(ph=r.random() * 6.28, amp=1.5 + 3.8 * r.random(), fr=0.6 + 1.2 * r.random(), drift=r.normal(0, 4.0),
                       br=float(np.clip(r.normal(1.0, 0.27), 0.5, 1.6)), ph2=r.random() * 6.28, flow=r.normal(0, 2.2)))
    out = []
    for i in range(count):
        if kind == "back":
            a = 0.15 + 0.85 * rng.random()
        else:
            a = rng.random() ** 1.12
        c = min(nclump - 1, int(a * nclump))
        C = cl[c]
        ac = (c + 0.5) / nclump
        P = A_ * (1 - a) + B_ * a
        Pc = A_ * (1 - ac) + B_ * ac
        conv = 0.06 + 0.52 * sst(0.12, 1.0, v) ** 1.2   # strands gather into their lock toward the tips
        P = P * (1 - conv[:, None]) + Pc * conv[:, None]
        tang = np.gradient(P, axis=0)
        tang /= np.linalg.norm(tang, axis=1, keepdims=True) + 1e-9
        nrm = np.c_[-tang[:, 1], tang[:, 0]]
        wave = C["amp"] * np.sin(2 * np.pi * v * C["fr"] + C["ph"]) * sst(0.05, 0.6, v) + C["drift"] * v ** 2 + C["flow"] * np.sin(np.pi * np.clip(v / 0.35, 0, 1)) * (v < 0.35)
        wave += 0.6 * np.sin(2 * np.pi * v * 3.1 + C["ph2"]) * v
        edge = max(0.0, 0.1 - a) / 0.1
        indiv = rng.normal(0, 0.3 + 1.6 * edge) * (0.3 + v) + 0.9 * (vnoise(v * 3.0, np.full(NG, i * 1.7), 1, 7) - 0.5) * v
        if rng.random() < 0.05:
            indiv = indiv + rng.normal(0, 5) * sst(0.25, 1.0, v) ** 2     # a stray that leaves its lock
        P = P + nrm * (wave + indiv)[:, None]
        # roots: scattered across the parting, some hairs cross over to the other side before turning
        if kind != "back":
            jx = side * rng.normal(0.9, 1.5) + part_zig(P[0, 1])
            P[:, 0] += jx * (1 - sst(0.0, 0.12, v))
        if kind == "front":
            lo = 0.55 if a < 0.3 else 0.72
            end = int(NG * rng.uniform(lo, 1.0))
        else:
            end = NG
        rel = (a - ac) * nclump                           # -0.5 .. 0.5 across the lock
        lock = 1 - 0.55 * (2 * abs(rel)) ** 2 * (0.12 + 0.88 * sst(0.04, 0.45, v))
        br = (1 + (C["br"] - 1) * (0.25 + 0.75 * sst(0.0, 0.3, v))) * float(np.exp(rng.normal(0, 0.2))) * lock
        if kind == "front":
            br = br * (0.55 + 0.45 * sst(0.0, 0.05, v))          # roots lift off the scalp: shadowed at the parting
        if rng.random() < 0.035:
            br *= 1.6                                     # a few lighter hairs
        out.append((P[:end], br[:end], a))
    return out


def make_hair():
    rng = np.random.default_rng(23)
    front = _strand_set(rng, GR_IN, GR_OUT, 5600, "front", 1, 26) + _strand_set(rng, GL_IN, GL_OUT, 4200, "front", -1, 21)
    back = _strand_set(rng, GBR_IN, GR_OUT, 2200, "back", 1, 30) + _strand_set(rng, GBL_IN, GL_OUT, 2200, "back", -1, 30)
    order = rng.permutation(len(front))
    front = [front[i] for i in order]
    # on the left the inner strands are tucked behind the ear: from the top of the ear down they go behind it
    keep, tucked = [], []
    for P, br, a in front:
        if P[0, 0] < PART_X + 4 and a < 0.42 and P[:, 0].min() < -110:
            k = np.nonzero((P[:, 1] > -42) & (P[:, 0] < -123.5))[0]
            if len(k) and k[0] > 2:
                k0 = int(k[0])
                ke = min(len(P), k0 + 2 + int(rng.integers(0, 5)))
                keep.append((P[:ke], br[:ke] * np.linspace(1, 0.75, ke), a))
                tucked.append((P[k0:], br[k0:], a))
                continue
        keep.append((P, br, a))
    front = keep
    # flyaways: long fine hairs that leave the mass near the crown and the sides
    fly = []
    sil = resample(spline(GR_OUT[:9], 10), 80)
    sil_l = resample(spline(GL_OUT[:9], 10), 80)
    for S_, sd in ((sil, 1), (sil_l, -1)):
        for i in range(40):
            k = int(rng.integers(22, 78))
            p = S_[k].copy() + rng.normal(0, 1.5, 2) - np.array([sd * 3.0, -2.0])
            d = S_[min(k + 1, 79)] - S_[k]
            a = math.atan2(d[1], d[0]) + sd * rng.normal(-0.15, 0.35)
            L = rng.uniform(14, 46)
            pts = [p.copy()]
            for j in range(14):
                a += rng.normal(0, 0.09) - sd * 0.02
                p = p + L / 14 * np.array([math.cos(a), math.sin(a)])
                pts.append(p.copy())
            fly.append(np.array(pts))
    # baby hairs along the forehead hairline and the temples
    baby = []
    for gin, sd in ((GR_IN, 1), (GL_IN, -1)):
        A_ = resample(spline(gin, 10), 220)[:120]
        T = np.gradient(A_, axis=0)
        T /= np.linalg.norm(T, axis=1, keepdims=True)
        Nn = np.c_[-T[:, 1], T[:, 0]] * sd                  # points into the face
        for i in range(320):
            j = int(rng.integers(4, len(A_) - 2))
            root = A_[j] + Nn[j] * rng.uniform(-1.5, 3.5)
            L = rng.uniform(2.0, 7.0)
            ang = math.atan2(T[j, 1], T[j, 0]) + rng.normal(0, 0.3)
            tt = np.linspace(0, 1, 7)
            P = np.c_[root[0] + np.cos(ang) * L * tt - Nn[j, 0] * L * 0.4 * tt ** 2,
                      root[1] + np.sin(ang) * L * tt - Nn[j, 1] * L * 0.4 * tt ** 2]
            baby.append(P)
    return front, back, fly, baby, tucked


HAIR = None

H_ALB = F32([0.040, 0.0225, 0.0128])                 # dark brown hair (linear albedo)


def strand_colours(P, br, a, GM, depth):
    """Kajiya-Kay shading of strand points on the hair shell -> linear radiance (n, 3)"""
    br = np.broadcast_to(np.asarray(br, np.float32), (len(P),))
    T2 = np.gradient(P, axis=0)
    T2 /= np.linalg.norm(T2, axis=1, keepdims=True) + 1e-9
    nx = sample_pts(GM.hair_n[0], GM.hair_box, GM.hair_ppu, P)
    ny = sample_pts(GM.hair_n[1], GM.hair_box, GM.hair_ppu, P)
    nz = np.maximum(sample_pts(GM.hair_n[2], GM.hair_box, GM.hair_ppu, P), 0.25)
    N = np.c_[nx, ny, nz]
    N /= np.linalg.norm(N, axis=1, keepdims=True)
    Tz = -(N[:, 0] * T2[:, 0] + N[:, 1] * T2[:, 1]) / N[:, 2]
    T = np.c_[T2, Tz]
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    ndl = N @ L_KEY
    wrapd = np.clip((ndl + 0.35) / 1.35, 0, 1)

    def kk(T):
        tl = T @ L_KEY
        th = T @ H_KEY                  # symmetric in the strand direction (no lobe shift)
        return np.sqrt(np.clip(1 - tl * tl, 0, 1)), np.clip(1 - th * th, 0, 1)
    kd, q = kk(T)
    # near the parting the two sides run in opposite directions; blend with the mirrored direction there so
    # the light does not split the hair into two differently lit halves
    Tm = T * F32([-1, 1, 1])
    Tm[:, 2] = -(N[:, 0] * Tm[:, 0] + N[:, 1] * Tm[:, 1]) / N[:, 2]
    Tm /= np.linalg.norm(Tm, axis=1, keepdims=True)
    kdm, qm = kk(Tm)
    wpart = 0.5                          # direction-symmetric everywhere: no step where the strands flip at the part
    kd = kd * (1 - wpart) + kdm * wpart
    q = q * (1 - wpart) + qm * wpart
    s1 = q ** 70
    s2 = q ** 9
    sh = sample_pts(GM.shadow, GM.BOX, GM.PPU, P)
    fp = sample_pts(GM.face_prox, GM.BOX, GM.PPU, P)
    occ = (0.55 + 0.45 * a) * (1 - 0.55 * np.clip(fp * 1.6, 0, 1)) * depth
    occ = occ * (1 - 0.45 * sst(160, 330, P[:, 1]))
    rim = np.clip(N @ L_RIM + 0.25, 0, 1) * (1 - N[:, 2]) ** 1.5
    fill = np.clip((N @ L_FILL + 0.3) / 1.3, 0, 1)
    lit = wrapd * (0.35 + 0.65 * sh)
    col = H_ALB * br[:, None] * (2.4 * kd[:, None] * lit[:, None] * F32([1.0, 0.94, 0.86]) + 0.30 * fill[:, None] * F32([0.8, 0.85, 0.95]) + 0.12) * occ[:, None]
    col += (0.28 * s1 * lit * occ * (0.6 + 0.4 * br))[:, None] * F32([1.0, 0.9, 0.78])
    col += (0.10 * s2 * lit * occ * br)[:, None] * F32([0.75, 0.42, 0.22])
    col += (0.10 * rim * occ * br)[:, None] * F32([0.75, 0.66, 0.58])
    # the two sides of the parting meet without a step: each strand is evened toward the other side's level near it
    dpart = P[:, 0] - PART_X - part_zig(P[:, 1])
    side = 1.0 if dpart.mean() > 0 else -1.0             # which side the strand falls to (its root sits on the part)
    col *= (1 + side * 0.1 * np.exp(-0.5 * (dpart / 9.0) ** 2) * sst(-120, -150, P[:, 1]))[:, None]
    return col


def shade_hair(strands, GM, depth):
    out = []
    for P, br, a in strands:
        if len(P) < 3:
            continue
        c = strand_colours(P, br, a, GM, depth)
        k = np.array([1, 2, 3, 2, 1], np.float32) / 9
        cp = np.pad(c, ((2, 2), (0, 0)), mode="edge")
        c = sum(k[i] * cp[i:i + len(c)] for i in range(5))
        n = len(P)
        tip = np.clip((np.arange(n - 1) - 0.86 * n) / (0.14 * n), 0, 1)     # tips taper (fade) over the last 14%
        cov = (255 * (1 - 0.75 * tip)).astype(np.int32).tolist()
        out.append((P, np.clip(srgb_f(c) * 255, 0, 255).astype(np.int32), cov))
    return out


def draw_strands(cw, ch, ox, oy, cppu, shaded, thick=1):
    """draw pre-shaded strands into uint8 canvases (sRGB of linear radiance; coverage), one segment at a time"""
    col = np.zeros((ch, cw, 3), np.uint8)
    cov = np.zeros((ch, cw), np.uint8)
    line = cv2.line
    for P, c8, cv8 in shaded:
        Q = (P - [ox, oy]) * cppu - 0.5
        if Q[:, 0].max() < -4 or Q[:, 1].max() < -4 or Q[:, 0].min() > cw + 4 or Q[:, 1].min() > ch + 4:
            continue
        Qi = np.round(Q * 16).astype(np.int32).tolist()
        cc = ((c8[:-1] + c8[1:]) // 2).tolist()
        for j in range(len(Qi) - 1):
            p0, p1 = tuple(Qi[j]), tuple(Qi[j + 1])
            line(col, p0, p1, cc[j], thick, cv2.LINE_AA, 4)
            line(cov, p0, p1, cv8[j], thick, cv2.LINE_AA, 4)
    return col, cov


def draw_lines(cw, ch, ox, oy, cppu, lines, val=255):
    cov = np.zeros((ch, cw), np.uint8)
    for P in lines:
        Q = np.round(((P - [ox, oy]) * cppu - 0.5) * 16).astype(np.int32)
        cv2.polylines(cov, [Q], False, val, 1, cv2.LINE_AA, shift=4)
    return cov


# ------------------------------------------------------------------ brows
def brow_hairs(side):
    rng = np.random.default_rng(31 if side > 0 else 32)
    C = resample(spline(BROW_C, 16), 240)
    th_x = np.array([p[0] for p in BROW_TH]); th_v = np.array([p[1] for p in BROW_TH])
    d = np.gradient(C, axis=0)
    T = d / np.hypot(d[:, 0], d[:, 1])[:, None]
    N = np.c_[T[:, 1], -T[:, 0]]          # "up" for a left-to-right brow
    hairs = []
    n = 2700
    for i in range(n):
        s = rng.random() ** 0.95
        k = min(239, int(s * 239))
        th = float(np.interp(C[k, 0], th_x, th_v))
        o = rng.uniform(-0.5, 0.5) + rng.normal(0, 0.06)
        # density: sparse at the head and tail and along the top edge
        keep = (0.3 + 0.7 * sst(0.0, 0.18, s)) * (1 - 0.55 * sst(0.78, 1.0, s)) * (1 - 0.55 * sst(0.1, 0.55, o)) * (1 - 0.3 * sst(-0.3, -0.55, o))
        if rng.random() > keep:
            continue
        root = C[k] + N[k] * (o * th - 0.08 * th)
        if s < 0.14:          # the head: hairs stand up, leaning slightly outward
            ang = math.radians(rng.uniform(62, 95) - 30 * s / 0.14)
            L = rng.uniform(3.0, 5.8)
        else:                 # herringbone: upper hairs lie down-and-out, lower hairs up-and-out
            rel = -o
            ang = math.radians(8 + 34 * rel + rng.normal(0, 7) - 8 * s)
            L = rng.uniform(4.5, 8.0) * (1.0 - 0.35 * s)
        bend = rng.normal(-0.035, 0.04)
        pts = []
        for j in range(7):
            t = j / 6
            a = ang + bend * t * 6 - 0.22 * t
            dv = T[k] * math.cos(a) + N[k] * math.sin(a)
            pts.append(root + dv * L * t)
        shade = float(np.clip(rng.normal(1.0, 0.18), 0.6, 1.5))
        hairs.append((np.array(pts), rng.uniform(0.11, 0.16), shade))
    if side < 0:
        hairs = [(np.c_[-P[:, 0], P[:, 1] - 1.0], w, c) for P, w, c in hairs]
    return hairs


BROWS = None


def tapered(P, w0, w1=0.015):
    d = np.gradient(P, axis=0)
    n = np.c_[-d[:, 1], d[:, 0]] / (np.hypot(d[:, 0], d[:, 1])[:, None] + 1e-9)
    w = (w0 + (w1 - w0) * np.linspace(0, 1, len(P)) ** 0.8)[:, None] / 2
    return np.r_[P + n * w, (P - n * w)[::-1]]


def brow_layer(g):
    """coverage and a per-pixel tone of brow hairs, super-sampled to a fixed density in face units"""
    global BROWS
    if BROWS is None:
        BROWS = brow_hairs(1) + brow_hairs(-1)
    ss = max(1, int(math.ceil(18.0 / g.ppu)))
    cov = np.zeros((g.H, g.W), np.float32)
    tone = np.zeros((g.H, g.W), np.float32)
    for sx in (1, -1):
        bx0, bx1 = (12, 112) if sx > 0 else (-112, -12)
        by0, by1 = -72, -32
        w, (r0, r1, c0, c1) = Grid.window(g, bx0, by0, bx1, by1)
        if w.W <= 0 or w.H <= 0:
            continue
        cw, chh = w.W * ss, w.H * ss
        cv_ = np.zeros((chh, cw), np.uint8)
        tn = np.zeros((chh, cw), np.uint8)
        for P, wd, shade in BROWS:
            if (P[0, 0] > 0) != (sx > 0):
                continue
            poly = tapered(P, wd)
            Q = np.round(((poly - [w.x0, w.y0]) * w.ppu * ss - 0.5) * 16).astype(np.int32)
            cv2.fillPoly(cv_, [Q], 255, cv2.LINE_AA, shift=4)
            cv2.fillPoly(tn, [Q], int(np.clip(110 * shade, 0, 255)), cv2.LINE_AA, shift=4)
        cvf = cv2.resize(cv_, (w.W, w.H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        tnf = cv2.resize(tn, (w.W, w.H), interpolation=cv2.INTER_AREA).astype(np.float32) / 110
        cov[r0:r1, c0:c1] = np.maximum(cov[r0:r1, c0:c1], cvf)
        tone[r0:r1, c0:c1] = np.maximum(tone[r0:r1, c0:c1], tnf)
    tone = np.where(cov > 1e-3, tone / np.maximum(cov, 1e-3), 1.0)
    return cov, tone


# ------------------------------------------------------------------ background and clothing (cheap, full grid)
def background(g):
    X, Y = g.X, g.Y
    r = np.sqrt((X / 1.1) ** 2 + (Y + 40) ** 2)
    bg = np.ones(X.shape + (3,), np.float32) * lin([11, 11, 12])
    bg += (np.exp(-0.5 * (r / 300) ** 2) * 0.012)[..., None] * F32([1.0, 0.9, 0.8])
    return bg


def cloth_layer(g):
    X, Y = g.X, g.Y
    AX = np.abs(X)
    bw = body_hw(Y)
    body_m = sst(-0.6, 0.6, bw - AX) * sst(126, 134, Y)
    nl = neckline_y(X)
    cloth_m = body_m * sst(-0.5, 0.5, Y - nl)
    sx = np.clip(X / np.maximum(bw, 1), -1, 1)
    cnz = np.sqrt(np.clip(1 - sx ** 2, 0.05, 1))
    cny = -0.6 * sst(420, 300, Y) * sst(60, 200, AX)
    cl = np.sqrt(sx ** 2 + cny ** 2 + cnz ** 2)
    cd = np.clip((sx * L_KEY[0] + cny * L_KEY[1] + cnz * L_KEY[2]) / cl, 0, 1)
    cf = np.clip((sx * L_FILL[0] + cny * L_FILL[1] + cnz * L_FILL[2]) / cl, 0, 1)
    knit = 1 + 0.18 * fbm(g, 16, 3, 13)
    cloth = lin([46, 47, 53]) * (0.32 + 0.85 * cd + 0.2 * cf)[..., None] * knit[..., None]
    if g.ppu > 3:
        cloth *= (1 + 0.05 * (vnoise(X * 1.0, Y * 0.3, 0.7, 51) - 0.5))[..., None]
    rib = sst(0.0, 1.0, Y - nl) * (1 - sst(6.5, 8.5, Y - nl))
    if g.ppu > 3:
        cloth *= (1 - 0.18 * rib * (0.5 + 0.5 * np.sin(X * 2.6)))[..., None]
    cloth *= (1 + 0.25 * rib)[..., None]
    cloth *= (1 - 0.40 * np.exp(-0.5 * ((Y - nl - 0.6) / 1.3) ** 2))[..., None]
    cloth *= (0.62 + 0.38 * sst(600, 300, Y))[..., None]
    return cloth, cloth_m, body_m


# ------------------------------------------------------------------ the head painter
def paint(g, GM):
    """paint the head (and everything around it) on grid g -> linear rgb (before tone curve) + subject alpha"""
    t0 = time.time()
    X, Y = g.X, g.Y
    AX = np.abs(X)
    ppu = g.ppu
    S = Surfaces(g, GM)
    det = S.det
    face_m, neck_m, ear_m = S.face_m, S.neck_m, S.ear_m

    # ---------------- normals (separately per surface, then blended by coverage)
    def normals(z, soft):
        z = g.blur(z, soft)
        gy, gx = np.gradient(z, 1 / ppu)
        return gx, gy

    gxf, gyf = normals(S.zface, 0.45)
    gxn, gyn = normals(S.zneck, 0.8)
    gxe, gye = normals(S.zear, 0.35)
    # skin micro relief, only where resolvable (zero-mean so LODs agree on average)
    wp = det(0.22)
    pore = np.zeros_like(X)
    if wp > 0:
        pn = vnoise(X, Y, 0.24, 5) + 0.6 * vnoise(X, Y, 0.12, 6)
        lidz = 1 - 0.85 * np.clip(G(X, Y, 55, -6, 30, 14) + G(X, Y, -55, -6, 30, 14), 0, 1)
        zone = (0.35 + 0.65 * np.clip(G(X, Y, 0, 52, 22, 24) + G(X, Y, 72, 42, 30, 26) + G(X, Y, -72, 42, 30, 26) + 0.6 * G(X, Y, 0, -100, 60, 40), 0, 1)) * lidz
        pore = sst(1.0, 1.32, pn) * wp * zone
        rel = (-0.04 * pore + 0.02 * (vnoise(X, Y, 0.5, 8) - 0.5) * (0.4 + 0.6 * lidz))
        ry, rx = np.gradient(g.blur(rel, 0.05), 1 / ppu)
        gxf, gyf = gxf + rx, gyf + ry
    wm = det(0.9)
    if wm > 0:
        rel = 0.05 * wm * (vnoise(X, Y, 1.1, 18) - 0.5)
        ry, rx = np.gradient(g.blur(rel, 0.2), 1 / ppu)
        gxf, gyf = gxf + rx, gyf + ry
    cf, cn, ce = face_m, neck_m * (1 - face_m), ear_m * (1 - face_m)
    tot = cf + cn + ce + 1e-6
    gx = (gxf * cf + gxn * cn + gxe * ce) / tot
    gy = (gyf * cf + gyn * cn + gye * ce) / tot
    Nz = 1 / np.sqrt(gx ** 2 + gy ** 2 + 1)
    Nx, Ny = -gx * Nz, -gy * Nz
    # ears face a little outward
    eo = ce / tot
    Nx = Nx + np.sign(X) * 0.42 * eo
    nn = np.sqrt(Nx ** 2 + Ny ** 2 + Nz ** 2)
    Nx, Ny, Nz = Nx / nn, Ny / nn, Nz / nn
    del gxf, gyf, gxn, gyn, gxe, gye, gx, gy

    # ---------------- occlusion and shadows
    shadow = GM.s("shadow", X, Y)
    ao_big = GM.s("ao_big", X, Y)
    zl = S.zall
    ao_s = np.clip(1 - 0.15 * np.clip(g.blur(zl, 1.3) - zl, 0, None) - 0.05 * np.clip(g.blur(zl, 3.5) - zl, 0, None), 0.3, 1)
    ao = ao_big * ao_s
    # the jaw shades the top of the neck (the head is above and in front of it)
    jaw = g.blur(np.roll(face_m, int(round(10 * ppu)), axis=0) * (Y < 230), 7.0)
    ao_neck = (1 - 0.42 * jaw * (1 - face_m)) * (1 - 0.16 * (1 - face_m) * sst(150, 260, Y) * (1 - sst(255, 300, Y)))

    # ---------------- skin albedo (linear)
    alb = np.ones(X.shape + (3,), np.float32) * lin([224, 177, 155])
    lowf = fbm(g, 24, 3, 1)
    midf = fbm(g, 4.5, 3, 2) + 0.6 * fbm(g, 1.4, 2, 21)
    alb *= (1 + 0.08 * lowf)[..., None]
    alb *= (1 + F32([0.05, 0.085, 0.1]) * midf[..., None])
    for sx in (1, -1):
        alb *= (1 + F32([-0.05, -0.01, 0.03]) * G(X, Y, sx * 118, -40, 14, 26)[..., None])   # temples: a little cooler
    red = np.zeros_like(X)
    for sx in (1, -1):
        red += 0.55 * G(X, Y, sx * 70, 42, 34, 30) * (1.08 if sx < 0 else 1.0) + 0.5 * G(X, Y, sx * 130, 12, 14, 42)
        red += 0.25 * G(X, Y, sx * 55, -10, 24, 9)                                # upper lids: thin, slightly pink
        red += 0.35 * G(X, Y, sx * 56, 4.5, 24, 2.8) + 0.25 * G(X, Y, sx * 52, -19, 20, 3)   # skin next to the lid margins
        alb *= (1 - F32([0.07, 0.085, 0.06]) * G(X, Y, sx * 52, 13, 24, 7)[..., None])   # under-eye: a little darker, cooler
        alb *= (1 - 0.05 * G(X, Y, sx * 55, 2, 30, 14))[..., None]
    red += 0.8 * G(X, Y, 0, 57, 10, 9) + 0.5 * G(X, Y, 0, 30, 6, 22) + 0.4 * G(X, Y, 0, 160, 22, 16) + 0.25 * G(X, Y, 0, -100, 70, 40)
    alb *= (1 + F32([0.0, 0.02, -0.035]) * G(X, Y, 0, -115, 90, 50)[..., None])           # forehead: a touch more yellow
    alb *= (1 + F32([0.03, -0.11, -0.12]) * red[..., None])
    alb *= (1 - F32([0.02, 0.03, 0.02]) * sst(120, 195, Y)[..., None] * face_m[..., None])
    # freckles and a mole, sized to stay legible at every LOD
    rf = np.random.default_rng(77)
    for i in range(34):
        fx = rf.normal(0, 30); fy = rf.normal(38, 12)
        if abs(fx) < 8 and fy > 30:
            continue
        s_ = rf.uniform(0.55, 1.0)
        alb *= (1 - F32([0.07, 0.10, 0.11]) * rf.uniform(0.4, 1.0) * G(X, Y, fx, fy, s_, s_ * 0.85)[..., None])
    alb *= (1 - F32([0.20, 0.25, 0.27]) * G(X, Y, -79, 64, 0.85, 0.85)[..., None])
    if wp > 0:
        alb *= (1 - 0.045 * pore + 0.012 * wp)[..., None]
    # lips: a dusty rose, darker toward the corners and in the upper lip, soft border
    lipm = np.clip(sst(-2.2, 2.0, S.sd_u) + sst(-2.6, 2.4, S.sd_l), 0, 1) * 0.9
    lipcol = lin([194, 128, 118]) * (1 + 0.05 * fbm(g, 1.4, 2, 9))[..., None]
    lipcol = lipcol * (1 - F32([0.07, 0.1, 0.08]) * sst(-0.5, 2.0, S.sd_u)[..., None])
    lipcol = lipcol * (1 - 0.16 * sst(28, 45, AX))[..., None]
    lipcol = lipcol * (1 + F32([0.05, 0.06, 0.06]) * G(X, Y, 0, 114, 18, 4)[..., None])
    lipcol = lipcol * (1 - F32([0.06, 0.10, 0.09]) * np.exp(-0.5 * (np.abs(S.tl - 0.0) / 0.18) ** 2)[..., None] * (S.sd_l > -1)[..., None])
    lipcol = lipcol * (1 + 0.06 * (fbm(g, 3.0, 2, 33)))[..., None]
    if det(0.3) > 0:
        ll = np.sin(X * 3.4 + 2.2 * vnoise(X, Y, 2.5, 12))
        lipcol = lipcol * (1 - 0.06 * det(0.3) * sst(0.55, 0.95, ll) + 0.02 * det(0.3))[..., None]
    ll2 = np.sin(X * 1.9 + 2.6 * vnoise(X, Y, 4.0, 13))
    lipcol = lipcol * (1 - (0.05 + 0.04 * (S.sd_l > 0)) * sst(0.45, 0.95, ll2) * (1 - 0.6 * det(0.3)))[..., None]
    alb = alb * (1 - lipm[..., None]) + lipcol * lipm[..., None]
    # nostrils, the lip line, the lash-free closed-lid line
    for sx in (1, -1):
        nm = sst(0.3, 0.85, G(X, Y, sx * 8.6 + 0.3, 67.2, 3.0, 1.05, sx * 0.45))
        alb *= (1 - 0.32 * nm)[..., None]
    alb *= (1 - F32([0.35, 0.45, 0.45]) * np.exp(-0.5 * (cdist(g, S.stom, 5) / 0.55) ** 2)[..., None] * sst(47, 39, AX)[..., None])
    # the alar creases hold a little shadow
    for sx in (1, -1):
        ad = cdist(g, spline([(sx * x, y) for x, y in [(15, 51.2), (21, 52.5), (24.6, 57), (25.0, 61.5), (23.0, 65.8), (18.5, 68.6)]], 6), 12)
        alb *= (1 - F32([0.09, 0.13, 0.12]) * np.exp(-0.5 * (ad / 1.3) ** 2)[..., None])
    # brows: a faint undertone under the hairs (fine vellus and follicles)
    for sx in (1, -1):
        C = spline(BROW_C if sx > 0 else [(-x, y - 1.0) for x, y in BROW_C], 5)
        bd = cdist(g, C, 16)
        alb *= (1 - F32([0.10, 0.12, 0.12]) * (np.exp(-0.5 * (bd / 4.0) ** 2) * sst(18, 30, X * sx) * sst(108, 80, X * sx))[..., None])
    # ears and neck tone
    alb = alb * (1 - ce[..., None]) + (alb * F32([1.0, 0.9, 0.88])) * ce[..., None]
    alb = alb * (1 - cn[..., None]) + (alb * F32([0.99, 1.0, 1.01])) * cn[..., None]

    # ---------------- light
    ndl = Nx * L_KEY[0] + Ny * L_KEY[1] + Nz * L_KEY[2]
    fall = (1 - 0.15 * sst(-140, 150, X)) * (1 - 0.12 * sst(60, 320, Y))
    E = np.clip((ndl + 0.14) / 1.14, 0, 1) ** 1.35 * shadow * fall
    skin_m = np.clip(face_m + neck_m + ear_m, 0, 1)
    parts = [(cf / tot), (cn / tot), (ce / tot)]

    def nblur(a, s):
        out = np.zeros_like(a)
        for m in parts:
            out += m * g.blur(a * m, s) / np.maximum(g.blur(m, s), 1e-3)
        return out
    Er, Eg, Eb = nblur(E, 1.5), nblur(E, 0.65), nblur(E, 0.3)
    Ek = np.stack([0.62 * Er + 0.38 * E, 0.72 * Eg + 0.28 * E, 0.8 * Eb + 0.2 * E], -1)
    term = np.clip(Er - E, 0, 1) * sst(0.92, 1.0, g.blur(skin_m, 1.4)) * sst(0.9, 1.0, g.blur(face_m, 1.2) + cn + ce)
    Ek = Ek + term[..., None] * F32([0.16, 0.035, 0.01])
    fill = np.clip((Nx * L_FILL[0] + Ny * L_FILL[1] + Nz * L_FILL[2] + 0.25) / 1.25, 0, 1)
    sky = 0.55 + 0.45 * np.clip(-Ny, -1, 1)
    rim = np.clip(Nx * L_RIM[0] + Ny * L_RIM[1] + Nz * L_RIM[2] + 0.12, 0, 1) * (1 - Nz) ** 1.6
    bounce = np.clip(Ny, 0, 1) ** 1.2 * sst(110, 160, Y)
    aoc = ao[..., None] ** F32([0.75, 1.0, 1.1])
    light = (Ek * F32([1.0, 0.93, 0.85]) * 1.7 * ao_s[..., None] ** 0.5 * ao_big[..., None] ** 0.35
             + fill[..., None] * F32([0.62, 0.54, 0.50]) * 0.32 * aoc
             + sky[..., None] * F32([0.56, 0.53, 0.53]) * 0.12 * aoc
             + rim[..., None] * F32([0.95, 0.80, 0.66]) * 0.50 * ao_big[..., None]
             + bounce[..., None] * F32([0.62, 0.42, 0.34]) * 0.30)
    # ears let red light through at the rim
    trans = ce * sst(0.5, 4.0, 5 - S.ear_sd) * 0.18
    skin = alb * light + trans[..., None] * F32([0.25, 0.06, 0.03])
    skin *= ao_neck[..., None]
    # specular: weak, broad, broken up; oilier T-zone
    ndh = np.clip(Nx * H_KEY[0] + Ny * H_KEY[1] + Nz * H_KEY[2], 0, 1)
    oil = 0.022 + 0.03 * G(X, Y, 0, -105, 62, 36) + 0.045 * G(X, Y, 0, 30, 8, 30) + 0.05 * G(X, Y, 0.5, 55, 8, 7) + 0.02 * G(X, Y, 0, 164, 16, 12)
    for sx in (1, -1):
        oil = oil + 0.022 * G(X, Y, sx * 76, 20, 18, 12) + 0.035 * G(X, Y, sx * 55, -8, 20, 9) + 0.02 * G(X, Y, sx * 56, 6, 22, 4)
    oil = oil + 0.05 * sst(0, 2.5, S.sd_l) * (1 - S.tl) + 0.015 * sst(0, 2, S.sd_u) + 0.07 * sst(0, 2.5, S.sd_l) * np.exp(-0.5 * ((S.tl - 0.38) / 0.16) ** 2) * sst(34, 14, AX)
    brk = 0.65 + 0.7 * vnoise(X, Y, 1.3, 41)
    if wp > 0:
        brk = brk * (1 - 0.7 * pore) + 0.25 * wp * (vnoise(X, Y, 0.3, 44) - 0.5)
    fres = 1 + 0.8 * (1 - Nz) ** 2
    spec = oil * (0.5 * ndh ** 10 + 0.5 * ndh ** 40) * shadow * brk * fres * ao_s * fall
    skin = skin + spec[..., None] * F32([1.0, 0.97, 0.93]) * 3.0
    del Er, Eg, Eb, Ek, E

    # ---------------- background, clothing
    out = background(g)
    cloth, cloth_m, body_m = cloth_layer(g)
    subj_a = np.zeros_like(X)

    def over(dst, src, a):
        return dst * (1 - a[..., None]) + src * a[..., None]

    # ---------------- hair (back layer, front layer, flyaways)
    global HAIR
    if HAIR is None:
        HAIR = make_hair()
    front_s, back_s, fly, baby, tucked = HAIR
    if not hasattr(GM, "shaded"):
        GM.shaded = (shade_hair(back_s, GM, 0.5) + shade_hair(tucked, GM, 0.85), shade_hair(front_s, GM, 1.0))
    cppu = ppu * max(1, round(8.0 / ppu)) if ppu < 8 else ppu
    ssh = cppu / ppu
    cw, chh = int(round(g.W * ssh)), int(round(g.H * ssh))
    t1 = time.time()
    bcol, bcov = draw_strands(cw, chh, g.x0, g.y0, cppu, GM.shaded[0])
    fcol, fcov = draw_strands(cw, chh, g.x0, g.y0, cppu, GM.shaded[1])
    flyc = draw_lines(cw, chh, g.x0, g.y0, cppu, fly)
    babyc = draw_lines(cw, chh, g.x0, g.y0, cppu, baby)
    rs = lambda a: cv2.resize(a, (g.W, g.H), interpolation=cv2.INTER_AREA) if ssh != 1 else a
    bcol, bcov, fcol, fcov, flyc, babyc = rs(bcol), rs(bcov), rs(fcol), rs(fcov), rs(flyc), rs(babyc)
    print(f"    strands {time.time() - t1:.1f}s")
    bcov = bcov.astype(np.float32) / 255
    fcov = fcov.astype(np.float32) / 255
    bcol = lin(bcol) / np.maximum(bcov, 1e-3)[..., None]
    fcol = lin(fcol) / np.maximum(fcov, 1e-3)[..., None]
    # the hair mass under the strands (fills gaps with a darker interior tone)
    hsil = S.hair_sil
    under = H_ALB * 0.55 * (0.4 + 0.6 * GM.s("shadow", X, Y))[..., None] * (1 - 0.5 * sst(150, 330, Y))[..., None]
    back_body = sst(0.3, 0.7, g.blur(bcov, 1.8)) * hsil
    back_a = np.maximum(bcov, back_body)
    back_c = (bcol * bcov[..., None] + under * 0.7 * (back_a - bcov)[..., None]) / np.maximum(back_a, 1e-3)[..., None]
    out = over(out, back_c, back_a)
    subj_a = np.maximum(subj_a, back_a)
    # neck, body skin, clothing
    bodyskin = body_m * (1 - cloth_m) * (1 - face_m)
    out = over(out, skin, bodyskin)
    out = over(out, cloth, cloth_m)
    subj_a = np.maximum(subj_a, body_m)
    # ears (behind the face edge), then the face
    out = over(out, skin, ear_m * (1 - face_m))
    out = over(out, skin, face_m)
    subj_a = np.maximum(subj_a, np.maximum(face_m, ear_m))
    fmb = g.blur(face_m, 1.0)
    jm = np.clip(4 * fmb * (1 - fmb) * 1.6, 0, 1) * sst(128, 150, Y) * np.clip(1.25 - AX / 75, 0, 1)
    jm = g.blur(jm, 2.0) / max(float(g.blur(jm, 2.0).max()), 1e-6) if jm.max() > 0 else jm
    out = out * (1 - 0.9 * jm[..., None]) + g.blur(out, 2.6) * (0.9 * jm[..., None])
    out = np.maximum(out, g.blur(out, 7.0) * (0.62 * jm)[..., None])
    # brows
    bcv, btone = brow_layer(g)
    blit = np.clip(0.3 + 0.85 * np.clip((ndl + 0.2) / 1.2, 0, 1) * shadow, 0, 1.2)
    browc = lin([74, 55, 44]) * (btone ** 1.2)[..., None] * (blit * 1.15)[..., None] + spec[..., None] * 0.4
    out = over(out, browc, bcv * 0.88 * face_m)
    # hair shadow on the forehead just under the hairline (soft, plus the cast shadow already in the light)
    inner = poly_mask(g, hair_inner_poly(), 0.0)
    out *= (1 - 0.28 * np.clip(g.blur((1 - inner) * hsil, 2.5) - (1 - inner) * hsil, 0, 1) * face_m)[..., None]
    # front hair: strands plus a darker body under them where the mass is dense
    pw = 0.55 + 0.35 * vnoise(X, Y, 3.0, 61) + 0.25 * sst(-175, -225, Y)
    part = np.exp(-0.5 * ((X - PART_X - part_zig(Y)) / pw) ** 2) * sst(-153, -158, Y) * sst(-236, -226, Y)
    hcore = sst(0.02, 0.06, sample(GM.hair_phi, GM.hair_box, GM.hair_ppu, X, Y, cv2.INTER_LINEAR, 0.0))   # inside the mass, away from the silhouette
    front_body = np.maximum(sst(0.35, 0.75, g.blur(fcov, 1.6)), hcore * sst(0.05, 0.3, g.blur(fcov, 2.5))) * (1 - inner) * hsil
    tuck = 0
    front_body = front_body * (1 - 0.9 * part)
    out = over(out, lin([168, 124, 108]) * (0.35 + 0.65 * GM.s("shadow", X, Y))[..., None] * 0.8, part * 0.9)
    sdi = sdf(g, hair_inner_poly())
    hd = sst(-1.2, 4.0, -sdi + 2.0 * (vnoise(X, Y, 2.6, 71) - 0.5))
    hd = 1 - (1 - (0.4 + 0.6 * hd)) * sst(-60, -90, Y)          # only along the forehead hairline, not the hair framing the cheeks
    fcov = fcov * hd
    front_body = front_body * hd
    fa = np.maximum(fcov, front_body)
    fc = (fcol * fcov[..., None] + under * (np.maximum(fcov, front_body) - fcov)[..., None]) / np.maximum(np.maximum(fcov, front_body), 1e-3)[..., None]
    out = over(out, fc, fa)
    subj_a = np.maximum(subj_a, fa)
    # baby hairs and flyaways (fine, lit by the key and the rim)
    babya = babyc.astype(np.float32) / 255 * 0.3
    out = over(out, H_ALB * 2.2 * (0.5 + 0.8 * shadow)[..., None], babya)
    flya = flyc.astype(np.float32) / 255 * 0.36
    flycol = H_ALB * 3.0 + F32([0.04, 0.032, 0.026]) * (0.4 + sst(-40, 120, X))[..., None]
    out = over(out, flycol, flya)
    subj_a = np.maximum(subj_a, flya)
    print(f"    painted {g.W}x{g.H} in {time.time() - t0:.1f}s")
    return out, subj_a


def finish(out, subj_a, g):
    """tone curve on the subject only (the background stays exactly the page's dark)"""
    bg = background(g)
    a = np.clip(subj_a, 0, 1)[..., None]
    subj = (out - bg * (1 - a)) / np.maximum(a, 1e-3)
    subj = aces(subj * EXPOSURE)
    return bg * (1 - a) + subj * a


def render_lod(name, GM, scale=1.0):
    x0, y0, x1, y1, ppu = LOD[name]
    ppu *= scale
    g = Grid(x0, y0, x1, y1, ppu, PAD)
    if name == "face":
        # only a window around the head needs the expensive work; the rest is background and clothing
        w, (r0, r1, c0, c1) = Grid.window(g, -245, -290, 245, 360)
        out = background(g)
        cloth, cloth_m, body_m = cloth_layer(g)
        out = out * (1 - cloth_m[..., None]) + aces(cloth * EXPOSURE) * cloth_m[..., None]
        o, a = paint(w, GM)
        out[r0:r1, c0:c1] = finish(o, a, w)
    else:
        o, a = paint(g, GM)
        out = finish(o, a, g)
    p = int(round(PAD * ppu))
    rgb = out[p:g.H - p, p:g.W - p]
    alpha = None
    fe = FEATHER[name]
    if fe > 0:
        H_, W_ = rgb.shape[:2]
        yy = (np.arange(H_) + 0.5) / ppu
        xx = (np.arange(W_) + 0.5) / ppu
        ax = sst(0, fe, xx) * sst(0, fe, xx[::-1])
        ay = sst(0, fe, yy) * sst(0, fe, yy[::-1])
        alpha = np.outer(ay, ax).astype(np.float32)
    return rgb, alpha


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--preview", default="")
    ap.add_argument("--only", default="face,eyes,eyeR")
    ap.add_argument("--scale", type=float, default=1.0, help="ppu multiplier (previews; nothing is written to lab/)")
    a = ap.parse_args()
    prev = Path(a.preview) if a.preview else None
    if prev:
        prev.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    GM = GlobalMaps()
    for name in a.only.split(","):
        rgb, alpha = render_lod(name, GM, a.scale)
        img = to8(rgb)
        if alpha is not None:
            img = np.dstack([img, (alpha * 255 + 0.5).astype(np.uint8)])
        im = Image.fromarray(img)
        if prev:
            im.save(prev / f"{name}.png")
        if a.scale == 1.0:
            out = LAB / OUTNAME[name]
            im.save(out, quality=QUALITY[name], method=6)
            print(name, img.shape, f"{out.stat().st_size / 1024:.0f} KB")
        else:
            print(name, img.shape)
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
