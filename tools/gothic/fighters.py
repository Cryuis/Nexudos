"""The hero with a sword, the guards in a fight, and everything that hunts on the island.

    python tools/gothic/fighters.py            all of them, several minutes
    python tools/gothic/fighters.py wolf ...   only some: sword icon guard watchman
                                               spearman sentry wolf
                                               werewolf aswang zombie zombie_old

They are posable figures like hero.py and villagers.py. Lengths and points are as there:
(forward, to the right, up). Every sheet has 8 facings down, in the order front,
front-left, left, back-left, back, back-right, right, front-right, like the hero's.
The JSON beside a sheet says where the blade or the eyes are in each picture.
"""

import json
import math
from pathlib import Path
import sys

import cv2
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import hero  # noqa: E402
import villagers  # noqa: E402
from hero import (  # noqa: E402
    BELT, CLOTH, CLOTH2, DARK, EDGE, GOLD, HAIR, HIP, LEATHER, RED, SKIN, STEEL, TRIM, WOOD,
    Figure, bend, turn, unit, vec,
)

ROOT = Path(__file__).resolve().parents[2]
CHAR = ROOT / "assets/char"
FOES = CHAR / "foes"
# The part of a 128 x 128 picture that a sheet of monsters keeps; the feet are at FOOT.
CUT = (4, 12, 120, 116)
RAISED = 10  # they are drawn this much higher than others, to leave room to fall
FEET = 116 - RAISED
FOOT = (64 - CUT[0], FEET - CUT[1])
UP = vec(0, 0, 1)
# What a pose may also say: a turn of the whole figure, a fall, the mouth and the head.
MORE = {"spin": 0, "tip": 0, "drop": 0, "jaw": 0, "loll": 0}


def draw(figures, colors):
    return hero.render(figures, finish=lambda tiny: hero._finish(tiny, colors, FEET))


def blend(keys, t):
    return hero.blend(tuple((at, {**MORE, **pose}) for at, pose in keys), t)


class Actor(Figure):
    """A figure that can also leap, turn round and fall over as a whole."""

    def __init__(self, row, size, materials, root=None, shift=(0, 0, 0)):
        super().__init__(row, size, materials)
        self.root = np.eye(3) if root is None else root
        self.shift = vec(*shift) + vec(0, 0, RAISED / 0.8660 / size)

    def place(self, point):
        return self.root @ np.asarray(point, float) + self.shift

    def cone(self, material, a, ra, b, rb, melt=2.0):
        super().cone(material, self.place(a), ra, self.place(b), rb, melt)

    def egg(self, material, center, radii, frame, melt=2.0):
        super().egg(material, self.place(center), radii, self.root @ frame, melt)

    def on_screen(self, point):
        return super().on_screen(self.place(point))


# ---------------------------------------------------------------------------- the sword
def kampilan(fig, hand, along, flat, scale=1.0, tassel=vec(0, 0, -1)):
    """The long sword of the islands: a blade that widens to its point, a hilt of dark
    wood bound with gold, its end carved like an open jaw, and a red tassel."""
    along = unit(along)
    side = unit(flat - along * (flat @ along))  # the way the edge looks
    thick = np.cross(along, side)
    frame = np.stack((thick, side, along), 1)
    if np.linalg.det(frame) < 0:
        frame[:, 0] *= -1
    k = scale

    def at(u, v=0.0):
        return hand + along * u * k + side * v * k

    for i in range(9):
        t = i / 8
        wide = (1.35 + 1.25 * t ** 1.5)
        fig.egg(STEEL, at(6.5 + 25.5 * t, 0.35 * t), (0.62 * k, wide * k, 3.6 * k), frame, 1.2 * k)
    fig.egg(STEEL, at(35.2, 1.3), (0.5 * k, 1.3 * k, 3.2 * k), frame, 1.6 * k)
    fig.cone(DARK, at(5, -0.1), 0.66 * k, at(27, 0.0), 0.66 * k, 0)  # the groove
    fig.cone(GOLD, at(3.1, -3.3), 0.95 * k, at(3.1, 3.3), 0.95 * k, 0.4)
    fig.egg(GOLD, at(3.1, -3.8), (1.2 * k,) * 3, np.eye(3), 0)
    fig.egg(GOLD, at(3.1, 3.8), (1.2 * k,) * 3, np.eye(3), 0)
    fig.cone(WOOD, at(2.4), 1.15 * k, at(-4.2), 1.25 * k, 0)
    for u in (1.0, -1.4, -3.4):
        fig.cone(GOLD, at(u), 1.42 * k, at(u - 0.35), 1.42 * k, 0)
    fig.cone(WOOD, at(-4.0), 1.4 * k, at(-7.4, 2.5), 0.95 * k, 0.8)
    fig.cone(WOOD, at(-4.0), 1.4 * k, at(-6.6, -2.3), 0.85 * k, 0.8)
    fig.egg(GOLD, at(-7.6, 2.7), (1.0 * k,) * 3, np.eye(3), 0)
    fig.cone(RED, at(-5.6, 0.4), 1.0 * k, at(-5.6, 0.4) + tassel * 5.0 * k, 1.35 * k, 0.5)


# ---------------------------------------------------------------- the hero and his sword
SWORD_MOVES = {
    "ready": 8, "walk": 8, "slash": 10, "backhand": 10, "thrust": 10, "overhead": 12, "spin": 14,
    "fall": 8,
}
WIDE = {"right_foot": (-6, 8.5, 0), "left_foot": (8, -8, 0)}
GUARD = {"right": (13, 13, 42), "blade": (0.62, 0.05, 0.78), "left": (9, -14, 44),
         "right_foot": (-5, 7.6, 0), "left_foot": (6, -7.4, 0), "twist": 10, "lean": 5}
SLASH = (
    (0, GUARD),
    (2.6, {"right": (-9, 23, 60), "blade": (-0.75, 0.45, 0.48), "left": (15, -11, 50), "twist": 48, "lean": 1,
           "hips": (-3, 0, -2), **WIDE}),
    (4.0, {"right": (11, 25, 56), "blade": (0.50, 0.86, 0.10), "left": (8, -16, 47), "twist": 16, "lean": 8,
           "hips": (1, 0, -3), **WIDE}),
    (5.0, {"right": (25, 6, 50), "blade": (0.97, -0.10, -0.06), "left": (0, -19, 46), "twist": -16, "lean": 13,
           "hips": (4, 0, -4), "right_foot": (-8, 9, 0), "left_foot": (12, -8, 0)}),
    (6.2, {"right": (16, -14, 44), "blade": (0.18, -0.96, -0.20), "left": (-6, -20, 45), "twist": -50, "lean": 13,
           "hips": (4, 0, -4), "right_foot": (-8, 9, 0), "left_foot": (12, -8, 0)}),
    (7.6, {"right": (11, -15, 43), "blade": (-0.28, -0.92, -0.20), "left": (-6, -19, 45), "twist": -54, "lean": 11,
           "hips": (3, 0, -3), "right_foot": (-8, 9, 0), "left_foot": (12, -8, 0)}),
    (10, GUARD),
)
BACKHAND = (
    (0, GUARD),
    (2.6, {"right": (7, -15, 54), "blade": (-0.45, -0.80, 0.40), "left": (4, -18, 44), "twist": -46, "lean": 4,
           "hips": (-1, 0, -2), **WIDE}),
    (4.0, {"right": (22, -7, 52), "blade": (0.74, -0.66, 0.12), "left": (-3, -18, 46), "twist": -18, "lean": 9,
           "hips": (2, 0, -3), "right_foot": (4, 9, 0), "left_foot": (2, -8, 0)}),
    (5.0, {"right": (26, 9, 52), "blade": (0.95, 0.30, 0.08), "left": (-6, -17, 48), "twist": 10, "lean": 10,
           "hips": (4, 0, -3), "right_foot": (11, 9, 0), "left_foot": (-6, -8, 0)}),
    (6.2, {"right": (10, 26, 52), "blade": (0.10, 0.98, 0.14), "left": (6, -16, 50), "twist": 44, "lean": 7,
           "hips": (4, 0, -3), "right_foot": (12, 9, 0), "left_foot": (-7, -8, 0)}),
    (7.6, {"right": (3, 26, 53), "blade": (-0.30, 0.94, 0.16), "left": (9, -15, 50), "twist": 50, "lean": 5,
           "hips": (3, 0, -2), "right_foot": (12, 9, 0), "left_foot": (-7, -8, 0)}),
    (10, GUARD),
)
THRUST = (
    (0, GUARD),
    (3.0, {"right": (-10, 17, 50), "blade": (0.99, -0.04, 0.10), "left": (20, -9, 52), "twist": 44, "lean": -3,
           "hips": (-6, 0, -4), "right_foot": (-11, 8, 0), "left_foot": (6, -8, 0)}),
    (4.6, {"right": (30, 3, 54), "blade": (0.995, -0.02, 0.02), "left": (-8, -18, 50), "twist": -36, "lean": 20,
           "hips": (9, 0, -8), "right_foot": (-15, 8, 0), "left_foot": (19, -7, 0)}),
    (6.6, {"right": (31, 2, 54), "blade": (0.995, -0.02, 0.00), "left": (-8, -18, 50), "twist": -38, "lean": 21,
           "hips": (9, 0, -8), "right_foot": (-15, 8, 0), "left_foot": (19, -7, 0)}),
    (10, GUARD),
)
OVERHEAD = (
    (0, GUARD),
    (4.0, {"right": (-1, 7, 82), "blade": (-0.80, 0.05, 0.58), "left": (4, -3, 80), "twist": 10, "lean": -11,
           "hips": (-3, 0, 1), "nod": -6, "right_foot": (-8, 8, 0), "left_foot": (6, -8, 3)}),
    (5.4, {"right": (19, 4, 70), "blade": (0.55, 0.02, 0.83), "left": (16, -4, 66), "twist": 0, "lean": 8,
           "hips": (3, 0, -1), "right_foot": (-9, 8, 0), "left_foot": (12, -8, 1)}),
    (6.4, {"right": (26, 1, 38), "blade": (0.88, 0, -0.47), "left": (22, -6, 38), "twist": -10, "lean": 33,
           "hips": (6, 0, -9), "nod": 8, "right_foot": (-12, 8, 0), "left_foot": (17, -8, 0)}),
    (8.4, {"right": (25, 1, 34), "blade": (0.86, 0, -0.51), "left": (21, -6, 34), "twist": -10, "lean": 35,
           "hips": (6, 0, -10), "nod": 8, "right_foot": (-12, 8, 0), "left_foot": (17, -8, 0)}),
    (12, GUARD),
)
SPIN = (
    (0, GUARD),
    (2.6, {"right": (-4, 24, 50), "blade": (-0.60, 0.79, 0.12), "left": (12, -10, 50), "twist": 46, "lean": 4,
           "hips": (0, 0, -6), "spin": -35, **WIDE}),
    (6.0, {"right": (14, 24, 50), "blade": (0.34, 0.94, 0.02), "left": (4, -22, 52), "twist": 16, "lean": 8,
           "hips": (1, 0, -5), "spin": 120, "right_foot": (-4, 8, 3), "left_foot": (5, -7, 0)}),
    (9.4, {"right": (15, 23, 48), "blade": (0.40, 0.91, -0.04), "left": (3, -22, 52), "twist": 10, "lean": 9,
           "hips": (1, 0, -5), "spin": 330, "right_foot": (5, 8, 0), "left_foot": (-4, -7, 3)}),
    (11, {"right": (20, 10, 44), "blade": (0.85, 0.45, -0.20), "left": (-2, -20, 48), "twist": -14, "lean": 13,
          "hips": (3, 0, -6), "spin": 360, **WIDE}),
    (14, {**GUARD, "spin": 360}),
)
FALL = (
    (0, {**GUARD, "tip": 0, "drop": 0}),
    (2, {"right": (14, 19, 36), "blade": (0.7, 0.6, -0.3), "left": (16, -12, 52), "lean": 24, "nod": 14,
         "hips": (-3, 0, -9), "tip": 0, "drop": 0, **WIDE}),
    (4, {"right": (10, 24, 30), "blade": (0.5, 0.8, -0.2), "left": (10, -22, 40), "lean": -8, "nod": -14,
         "hips": (-6, 0, -15), "tip": 30, "drop": 0, **WIDE}),
    (6.4, {"right": (4, 28, 44), "blade": (0.3, 0.9, 0.1), "left": (2, -28, 50), "lean": -4, "nod": -10,
           "hips": (0, 0, -3), "tip": 86, "drop": 7, "right_foot": (2, 9, 2), "left_foot": (4, -9, 5)}),
    (8, {"right": (0, 28, 44), "blade": (0.1, 0.95, 0.1), "left": (0, -28, 50), "lean": -2, "nod": -8,
         "hips": (0, 0, -2), "tip": 88, "drop": 7, "right_foot": (1, 9, 1), "left_foot": (2, -9, 3)}),
)


def sword_pose(move, frame):
    if move == "ready":
        breath = 0.5 - 0.5 * math.cos(2 * math.pi * frame / SWORD_MOVES["ready"])
        return blend(((0, GUARD), (1, {**GUARD, "breath": 1, "right": (13, 13.4, 43.2), "left": (9, -14.3, 45)})), breath)
    if move == "walk":
        pose = {**hero.pose_for("walk", frame)}
        sway = math.cos(2 * math.pi * frame / 8)
        pose["right"] = (8 - 3 * sway, 16, 39 + sway)
        pose["blade"] = (0.80, 0.20, 0.50 + 0.06 * sway)
        return pose
    return blend({"slash": SLASH, "backhand": BACKHAND, "thrust": THRUST, "overhead": OVERHEAD,
                  "spin": SPIN, "fall": FALL}[move], frame)


def hero_with_sword(move, frame, row):
    """hero.build draws the man; this turns him and puts the sword in his hand."""
    pose = sword_pose(move, frame)
    spin = float(pose.get("spin", 0))
    root, shift = turn(-spin), (0, 0, 0)
    if pose.get("tip"):
        root, shift = turn(0, -float(pose["tip"])), (float(pose["tip"]) * 0.42, 0, float(pose["drop"]))
    old_figure, old_pose = hero.Figure, hero.pose_for
    hero.Figure = lambda facing: Actor(facing, hero.SIZE, None, root, shift)
    hero.pose_for = lambda *_: {k: v for k, v in pose.items()}
    try:
        fig, hands, _ = hero.build(move, frame, row)
    finally:
        hero.Figure, hero.pose_for = old_figure, old_pose
    hand, along = hands["right"] + vec(0.6, 0, 0), unit(np.array(pose["blade"], float))
    flat = vec(0, 0, -1) if abs(along[2]) < 0.7 else vec(1, 0, 0)
    kampilan(fig, hand, along, flat, 0.98)
    low, tip = fig.on_screen(hand + along * 9), fig.on_screen(hand + along * 37)
    chest = fig.on_screen(vec(0, 0, 50))[2]
    return fig, [round(v, 1) for v in (*low[:2], *tip[:2])] + [int((low[2] + tip[2]) / 2 < chest)]


def make_sword():
    figures, blades = [], {move: [[] for _ in range(8)] for move in SWORD_MOVES}
    for row in range(8):
        for move, count in SWORD_MOVES.items():
            for frame in range(count):
                fig, blade = hero_with_sword(move, frame, row)
                figures.append(fig)
                blades[move][row].append(blade)
    pictures = draw(figures, hero.COLORS)
    across = sum(SWORD_MOVES.values())
    sheet = np.concatenate([np.concatenate(pictures[r * across:(r + 1) * across], 1) for r in range(8)], 0)
    save(sheet, CHAR / "hero_sword.png")
    write(CHAR / "hero_sword.json", {"feet": [64, FEET], "moves": SWORD_MOVES, "blades": blades})


def make_icon():
    """The sword alone, lying across its slot: painted by hand at eight times its size."""
    from PIL import ImageDraw, ImageFilter

    big, size = 1152, 144
    c = math.cos(math.radians(45))

    def at(u, v):  # u runs from the pommel to the point, v towards the edge
        x, y = 150 + u * 7.05, 0 + v * 7.05
        return 92 + x * c + y * c, big - 92 - x * c + y * c

    def shape(points, color, blur=0):
        layer = Image.new("RGBA", (big, big))
        ImageDraw.Draw(layer).polygon([at(*p) for p in points], fill=color)
        if blur:
            layer = layer.filter(ImageFilter.GaussianBlur(blur))
        canvas.alpha_composite(layer)

    def ball(u, v, r, color):
        x, y = at(u, v)
        r *= 7.05
        for k in range(14):  # lit from the upper left
            t = k / 13
            near = r * (1 - t) ** 0.8
            tone = tuple(round(a * (0.45 + 0.75 * t) + 255 * 0.45 * max(0, t - 0.72)) for a in color)
            pen.ellipse((x - near - r * 0.28 * t, y - near - r * 0.28 * t, x + near - r * 0.28 * t, y + near - r * 0.28 * t),
                        fill=(*(min(255, v) for v in tone), 255))

    canvas = Image.new("RGBA", (big, big))
    back = [(19, -4.9), (60, -5.9), (96, -7.6), (104, -7.4), (120, 4.5)]
    edge = [(120, 4.5), (107, 9.0), (92, 8.8), (60, 7.0), (19, 5.2)]
    ridge = [(120, 4.5), (100, -0.6), (19, -0.4)]
    shape(back + edge, (120, 130, 142, 255))
    shape(back + ridge, (214, 222, 230, 255))  # the upper bevel catches the light
    shape(ridge[::-1] + edge, (126, 138, 152, 255))
    shape([(19, 3.3), (60, 4.7), (93, 6.3), (108, 6.3), (120, 4.5), (107, 9.0), (92, 8.8), (60, 7.0), (19, 5.2)], (238, 244, 250, 255))
    shape([(19, -4.9), (60, -5.9), (96, -7.6), (104, -7.4), (103, -6.0), (96, -6.1), (60, -4.5), (19, -3.5)], (150, 162, 176, 255))
    shape([(24, -2.3), (84, -3.0), (88, -2.0), (84, -1.0), (24, -0.7)], (88, 98, 112, 255))  # the groove
    shape([(24, -1.1), (84, -1.5), (87, -1.6), (84, -0.9), (24, -0.6)], (232, 240, 246, 255))
    for u in range(28, 84, 9):  # a row of brass dots let into the steel
        pen = ImageDraw.Draw(canvas)
        ball(u, 1.5, 0.85, (214, 160, 62))
    shape([(64, -5.6), (74, -6.0), (82, 7.6), (72, 7.2)], (255, 255, 255, 120), 9)  # a gleam
    shape([(40, -5.0), (44, -5.1), (52, 6.2), (48, 6.0)], (255, 255, 255, 90), 6)
    # the hilt: a winged guard, a grip bound with gold wire, and a jaw for a pommel
    shape([(15, -12.5), (18.5, -13.5), (20.5, -5), (20.5, 5), (18.5, 13.5), (15, 12.5), (14.2, 0)], (150, 96, 26, 255))
    shape([(16.2, -12), (18.2, -12.6), (19.6, -5), (19.6, 0), (16.6, 0)], (250, 206, 104, 255))
    shape([(16.6, 0), (19.6, 0), (19.6, 5), (18.2, 12.6), (16.6, 12)], (212, 152, 52, 255))
    shape([(-1, -3.2), (15, -3.0), (15, 3.0), (-1, 3.2)], (66, 30, 20, 255))
    shape([(-1, -2.4), (15, -2.2), (15, -0.6), (-1, -0.8)], (136, 74, 46, 255))
    for u in (1.4, 4.4, 7.4, 10.4, 13.2):
        shape([(u, -3.4), (u + 1.1, -3.4), (u + 1.9, 3.4), (u + 0.8, 3.4)], (232, 178, 74, 255))
    shape([(1, -3.6), (-4, -4.6), (-12, -9.8), (-9.5, -3.2), (-6.5, -0.4), (-10, 3.2), (-13, 9.4), (-4.5, 4.8), (1, 3.6)], (84, 42, 26, 255))
    shape([(1, -2.8), (-4, -3.6), (-10.6, -8.2), (-8.6, -3.6), (-5, -1.4), (1, -0.8)], (164, 96, 58, 255))
    pen = ImageDraw.Draw(canvas)
    ball(-3.2, 0, 2.5, (236, 172, 62))
    ball(17.2, 0, 3.4, (196, 36, 30))  # a red stone
    ball(17.0, -12.9, 2.2, (240, 180, 70))
    ball(17.0, 12.9, 2.2, (240, 180, 70))
    # the tassel hangs straight down
    x, y = at(-8.5, 5.6)
    for k in range(9):
        side = (k - 4) * 7.5
        pen.line((x + side * 0.35, y, x + side + 10 * math.sin(k), y + 150 - 9 * abs(k - 4)), fill=((212, 48, 36) if k % 2 else (142, 24, 22)) + (255,), width=12)
    ball(-8.5, 5.6, 2.4, (240, 180, 70))
    left, top, right, low = canvas.getbbox()
    side = max(right - left, low - top) + 40
    x, y = (left + right - side) // 2, (top + low - side) // 2
    small = canvas.crop((x, y, x + side, y + side)).resize((size, size), Image.LANCZOS)
    solid = np.asarray(small, np.float32)
    ring = cv2.dilate(solid[..., 3], cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    k = solid[..., 3:] / 255
    out = np.dstack((solid[..., :3] * k + np.array((14, 9, 7)) * (1 - k), np.maximum(solid[..., 3], ring)))
    Image.fromarray(out.clip(0, 255).astype(np.uint8)).save(ROOT / "assets/items/kampilan.png", optimize=True)


# -------------------------------------------------------------------- guards in a fight
GUARDS = ("guard", "watchman", "spearman", "sentry")
SPEAR_MOVES = {"thrust": 8, "sweep": 10}
STAND = {"right": (10, 13, 46), "blade": (0.55, 0, 0.84), "left": (12, -13, 46), "right_foot": (-6, 7, 0),
         "left_foot": (7, -7, 0), "lean": 6, "hips": (0, 0, 0)}
JAB = (
    (0, STAND),
    (2.2, {"right": (-9, 16, 52), "blade": (0.99, -0.05, 0.08), "left": (18, -11, 48), "twist": 40, "lean": 0,
           "hips": (-5, 0, -3), "right_foot": (-10, 8, 0), "left_foot": (7, -8, 0)}),
    (3.6, {"right": (22, 5, 52), "blade": (0.99, -0.03, -0.06), "left": (8, -15, 48), "twist": -32, "lean": 19,
           "hips": (7, 0, -6), "right_foot": (-14, 8, 0), "left_foot": (16, -8, 0)}),
    (5.0, {"right": (22, 5, 51), "blade": (0.99, -0.03, -0.08), "left": (8, -15, 48), "twist": -33, "lean": 20,
           "hips": (7, 0, -6), "right_foot": (-14, 8, 0), "left_foot": (16, -8, 0)}),
    (8, STAND),
)
SWEEP = (
    (0, STAND),
    (3.0, {"right": (-3, 23, 58), "blade": (-0.25, 0.92, 0.28), "left": (14, -12, 50), "twist": 50, "lean": 2,
           "hips": (-3, 0, -2), **WIDE}),
    (4.4, {"right": (19, 15, 52), "blade": (0.80, 0.60, 0.00), "left": (8, -15, 48), "twist": 12, "lean": 11,
           "hips": (2, 0, -4), **WIDE}),
    (5.6, {"right": (20, -5, 48), "blade": (0.70, -0.71, -0.08), "left": (3, -18, 46), "twist": -34, "lean": 14,
           "hips": (3, 0, -5), **WIDE}),
    (7.0, {"right": (11, -12, 47), "blade": (-0.05, -0.99, -0.06), "left": (1, -18, 46), "twist": -52, "lean": 11,
           "hips": (3, 0, -4), **WIDE}),
    (10, STAND),
)


def guard(move, frame, row, name):
    colors, look = villagers.LOOKS[name]
    pose = blend(JAB if move == "thrust" else SWEEP, frame)
    old = villagers.pose_for, villagers.Figure
    villagers.pose_for = lambda *_: dict(pose)
    villagers.Figure = Actor
    try:
        fig = villagers.build(move, frame, row, colors, {**look, "hold": None})
    finally:
        villagers.pose_for, villagers.Figure = old
    # The hand follows the arm, which may be shorter than the pose asks for.
    hand = np.array(pose["right"], float)
    along = unit(np.array(pose["blade"], float))
    fig.cone(WOOD, hand - along * 34, 0.95, hand + along * 32, 0.9, 0)
    side = unit(np.cross(along, UP))
    frame3 = np.stack((np.cross(side, along), side, along), 1)
    fig.egg(STEEL, hand + along * 37, (0.8, 2.5, 7.0), frame3, 0)
    fig.cone(RED, hand + along * 30, 1.8, hand + along * 27, 1.2, 0)
    low, tip = fig.on_screen(hand + along * 18), fig.on_screen(hand + along * 42)
    return fig, [round(v, 1) for v in (*low[:2], *tip[:2])]


def make_guard(name):
    figures, blades = [], {move: [[] for _ in range(8)] for move in SPEAR_MOVES}
    for row in range(8):
        for move, count in SPEAR_MOVES.items():
            for frame in range(count):
                fig, blade = guard(move, frame, row, name)
                figures.append(fig)
                blades[move][row].append(blade)
    pictures = draw(figures, villagers.COLORS)
    across = sum(SPEAR_MOVES.values())
    sheet = np.concatenate([np.concatenate(pictures[r * across:(r + 1) * across], 1) for r in range(8)], 0)
    save(sheet, CHAR / f"npc/fight_{name}.png")
    write(CHAR / f"npc/fight_{name}.json", {"feet": [64, FEET], "moves": SPEAR_MOVES, "blades": blades})


# ------------------------------------------------------------------------------ monsters
FOE_MOVES = {"idle": 4, "walk": 8, "attack": 8, "death": 7}


def cycle(frame, count, shift=0.0):
    return 2 * math.pi * (frame / count + shift)


def wolf(move, frame, row):
    """A lean grey wolf: it gallops, leaps to bite, and falls on its side."""
    colors = {CLOTH: (112, 102, 92, 0.06), HAIR: (62, 56, 54, 0.05), EDGE: (172, 160, 140, 0.04),
              GOLD: (255, 196, 40, 1.0), DARK: (18, 14, 14, 0.5), RED: (150, 40, 36, 0.3), SKIN: (88, 80, 72, 0.05),
              CLOTH2: (226, 218, 196, 0.3)}
    lift, ahead, pitch, roll, jaw, wag, low = 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
    feet = {}
    nod = 0.0
    for side in (1, -1):
        for end, at in (("front", 11.0), ("hind", -13.0)):
            f, u = at, 0.0
            if move == "walk":
                p = cycle(frame, 8, (0.0 if end == "front" else 0.42) + (0.10 if side > 0 else 0.0))
                f = at + 13.0 * math.cos(p)
                u = max(0.0, -math.sin(p)) * 8.5
            feet[end, side] = [f, side * 4.4, u]
    if move == "walk":
        p = cycle(frame, 8)
        lift, pitch, wag = 2.2 * math.sin(p + 0.6), 7 * math.sin(p), 3 * math.sin(p)
        nod = -4 * math.sin(p)
    elif move == "idle":
        p = cycle(frame, 4)
        low, wag, nod, jaw = 0.8 * math.sin(p), 4 * math.sin(p), 5 + 2 * math.sin(p), 0.22
    elif move == "attack":
        t = frame / 7
        crouch = math.sin(min(1, t / 0.34) * math.pi) if t < 0.34 else 0
        leap = math.sin(max(0, min(1, (t - 0.28) / 0.50)) * math.pi)
        low, ahead, lift, pitch = 6 * crouch, 15 * leap - 5 * crouch, 10 * leap, -18 * leap + 6 * crouch
        jaw = max(0.0, min(1.0, leap * 1.5))
        for (end, side), foot in feet.items():
            foot[0] += (15 * leap if end == "front" else -9 * leap)
            foot[2] += (11 * leap if end == "front" else 0)
    elif move == "death":
        t = min(1, frame / 5)
        t = t * t * (3 - 2 * t)
        roll, low, jaw, nod = 86 * t, 0, 0.5 * t, 14 * t
        for (end, side), foot in feet.items():
            foot[0] += (5 if end == "front" else -4) * t * (1 if side > 0 else 0.4)
    root = turn(0, 0, roll)
    down = roll / 86
    fig = Actor(row, 0.98, colors, root, (ahead, -10 * down, lift * (1 - down) + 5.5 * down))
    body = turn(0, pitch)
    mid = vec(0, 0, 25 - low)

    def at(f, r, u):
        return mid + body @ vec(f, r, u - 25)

    fig.egg(CLOTH, at(8, 0, 25.5), (10.0, 6.4, 8.8), body, 5)
    fig.egg(CLOTH, at(-3, 0, 26), (10.5, 5.0, 6.6), body, 5)
    fig.egg(CLOTH, at(-13, 0, 26.5), (7.4, 5.3, 7.4), body, 5)
    fig.egg(EDGE, at(3, 0, 20.5), (11, 3.9, 4.0), body, 3)
    for k in range(7):  # the dark ridge of his back
        height = (34.6, 34.4, 33.4, 32.9, 32.9, 33.4, 32.6)[k]
        fig.egg(HAIR, at(14 - 5.0 * k, 0, height), (4.8, 3.5 - 0.1 * k, 2.4), body, 3.5)
    for (end, side), foot in feet.items():
        paw = vec(foot[0], foot[1], foot[2] + 1.8 - 0) - vec(0, 0, 0)
        if end == "front":
            top = at(11, side * 4.6, 23)
            elbow, paw = bend(top, paw + vec(0, 0, 0.6), 12.5, 12.0, vec(-1, 0, 0.1))
            fig.cone(CLOTH, top, 4.2, elbow, 2.8, 3)
            fig.cone(SKIN, elbow, 2.6, paw, 1.8, 2)
        else:
            top = at(-13, side * 4.3, 25)
            hock = paw + vec(-4.6, 0, 8.5)
            knee, hock = bend(top, hock, 11.5, 11.0, vec(1, 0, -0.1))
            fig.cone(CLOTH, top, 5.4, knee, 3.6, 3)
            fig.cone(CLOTH, knee, 3.3, hock, 1.9, 2)
            fig.cone(SKIN, hock, 1.8, paw, 1.7, 1)
        fig.egg(SKIN, paw + vec(1.6, 0, -0.4), (2.9, 2.0, 1.6), np.eye(3), 1)
    for k, (f, u, r) in enumerate(((-19, 28, 2.5), (-25, 26, 3.3), (-31, 22.5, 3.0), (-36, 19, 1.2))):
        if k:
            fig.cone(HAIR if k > 1 else CLOTH, last, last_r, at(f, wag * k * 0.45, u), r, 2.5)
        last, last_r = at(f, wag * k * 0.45, u), r
    look = body @ turn(0, nod + 4)
    neck, head_at = at(13, 0, 29), at(23.5, 0, 35.5)
    fig.cone(CLOTH, neck, 7.2, head_at, 5.2, 4)
    for k in range(3):
        for side in (1, -1):
            fig.cone(HAIR, at(12 + 2.6 * k, side * 3.0, 33 + 1.3 * k), 2.8, at(8.5 + 2.6 * k, side * 4.4, 33.6 + 1.0 * k), 1.0, 2)

    def head(f, r, u):
        return head_at + look @ vec(f, r, u)

    fig.egg(CLOTH, head(1.2, 0, 0.8), (6.0, 4.7, 4.7), look, 2)
    fig.cone(EDGE, head(2.5, 0, -1.2), 3.3, head(9.0, 0, -1.6), 2.0, 2)
    fig.cone(CLOTH, head(3.2, 0, 1.2), 3.1, head(10.6, 0, 0.0), 1.75, 2)
    fig.egg(DARK, head(12.2, 0, 0.5), (1.2, 1.3, 1.1), look, 0)
    drop = 5.2 * jaw
    fig.cone(EDGE, head(3.0, 0, -3.0), 2.0, head(9.4, 0, -3.3 - drop), 1.25, 1)
    if jaw > 0.3:
        fig.cone(RED, head(4.0, 0, -2.6 - drop * 0.3), 1.5, head(8.6, 0, -2.4 - drop * 0.8), 1.0, 0)
        for side in (1, -1):
            fig.cone(CLOTH2, head(9.6, side * 1.3, -1.0), 0.6, head(9.8, side * 1.3, -3.4), 0.2, 0)
            fig.cone(CLOTH2, head(8.8, side * 1.0, -2.8 - drop), 0.5, head(9.1, side * 1.0, -1.0 - drop), 0.2, 0)
    eyes = []
    for side in (1, -1):
        back = 1.6 if move in ("attack", "walk") else 0
        fig.cone(HAIR, head(-1.8, side * 2.9, 3.6), 1.9, head(-2.8 - back, side * 3.9, 9.4 - back), 0.5, 1)
        eye = head(4.4, side * 2.9, 2.3)
        fig.egg(GOLD, eye, (1.0, 0.8, 0.8), look, 0)
        eyes.append((eye, head(0, 0, 0)))
    return fig, eyes


HUMAN = {
    "hips": (0, 0, 0), "twist": 0, "lean": 0, "roll": 0, "nod": 0, "breath": 0,
    "right": (6, 14, 38), "left": (6, -14, 38), "right_foot": (-3, 6, 0), "left_foot": (4, -6, 0),
}


def prowl(frame, step, lift, **pose):
    """A walk with feet that reach so far."""
    p = cycle(frame, 8)
    pose = {**HUMAN, **pose}
    for side, shift, sign in (("right", 0, 1), ("left", math.pi, -1)):
        q = (p + shift) % (2 * math.pi)
        if q < math.pi:
            f, u = step - 2 * step * q / math.pi, 0
        else:
            k = (q - math.pi) / math.pi
            f, u = -step + 2 * step * (k * k * (3 - 2 * k)), lift * math.sin(math.pi * k)
        pose[f"{side}_foot"] = (f, sign * 5, u)
    return pose


def creature(row, pose, size, colors, look):
    """Zombies, the aswang and the werewolf, which share a man's build."""
    root, shift = np.eye(3), (0, 0, 0)
    tip = float(pose.get("tip", 0))
    if tip:
        root, shift = turn(0, tip), (-0.44 * tip, 0, float(pose.get("drop", 0)))
    fig = Actor(row, size, colors, root, shift)
    has = look.get
    broad, thin = has("broad", 1.0), has("thin", 1.0)
    upper, fore = has("arm", (14.0, 13.0))
    hips = vec(0, 0, HIP) + np.array(pose["hips"], float)
    twist, lean, roll = (float(pose[k]) for k in ("twist", "lean", "roll"))
    low, body = turn(twist * 0.35, lean * 0.3, roll * -0.6), turn(twist, lean, roll)
    breath = float(pose["breath"])
    beast = has("beast")

    def trunk(f, r, u):
        return hips + body @ vec(f, r, u - HIP)

    for side, sign in (("right", 1), ("left", -1)):
        top = hips + low @ vec(0, sign * 4.0 * broad, 0)
        foot = np.array(pose[f"{side}_foot"], float)
        if beast:  # walks on its toes
            hock = foot + vec(-6.5, 0, 11.5)
            knee, hock = bend(top, hock, 17, 15, vec(1, sign * 0.25, 0))
            fig.cone(CLOTH, top, 6.8, knee, 4.6, 3)
            fig.cone(CLOTH, knee, 4.4, hock, 2.7, 2)
            fig.cone(CLOTH, hock, 2.6, foot + vec(0, 0, 2.2), 2.4, 1.5)
            fig.egg(CLOTH, foot + vec(2.4, 0, 1.8), (4.4, 3.0, 2.0), np.eye(3), 1)
            for k in (-1.5, 0, 1.5):
                fig.cone(CLOTH2, foot + vec(5.6, k, 1.6), 0.8, foot + vec(8.4, k * 1.2, 0.5), 0.25, 0)
        else:
            knee, ankle = bend(top, foot + vec(-1, 0, 4.0), 18.5, 18.0, vec(1, sign * 0.2, 0.1))
            fig.cone(SKIN, top, 4.9 * thin, knee, 3.3 * thin)
            fig.cone(SKIN, knee, 3.3 * thin, ankle, 2.1 * thin)
            fig.egg(SKIN, knee + vec(1, 0, 0), (2.6, 2.8, 2.9), np.eye(3), 1)
            fig.cone(SKIN, ankle + vec(-0.8, 0, -1.6), 2.0, ankle + vec(6, sign * 1.2, -2.3), 1.5)
            if has("trousers"):
                fig.cone(CLOTH2, top, 5.7, knee + vec(0, 0, 2), 4.9, 4)
                for k in range(3):  # torn hems
                    a = k * 2.1 + sign
                    fig.cone(CLOTH2, knee + vec(2.6 * math.cos(a), 2.6 * math.sin(a), 2), 2.0, knee + vec(3.6 * math.cos(a), 3.6 * math.sin(a), -4 - 2 * (k % 2)), 0.6, 1.5)
    if has("dress"):  # a ragged white shift to the shins
        for k in range(9):
            a = k * math.tau / 9
            f, r = math.cos(a), math.sin(a)
            hem = hips + vec(8.5 * f - 2, 9 * r, -25 - 4.5 * (k % 3) + 1.5 * math.sin(k * 2.3))
            fig.cone(CLOTH, hips + low @ vec(4.0 * f, 5.4 * r, 1), 3.4, hem, 1.9, 5)
    elif not beast:  # a loincloth in rags
        fig.egg(CLOTH, hips + low @ vec(0, 0, 0.5), (5.8, 7.0, 4.3), low, 3)
        for k, (r, drop) in enumerate(((-3.0, 11), (-0.5, 16), (2.4, 12.5))):
            fig.cone(CLOTH, hips + low @ vec(5.8, r, -1), 2.2, hips + vec(6.4, r * 1.2, -drop), 0.8, 2)

    fur = CLOTH if beast or has("dress") else SKIN
    fig.egg(fur, trunk(0.3, 0, 46), (5.4 * thin, 6.8 * broad * thin, 8.5), body, 5)
    fig.egg(fur, trunk(-0.4, 0, 57.0), (7.0 * thin * (1.18 if beast else 1) + breath * 0.5, 10.4 * broad, 7.9), body, 5)
    if beast:
        fig.egg(EDGE, trunk(4.6, 0, 55), (4.6, 6.6, 7.0), body, 3)
        fig.egg(EDGE, trunk(4.0, 0, 46), (3.6, 4.4, 6.0), body, 3)
        for k in range(8):  # a mane down the back
            fig.cone(HAIR, trunk(-5.5, 0, 66 - 3.6 * k), 3.9 - 0.2 * k, trunk(-10.5, 0, 63 - 3.9 * k), 1.0, 3)
        for sign in (1, -1):
            for k in range(3):
                fig.cone(HAIR, trunk(-2, sign * (7 + 2.4 * k), 65 - k), 3.0, trunk(-5, sign * (9 + 3.2 * k), 62 - 2.6 * k), 0.8, 2)
        last, thickness = trunk(-5, 0, 40), 2.6
        for k in range(1, 5):
            tail = trunk(-5 - 4.4 * k, 2.6 * math.sin(twist * 0.05 + k), 40 - 4.8 * k)
            fig.cone(HAIR, last, thickness, tail, 3.2 - 0.55 * max(0, k - 2), 2)
            last, thickness = tail, 3.2 - 0.55 * max(0, k - 2)
    elif has("ribs"):  # the flesh has gone from one side
        for k in range(4):
            fig.cone(EDGE, trunk(5.6, 2.0, 60 - 3.4 * k), 0.95, trunk(2.2, 8.4 - 0.5 * k, 58.6 - 3.4 * k), 0.75, 0)
        fig.egg(RED, trunk(4.4, 4.6, 54), (3.0, 4.2, 6.8), body, 1)
        fig.egg(RED, trunk(4.6, -4.0, 47), (2.2, 2.4, 2.6), body, 1)
    if has("shirt"):
        fig.egg(CLOTH2, trunk(-0.6, -2.5, 57), (7.5, 9.2, 7.6), body, 3)
        fig.egg(CLOTH2, trunk(-0.3, -1.5, 48), (6.0, 7.0, 6.0), body, 3)

    for side, sign in (("right", 1), ("left", -1)):
        shoulder = trunk(-0.4, sign * 11.0 * broad * (0.86 if has("dress") else 1), 61)
        elbow, hand = bend(shoulder, np.array(pose[side], float), upper, fore, vec(-0.7, sign * 0.8, -0.5))
        arm = CLOTH if beast else SKIN
        thick = (5.8, 4.4, 3.2) if beast else (3.9 * thin, 2.9 * thin, 2.1 * thin)
        fig.egg(arm, shoulder, (thick[0] + 0.4,) * 3, body, 3)
        fig.cone(arm, shoulder, thick[0], elbow, thick[1], 3)
        fig.cone(arm, elbow, thick[1], hand, thick[2], 2)
        if beast:
            fig.cone(HAIR, elbow, 3.4, elbow + unit(elbow - shoulder) * 2 + vec(-5, 0, -1), 0.8, 2)
        along = unit(hand - elbow)
        across = unit(np.cross(along, UP) + 1e-4)
        fig.egg(arm, hand + along * 1.6, (3.4,) * 3 if beast else (2.5,) * 3, np.eye(3), 1)
        long = has("claws", 0)
        for k in (-1.5, -0.5, 0.5, 1.5):
            base = hand + along * 2.6 + across * k * (1.9 if beast else 1.4)
            far = base + (along + across * k * 0.22 + vec(0, 0, -0.25)) * (4.2 + long)
            if long:
                fig.cone(CLOTH2 if beast else DARK, base, 0.95, far, 0.25, 0)
            else:
                fig.cone(SKIN, base, 1.0, far, 0.6, 0)

    look_at = turn(twist * 0.35, lean * 0.35 + float(pose["nod"]), float(pose.get("loll", 0)))
    neck = trunk(1.0 if beast else 0.6, 0, 64.5)
    middle = neck + look_at @ (vec(5.0, 0, 6.0) if beast else vec(1.8, 0, 7.8))

    def head(f, r, u):
        return middle + look_at @ vec(f, r, u)

    eyes = []
    jaw = float(pose.get("jaw", 0))
    if beast:
        fig.cone(CLOTH, neck, 7.2, head(-1, 0, 0), 5.6, 3)
        fig.egg(CLOTH, head(0.6, 0, 1), (6.2, 5.2, 5.2), look_at, 2)
        fig.cone(CLOTH, head(3.0, 0, 0.8), 3.5, head(10.8, 0, -0.6), 2.0, 2)
        fig.egg(DARK, head(12.6, 0, 0.1), (1.3, 1.5, 1.2), look_at, 0)
        fig.cone(EDGE, head(2.6, 0, -3.6), 2.4, head(9.6, 0, -3.8 - 4.6 * jaw), 1.4, 1)
        if jaw > 0.25:
            fig.cone(RED, head(3.6, 0, -3.0 - jaw), 1.9, head(8.8, 0, -2.8 - 3.8 * jaw), 1.1, 0)
        for sign in (1, -1):
            fig.cone(CLOTH2, head(9.8, sign * 1.6, -1.6), 0.75, head(10.1, sign * 1.5, -4.6), 0.2, 0)
            fig.cone(CLOTH2, head(8.6, sign * 1.2, -3.4 - 4.4 * jaw), 0.65, head(9.0, sign * 1.2, -1.2 - 4.2 * jaw), 0.2, 0)
            fig.cone(HAIR, head(-2.0, sign * 3.4, 4.0), 2.3, head(-4.6, sign * 5.0, 11.5), 0.5, 1)
            fig.cone(HAIR, head(-1, sign * 4.6, 0), 2.8, head(-6, sign * 6.6, -4), 0.8, 2)
            eye = head(4.6, sign * 2.9, 2.4)
            fig.egg(GOLD, eye, (1.2, 1.0, 0.9), look_at, 0)
            fig.cone(HAIR, head(5.2, sign * 1.4, 3.4), 0.8, head(3.6, sign * 4.2, 4.4), 0.7, 0)
            eyes.append((eye, head(0, 0, 0)))
        return fig, eyes
    fig.cone(SKIN, neck, 2.8, head(-0.5, 0, -3), 2.8)
    fig.egg(SKIN, middle, (5.5, 4.7, 6.1), look_at)
    fig.egg(SKIN, head(1.9, 0, -3.8 - 1.8 * jaw), (3.3, 3.1, 2.7), look_at, 1.5)
    fig.egg(DARK, head(5.0, 0, -3.6 - 0.8 * jaw), (1.2, 1.9, 0.8 + 1.7 * jaw), look_at, 0)
    fig.egg(SKIN, head(5.8, 0, -0.7), (1.0, 0.9, 1.3), look_at, 1)
    for sign in (1, -1):
        fig.egg(DARK, head(4.7, sign * 2.3, 0.6), (1.1, 1.6, 1.5), look_at, 0)
        eye = head(5.4, sign * 2.3, 0.6)
        fig.egg(GOLD, eye, (0.7, 0.8, 0.8), look_at, 0)
        eyes.append((eye, head(0, 0, 0)))
    if has("hair"):  # it hangs over the face and down to the waist
        fig.egg(HAIR, head(-1.4, 0, 2.6), (6.3, 5.6, 5.0), look_at, 2)
        for k in range(9):
            a = math.radians(38 + k * 35.5)
            top = head(5.0 * math.cos(a) - 0.6, 5.1 * math.sin(a), 2.4)
            drop = 16 + 9 * (k in (2, 3, 4, 5, 6)) + 2 * math.sin(k * 2.0)
            fig.cone(HAIR, top, 2.2, top + vec(-1.0, 0.8 * math.sin(a), -drop * 0.55), 2.0, 2)
            fig.cone(HAIR, top + vec(-1.0, 0.8 * math.sin(a), -drop * 0.55), 2.0, top + vec(-2.4, 2.0 * math.sin(a), -drop), 0.5, 2)
        fig.cone(RED, head(5.0, 0, -4.0), 1.0, head(8.5, 0, -7.5 - 3 * jaw), 0.8, 1)
        fig.cone(RED, head(8.5, 0, -7.5 - 3 * jaw), 0.8, head(8.0, 1.0, -13 - 5 * jaw), 0.5, 1)
    else:  # a few strands, and a wound
        fig.egg(HAIR, head(-2.4, -0.8, 3.4), (4.6, 4.2, 3.6), look_at, 2)
        fig.egg(HAIR, head(-4.0, 0, -1.0), (2.4, 4.0, 4.6), look_at, 2)
        fig.egg(RED, head(1.0, 3.4, 4.2), (2.4, 2.0, 1.6), look_at, 0)
    return fig, eyes


DYING = (
    (0, {}), (2, {"lean": -14, "nod": -18, "hips": (-3, 0, -6), "right": (10, 22, 52), "left": (8, -22, 56), "tip": 0, "drop": 0}),
    (4, {"lean": 26, "nod": 10, "hips": (-4, 0, -16), "right": (18, 14, 24), "left": (18, -14, 22), "tip": 18, "drop": 0}),
    (6, {"lean": 8, "nod": -6, "hips": (0, 0, -3), "right": (8, 22, 66), "left": (4, -20, 70), "tip": 87, "drop": 6.5,
         "right_foot": (0, 8, 2), "left_foot": (0, -9, 1)}),
)


def dying(frame, first):
    keys = tuple((t, {**HUMAN, "tip": 0, "drop": 0, **first, **pose} if t == 0 else {**HUMAN, **pose}) for t, pose in DYING)
    return blend(keys, frame)


def zombie(move, frame, row, old=False):
    flesh = (118, 134, 96) if not old else (132, 124, 104)
    colors = {SKIN: (*flesh, 0.08), CLOTH: ((86, 60, 44) if not old else (70, 74, 84)) + (0.04,), CLOTH2: (96, 84, 66, 0.04),
              HAIR: (34, 30, 28, 0.1), RED: (118, 26, 22, 0.35), EDGE: (206, 196, 168, 0.15), DARK: (16, 12, 10, 0.0),
              GOLD: (255, 92, 24, 1.0)}
    look = dict(thin=0.92, ribs=not old, shirt=old, trousers=old)
    reach = {"lean": 15, "nod": -6, "loll": -14 if old else 12, "right": (25, 9, 53), "left": (21, -12, 47)}
    if move == "idle":
        p = cycle(frame, 4)
        pose = {**HUMAN, **reach, "right": (12, 13, 36 + 1.5 * math.sin(p)), "left": (14, -12, 40 - math.sin(p)), "roll": 3 * math.sin(p), "jaw": 0.3}
    elif move == "walk":
        p = cycle(frame, 8)
        pose = prowl(frame, 8.5, 2.6, **reach)
        pose.update(roll=6 * math.sin(p), twist=8 * math.cos(p), jaw=0.3 + 0.2 * math.sin(p), hips=(0, 1.5 * math.sin(p), -1.5 - abs(math.cos(p))),
                    right=(25, 9 + 2 * math.sin(p), 53 + 2 * math.sin(p + 1)), left=(21, -12, 47 + 2.5 * math.cos(p)))
    elif move == "attack":
        pose = blend((
            (0, {**HUMAN, **reach}),
            (2.4, {**HUMAN, "lean": -6, "nod": -12, "right": (4, 17, 74), "left": (6, -16, 72), "jaw": 1, "hips": (-3, 0, -1)}),
            (4.2, {**HUMAN, "lean": 34, "nod": -14, "right": (28, 5, 42), "left": (27, -6, 40), "jaw": 1, "hips": (6, 0, -6), "left_foot": (12, -7, 0), "right_foot": (-8, 7, 0)}),
            (5.4, {**HUMAN, "lean": 36, "nod": -10, "right": (26, 3, 34), "left": (25, -4, 34), "jaw": 0.6, "hips": (6, 0, -7), "left_foot": (12, -7, 0), "right_foot": (-8, 7, 0)}),
            (8, {**HUMAN, **reach}),
        ), frame)
    else:
        pose = dying(frame, reach)
    return creature(row, pose, 0.87 if not old else 0.84, colors, look)


def werewolf(move, frame, row):
    colors = {CLOTH: (82, 70, 62, 0.08), HAIR: (40, 34, 34, 0.06), EDGE: (128, 110, 92, 0.05), CLOTH2: (232, 224, 200, 0.5),
              GOLD: (255, 170, 20, 1.0), DARK: (14, 10, 10, 0.5), RED: (158, 36, 32, 0.3)}
    look = dict(beast=True, broad=1.34, arm=(18.0, 18.0), claws=3.6)
    crouch = {"lean": 30, "nod": -22, "hips": (-2, 0, -5), "right": (17, 21, 30), "left": (19, -20, 33)}
    if move == "idle":
        p = cycle(frame, 4)
        pose = {**HUMAN, **crouch, "breath": 0.5 + 0.5 * math.sin(p), "right": (17, 21, 30 + 1.4 * math.sin(p)), "left": (19, -20, 33 - math.sin(p)), "jaw": 0.25,
                "right_foot": (-6, 8, 0), "left_foot": (6, -8, 0)}
    elif move == "walk":
        p = cycle(frame, 8)
        pose = prowl(frame, 15, 8, **crouch)
        pose.update(lean=38, nod=-30, twist=14 * math.cos(p), hips=(0, 0, -5 + 2.4 * math.sin(2 * p)), jaw=0.3,
                    right=(16 - 16 * math.cos(p), 20, 31 + 5 * abs(math.cos(p))), left=(16 + 16 * math.cos(p), -20, 31 + 5 * abs(math.cos(p))))
    elif move == "attack":
        pose = blend((
            (0, {**HUMAN, **crouch}),
            (2.4, {**HUMAN, "lean": 6, "nod": -10, "twist": 44, "right": (-6, 30, 84), "left": (20, -14, 50), "jaw": 1, "hips": (-4, 0, -2), "right_foot": (-9, 9, 0), "left_foot": (7, -9, 0)}),
            (4.0, {**HUMAN, "lean": 34, "nod": -20, "twist": -26, "right": (34, 0, 46), "left": (2, -24, 50), "jaw": 1, "hips": (7, 0, -6), "right_foot": (-11, 9, 0), "left_foot": (15, -9, 0)}),
            (5.0, {**HUMAN, "lean": 38, "nod": -20, "twist": -50, "right": (22, -18, 30), "left": (-8, -28, 56), "jaw": 0.8, "hips": (7, 0, -7), "right_foot": (-11, 9, 0), "left_foot": (15, -9, 0)}),
            (8, {**HUMAN, **crouch}),
        ), frame)
    else:
        pose = dying(frame, crouch)
    return creature(row, pose, 0.98, colors, look)


def aswang(move, frame, row):
    """One of the lesser aswang: a starved thing in a burial shift, all hair and claws."""
    colors = {SKIN: (156, 150, 148, 0.16), CLOTH: (150, 142, 128, 0.05), HAIR: (20, 17, 22, 0.35), RED: (176, 32, 40, 0.5),
              DARK: (20, 12, 16, 0.3), GOLD: (255, 48, 28, 1.0), CLOTH2: (120, 110, 100, 0.05), EDGE: (200, 190, 170, 0.1)}
    look = dict(dress=True, hair=True, thin=0.80, broad=0.84, arm=(16.0, 17.0), claws=5.0)
    stoop = {"lean": 34, "nod": -24, "hips": (-2, 0, -6), "right": (20, 15, 34), "left": (22, -13, 38)}
    if move == "idle":
        p = cycle(frame, 4)
        pose = {**HUMAN, **stoop, "right": (20, 15, 34 + 2 * math.sin(p)), "left": (22, -13, 38 + 2 * math.cos(p)), "loll": 10 * math.sin(p), "jaw": 0.3}
    elif move == "walk":
        p = cycle(frame, 8)
        pose = prowl(frame, 12, 5, **stoop)
        pose.update(lean=40, roll=9 * math.sin(p), twist=12 * math.cos(p), jaw=0.5, loll=8 * math.sin(p),
                    right=(21 - 8 * math.cos(p), 15, 33 + 6 * math.sin(p)), left=(21 + 8 * math.cos(p), -14, 35 - 6 * math.sin(p)))
    elif move == "attack":
        pose = blend((
            (0, {**HUMAN, **stoop}),
            (2.2, {**HUMAN, "lean": 2, "nod": -16, "right": (-2, 24, 80), "left": (0, -24, 80), "jaw": 1, "hips": (-4, 0, 0)}),
            (3.8, {**HUMAN, "lean": 36, "nod": -24, "right": (33, 2, 48), "left": (32, -3, 46), "jaw": 1, "hips": (8, 0, -6), "left_foot": (14, -6, 0), "right_foot": (-9, 6, 0)}),
            (5.0, {**HUMAN, "lean": 40, "nod": -22, "right": (24, -12, 32), "left": (24, 11, 32), "jaw": 0.9, "hips": (8, 0, -7), "left_foot": (14, -6, 0), "right_foot": (-9, 6, 0)}),
            (8, {**HUMAN, **stoop}),
        ), frame)
    else:
        pose = dying(frame, stoop)
    return creature(row, pose, 0.84, colors, look)


MONSTERS = {
    "wolf": wolf, "werewolf": werewolf, "aswang": aswang, "zombie": zombie,
    "zombie_old": lambda *a: zombie(*a, old=True),
}


def make_monster(name):
    figures, eyes = [], {move: [[] for _ in range(8)] for move in FOE_MOVES}
    for row in range(8):
        for move, count in FOE_MOVES.items():
            for frame in range(count):
                fig, sockets = MONSTERS[name](move, frame, row)
                figures.append(fig)
                seen = []
                for eye, skull in sockets:
                    x, y, depth = fig.on_screen(eye)
                    if depth > fig.on_screen(skull)[2] - 1.0:
                        seen.append([round(x - CUT[0]), round(y - CUT[1])])
                eyes[move][row].append(seen)
    left, top, wide, high = CUT
    pictures = [p[top:top + high, left:left + wide] for p in draw(figures, villagers.COLORS)]
    across = sum(FOE_MOVES.values())
    sheet = np.concatenate([np.concatenate(pictures[r * across:(r + 1) * across], 1) for r in range(8)], 0)
    save(sheet, FOES / f"{name}.png")
    write(FOES / f"{name}.json", {"moves": FOE_MOVES, "cell": [wide, high], "foot": FOOT, "eyes": eyes})


def save(sheet, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(sheet).save(path, optimize=True)


def write(path, data):
    path.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")


def main():
    wanted = sys.argv[1:] or ["icon", "sword", *GUARDS, *MONSTERS]
    for name in wanted:
        if name == "icon":
            make_icon()
        elif name == "sword":
            make_sword()
        elif name in GUARDS:
            make_guard(name)
        else:
            make_monster(name)
        print(name, "done", flush=True)


if __name__ == "__main__":
    main()
