"""'doodle' visual style (lever 'style', Max picked it 2026-12-10): the same plan, sets and camera
as the v6 cartoon, but people are stick figures and the picture is redrawn as wobbly pencil on
paper at 8 drawings a second (line boil). Pop-up text is drawn clean on top AFTER the pencil
pass, so it is never warped (the AI review blocks 'garbled text'); captions and cards are
burned in later by FFmpeg as before.

Prototype and samples: debug/styles/stylize.py, debug/styles/out/doodle_SAMPLE.mp4.
"""
import math

import cv2
import numpy as np

from . import kit
from .kit import H, W

STEP_FPS = 8                                   # drawings per second ("on fours" at 30 fps)
PAPER = np.array([228, 239, 246], np.float32)   # BGR of #f6efe4
INK_BGR = np.array([55, 40, 40], np.float32)
INK = "#1d1a2b"

_GRID = {}
_GRAIN = {}


def _grid():
    if "xy" not in _GRID:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        _GRID["xy"] = (xx, yy)
    return _GRID["xy"]


def _grain(seed):
    if seed not in _GRAIN:
        g = np.random.default_rng(seed).standard_normal((H, W)).astype(np.float32)
        _GRAIN.clear()                          # one video at a time: keep memory flat
        _GRAIN[seed] = cv2.GaussianBlur(g, (0, 0), 0.8)
    return _GRAIN[seed]


def _edges(img):
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    e = cv2.Canny(img, 18, 50)
    e |= (gray < 60).astype(np.uint8) * 255      # the ink outlines themselves
    return e


def post(img, step, seed):
    """BGR uint8 frame -> pencil-on-paper. A fresh smooth wobble every step = line boil."""
    rng = np.random.default_rng(seed * 1000 + step)
    e = cv2.dilate(_edges(img), np.ones((2, 2), np.uint8))
    dx = cv2.GaussianBlur(rng.standard_normal((H // 8, W // 8)).astype(np.float32), (0, 0), 1.5)
    dy = cv2.GaussianBlur(rng.standard_normal((H // 8, W // 8)).astype(np.float32), (0, 0), 1.5)
    xx, yy = _grid()
    lines = cv2.remap(e, xx + cv2.resize(dx, (W, H)) * 9, yy + cv2.resize(dy, (W, H)) * 9,
                      cv2.INTER_LINEAR).astype(np.float32) / 255
    # marker fills: washed toward paper and nudged off the lines (misregistered)
    col = cv2.GaussianBlur(img.astype(np.float32), (0, 0), 3)
    col = PAPER + (col - PAPER) * 0.5
    col = np.roll(col, (6, -5), axis=(0, 1))
    paper = col * (1 + 0.035 * _grain(seed)[..., None])
    a = lines[..., None] * 0.9
    return np.clip(paper * (1 - a) + INK_BGR * a, 0, 255).astype(np.uint8)


def jitter(img, step, seed):
    """Stop-motion: the whole drawing shifts a hair each step."""
    rng = np.random.default_rng(seed + step)
    M = np.float32([[1, 0, rng.uniform(-2, 2)], [0, 1, rng.uniform(-2, 2)]])
    return cv2.warpAffine(img, M, (W, H), borderMode=cv2.BORDER_REPLICATE)


def _mouth(ctx, hy, mood, talk):
    _, m = kit.MOODS.get(mood, kit.MOODS["neutral"])
    if m == "o" or talk > 0.5:
        kit.ellipse(ctx, 4, hy + 24, 8, 10)
        kit.stroke(ctx, 5, INK)
        return
    bend = {"smile": 8, "grin": 6, "frown": -8}.get(m, 0)   # neutral/flat = a flat line, never a grin
    ctx.move_to(-10, hy + 22)
    ctx.curve_to(-2, hy + 22 + bend, 10, hy + 22 + bend, 18, hy + 22)
    kit.stroke(ctx, 6, INK)


def stick_person(ctx, x, y, s=1.0, role="man", face=1, mood="neutral", talk=0.0, look=(0, 0), la=10, ra=10,
                 walk=None, hold=None, t=0.0, tilt=0.0, sweat=False, wink=False, tint=0, lean=0.0):
    """Drop-in for kit.person (same signature, feet at (x, y)). A stick figure with a role cue.
    Suspects and convicts stay faceless (shadow head, eyes only), as in v6."""
    spec = kit.ROLES.get(role, kit.ROLES["man"])
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(s * face, s)
    LEG = 190
    bob = abs(math.sin(walk)) * 8 if walk is not None else math.sin(t * 2.2 + tint) * 1.5
    hip = -LEG - bob
    sw = math.sin(walk) * 0.42 if walk is not None else 0.0
    for side, a in ((-1, sw), (1, -sw)):
        ctx.move_to(0, hip)
        ctx.line_to(side * 6 + math.sin(a) * LEG, hip + math.cos(a) * LEG)
    ctx.translate(0, -bob)
    ctx.rotate(lean)
    neck = hip - 175
    ctx.move_to(0, hip)
    ctx.line_to(0, neck)
    arm_y = neck + 30
    for side, ang in ((-1, la), (1, ra)):
        r = math.radians(ang)
        ex, ey = side * (55 + 25 * math.sin(r)), arm_y + 70 * math.cos(r)
        ctx.move_to(0, arm_y)
        ctx.line_to(ex, ey)
        ctx.line_to(ex + side * 30, ey + 55 - talk * 20)
    kit.stroke(ctx, 9, INK)
    hr = 52
    hy = neck - hr
    hair = spec.get("hair")
    if hair == "long":                                   # long hair falls behind the head
        for k in (-1, 1):
            ctx.move_to(k * 40, hy - 30)
            ctx.curve_to(k * 70, hy + 10, k * 62, hy + 50, k * 50, hy + 78)
        kit.stroke(ctx, 8, INK)
    kit.ellipse(ctx, 0, hy, hr, hr)
    kit.fill(ctx, "#ffffff", ow=8, oc=INK)
    if spec.get("shadow"):
        kit.ellipse(ctx, 0, hy, hr, hr)
        kit.fill(ctx, "#3a3550", ow=8, oc=INK)
        for ex in (-16, 18):
            kit.ellipse(ctx, ex + 6, hy - 6, 7, 4)
            kit.fill(ctx, "#f2f2f2", ow=0)
    else:
        lx, ly = look
        for ex in (-14, 20):
            kit.ellipse(ctx, ex + lx * 4, hy - 8 + ly * 3, 5, 6)
            kit.fill(ctx, INK, ow=0)
        if spec.get("glasses") or hair in ("grey_sides", "grey_bun"):
            for ex in (-14, 20):
                kit.ellipse(ctx, ex + lx * 4, hy - 8 + ly * 3, 15, 13)
                kit.stroke(ctx, 4, INK)
        _mouth(ctx, hy, mood, talk)
    if hair in ("short", "grey_sides", "grey_bun") and not spec.get("hat"):
        ctx.move_to(-48, hy - 18)
        ctx.curve_to(-30, hy - 70, 30, hy - 70, 48, hy - 18)
        kit.stroke(ctx, 7, INK)
        if hair == "grey_bun":
            kit.ellipse(ctx, 0, hy - 62, 18, 14)
            kit.fill(ctx, "#cfcfcf", ow=6, oc=INK)
    if role == "detective":
        kit.poly(ctx, [(-85, hy - 38), (85, hy - 38), (70, hy - 48), (-70, hy - 48)])
        kit.fill(ctx, "#8a5a3b", ow=7, oc=INK)
        kit.rrect(ctx, -48, hy - 95, 96, 50, 14)
        kit.fill(ctx, "#8a5a3b", ow=7, oc=INK)
    elif role in ("police", "officer"):
        kit.rrect(ctx, -58, hy - 82, 116, 38, 10)
        kit.fill(ctx, "#2b3f7a", ow=7, oc=INK)
        kit.poly(ctx, [(-60, hy - 44), (75, hy - 44), (80, hy - 34), (-60, hy - 34)])
        kit.fill(ctx, INK, ow=0)
    elif role == "judge":
        for k in range(-2, 3):
            kit.ellipse(ctx, k * 24, hy - 46, 18, 18)
            kit.fill(ctx, "#f2f2f2", ow=6, oc=INK)
    elif role == "reporter":
        kit.rrect(ctx, 52, arm_y + 40, 22, 40, 6)
        kit.fill(ctx, "#2b2b2b", ow=5, oc=INK)
    elif role == "forensic":
        kit.rrect(ctx, -30, neck + 10, 60, 120, 10)       # white coat panel
        kit.fill(ctx, "#ffffff", ow=6, oc=INK)
    ctx.restore()


def grab(surf):
    """BGR copy of a cairo ARGB32 surface."""
    surf.flush()
    return np.ndarray((H, surf.get_stride() // 4, 4), np.uint8, buffer=surf.get_data())[:, :W, :3].copy()


def paste(surf, bgr):
    """Write a BGR frame into a cairo ARGB32 surface (opaque)."""
    surf.flush()
    a = np.ndarray((H, surf.get_stride() // 4, 4), np.uint8, buffer=surf.get_data())
    a[:, :W, :3] = bgr
    a[:, :W, 3] = 255
    surf.mark_dirty()
