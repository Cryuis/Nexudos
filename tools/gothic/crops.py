"""Every crop as it really grows, from seedling to ripe.

Mangoes hang from the tree, jackfruit sits on the trunk, bananas come in one
great bunch, papayas crowd under the leaves, grapes hang from a bamboo trellis,
and melons lie on the ground. Pictures are drawn by hero_render.c. Points are
(right, towards the viewer, up) in game pixels, from the foot of the plant.
"""

import math

import cv2
import numpy as np

import hero
from common import grade
from hero import Figure, unit

STAGES = 4  # seedling, young, with green fruit, ripe
PICKED = "picked"  # full grown, with no fruit on it
WITHERED = ("withered_0", "withered_1", "withered_2")  # out of season
BARK, LEAF, PALE, DEEP, FRUIT, SECOND, STEM, EXTRA, POLE, FLOWER = range(10)
GREEN = (112, 142, 56)


def P(x, y, z):
    return np.array((x, y, z), float)


def leaf_colors(middle):
    middle = np.array(middle, float)
    return {LEAF: middle, PALE: np.clip(middle * (1.36, 1.28, 1.2), 0, 255), DEEP: middle * 0.62}


LEAVES = {
    "fresh": leaf_colors((84, 128, 46)), "deep": leaf_colors((52, 100, 46)),
    "olive": leaf_colors((104, 118, 48)), "bright": leaf_colors((112, 148, 52)),
    "blue": leaf_colors((62, 108, 72)),
    "dry": leaf_colors((104, 82, 50)),
}


class Plant:
    def __init__(self, seed, scale, colors):
        self.fig = Figure(0, 1.0, {k: (*v, 0.12) for k, v in colors.items()})
        self.fig.view = np.eye(3)
        self.rng = np.random.default_rng(seed)
        self.s = scale

    def rod(self, material, a, ra, b, rb, melt=0.0):
        self.fig.cone(material, np.asarray(a, float), ra, np.asarray(b, float), rb, melt)

    def egg(self, material, center, radii, along=None, melt=0.0, facing=(0, 0, 1)):
        """An egg whose first radius points along a direction."""
        front = unit(np.asarray((1, 0, 0) if along is None else along, float))
        side = np.cross(np.asarray(facing, float), front)
        if np.linalg.norm(side) < 1e-3:
            side = np.cross((0, 1, 0.1), front)
        self.fig.egg(material, np.asarray(center, float), radii, np.stack((front, unit(side), np.cross(front, unit(side))), 1), melt)

    def ball(self, material, center, r, melt=0.0):
        self.egg(material, center, (r, r, r), melt=melt)

    def leaf(self, at, way, size, wide=0.5, shade=None, facing=(0, 0, 1)):
        pick = self.rng.random()
        material = shade if shade is not None else PALE if pick > 0.72 else DEEP if pick < 0.2 else LEAF
        way = unit(np.asarray(way, float))
        self.egg(material, np.asarray(at) + way * size * 0.5, (size * 0.56, size * wide * 0.56, size * 0.13), way, facing=facing)

    def blade(self, start, way, length, droop, width, parts=6, material=None, facing=(0, 0, 1)):
        """A long leaf that bends down under its own weight."""
        at, way = np.asarray(start, float), unit(np.asarray(way, float))
        step = length / parts
        for k in range(parts):
            t = (k + 0.5) / parts
            fat = width * math.sin(math.pi * min(0.97, 0.12 + 0.85 * t)) ** 0.7
            shade = material if material is not None else (PALE if t > 0.45 else LEAF)
            self.egg(shade, at + way * step * 0.5, (step * 0.72, fat, 0.5), way, 1.5, facing)
            at = at + way * step
            way = unit(way + P(0, 0, -droop / parts))
        return at


# ---- the fruits ----------------------------------------------------------------
def simple(rx, rz, glow=True):
    def draw(p, at, r):
        p.egg(FRUIT, at, (rx * r, rx * r, rz * r))
        p.rod(STEM, at + P(0, 0, rz * r * 0.9), 0.5, at + P(0, 0, rz * r + 2.2), 0.5)
    return draw


def bunch(count, size, long=1.0, spread=1.7, drop=2.2):
    """Berries crowded on a hanging stalk."""
    def draw(p, at, r):
        p.rod(STEM, at + P(0, 0, 4), 0.5, at - P(0, 0, drop * r), 0.5)
        for k in range(count):
            a, down = k * 2.4, k / max(1, count - 1)
            wide = spread * r * (1 - 0.62 * down)
            p.egg(FRUIT, at + P(wide * math.cos(a), wide * math.sin(a) * 0.8 + 0.6, r * (0.9 - drop * down)),
                  (size * r, size * r, size * r * long))
    return draw


def knobby(p, at, r):  # atis
    p.ball(FRUIT, at, r * 0.92)
    for k in range(26):
        z = 1 - 2 * (k + 0.5) / 26
        a, w = k * 2.4, math.sqrt(1 - z * z)
        p.ball(FRUIT if k % 3 else SECOND, at + P(w * math.cos(a), w * math.sin(a), z) * r * 0.82, r * 0.31)


def star(p, at, r):  # balimbing
    for k in range(5):
        a = k * math.tau / 5 + 0.3
        p.egg(FRUIT if k % 2 else SECOND, at + P(math.cos(a), math.sin(a), 0) * r * 0.45, (r * 0.62, r * 0.26, r * 1.25), P(math.cos(a), math.sin(a), 0), 0.6)


def spiky(length, count, body=(1.0, 1.15), thin=0.5):
    def draw(p, at, r):
        p.egg(FRUIT, at, (body[0] * r, body[0] * r, body[1] * r))
        for k in range(count):
            z = 1 - 2 * (k + 0.5) / count
            a, w = k * 2.4, math.sqrt(1 - z * z)
            way = P(w * math.cos(a), w * math.sin(a), z)
            if way[1] < -0.35:
                continue
            root = at + way * P(body[0], body[0], body[1]) * r * 0.94
            p.rod(SECOND, root, thin, root + way * length * r + P(0, 0, -0.12 * length * r), thin * 0.25)
        p.rod(STEM, at + P(0, 0, body[1] * r * 0.9), 0.8, at + P(0, 0, body[1] * r + 3), 0.7)
    return draw


def jack(p, at, r):  # langka
    p.egg(FRUIT, at, (r * 0.86, r * 0.86, r * 1.35))
    for k in range(54):
        z = 1 - 2 * (k + 0.5) / 54
        a, w = k * 2.4, math.sqrt(1 - z * z)
        if w * math.sin(a) > -0.3:
            p.ball(SECOND if k % 2 else FRUIT, at + P(w * math.cos(a) * 0.86, w * math.sin(a) * 0.86, z * 1.35) * r * 0.97, r * 0.14)
    p.rod(STEM, at + P(0, 0, r * 1.2), 1.0, at + P(0, -2, r * 1.35 + 3), 1.0)


def cashew(p, at, r):
    p.egg(FRUIT, at, (r * 0.85, r * 0.85, r * 1.05))
    p.egg(EXTRA, at - P(-r * 0.15, -0.5, r * 1.35), (r * 0.62, r * 0.4, r * 0.4), P(1, 0, -0.3))


def capped(p, at, r):  # mangosteen
    p.ball(FRUIT, at, r)
    for k in range(4):
        a = k * math.tau / 4 + 0.5
        p.egg(EXTRA, at + P(math.cos(a) * r * 0.5, math.sin(a) * r * 0.5, r * 0.86), (r * 0.5, r * 0.4, r * 0.18), P(math.cos(a), math.sin(a), -0.3))


def bell(p, at, r):  # makopa
    p.egg(FRUIT, at - P(0, 0, r * 0.35), (r * 0.95, r * 0.95, r * 0.75), melt=2)
    p.egg(FRUIT, at + P(0, 0, r * 0.45), (r * 0.55, r * 0.55, r * 0.8), melt=2)


def slim(p, at, r):  # kamias, in pairs
    for dx, tilt in ((-0.55, -0.15), (0.55, 0.12)):
        p.egg(FRUIT, at + P(dx * r, 0.3, 0), (r * 1.25, r * 0.52, r * 0.52), P(tilt, 0, -1))


def pods(p, at, r):  # sampalok
    for dx in (-0.8, 0.8):
        for k in range(4):
            p.ball(FRUIT if k % 2 else SECOND, at + P(dx * r + 0.35 * r * math.sin(k * 0.9), 0.4 * k * 0.3, r * (1.2 - 0.85 * k)), r * 0.52, 0.8)


def mango(p, at, r):
    p.rod(STEM, at + P(0.4, 0, r), 0.5, at + P(0.4, 0, r + 5), 0.5)
    p.egg(FRUIT, at, (r * 1.22, r * 0.86, r * 0.86), P(0.32, 0.1, -1), 1)
    p.egg(SECOND, at + P(-0.5 * r, 0.25 * r, 0.45 * r), (r * 0.62, r * 0.55, r * 0.5), P(0.3, 0, -1))


def two_tone(rx, rz):
    """Riper on the side of the sun."""
    def draw(p, at, r):
        simple(rx, rz)(p, at, r)
        p.egg(SECOND, at + P(-0.22 * r, 0.24 * r, 0.24 * r), (rx * r * 0.80, rx * r * 0.80, rz * r * 0.80))
    return draw


# ---- the plants ----------------------------------------------------------------
def crown_tree(p, stage, spec, fruit, ripe):
    s, rng = p.s, p.rng
    tall, wide, high = spec.get("tall", 46) * s, spec.get("wide", 27) * s, spec.get("high", 22) * s
    size, slim_, droop = spec.get("leaf", 7.0) * (0.62 + 0.38 * s), spec.get("slim", 0.5), spec.get("droop", 0.35)
    thick = 3.6 * s + 0.7
    lean = (rng.random() - 0.5) * 5 * s
    top = P(lean, 0, tall)
    mid = P(lean * 0.2, 0, tall * 0.5)
    p.rod(BARK, P(0, 0, 0), thick * 1.25, mid, thick * 0.85, 2)
    p.rod(BARK, mid, thick * 0.85, top, thick * 0.6, 2)
    for k in range(5):
        a = k * math.tau / 5 + 0.4
        p.rod(BARK, P(0, 0, 3 * s), thick * 0.55, P(math.cos(a) * 7 * s, math.sin(a) * 7 * s, -0.3), thick * 0.3, 2)
    shape = spec.get("shape", "round")
    if shape == "cone":
        lobes = [(0, 0, -0.35, 0.95), (-0.35, 0.2, -0.45, 0.68), (0.38, 0.1, -0.4, 0.68), (0, 0.2, 0.45, 0.66), (0, 0, 1.05, 0.42)]
    elif shape == "wide":
        lobes = [(0, 0, 0.15, 0.78), (-0.72, 0.1, -0.08, 0.58), (0.72, 0.05, 0, 0.6), (-0.3, 0.5, -0.05, 0.6), (0.32, 0.5, -0.12, 0.58)]
    else:
        lobes = [(0, 0, 0.35, 0.78), (-0.52, 0.15, 0, 0.64), (0.55, 0.1, 0.06, 0.62), (0, 0.45, -0.18, 0.66), (-0.12, -0.2, 0.6, 0.5)]
    middle = P(lean, 0, tall + high * 0.35)
    if stage:
        for x, y, z, _ in lobes if spec.get("dry") else lobes[1:4]:
            p.rod(BARK, top - P(0, 0, 4 * s), thick * 0.45, middle + P(x * wide, y * wide, z * high) * 0.8 + P(lean, 0, tall) * 0.2 * 0, thick * 0.22, 1)
    for x, y, z, q in lobes:
        center = middle + P(x * wide, y * wide, z * high)
        count = int(spec.get("full", 46) * (0.35 + 0.65 * s) * (0.6 + q * 0.6))
        if spec.get("dry"):  # bare twigs and the last few leaves
            count = round(count * 0.2)
            for k in range(6):
                a = k * math.tau / 6 + q * 9
                tip = center + P(math.cos(a) * wide * q * 0.75, math.sin(a) * wide * q * 0.6, high * q * (0.75 if k % 2 else 0.2))
                p.rod(BARK, center - P(0, 0, high * q * 0.3), thick * 0.2, tip, thick * 0.09, 0.5)
        else:
            p.egg(DEEP, center, (wide * q * 0.80, wide * q * 0.78, high * q * 0.86))
        for _ in range(count):
            n = rng.normal(size=3)
            n[1] = abs(n[1]) * 0.9 - 0.15  # few on the far side, where nobody looks
            n = unit(n)
            at = center + n * P(wide * q * 0.86, wide * q * 0.84, high * q * 0.92)
            way = unit(n * P(1, 1, 0.45) + P(0, 0, -droop) + rng.normal(size=3) * 0.28)
            p.leaf(at, way, size * (0.8 + 0.4 * rng.random()), slim_, facing=n)
    # Fruit hangs where it can be seen: over the lit front of the crown.
    r = spec.get("size", 4.6)
    r = r * (1.0 if ripe else 0.62)
    if stage < 2:
        return
    where = spec.get("where", "crown")
    if where == "trunk":
        for x, z, y in spec["spots"]:
            fruit(p, P(x + lean * 0.4, thick + r * y, z), r)
        return
    spots = [(-0.86, -0.32), (0.84, -0.30), (-0.42, -0.66), (0.40, -0.70), (0.02, -0.18), (-0.52, 0.22), (0.56, 0.26), (0.0, 0.62), (-0.02, -0.86)]
    for x, z in spots[: spec.get("count", 7)]:
        depth = math.sqrt(max(0.05, 1 - 0.75 * x * x - 0.5 * z * z)) * 1.10
        fruit(p, middle + P(x * wide * 0.96, depth * wide * 0.98 + r * 0.3, z * high * 0.92 - r * 0.3), r)


def coconut_palm(p, stage, spec, fruit, ripe):
    s = p.s
    tall = 72 * s
    at = P(0, 0, 0)
    parts = 9
    for k in range(parts):  # a ringed trunk with a slight bow
        t = (k + 1) / parts
        nxt = P(7 * s * math.sin(t * 1.7), 0, tall * t)
        p.rod(BARK, at, (4.3 - 1.7 * t) * s + 0.6, nxt, (3.9 - 1.7 * t) * s + 0.6, 0)
        p.egg(POLE, nxt, ((4.4 - 1.7 * t) * s + 0.5, (4.4 - 1.7 * t) * s + 0.5, 0.45))
        at = nxt
    for k in range(13):
        a = k * 2.4 + 0.3
        up = 0.95 if k < 5 else 0.55 if k < 9 else 0.22
        if stage >= 2 and k >= 5 and math.sin(a) > 0.45:
            continue  # leave the coconuts in view
        way = unit(P(math.cos(a), math.sin(a), up))
        side = unit(np.cross(way, (0, 0, 1)))
        spine, step = at + way * 1.5, 40 * s / 9
        for j in range(9):  # leaflets on both sides of a drooping rib
            nxt = spine + way * step
            p.rod(STEM, spine, 0.7, nxt, 0.6)
            reach = (12.5 * math.sin(math.pi * min(0.95, (j + 1.6) / 10.5))) * (0.35 + 0.65 * s)
            for sign in (1, -1):
                p.leaf(spine, side * sign + way * 0.55 + P(0, 0, -0.55), reach, 0.26, PALE if (j + k) % 3 == 0 else LEAF)
            spine, way = nxt, unit(way + P(0, 0, -0.20))
    if stage >= 2:
        r = 5.8 if ripe else 3.6
        for x, y, z in ((-7, 8, -10), (6, 9, -10.5), (-0.5, 12, -16), (10.5, 4, -12), (-11.5, 3, -11)):
            fruit(p, at + P(x, y, z), r)


def papaya_plant(p, stage, spec, fruit, ripe):
    s = p.s
    tall = 60 * s
    top = P(1.5 * s, 0, tall)
    p.rod(BARK, P(0, 0, 0), 4.0 * s + 0.6, top, 2.8 * s + 0.6)
    for k in range(int(9 * s) + 1):
        p.egg(POLE, P(1.5 * s * k / 9, 0, 6 * k * s + 5), (3.9 * s + 0.6, 3.9 * s + 0.6, 0.5))
    for k in range(12):
        a = k * 2.4
        up = 0.95 if k < 5 else 0.35
        if stage >= 2 and k >= 5 and math.sin(a) > 0.6:
            continue
        tip = top + unit(P(math.cos(a), math.sin(a), up)) * (21 * s + 2) * (0.7 if k < 5 else 1)
        p.rod(STEM, top, 0.9, tip, 0.6)
        out = unit((tip - top) * P(1, 1, 0) + P(1e-3, 0, 0))
        side = np.cross(P(0, 0, 1), out)
        for j in range(7):  # a hand of seven fingers
            f = -1.35 + j * 0.45
            way = out * math.cos(f) + side * math.sin(f) + P(0, 0, -0.42)
            p.leaf(tip, way, (13.5 - 1.3 * abs(j - 3)) * (0.35 + 0.65 * s), 0.34, PALE if j % 2 else LEAF)
    if stage >= 2:
        r = 6.0 if ripe else 3.8
        for k, (a, z) in enumerate(((0.35, -8), (1.25, -7), (2.2, -8), (3.0, -9), (0.8, -17), (1.7, -18), (2.6, -17), (0.0, -15))):
            fruit(p, top + P(math.cos(a) * 7.0, math.sin(a) * 9.0, z), r * (1 if k < 4 else 0.86))


def banana_plant(p, stage, spec, fruit, ripe):
    s = p.s
    tall = 52 * s
    top = P(0, 0, tall)
    p.rod(BARK, P(0, 0, 0), 5.6 * s + 0.8, top, 3.4 * s + 0.8)
    for k in range(4):  # old sheaths round the stem
        a = k * 1.7
        p.rod(POLE if k % 2 else STEM, P(math.cos(a) * 2.6 * s, math.sin(a) * 2.6 * s, 0), 3.4 * s, P(math.cos(a) * 1.4 * s, math.sin(a) * 1.4 * s, tall * (0.5 + 0.12 * k)), 2.0 * s, 0)
    for k in range(9):
        a = k * 2.4 + 0.5
        up = (1.7, 1.3, 1.0, 0.8, 0.75, 0.6, 0.55, 0.5, 0.45)[k]
        if stage >= 2 and k >= 3 and math.sin(a) > 0.2 and math.cos(a) > -0.5:
            a += math.pi  # out of the way of the bunch
        way = unit(P(math.cos(a), math.sin(a) * 0.9, up))
        p.blade(top - P(0, 0, 2 * s), way, (38 + 4 * (k % 3)) * s + 4, 1.9, 7.4 * s + 1.0, 8, PALE if k % 3 == 0 else None)
    if stage >= 2 and not spec.get("bare"):  # the bunch hangs on a thick stalk in front, over a purple bud
        grown = 1.0 if ripe else 0.62
        neck, low = top + P(5, 13, 0), top + P(8, 22, -30 * (0.6 + 0.4 * grown))
        p.rod(STEM, top, 1.7, neck, 1.6, 1)
        p.rod(STEM, neck, 1.6, low, 1.0, 1)
        p.egg(EXTRA, low - P(0, 0, 4), (5.2, 3.0, 3.0), P(0, 0, -1))
        for tier in range(4):
            c = neck + (low - neck) * (0.16 + 0.2 * tier)
            for k in range(9):
                a = k * math.tau / 9 + tier * 0.35
                way = P(math.cos(a), math.sin(a), 0)
                r = (2.3 - 0.14 * tier) * grown
                root, bend_, tip = c + way * 2.0, c + way * 7.4 * grown + P(0, 0, 0.4), c + way * 8.6 * grown + P(0, 0, 6.0 * grown)
                p.rod(FRUIT if k % 2 else SECOND, root, r * 0.75, bend_, r, 0.4)
                p.rod(FRUIT if k % 2 else SECOND, bend_, r, tip, r * 0.6, 0.4)


def trellis(p, stage, spec, fruit, ripe):
    s = p.s
    for x in (-21, 21):
        for y in (-9, 9):
            p.rod(POLE, P(x, y, 0), 1.3, P(x, y, 44), 1.1)
    for y in (-9, 0, 9):
        p.rod(POLE, P(-25, y, 42), 1.0, P(25, y, 42), 1.0)
    for x in (-21, 0, 21):
        p.rod(POLE, P(x, -13, 43.4), 0.9, P(x, 13, 43.4), 0.9)
    height = 44 * min(1, 0.35 + 0.8 * s)
    at = P(0, 3, 0)
    for k in range(6):  # the vine winds up a cane
        nxt = P(2.4 * math.sin(k * 1.7), 3, height * (k + 1) / 6)
        p.rod(BARK, at, 1.7 * s + 0.5, nxt, 1.5 * s + 0.4, 1)
        for side in (-1, 1):
            p.leaf(nxt, P(side, 0.6, 0.1), 6.5, 0.9, facing=(0, 1, 0.6))
        at = nxt
    if stage >= 1:
        spread = 24 if stage >= 2 else 14
        for _ in range(150 if stage >= 2 else 60):
            x, y = (p.rng.random() * 2 - 1) * spread, (p.rng.random() * 2 - 1) * 12
            way = P(p.rng.normal(), 0.5 + p.rng.normal() * 0.6, -0.45)
            p.leaf(P(x, y, 44.5 + p.rng.random() * 3.5), way, 7.6, 0.92, facing=(0, 0.5, 1))
    if stage >= 2:
        r = 3.6 if ripe else 2.4
        for x, y, z in ((-18, 12, 35), (-9, 13, 33), (0.5, 13, 35), (10, 13, 33), (19, 12, 35)):
            fruit(p, P(x, y, z), r)


def ground_vine(p, stage, spec, fruit, ripe):
    s, rng = p.s, p.rng
    for k in range(5 if stage else 2):
        a, at = k * 1.26 + 0.2, P(0, 0, 1.4)
        reach = 6.2 * s + 1.5
        for j in range(4):
            nxt = at + P(math.cos(a) * reach, math.sin(a) * reach * 0.8, 0)
            p.rod(STEM, at, 0.9, nxt, 0.8)
            for side in (-1, 1):
                way = P(math.cos(a + side * 1.2), math.sin(a + side * 1.2), 0.25)
                stalk = nxt + way * 3 * s + P(0, 0, 4.5 * s + 1)
                p.rod(STEM, nxt, 0.5, stalk, 0.4)
                for f in (-0.75, 0, 0.75):  # a leaf of three lobes
                    p.leaf(stalk, P(math.cos(a + side * 1.2 + f), math.sin(a + side * 1.2 + f), -0.15), 7.0 * s + 2.5, 0.62)
            at, a = nxt, a + (rng.random() - 0.5) * 0.9
    if stage >= 2:
        r = spec.get("size", 9) * (1 if ripe else 0.52)
        for x, y, q in ((-15, 9, 1.0), (13, 11, 0.94), (1, -4, 0.8)) if ripe else ((-13, 8, 1.0), (12, 9, 0.9)):
            fruit(p, P(x, y, r * q * 0.86), r * q)
    elif stage == 1:
        for x, y in ((-8, 5), (9, 3), (1, 8)):
            for k in range(5):
                a = k * math.tau / 5
                p.egg(FLOWER, P(x + math.cos(a) * 1.7, y + math.sin(a) * 1.5, 8), (1.6, 1.2, 0.6), P(math.cos(a), math.sin(a), 0.4))


def striped(p, at, r):  # pakwan
    p.egg(FRUIT, at, (r * 1.22, r, r * 0.95))
    for k in range(9):
        a = k * math.pi / 9
        p.egg(SECOND, at, (r * 1.235, r * 1.02, r * 0.075), P(1, 0, 0), facing=(0, math.sin(a), math.cos(a)))
    p.rod(STEM, at + P(-r * 1.15, 0, r * 0.3), 0.8, at + P(-r * 1.6, 0, r * 0.7), 0.6)


def netted(p, at, r):  # melon
    p.egg(FRUIT, at, (r * 1.05, r, r * 0.95))
    for k in range(6):  # pale ribs from end to end
        a = k * math.pi / 6 + 0.2
        p.egg(SECOND, at, (r * 1.08, r * 1.03, r * 0.07), P(1, 0, 0), facing=(0, math.sin(a), math.cos(a)))
    p.rod(STEM, at + P(-r, 0, r * 0.3), 0.8, at + P(-r * 1.45, 0, r * 0.7), 0.6)


def pineapple(p, stage, spec, fruit, ripe):
    s = p.s
    for k in range(26):
        a, ring = k * 2.4, k / 26
        way = unit(P(math.cos(a), math.sin(a), 0.35 + 1.1 * ring))
        p.blade(P(0, 0, 1.5), way, (25 - 7 * ring) * s + 3, 1.0, 1.9 * s + 0.6, 5, PALE if k % 3 == 0 else None)
    if stage < 2:
        return
    r = 8.2 if ripe else 4.8
    c = P(0, 1, 12 + r * 1.35)
    p.rod(STEM, P(0, 0, 0), 2.0, c, 1.6)
    p.egg(FRUIT, c, (r * 0.86, r * 0.86, r * 1.28))
    for k in range(64):
        z = 1 - 2 * (k + 0.5) / 64
        a, w = k * 2.4, math.sqrt(1 - z * z)
        if w * math.sin(a) > -0.3:
            p.ball(SECOND if k % 2 else FRUIT, c + P(w * math.cos(a) * 0.86, w * math.sin(a) * 0.86, z * 1.28) * r * 0.96, r * 0.15)
    for k in range(13):
        a = k * 2.4
        p.blade(c + P(0, 0, r * 1.15), P(math.cos(a), math.sin(a), 1.2 + 0.14 * k), r * 1.35, 0.8, 1.3, 4, PALE if k % 2 else LEAF)


def spinach(p, stage, spec, fruit, ripe):
    s = p.s
    for k in range((5, 11, 18, 26)[stage]):
        a, ring = k * 2.4, 1 - k / 26
        way = unit(P(math.cos(a), math.sin(a) * 0.9, 0.5 + 1.0 * (1 - ring)))
        stalk = P(0, 0, 0) + way * (8 * s + 1)
        p.rod(EXTRA, P(0, 0, 0), 0.9, stalk, 0.7)
        p.blade(stalk, way, 14 * s + 3, 1.2, 4.6 * s + 1.0, 4, (LEAF, PALE, DEEP)[k % 3])


def cabbage(p, stage, spec, fruit, ripe):
    s = p.s
    for k in range((5, 9, 12, 14)[stage]):  # open outer leaves
        a = k * 2.4
        way = unit(P(math.cos(a), math.sin(a), 0.35 + 0.05 * k))
        at = way * (6 * s + 1)
        p.egg(DEEP if k % 3 == 0 else LEAF, at + way * 6 * s + P(0, 0, 2), (9.5 * s + 1.5, 8.0 * s + 1.2, 1.1), way, facing=(0, 0, 1))
        p.rod(PALE, at * 0.4 + P(0, 0, 2.6), 0.6, at + way * 13 * s + P(0, 0, 3.0), 0.35)
    if stage >= 2:
        r = 12.5 if ripe else 7.0
        c = P(0, 1, r * 0.92)
        p.egg(FRUIT, c, (r, r, r * 0.92))
        for k in range(8):  # leaves folded over the head
            a = k * 2.4 + 0.4
            tilt = unit(P(math.cos(a) * 0.9, math.sin(a) * 0.9 + 0.25, 0.65))
            p.egg((SECOND, FRUIT, PALE)[k % 3], c + tilt * r * 0.17, (r * 0.93, r * 0.93, r * 0.86), tilt)
        for k in range(5):
            a = 0.35 + k * 0.62
            low, high = c + P(math.cos(a) * r * 1.05, math.sin(a) * r * 1.05, -r * 0.3), c + P(math.cos(a) * r * 0.5, math.sin(a) * r * 0.62, r * 0.88)
            p.rod(FLOWER, low, 0.75, high, 0.4)


def rice(p, stage, spec, fruit, ripe):
    s, rng = p.s, p.rng
    for clump, (x, y) in enumerate(((-13, -3), (0, -6), (13, -2), (-7, 7), (8, 8))):
        for k in range((4, 7, 9, 9)[stage]):
            a = k * 2.4 + clump
            way = unit(P(math.cos(a) * 0.42, math.sin(a) * 0.3, 1.6))
            p.blade(P(x, y, 0), way, 33 * s + 2, 0.9, 1.3 * s + 0.6, 6, PALE if k % 3 == 0 else None)
        if stage < 2:
            continue
        for k in range(4):  # ears heavy with grain, bending over
            a = k * 1.57 + clump * 0.7
            at, way = P(x, y, 26 * s), unit(P(math.cos(a) * 0.5, math.sin(a) * 0.35 + 0.15, 1.1))
            for j in range(9):
                at = at + way * 2.5
                way = unit(way + P(math.cos(a) * 0.12, 0.05, -0.30))
                p.rod(STEM, at - way * 2.5, 0.5, at, 0.4)
                if j > 1:
                    p.egg(FRUIT if j % 2 else SECOND, at + P(0, 0.4, -0.5), (1.9, 1.25, 1.25), way)


def eggplant(p, stage, spec, fruit, ripe):
    s, rng = p.s, p.rng
    top = P(0, 0, 25 * s)
    p.rod(STEM, P(0, 0, 0), 1.5 * s + 0.5, top, 1.1 * s + 0.3)
    for k in range((5, 9, 13, 13)[stage]):
        a, high = k * 2.4, 0.3 + 0.7 * ((k * 5) % 13) / 13
        way = unit(P(math.cos(a), math.sin(a), 0.45))
        root = P(0, 0, 25 * s * high)
        tip = root + way * 9 * s
        p.rod(STEM, root, 0.7, tip, 0.5)
        p.leaf(tip, unit(way + P(0, 0, -0.35)), 13 * s + 3, 0.72)
    if stage >= 2:
        r = 3.9 if ripe else 2.3
        for x, y, z in ((-12, 9, 12), (11, 10, 13), (0, 13, 10), (-5, 9, 22), (9, 6, 24)):
            at = P(x, y, z)
            p.egg(FRUIT, at, (r * 1.9, r * 0.82, r * 0.82), P(0.12, 0, -1), 1)
            p.egg(SECOND, at + P(-0.9, r * 0.45, 1.5), (r * 1.2, r * 0.3, r * 0.3), P(0.12, 0, -1), 1)
            p.egg(EXTRA, at + P(0, 0, r * 1.75), (r * 0.7, r * 0.72, r * 0.5))
            p.rod(EXTRA, at + P(0, 0, r * 1.7), 0.7, at + P(0, -2, r * 1.9 + 4), 0.6)


def long_beans(p, at, r):
    for dx in (-1.2, 0.2, 1.5):
        last = at + P(dx * 1.4, 0, 6)
        for k in range(4):
            nxt = last + P(0.5 * math.sin(k + dx), 0.15, -5.2)
            p.rod(FRUIT if dx < 1 else SECOND, last, 0.95, nxt, 0.85)
            last = nxt


def ribbed(p, at, r):  # kalabasa
    for k in range(9):
        a = k * math.tau / 9
        p.egg(FRUIT if k % 2 else SECOND, at + P(math.cos(a), math.sin(a), 0) * r * 0.5, (r * 0.62, r * 0.50, r * 0.72), P(math.cos(a), math.sin(a), 0))
    p.rod(STEM, at + P(0, 0, r * 0.5), 1.5, at + P(1.5, 0, r * 1.12), 1.1)


def taro(p, stage, spec, fruit, ripe):
    s = p.s
    for k in range((3, 5, 8, 9)[stage]):
        a = k * 2.4 + 0.5
        up = 1.5 if k < 3 else 0.9
        way = unit(P(math.cos(a), math.sin(a) * 0.8, up))
        tip = way * (30 * s + 3) * (1 if k < 6 else 0.72)
        p.rod(EXTRA, P(math.cos(a) * 1.5, math.sin(a) * 1.5, 0), 1.4 * s + 0.4, tip, 0.8)
        out = unit(P(math.cos(a), math.sin(a) + 0.25, -0.75))
        side = np.cross(P(0, 0, 1), unit(out * P(1, 1, 0)))
        big = 13 * s + 2
        for f in (-1, 1):  # two lobes and a point: a heart
            p.leaf(tip - out * big * 0.3 + side * f * big * 0.16, unit(out + side * f * 0.12), big * 1.15, 0.62, PALE if k % 2 else LEAF)
        p.rod(PALE, tip - out * big * 0.25 + P(0, 0, 0.9), 0.5, tip + out * big * 0.65 + P(0, 0, 0.9), 0.3)
    if stage >= 2:
        r = 6.0 if ripe else 3.4
        for x, y, q in ((-7, 6, 0.8), (6, 7, 0.85), (0, 9, 1.0)):
            p.egg(FRUIT, P(x, y, r * 0.5 * q), (r * q, r * 0.85 * q, r * 0.95 * q))
            for k in range(3):
                p.egg(SECOND, P(x, y, r * q * (0.1 + 0.34 * k)), (r * q * (1.02 - 0.12 * k), r * q * (0.88 - 0.1 * k), 0.5))


def garlic(p, stage, spec, fruit, ripe):
    s = p.s
    for clump, (x, y) in enumerate(((-13, -1), (0, -5), (13, 0), (-7, 9), (8, 10))):
        for k in range((3, 4, 6, 6)[stage]):
            a = k * 2.4 + clump
            p.blade(P(x, y, 2), unit(P(math.cos(a) * 0.55, math.sin(a) * 0.4, 1.3)), 23 * s + 2, 1.3, 1.5 * s + 0.5, 5, PALE if k % 2 else None)
        if stage >= 2:
            r = 4.6 if ripe else 2.7
            at = P(x, y, r * 0.75)
            for k in range(6):
                a = k * math.tau / 6
                p.egg(FRUIT if k % 2 else SECOND, at + P(math.cos(a), math.sin(a), 0) * r * 0.42, (r * 0.5, r * 0.56, r * 0.82))
            p.rod(FRUIT, at + P(0, 0, r * 0.5), r * 0.42, at + P(0, 0, r * 1.5), r * 0.2, 1)


def tree(fruit, color, second=None, leaf="fresh", bark=(112, 82, 56), extra=None, **spec):
    return crown_tree, fruit, color, second, leaf, bark, extra, spec


def other(build, fruit, color, second=None, leaf="fresh", bark=(112, 82, 56), extra=None, **spec):
    return build, fruit, color, second, leaf, bark, extra, spec


# How every crop grows: the kind of plant, its fruit, and their colors.
CROPS = {
    "spinach": other(spinach, None, (70, 140, 50), None, "fresh", extra=(168, 196, 104)),
    "cabbage": other(cabbage, None, (150, 194, 98), (178, 214, 122), "blue"),
    "palay": other(rice, None, (232, 190, 84), (206, 154, 58), "bright"),
    "talong": other(eggplant, None, (92, 42, 118), (160, 104, 184), "fresh", extra=(96, 138, 62)),
    "sitaw": other(trellis, long_beans, (150, 196, 72), (122, 170, 62), "fresh", bark=(104, 112, 60)),
    "kalabasa": other(ground_vine, ribbed, (226, 142, 52), (196, 108, 36), "deep", size=10.5),
    "gabi": other(taro, None, (134, 96, 66), (98, 68, 48), "blue", extra=(132, 92, 104)),
    "bawang": other(garlic, None, (240, 230, 212), (206, 180, 190), "bright"),
    "atis": tree(knobby, (150, 180, 92), (118, 152, 74), size=5.4, slim=0.42),
    "abukado": tree(two_tone(0.82, 1.22), (104, 62, 78), (134, 84, 92), "bright", size=5.9, count=8),
    "balimbing": tree(star, (255, 226, 84), (246, 196, 52), "fresh", size=5.6, shape="wide"),
    "batwan": tree(simple(0.95, 0.85), (178, 200, 82), leaf="deep", size=4.6, count=9, shape="cone"),
    "bayabas": tree(two_tone(0.95, 1.05), (152, 186, 78), (190, 206, 104), "olive", (150, 112, 78), size=5.2),
    "buko": other(coconut_palm, two_tone(0.95, 1.05), (150, 178, 60), (208, 196, 84), bark=(136, 116, 88)),
    "caimito": tree(simple(1, 1), (138, 60, 128), leaf="deep", bark=(104, 80, 60), size=5.4),
    "chico": tree(simple(0.9, 1.05), (172, 116, 66), leaf="deep", size=5.2, count=8),
    "dalandan": tree(two_tone(1, 0.95), (156, 176, 56), (216, 186, 58), "deep", size=5.6),
    "dalanghita": tree(simple(1.05, 0.88), (246, 138, 32), leaf="deep", size=5.6, count=8),
    "dayap": tree(simple(0.9, 0.9), (132, 190, 58), leaf="fresh", size=5.0, count=9, tall=36, wide=24),
    "duhat": tree(bunch(7, 0.62, 1.2), (84, 46, 124), leaf="fresh", size=4.0, count=7),
    "durian": tree(spiky(0.34, 60, (0.95, 1.2), 1.0), (172, 164, 64), (218, 204, 98), "fresh", size=8.6, count=5, shape="cone", tall=48),
    "guyabano": tree(spiky(0.24, 34, (0.88, 1.2), 0.6), (84, 144, 58), (142, 186, 84), "deep", size=7.6, count=5),
    "kalamansi": tree(simple(0.95, 0.95), (166, 200, 54), leaf="deep", tall=17, wide=23, high=20, size=4.0, count=9),
    "kamias": tree(slim, (196, 226, 84), leaf="deep", slim=0.34, size=4.8, where="trunk", tall=56, wide=24, high=17,
                   spots=((-5, 41, 0.7), (5, 37, 0.8), (-5, 29, 0.6), (5, 24, 0.7), (-4, 16, 0.6), (4, 11, 0.5))),
    "kasoy": tree(cashew, (232, 84, 40), leaf="bright", extra=(142, 120, 88), size=5.0, shape="wide", tall=36),
    "langka": tree(jack, (204, 196, 78), (232, 220, 112), "deep", size=9.0, where="trunk", tall=52,
                   spots=((-6, 36, 0.5), (6, 27, 0.55), (-4, 14, 0.5))),
    "lanzones": tree(bunch(9, 0.66, 1.0, 1.5, 3.0), (232, 204, 128), leaf="fresh", size=4.0, count=7),
    "mabolo": tree(capped, (186, 62, 46), leaf="deep", extra=(150, 140, 84), size=5.4),
    "makopa": tree(bell, (232, 62, 76), leaf="deep", size=5.2, count=9),
    "mangga": (crown_tree, mango, (246, 180, 48), (238, 112, 54), "deep", (108, 82, 58), None,
               dict(size=5.8, slim=0.27, leaf=9.6, droop=0.85, count=8, tall=44, wide=29, high=23)),
    "mangosteen": tree(capped, (112, 38, 76), leaf="deep", extra=(140, 166, 84), size=5.6, shape="cone"),
    "melon": other(ground_vine, netted, (240, 190, 96), (252, 230, 168), "fresh", size=9.6),
    "pakwan": other(ground_vine, striped, (190, 232, 112), (48, 112, 46), "fresh", size=11),
    "papaya": other(papaya_plant, two_tone(0.78, 1.3), (226, 168, 56), (250, 150, 46), "fresh", (148, 128, 96)),
    "pili": tree(slim, (76, 50, 104), leaf="fresh", size=4.6, count=8, tall=50),
    "pinya": other(pineapple, None, (232, 160, 44), (250, 196, 78), "blue"),
    "rambutan": tree(spiky(0.55, 40, (0.9, 0.95), 0.45), (222, 48, 40), (236, 116, 56), "fresh", size=4.7, count=9),
    "saging": other(banana_plant, None, (252, 210, 66), (232, 178, 44), "bright", (136, 140, 74), (128, 42, 74)),
    "sampalok": tree(pods, (164, 108, 62), (138, 86, 48), "fresh", size=3.5, count=8, shape="wide", slim=0.3, full=70),
    "santol": tree(two_tone(1.02, 0.95), (222, 162, 78), (248, 194, 104), "fresh", size=5.8),
    "suha": tree(two_tone(1.05, 1.02), (170, 186, 84), (216, 212, 110), "deep", size=7.4, count=6),
    "tiesa": tree(simple(0.86, 1.15), (252, 178, 40), leaf="fresh", size=5.4, count=8),
    "ubas": other(trellis, bunch(12, 0.70, 1.0, 1.55, 3.2), (134, 60, 142), leaf="bright", bark=(98, 72, 52)),
}


def _finish(tiny):
    """Clear colors, a dark rim so that it stands out, and a soft shadow."""
    cover = tiny[..., 3]
    solid = cover > 0.45
    rgb = np.clip(tiny[..., :3] / np.maximum(cover, 1e-3)[..., None], 0, 255)
    rgb = grade(rgb, 1.16, 1.08, 0.94)
    inside = solid & np.roll(solid, 1, 0) & np.roll(solid, -1, 0) & np.roll(solid, 1, 1) & np.roll(solid, -1, 1)
    rgb = np.where((solid & ~inside)[..., None], rgb * 0.42, rgb)
    size = tiny.shape[0]
    y, x = np.mgrid[0:size, 0:size] + 0.5
    wide = np.clip((np.ptp(np.nonzero(solid.any(0))[0])) * 0.42, 9, 30)
    shadow = 125 * np.clip(1.15 - np.hypot((x - 68) / wide, (y - 116) / (wide * 0.42)), 0, 1)
    out = np.dstack((np.where(solid[..., None], rgb, 0), np.where(solid, 255, shadow)))
    return out.clip(0, 255).astype(np.uint8)


def figure(key, stage):
    build, fruit, color, second, leaf, bark, extra, spec = CROPS[key]
    dry = stage in WITHERED
    bare = stage == PICKED or dry
    if bare:
        stage = int(stage[-1]) if dry else 2
    ripe = stage == STAGES - 1
    color = np.array(color, float)
    second = color * 1.12 if second is None else np.array(second, float)
    if not ripe:  # still green
        color, second = color * 0.25 + np.array(GREEN) * 0.75, second * 0.25 + np.array(GREEN) * 0.82
    colors = {
        **LEAVES[leaf], BARK: bark, FRUIT: color, SECOND: second, STEM: (108, 122, 58),
        EXTRA: extra or (150, 150, 90), POLE: (166, 138, 84), FLOWER: (246, 214, 96),
    }
    if key == "cabbage":
        colors[FLOWER] = (222, 236, 186)
    if key in ("buko", "papaya"):
        colors[POLE] = np.array(bark) * 0.72
    if key == "saging":
        colors[POLE] = (152, 120, 72)
    if dry:  # brown leaves, grey wood, and nothing green left
        colors.update(LEAVES["dry"])
        for part in (STEM, POLE) if key != "ubas" else (STEM,):
            colors[part] = (112, 88, 56)
        for part in (FRUIT, SECOND, EXTRA, FLOWER):
            colors[part] = (100, 80, 50)
        colors[SECOND] = (116, 94, 60)
        colors[BARK] = np.array(bark) * 0.55 + 42
    colors = {k: np.clip(v, 0, 255) for k, v in colors.items()}
    p = Plant([sum(map(ord, key)), 5], (0.36, 0.68, 1.0, 1.0)[stage], colors)
    if key in ("abukado", "kalamansi"):
        spec = {**spec, "leaf": 8.4 if key == "abukado" else 5.4}
    if bare:
        # Everything a plant does for its fruit it does in stage 2 and later.
        spec, fruit = {**spec, "bare": True, "dry": dry}, lambda *_: None
    build(p, stage, spec, fruit, ripe)
    return p.fig


def make_all(keys=None):
    """Yield (file name, picture): KEY_0 to KEY_2 while growing, and KEY when ripe.

    Plants that bear again also have KEY_picked, and those with a season have
    KEY_withered_0 to KEY_withered_2.
    """
    from obj.items.catalog import ALL_YEAR, CROPS as SOLD

    names = []
    for key in keys or CROPS:
        names += [(key, stage) for stage in range(STAGES)]
        names += [(key, PICKED)] * SOLD[key].regrows
        names += [(key, stage) for stage in WITHERED if SOLD[key].seasons != ALL_YEAR]
    pictures = hero.render([figure(*name) for name in names], finish=_finish)
    for (key, stage), picture in zip(names, pictures):
        end = "" if stage == STAGES - 1 else f"_{stage}"
        yield f"{key}{end}.png", picture
