"""The hero: a fit, broad-shouldered man with white hair, dressed in black.

He is a posable figure. Each pose says where the hips, hands and feet are; the
elbows and knees follow. Lengths are in game pixels, and points are written as
(forward, to his right, up) from the ground between his feet.
"""

import json
import math
from pathlib import Path
import subprocess
import tempfile

import cv2
import numpy as np

from common import PALETTE, PER_RAMP, grade

SKIN, HAIR, CLOTH, TRIM, LEATHER, SILVER, HOSE, DARK, EDGE, BELT = range(10)
GOLD, STRAW, WOOD, CLOTH2, RED, STEEL = range(10, 16)
# The color of every material, and how much it shines.
MATERIALS = {
    SKIN: (196, 138, 102, 0.10), HAIR: (236, 234, 226, 0.22), CLOTH: (46, 46, 54, 0.16),
    TRIM: (76, 76, 84, 0.18), LEATHER: (58, 44, 36, 0.34), SILVER: (190, 192, 196, 0.9),
    HOSE: (40, 38, 42, 0.10), DARK: (18, 12, 10, 0.0), EDGE: (172, 168, 158, 0.1),
    BELT: (112, 74, 46, 0.3), GOLD: (206, 150, 58, 0.8), STRAW: (150, 122, 74, 0.06),
    WOOD: (96, 68, 44, 0.12), CLOTH2: (120, 108, 86, 0.10), RED: (150, 48, 34, 0.12),
    STEEL: (150, 156, 160, 0.9),
}
CELL = 128  # width and height of one picture; he stands at (64, 116)
BIG = 1  # the game shows figures in pixels this big
FINE = 3  # and each of those is averaged from this many points across
UPPER_ARM, FOREARM, THIGH, SHIN = 14.0, 13.0, 18.5, 18.0
HIP = 37.5
SIZE = 0.87  # the finished man against the lengths used here
# name: number of pictures; this is also their order across the sheet
MOVES = {"idle": 10, "walk": 8, "attack": 16, "swing": 16, "water": 6, "refill": 6}


# The shared palette without fire and gold, and with the white of his hair.
_WHITE = np.linspace(0, 1, 12)[:, None]
COLORS = np.concatenate((
    PALETTE[:-PER_RAMP],
    np.array((104, 108, 116)) * (1 - _WHITE) + np.array((236, 238, 236)) * _WHITE,
)).astype(np.float32)


def vec(*values):
    return np.array(values, float)


def unit(a):
    return a / (np.linalg.norm(a) + 1e-9)


def turn(yaw=0.0, pitch=0.0, roll=0.0):
    """Yaw to the right, pitch forward and roll to the right, in degrees."""
    y, p, r = (math.radians(a) for a in (yaw, pitch, roll))
    about_up = np.array([[math.cos(y), -math.sin(y), 0], [math.sin(y), math.cos(y), 0], [0, 0, 1]])
    about_side = np.array([[math.cos(p), 0, math.sin(p)], [0, 1, 0], [-math.sin(p), 0, math.cos(p)]])
    about_front = np.array([[1, 0, 0], [0, math.cos(r), math.sin(r)], [0, -math.sin(r), math.cos(r)]])
    return about_up @ about_side @ about_front


def bend(start, end, first, second, towards):
    """The joint between two bones, and the end they can really reach."""
    line = end - start
    reach = min(np.linalg.norm(line), (first + second) * 0.995)
    line = unit(line)
    along = (first**2 - second**2 + reach**2) / (2 * reach)
    side = unit(towards - line * (towards @ line))
    joint = start + line * along + side * math.sqrt(max(0.0, first**2 - along**2))
    return joint, start + line * reach


REST = {
    "hips": (0, 0, 0), "twist": 0, "lean": 3, "roll": 0, "nod": 0, "breath": 0,
    "right": (5, 14.8, 38), "left": (6, -14.3, 38),
    "right_foot": (-4, 7.2, 0), "left_foot": (4.5, -6.8, 0),
}


def blend(keys, t):
    """The pose at a moment, from (moment, pose) pairs with soft changes."""
    for (t0, a), (t1, b) in zip(keys, keys[1:]):
        if t <= t1:
            k = (t - t0) / (t1 - t0)
            k = k * k * (3 - 2 * k)
            break
    else:
        a = b = keys[-1][1]
        k = 0
    a, b = {**REST, **a}, {**REST, **b}
    return {
        name: np.array(a.get(name, b[name]), float) * (1 - k)
        + np.array(b.get(name, a[name]), float) * k
        for name in {*a, *b}
    }


def grips(pose):
    """Both hands on a tool: where it is held and which way it points."""
    angle, out = math.radians(float(pose["tool"][0])), float(pose["tool"][1])
    points = unit(vec(math.sin(angle), out, math.cos(angle)))
    low = np.array(pose["grip"], float)
    return low, low + points * 9.0, points


SWING = (
    (0, {"grip": (13, 1, 38), "tool": (28, 0.35), "lean": 6}),
    (5, {"grip": (6, 5, 66), "tool": (-38, 0.5), "lean": -7, "twist": 14, "hips": (-1.5, 0, 0), "nod": -4,
         "right_foot": (-6, 8.5, 0), "left_foot": (6, -7.5, 0)}),
    (7.5, {"grip": (17, 4, 60), "tool": (38, 0.42), "lean": 8, "hips": (1, 0, -1),
           "right_foot": (-6, 8.5, 0), "left_foot": (8, -7.5, 0)}),
    (10, {"grip": (19, 0, 31), "tool": (100, 0.3), "lean": 30, "twist": -12, "hips": (2, 0, -5), "nod": 6,
          "right_foot": (-7, 9, 0), "left_foot": (10, -8, 0)}),
    (12, {"grip": (19, 0, 30), "tool": (102, 0.3), "lean": 31, "twist": -12, "hips": (2, 0, -5), "nod": 6,
          "right_foot": (-7, 9, 0), "left_foot": (10, -8, 0)}),
    (16, {"grip": (13, 1, 38), "tool": (28, 0.35), "lean": 6}),
)
PUNCH = (
    (0, {"right": (9, 12, 47), "left": (13, -9, 50), "twist": 0, "right_foot": (-5, 8, 0), "left_foot": (6, -8, 0)}),
    (5, {"right": (-6, 17, 50), "left": (17, -7, 53), "twist": 38, "lean": 0, "hips": (-3, 0, -2),
         "right_foot": (-8, 8.5, 0), "left_foot": (6, -8, 0)}),
    (9, {"right": (31, -2, 55), "left": (6, -13, 48), "twist": -42, "lean": 14, "hips": (5, 0, -3),
         "right_foot": (-9, 8.5, 0), "left_foot": (11, -8, 0)}),
    (11, {"right": (30, -4, 54), "left": (6, -13, 48), "twist": -44, "lean": 14, "hips": (5, 0, -3),
          "right_foot": (-9, 8.5, 0), "left_foot": (11, -8, 0)}),
    (16, {"right": (9, 12, 47), "left": (13, -9, 50), "right_foot": (-5, 8, 0), "left_foot": (6, -8, 0)}),
)
WATER = (
    (0, {"right": (11, 14, 34), "twist": 0}),
    (5, {"right": (21, 8, 45), "left": (0, -20, 38), "lean": 13, "twist": -16, "nod": 8, "hips": (0, 0, -1.5),
         "right_foot": (-3, 8, 0), "left_foot": (6, -8, 0)}),
)
REFILL = (
    (0, {"right": (11, 14, 34), "twist": 0}),
    (5, {"right": (24, 6, 15), "left": (11, -13, 21), "lean": 42, "twist": -16, "nod": -8, "hips": (-5, 0, -13),
         "right_foot": (-7, 9, 0), "left_foot": (8, -9, 0)}),
)


def pose_for(move, frame):
    if move == "idle":
        breath = 0.5 - 0.5 * math.cos(2 * math.pi * frame / MOVES["idle"])
        return blend(((0, {}), (1, {
            "breath": 1, "right": (5, 15.1, 38.7), "left": (6, -14.6, 38.7),
        })), breath)
    if move == "walk":
        phase = 2 * math.pi * frame / MOVES["walk"]
        pose = {**REST, "lean": 5}
        for side, shift in (("right", 0.0), ("left", math.pi)):
            p = (phase + shift) % (2 * math.pi)
            sign = 1 if side == "right" else -1
            if p < math.pi:  # on the ground, sliding back under him
                forward, lift = 12 - 24 * p / math.pi, 0.0
            else:
                k = (p - math.pi) / math.pi
                forward, lift = -12 + 24 * (k * k * (3 - 2 * k)), 6.5 * math.sin(math.pi * k)
            pose[f"{side}_foot"] = (forward, sign * 4.0, lift)
            swing = -math.cos(p)
            pose[side] = (5 + 11 * swing, sign * 14.4, 38.5 + 2.5 * abs(swing) + 2 * max(0, swing))
        pose["hips"] = (0, 1.3 * math.sin(phase), 0.6 - 1.8 * abs(math.cos(phase)))
        pose["twist"] = 9 * math.cos(phase)
        pose["roll"] = 2.5 * math.sin(phase)
        return pose
    keys = {"attack": PUNCH, "swing": SWING, "water": WATER, "refill": REFILL}[move]
    return blend(keys, frame)


class Figure:
    """The parts of one picture, turned to face the way he looks."""

    def __init__(self, row, size=None, materials=None):
        self.size = SIZE if size is None else size
        self.materials = {**MATERIALS, **(materials or {})}
        a = math.radians(row * 45)
        # Facings run clockwise from the viewer; his right is then our left.
        self.view = np.array([
            [-math.sin(a), -math.cos(a), 0], [math.cos(a), -math.sin(a), 0], [0, 0, 1],
        ])
        self.parts = []

    def cone(self, material, a, ra, b, rb, melt=2.0):
        a, b = self.view @ a * self.size, self.view @ b * self.size
        ra, rb, melt = ra * self.size, rb * self.size, melt * self.size
        self.parts.append((0, material, melt, *a, ra, *b, rb, 0, 0, 0, 0))

    def egg(self, material, center, radii, frame, melt=2.0):
        """Radii are forward, sideways and up in the given frame."""
        front, side = self.view @ frame[:, 0], self.view @ frame[:, 1]
        self.parts.append((1, material, melt * self.size, *(self.view @ center * self.size), *(r * self.size for r in radii), *front, *side))

    def on_screen(self, point):
        x, y, z = self.view @ point * self.size
        return 64 + x, 116 + y * 0.5 - z * 0.8660, y


def build(move, frame, row):
    pose, fig = pose_for(move, frame), Figure(row)
    grip = None
    if "grip" in pose:
        pose["left"], pose["right"], points = grips(pose)
        grip = pose["left"], points
    hips = vec(0, 0, HIP) + np.array(pose["hips"], float)
    low = turn(float(pose["twist"]) * 0.35, float(pose["lean"]) * 0.25, float(pose["roll"]) * -0.6)
    body = turn(float(pose["twist"]), float(pose["lean"]), float(pose["roll"]))
    breath = float(pose["breath"])

    def trunk(f, r, u):
        """A point of the upper body, given as if he stood straight."""
        return hips + body @ vec(f, r, u - HIP)

    # Legs, boots and the skirt of the tunic over them
    for side, sign in (("right", 1), ("left", -1)):
        top = hips + low @ vec(0, sign * 3.7, 0)
        foot = np.array(pose[f"{side}_foot"], float)
        knee, ankle = bend(top, foot + vec(-1, 0, 4.2), THIGH, SHIN, vec(1, sign * 0.22, 0.1))
        fig.cone(HOSE, top, 5.2, knee, 4.1)
        fig.cone(HOSE, knee, 4.1, ankle, 3.1)
        calf = knee + (ankle - knee) * 0.38
        fig.cone(LEATHER, calf, 4.7, ankle, 3.4)
        fig.cone(TRIM, calf + vec(0, 0, 0.4), 5.1, calf - vec(0, 0, 0.8), 5.1, 0)
        out = unit(vec(1, sign * 0.25, 0))
        fig.cone(LEATHER, ankle + vec(-1.0, 0, -1.4), 3.0, ankle + out * 6.0 + vec(0, 0, -1.8), 2.5)
        hem = top + (knee - top) * 0.52
        out = hem + vec(0, sign * 0.5, 0)
        fig.cone(CLOTH, top + vec(0, 0, 0), 4.9, out, 5.7, 5.0)
        fig.cone(EDGE, out + vec(0, 0, -1.6), 5.8, out + vec(0, 0, -2.2), 5.7, 5.0)

    # A broad back and chest over a narrow waist
    fig.egg(CLOTH, hips + low @ vec(0, 0, 2), (5.4, 6.6, 5.5), low, 4)
    fig.egg(CLOTH, trunk(0.4, 0, 47), (6.0 + breath * 0.2, 7.2, 8.5), body, 5)
    fig.egg(CLOTH, trunk(-0.2, 0, 57.0), (7.4 + breath * 0.5, 10.8 + breath * 0.3, 7.6), body, 5)
    for sign in (1, -1):
        fig.egg(CLOTH, trunk(3.6, sign * 4.7, 58.4), (4.2 + breath * 0.4, 5.0, 3.8), body, 3)
    # Belt, buckle, and the pale edge down the front of the tunic
    fig.egg(BELT, trunk(0.2, 0, 41.2), (8.0, 9.2, 2.6), body, 0)
    fig.egg(SILVER, trunk(8.0, 0, 41.3), (1.6, 2.5, 2.4), body, 0)
    fig.cone(EDGE, trunk(6.4, 0, 46), 1.25, trunk(7.4, 0, 60.5), 1.25, 0)

    # A hood lying round the neck
    fig.egg(TRIM, trunk(0.0, 0, 64.6), (5.6, 7.4, 2.4), body, 2)
    fig.egg(TRIM, trunk(-4.8, 0, 62.4), (2.7, 5.0, 3.8), body, 4)

    # Arms: close sleeves, laced leather at the wrist, bare fists
    hands = {}
    for side, sign in (("right", 1), ("left", -1)):
        shoulder = trunk(-0.4, sign * 11.6, 61.2 + breath * 0.4)
        elbow, hand = bend(
            shoulder, np.array(pose[side], float), UPPER_ARM, FOREARM,
            vec(-0.7, sign * 0.75, -0.55),
        )
        hands[side] = hand
        fig.egg(CLOTH, shoulder, (4.9, 4.7, 4.8), body, 3)
        fig.cone(CLOTH, shoulder, 4.5, elbow, 3.7, 3)
        fig.cone(CLOTH, elbow, 3.7, elbow + (hand - elbow) * 0.45, 3.7, 2)
        fig.cone(LEATHER, elbow + (hand - elbow) * 0.42, 3.9, elbow + (hand - elbow) * 0.8, 3.0, 0)
        fig.cone(EDGE, elbow + (hand - elbow) * 0.40, 4.1, elbow + (hand - elbow) * 0.45, 4.1, 0)
        fig.cone(SKIN, hand, 3.0, hand + unit(hand - elbow) * 1.6, 2.8, 1)

    # Head: a lean face, white hair swept back to the neck
    look = turn(float(pose["twist"]) * 0.3, float(pose["lean"]) * 0.55 + float(pose["nod"]), 0)
    neck = trunk(0.4, 0, 65)
    middle = neck + look @ vec(1.4, 0, 8.0)

    def head(f, r, u):
        return middle + look @ vec(f, r, u)

    fig.cone(SKIN, neck, 3.6, head(-0.5, 0, -3), 3.5)
    fig.egg(SKIN, middle, (5.6, 4.9, 6.2), look)
    fig.egg(SKIN, head(1.8, 0, -3.6), (3.9, 3.6, 3.2), look)
    fig.egg(SKIN, head(6.1, 0, -0.9), (1.4, 1.1, 1.6), look, 1)
    for sign in (1, -1):
        fig.egg(DARK, head(5.2, sign * 2.35, 0.3), (0.9, 1.15, 0.95), look, 0)
        fig.egg(HAIR, head(5.6, sign * 2.5, 2.1), (0.8, 1.6, 0.5), look, 0)
        fig.egg(HAIR, head(-1.6, sign * 4.5, -0.6), (3.0, 1.4, 4.4), look, 2)
    fig.egg(HAIR, head(-2.4, 0, 4.0), (6.1, 5.7, 4.7), look, 2)
    fig.egg(HAIR, head(2.6, 1.4, 6.0), (3.2, 4.2, 1.8), look, 2)
    fig.egg(HAIR, head(-4.4, 0, -1.6), (3.0, 4.8, 5.6), look, 3)
    fig.egg(HAIR, head(-4.4, 0, -5.6), (2.0, 3.8, 2.6), look, 2)
    return fig, hands, grip


def _renderer(folder):
    program = Path(folder) / "hero_render"
    source = Path(__file__).with_name("hero_render.c")
    subprocess.run(["gcc", "-O3", "-ffast-math", "-march=native", "-fopenmp", source, "-o", program, "-lm"], check=True)
    return program


def render(figures, colors=COLORS, finish=None):
    """Every figure as an RGBA picture CELL across."""
    size = CELL // BIG * FINE
    small = CELL // BIG
    result = []
    with tempfile.TemporaryDirectory() as folder:
        program = _renderer(folder)
        for start in range(0, len(figures), 62):
            batch = figures[start : start + 62]
            text = [f"{size} {len(batch)}"]
            for fig in batch:
                text += [" ".join(f"{v:g}" for v in fig.materials[m]) for m in range(16)]
                text.append(str(len(fig.parts)))
                text += [" ".join(f"{v:.5g}" for v in part) for part in fig.parts]
            raw = subprocess.run([program], input="\n".join(text).encode(), stdout=subprocess.PIPE, check=True).stdout
            for picture in np.frombuffer(raw, np.float32).reshape(len(batch), size, size, 4):
                tiny = cv2.resize(picture, (small, small), interpolation=cv2.INTER_AREA)
                result.append(_finish(tiny, colors) if finish is None else finish(tiny))
    return result


def _finish(tiny, colors, foot=116):
    """Dark outline, shared palette, soft shadow, then up to the game's size."""
    small = tiny.shape[0]
    cover = tiny[..., 3]
    solid = cover > 0.45
    rgb = tiny[..., :3] / np.maximum(cover, 1e-3)[..., None]
    rgb = grade(np.clip(rgb, 0, 255), 1.06, 0.85, 1.0)
    # The lowest and leftmost edges fall into shadow, which sets him off the grass.
    below = solid & ~np.roll(solid, -1, 0)
    rgb = np.where(below[..., None], rgb * 0.55, rgb)
    near = ((rgb[:, :, None] - colors) ** 2 * np.array((0.30, 0.55, 0.15))).sum(3)
    rgb = colors[near.argmin(2)]
    y, x = np.mgrid[0:small, 0:small] * BIG + BIG / 2
    shadow = 130 * np.clip(1.2 - np.hypot((x - 66) / 17, (y - foot + 1) / 7.2), 0, 1)
    out = np.dstack((np.where(solid[..., None], rgb, 0), np.where(solid, 255, shadow)))
    return out.astype(np.uint8).repeat(BIG, 0).repeat(BIG, 1)


def make_hero():
    """The whole sheet, and where his hands and tools are in each picture."""
    order = [(row, move, frame) for row in range(8) for move, count in MOVES.items() for frame in range(count)]
    figures, places = [], {move: [[] for _ in range(8)] for move in ("swing", "water", "refill")}
    for row, move, frame in order:
        fig, hands, grip = build(move, frame, row)
        figures.append(fig)
        if move == "swing":
            x, y, depth = fig.on_screen(grip[0])
            x1, y1, depth1 = fig.on_screen(grip[0] + grip[1] * 20)
            body = fig.on_screen(vec(3, 0, 50))[2]
            places[move][row].append([
                round(x, 1), round(y, 1), round(math.degrees(math.atan2(y1 - y, x1 - x)), 1),
                int((depth + depth1) / 2 < body),
            ])
        elif move in places:
            x, y, depth = fig.on_screen(hands["right"])
            places[move][row].append([round(x, 1), round(y, 1), int(depth < fig.on_screen(vec(3, 0, 40))[2])])
    pictures = render(figures)
    across = sum(MOVES.values())
    sheet = np.concatenate(
        [np.concatenate(pictures[row * across : (row + 1) * across], 1) for row in range(8)], 0
    )
    return sheet, json.dumps({"moves": MOVES, **places}, separators=(",", ":"))
