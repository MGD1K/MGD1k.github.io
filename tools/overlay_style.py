"""One drawing style for human labels, shared by every generated preview.

gland  = ember fill (70 %) + a light ember edge (only at >= 640 px wide, where it is visible)
eyelid = violet stroke + a faint violet wash
base   = infrared image dimmed to 70 % so the labels keep contrast on bright tissue
"""
import numpy as np
from PIL import Image, ImageFilter

EMBER = np.array([255, 122, 69], np.float32)
EMBER_EDGE = np.array([255, 179, 143], np.float32)
VIOLET = np.array([167, 155, 255], np.float32)
CYAN = np.array([61, 214, 245], np.float32)


def edge(mask_l, width):
    """Binary-ish edge band of a grayscale mask, as float 0..1."""
    k = 2 * width + 1
    dil = np.array(mask_l.filter(ImageFilter.MaxFilter(k)), np.float32)
    ero = np.array(mask_l.filter(ImageFilter.MinFilter(k)), np.float32)
    return np.clip(dil - ero, 0, 255) / 255.0


def overlay(ir_l, gland_l, lid_l, base_gain=0.7, gland_alpha=0.7, lid_fill=0.07):
    """Return an RGB PIL image with the standard human-label overlay."""
    w = ir_l.width
    base = np.stack([np.array(ir_l, np.float32)] * 3, -1) * base_gain
    ga = np.array(gland_l, np.float32)[..., None] / 255.0
    la = np.array(lid_l, np.float32)[..., None] / 255.0
    lid_w = 1 if w < 480 else (2 if w < 1100 else 3)
    le = edge(lid_l, lid_w)[..., None]
    base = base * (1 - lid_fill * la) + VIOLET * lid_fill * la
    base = base * (1 - gland_alpha * ga) + EMBER * gland_alpha * ga
    if w >= 640:
        ge = edge(gland_l, 1)[..., None]
        base = base * (1 - 0.55 * ge) + EMBER_EDGE * 0.55 * ge
    base = base * (1 - 0.95 * le) + VIOLET * 0.95 * le
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))


def outline(ir_l, gland_l, lid_l, base_gain=0.8):
    """Outline-only style used by the loupe (precision view)."""
    w = ir_l.width
    base = np.stack([np.array(ir_l, np.float32)] * 3, -1) * base_gain
    ga = np.array(gland_l, np.float32)[..., None] / 255.0
    ge = edge(gland_l, 1)[..., None]
    le = edge(lid_l, 2 if w >= 1100 else 1)[..., None]
    base = base * (1 - 0.22 * ga) + EMBER * 0.22 * ga
    base = base * (1 - ge) + EMBER * ge
    base = base * (1 - 0.95 * le) + VIOLET * 0.95 * le
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))
