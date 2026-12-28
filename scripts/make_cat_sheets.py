r"""Turn the 18 single-pose cat references into animated sprite sheets (cut-out / skinned puppet animation).

  python scripts\make_cat_sheets.py            # needs numpy, opencv-python and Pillow (only needed when you regenerate)

Input : art/cat_references/reference_cat_<agent>.png  (one front-facing pose per cat, transparent background)
Output: web/public/sprites/cats/cat_<agent>.png  (8 columns x 10 rows of 192 x 192 cells) and manifest.json

How it works: the reference is warped by a soft 2D skeleton (head, tail, two arms, two feet, torso) with a small motion
cycle per animation. Nothing is repainted, so the cat always looks exactly like its reference. Limits: one view only (the
reference faces the viewer), no closed eyes, no new poses. Cats that sit, meet, count or stamp are cut at the waist and
are meant to be drawn BEHIND a desk, table or counter that hides the cut edge (sleeping shows only the head).
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

CELL, COLS, BODY_H = 192, 8, 140
FEET_Y, CUT_Y = 180, 152            # cell row of the feet (full-body animations) / of the desk-top cut line
CUT_V = {"cut": 0.70, "sleep": 0.235}   # where the sprite is cut, as a fraction of the cat's height from the top
OUTLINE, GOLD, PINK = (59, 51, 80), (243, 203, 120), (245, 154, 178)
ANIMS = [("idle_stand", 4, 4, "full"), ("walk", 8, 10, "full"), ("sit_idle", 4, 4, "cut"), ("sit_type", 6, 8, "cut"),
         ("sit_wait", 6, 5, "cut"), ("sit_sleep", 4, 2, "sleep"), ("meeting_listen", 4, 4, "cut"),
         ("meeting_talk", 6, 8, "cut"), ("count_coins", 6, 6, "cut"), ("stamp_paper", 6, 7, "cut")]
PIVOT = {"head": (0.55, 0.45), "tail": (0.28, 0.75), "armL": (0.31, 0.52), "armR": (0.77, 0.52), "footL": (0.45, 0.8), "footR": (0.70, 0.8)}
AGENTS = ["stats_collector", "odds_clerk", "schedule_clerk", "fact_clerk", "analyst", "skeptic", "control_coin", "bettor_shopper",
          "bettor_shopper_spread", "bettor_shopper_total", "bettor_sides", "head_of_desk", "risk_officer", "api_budget_officer",
          "bankroll_manager", "bet_recorder", "grader", "auditor"]


def sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def gauss(u, v, cu, cv, su, sv):
    return np.exp(-(((u - cu) / su) ** 2 + ((v - cv) / sv) ** 2))


def weights(u, v):
    head = sstep(0.50, 0.42, v)
    tail = sstep(0.30, 0.12, u) * sstep(0.40, 0.48, v) * sstep(0.95, 0.85, v) * (1 - head)
    armL = gauss(u, v, 0.30, 0.66, 0.07, 0.11) * (1 - head)
    armR = gauss(u, v, 0.78, 0.66, 0.07, 0.11) * (1 - head)
    low = sstep(0.78, 0.86, v)
    footL = low * sstep(0.60, 0.45, u)
    footR = low * sstep(0.45, 0.60, u)
    ws = {"head": head, "tail": tail, "armL": armL, "armR": armR, "footL": footL, "footR": footR}
    tot = sum(ws.values())
    scale = np.where(tot > 1, 1 / np.maximum(tot, 1e-6), 1)
    return {k: w * scale for k, w in ws.items()}


class Cat:
    def __init__(self, path: Path):
        im = np.asarray(Image.open(path).convert("RGBA"), dtype=np.float32) / 255.0
        ys, xs = np.where(im[..., 3] > 0.05)
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        self.bw, self.bh = x1 - x0, y1 - y0
        m = 40
        canvas = np.zeros((self.bh + 2 * m, self.bw + 2 * m, 4), np.float32)
        crop = im[y0:y1, x0:x1].copy()
        crop[..., :3] *= crop[..., 3:4]                       # premultiply
        canvas[m:m + self.bh, m:m + self.bw] = crop
        k = 2 * BODY_H / self.bh                              # 1 working px = half a cell px
        self.A = cv2.resize(canvas, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
        self.m, self.w, self.h = m * k, self.bw * k, self.bh * k


def rot(x, y, deg):
    t = math.radians(deg)
    c, s = math.cos(t), math.sin(t)
    return c * x - s * y, s * x + c * y


def skin_displacement(cat: Cat, x, y, tf):
    u, v = (x - cat.m) / cat.w, (y - cat.m) / cat.h
    W = weights(u, v)
    dx, dy = np.zeros_like(x), np.zeros_like(x)
    for name, (th, tx, ty) in tf.items():
        if name not in W or (th == 0 and tx == 0 and ty == 0):
            continue
        cx, cy = cat.m + PIVOT[name][0] * cat.w, cat.m + PIVOT[name][1] * cat.h
        rx, ry = rot(x - cx, y - cy, th)
        dx += W[name] * (rx + cx + 2 * tx - x)
        dy += W[name] * (ry + cy + 2 * ty - y)
    return dx, dy


def render(cat: Cat, kind: str, g: dict, tf: dict) -> np.ndarray:
    """One frame, premultiplied float RGBA at 2x cell size, then returned at cell size."""
    N = CELL * 2
    X, Y = np.meshgrid(np.arange(N, dtype=np.float32), np.arange(N, dtype=np.float32))
    cutv = CUT_V.get(kind)
    yref = cat.m + (cat.h if cutv is None else cutv * cat.h)
    anchor = FEET_Y if cutv is None else CUT_Y
    a0x = X - CELL + cat.m + cat.w / 2
    a0y = Y - 2 * anchor + yref
    gx, gy = cat.m + cat.w / 2, yref                          # global transform about the feet or the cut line
    sy = g.get("sy", 1.0)
    px, py = rot(a0x - gx - 2 * g.get("dx", 0), a0y - gy - 2 * g.get("dy", 0), -g.get("lean", 0))
    px, py = gx + px, gy + py / sy
    sx_, sy_ = px.copy(), py.copy()
    for _ in range(3):
        dx, dy = skin_displacement(cat, sx_, sy_, tf)
        sx_, sy_ = px - dx, py - dy
    out = cv2.remap(cat.A, sx_.astype(np.float32), sy_.astype(np.float32), cv2.INTER_LINEAR,
                    borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    if cutv is not None:
        out *= np.clip((cat.m + cutv * cat.h - sy_) / 2 + 0.5, 0, 1)[..., None]
    return cv2.resize(out, (CELL, CELL), interpolation=cv2.INTER_AREA)


def hand_cell(cat: Cat, kind: str, g: dict, tf: dict, joint: str, u: float, v: float) -> tuple[float, float]:
    """Cell position of a source point after the joint and global transforms (forward map)."""
    x, y = cat.m + u * cat.w, cat.m + v * cat.h
    th, tx, ty = tf.get(joint, (0, 0, 0))
    cx, cy = cat.m + PIVOT[joint][0] * cat.w, cat.m + PIVOT[joint][1] * cat.h
    rx, ry = rot(x - cx, y - cy, th)
    x, y = rx + cx + 2 * tx, ry + cy + 2 * ty
    yref = cat.m + CUT_V.get(kind, 1.0) * cat.h if kind in CUT_V else cat.m + cat.h
    gx = cat.m + cat.w / 2
    qx, qy = rot(x - gx, (y - yref) * g.get("sy", 1.0), g.get("lean", 0))
    anchor = CUT_Y if kind in CUT_V else FEET_Y
    return CELL / 2 + qx / 2 + g.get("dx", 0), anchor + qy / 2 + g.get("dy", 0)


def prop(fn) -> Image.Image:
    S = 4
    im = Image.new("RGBA", (CELL * S, CELL * S), (0, 0, 0, 0))
    fn(ImageDraw.Draw(im), S)
    return im.resize((CELL, CELL), Image.LANCZOS)


def coin_prop(i: int, n: int):
    ph = 2 * math.pi * i / n
    cx, cy = CELL / 2 + 26 * math.cos(ph), 140 - 16 * abs(math.sin(ph))
    wd = max(2.5, 6.5 * abs(math.cos(ph * 2)))
    def draw(d, S):
        d.ellipse([(cx - wd) * S, (cy - 6.5) * S, (cx + wd) * S, (cy + 6.5) * S], fill=GOLD, outline=OUTLINE, width=2 * S)
    return prop(draw)


def stamp_prop(pos: tuple[float, float]):
    x, y = pos
    def draw(d, S):
        d.rounded_rectangle([(x - 5) * S, (y - 15) * S, (x + 5) * S, (y - 6) * S], 3 * S, fill=PINK, outline=OUTLINE, width=2 * S)
        d.rectangle([(x - 8) * S, (y - 6) * S, (x + 8) * S, (y - 1) * S], fill=OUTLINE)
    return prop(draw)


def params(name: str, i: int, n: int):
    ph = 2 * math.pi * i / n
    s, c = math.sin(ph), math.cos(ph)
    g: dict = {}
    tf: dict = {}
    if name == "idle_stand":
        g = {"sy": 1 + 0.012 * s}
        tf = {"head": (1.5 * math.sin(ph + 1), 0, -1.0 * s), "tail": (8 * s, 0, 0)}
    elif name == "walk":
        a = abs(s)
        g = {"dy": -3.5 * a, "lean": 2.0 * s, "sy": 1 + 0.02 * (a - 0.6)}
        tf = {"footL": (0, 2 * s, -6 * max(0, s)), "footR": (0, -2 * s, -6 * max(0, -s)), "armL": (10 * s, 0, 0), "armR": (-10 * s, 0, 0),
              "head": (-2 * s, 0, -0.5), "tail": (12 * c, 0, 0)}
    elif name == "sit_idle":
        g = {"sy": 1 + 0.01 * s}
        tf = {"head": (1.0 * math.sin(ph + 1), 0, -0.8 * s), "tail": (5 * s, 0, 0)}
    elif name == "sit_type":
        tf = {"armL": (4 * s, 0, -3 * max(0, s)), "armR": (-4 * s, 0, -3 * max(0, -s)),
              "head": (2.5 * math.sin(2 * ph), 0, 0.8 * math.sin(2 * ph)), "tail": (4 * s, 0, 0)}
    elif name == "sit_wait":
        g = {"sy": 1 + 0.008 * s}
        tf = {"head": (7 * s, 2 * s, 0), "armR": (-10 - 6 * math.sin(3 * ph), 0, -2 * abs(math.sin(3 * ph))), "tail": (6 * s, 0, 0)}
    elif name == "sit_sleep":
        g = {"sy": 1 + 0.015 * s}
        tf = {"head": (0, 0, 1.2 * s)}
    elif name == "meeting_listen":
        tf = {"head": (2 * s, 0, 1.5 * s), "tail": (4 * s, 0, 0)}
    elif name == "meeting_talk":
        tf = {"head": (4 * math.sin(2 * ph), 0, -1.2 * abs(math.sin(2 * ph))), "armR": (-10 - 22 * (0.5 + 0.5 * s), 0, -3 * (0.5 + 0.5 * s)), "tail": (5 * s, 0, 0)}
    elif name == "count_coins":
        g = {"dy": -0.6 * abs(s)}
        tf = {"armL": (6 * s, 0, -3 * max(0, s)), "armR": (-6 * s, 0, -3 * max(0, -s)), "head": (2 * s, 0, 0)}
    elif name == "stamp_paper":
        up = [0, 0.6, 1.0, 0.7, 0.0, 0.0][i % 6]               # raise, hold, slam, rest
        g = {"sy": 1 - 0.03 * (1 if i == 4 else 0)}
        tf = {"armR": (-34 * up, 0, -9 * up), "head": (-2 * up, 0, 0)}
    return g, tf


def make_sheet(cat: Cat) -> Image.Image:
    sheet = Image.new("RGBA", (COLS * CELL, len(ANIMS) * CELL), (0, 0, 0, 0))
    for r, (name, n, _fps, kind) in enumerate(ANIMS):
        for i in range(n):
            g, tf = params(name, i, n)
            f = render(cat, kind, g, tf)
            a = f[..., 3:4]
            rgb = np.where(a > 1e-4, f[..., :3] / np.maximum(a, 1e-4), 0)
            img = Image.fromarray((np.clip(np.concatenate([rgb, a], -1), 0, 1) * 255).astype(np.uint8), "RGBA")
            if name == "count_coins":
                img.alpha_composite(coin_prop(i, n))
            if name == "stamp_paper":
                img.alpha_composite(stamp_prop(hand_cell(cat, kind, g, tf, "armR", 0.78, 0.70)))
            sheet.paste(img, (i * CELL, r * CELL))
    return sheet


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    ap = argparse.ArgumentParser()
    ap.add_argument("--refs", default=str(root / "art" / "cat_references"))
    ap.add_argument("--out", default=str(root / "web" / "public" / "sprites" / "cats"))
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for agent in a.only or AGENTS:
        sheet = make_sheet(Cat(Path(a.refs) / f"reference_cat_{agent}.png"))
        sheet.save(out / f"cat_{agent}.png", optimize=True)
        print("wrote", f"cat_{agent}.png", sheet.size)
    manifest = {"cell": CELL, "columns": COLS, "feet_anchor": [CELL // 2, FEET_Y], "cut_anchor": [CELL // 2, CUT_Y],
                "body_height_px": BODY_H, "view": "front (SE); mirror horizontally for the other direction",
                "animations": {n: {"row": r, "frames": f, "fps": fps, "anchor": "feet" if k == "full" else "cut"} for r, (n, f, fps, k) in enumerate(ANIMS)},
                "agents": AGENTS}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("wrote manifest.json")


if __name__ == "__main__":
    main()
