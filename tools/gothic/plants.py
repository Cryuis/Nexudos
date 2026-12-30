"""Gnarled trees, palms, bamboo, crops, flames and ground litter."""

import math

import cv2
import numpy as np

Z = 4  # drawn this many times larger, then shrunk
SHIFT = 4
ONE = 1 << SHIFT


class Canvas:
    def __init__(self, width, height):
        self.size = (width, height)
        self.a = np.zeros((height * Z, width * Z, 4), np.float32)

    def _p(self, x, y):
        return round(x * Z * ONE), round(y * Z * ONE)

    def line(self, x0, y0, x1, y1, width, color):
        cv2.line(self.a, self._p(x0, y0), self._p(x1, y1),
                 (*map(float, np.clip(color, 1, 255)), 255.0),
                 max(1, round(width * Z)), cv2.LINE_8, SHIFT)

    def blob(self, x, y, rx, ry, angle, color):
        cv2.ellipse(self.a, self._p(x, y),
                    (max(1, round(rx * Z * ONE)), max(1, round(ry * Z * ONE))),
                    math.degrees(angle), 0, 360,
                    (*map(float, np.clip(color, 1, 255)), 255.0), -1, cv2.LINE_8, SHIFT)

    def result(self, shadows=()):
        """Shrink to game size and lay soft shadows underneath."""
        width, height = self.size
        solid = self.a[..., 3:] / 255
        rgb = cv2.resize(self.a[..., :3] * solid, (width, height), interpolation=cv2.INTER_AREA)
        alpha = cv2.resize(solid[..., 0], (width, height), interpolation=cv2.INTER_AREA)
        y, x = np.mgrid[0:height, 0:width] + 0.5
        dark = np.zeros((height, width))
        for cx, cy, rx, ry, strength in shadows:
            d = np.hypot((x - cx) / rx, (y - cy) / ry)
            dark = np.maximum(dark, strength * np.clip(1.15 - d, 0, 1) ** 0.8)
        total = alpha + dark * (1 - alpha)
        rgb = rgb / np.maximum(total, 1e-4)[..., None]
        return np.dstack((rgb, total * 255))


def shade(base, amount):
    return np.array(base, float) * amount


def limb(c, rng, x0, y0, x1, y1, w0, w1, base, depth=0.0):
    """A stretch of bark, lit from the upper left, with dark furrows."""
    steps = max(2, int(math.hypot(x1 - x0, y1 - y0) / 1.6))
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy) + 1e-6
    nx, ny = dy / length, -dx / length
    if nx > 0 or (nx == 0 and ny > 0):
        nx, ny = -nx, -ny
    strands = 7
    for k in range(strands):
        f = (k / (strands - 1)) * 2 - 1  # -1 is the lit side
        lit = 0.42 + 0.78 * max(0, -f * 0.8 + 0.25) ** 1.2
        lit *= 1 - 0.35 * depth
        for s in range(steps):
            t0, t1 = s / steps, (s + 1.2) / steps
            w = w0 + (w1 - w0) * t0
            tone = lit * (0.68 + 0.6 * rng.random())
            off = -f * w * 0.46
            c.line(x0 + dx * t0 + nx * off, y0 + dy * t0 + ny * off,
                   x0 + dx * t1 + nx * off, y0 + dy * t1 + ny * off,
                   max(0.4, w / strands * 1.5), shade(base, tone))


BARK = (92, 76, 58)


def gnarled(rng, leafiness, lean):
    """A twisted old tree: buttress roots, crooked limbs, ragged leaves."""
    width, height, bx, by = 130, 170, 65, 156
    c = Canvas(width, height)
    limbs, tips = [], []

    def grow(x, y, angle, length, thick, level, z):
        pieces = 3
        for _ in range(pieces):
            angle += rng.normal() * 0.27
            angle += (-math.pi / 2 - angle) * 0.05
            nx = x + math.cos(angle) * length / pieces
            ny = y + math.sin(angle) * length / pieces * 0.94
            # Boughs near the side of the picture turn back towards the middle.
            nx += (bx - nx) * 0.55 * max(0.0, abs(nx - bx) / 40 - 0.6)
            nx = min(max(nx, 18), width - 18)
            ny = max(ny, 14)
            limbs.append((z, x, y, nx, ny, thick, thick * 0.86))
            x, y, thick = nx, ny, thick * 0.86
            if level >= 2:
                tips.append((x, y, z, level))
        if level >= 4 or thick < 0.7:
            return
        count = 3 if level == 0 else 2 + (rng.random() < 0.35)
        spread = 0.62 if level == 0 else 0.55
        for i in range(count):
            turn = (i - (count - 1) / 2) * spread * 1.35 + rng.normal() * 0.16
            grow(x, y, angle + turn, length * (0.70 + 0.2 * rng.random()),
                 thick * (0.66 + 0.12 * rng.random()), level + 1,
                 z + rng.normal() * 0.5)

    for i, turn in enumerate((-1.25, -0.8, -0.3, 0.35, 0.85, 1.3)):
        reach = 15 + 7 * rng.random()
        x1, y1 = bx + math.sin(turn) * reach, by + 2 + math.cos(turn) * 5 - 3
        limbs.append((-3 + math.cos(turn), bx + math.sin(turn) * 3, by - 13, bx + math.sin(turn) * reach * 0.5, by - 4 + math.cos(turn) * 2, 4.4, 3.2))
        limbs.append((-3 + math.cos(turn), bx + math.sin(turn) * reach * 0.5, by - 4 + math.cos(turn) * 2, x1, y1, 3.2, 1.0))
    grow(bx, by - 7, -math.pi / 2 + lean, 45, 10.5, 0, 0.0)
    limbs.sort(key=lambda item: item[0])
    ends = [tip for tip in tips if tip[3] >= 2]

    leaves = []
    top = min(t[1] for t in ends)
    for x, y, z, level in ends:
        if rng.random() > leafiness * 1.15:
            continue
        r = 6.5 + 5.5 * rng.random()
        for _ in range(int(105 * leafiness)):
            u = rng.normal(size=3)
            u /= np.linalg.norm(u)
            q = (0.35 + 0.75 * rng.random()) * r
            px, py = x + u[0] * q * 1.3, y + u[1] * q * 0.72
            # Thin out towards the sides, so no treetop ends in a straight line.
            room = min(px, width - px) - 2 - 9 * rng.random()
            if room < 0 or not (3 < py < by - 30):
                continue
            light = max(0, -0.50 * u[0] - 0.72 * u[1] + 0.40 * u[2])
            high = 1 - (py - top) / max(1, by - 45 - top)
            tone = (0.24 + 0.85 * light) * (0.42 + 0.75 * max(0, high)) + 0.13 * rng.random()
            leaves.append((z + u[2] * q / 12, px, py, tone, rng.random()))
    leaves.sort(key=lambda item: item[0])
    green, dry = np.array((70, 75, 39)), np.array((96, 74, 40))
    middle = float(np.median([leaf[0] for leaf in leaves])) if leaves else 0
    drawn = 0

    def leaf(item):
        _, px, py, tone, pick = item
        color = dry if pick < 0.12 else green * (0.85 + 0.3 * pick)
        c.blob(px, py, 1.55, 0.8, rng.random() * math.pi, shade(color, tone * 1.28))

    for item in leaves:
        if item[0] < middle - 0.15:
            leaf(item)
            drawn += 1
    for z, x0, y0, x1, y1, w0, w1 in limbs:
        limb(c, rng, x0, y0, x1, y1, w0, w1, BARK, max(0.0, min(1.0, -z * 0.4)) if z > -2 else 0)
    for item in leaves[drawn:]:
        leaf(item)
    # Beards of moss hang from the outer boughs.
    for x, y, z, _ in ends:
        if rng.random() < 0.30:
            fall = 6 + 13 * rng.random()
            for _ in range(3):
                sx = x + rng.normal() * 1.6
                f = fall * (0.5 + 0.6 * rng.random())
                c.line(sx, y, sx + rng.normal() * 0.8, y + f, 0.5, shade((74, 78, 52), 0.5 + 0.5 * rng.random()))
    return c.result([(bx + 14, by, 44, 12, 0.52), (bx + 3, by + 1, 20, 7, 0.55)])


def frond(c, rng, x, y, angle, length, droop, base, wide=0.2):
    points = []
    for i in range(23):
        t = i / 22
        points.append((x + math.cos(angle) * length * t,
                       y + math.sin(angle) * length * 0.55 * t
                       - math.sin(t * 2.2) * length * 0.24 + droop * t * t * length))
    for side in (1, -1):
        for i in range(2, 22):
            if rng.random() < 0.16:  # torn and missing blades
                continue
            (x0, y0), (x1, y1) = points[i - 1], points[i]
            dx, dy = x1 - x0, y1 - y0
            d = math.hypot(dx, dy) + 1e-6
            t = i / 22
            blade = length * wide * math.sin(math.pi * min(1, 0.12 + t * 0.92)) ** 0.7
            nx, ny = -dy / d * side, dx / d * side
            ex = x1 + dx / d * blade * 0.6 + nx * blade * 0.75
            ey = y1 + dy / d * blade * 0.6 + ny * blade * 0.5 + blade * 0.6
            tone = (0.95 if side * math.cos(angle) > 0 else 0.5) * (0.6 + 0.6 * rng.random())
            color = (104, 84, 48) if rng.random() < 0.14 else base
            c.line(x1, y1, (x1 + ex) / 2 + nx, (y1 + ey) / 2 - blade * 0.08, 1.0, shade(color, tone))
            c.line((x1 + ex) / 2 + nx, (y1 + ey) / 2 - blade * 0.08, ex, ey, 0.75, shade(color, tone * 0.85))
    for a, b in zip(points, points[1:]):
        c.line(*a, *b, 0.8, (74, 66, 40))


def palm(rng, lean, tall):
    bx, by = 75, 170
    c = Canvas(150, 186)
    trunk = [(bx + lean * (i / 20) ** 1.7, by - tall * i / 20) for i in range(21)]
    for i in range(20):
        w = 5.4 - 2.1 * i / 20
        limb(c, rng, *trunk[i], *trunk[i + 1], w * (1.12 if i % 2 else 0.94), w, (92, 78, 58) if i % 2 else (68, 56, 42))
    tx, ty = trunk[-1]
    for k in range(6):  # dead fronds hanging against the trunk
        frond(c, rng, tx, ty + 2, rng.random() * math.tau, 18, 1.15, (86, 68, 42), 0.12)
    angles = np.linspace(0, math.tau, 12, endpoint=False) + rng.random() * 0.4
    for a in sorted(angles, key=math.sin):
        back = math.sin(a) < 0.2
        frond(c, rng, tx, ty, a, 42 + rng.random() * 12, 0.5 + 0.3 * rng.random() + (0 if back else 0.12),
              (54, 62, 34) if back else (80, 86, 46))
    return c.result([(bx + 12, by, 34, 11, 0.45)])


def bamboo(rng):
    bx, by = 55, 150
    c = Canvas(110, 162)
    for _ in range(18):
        x0, y0 = bx + rng.normal() * 9, by + rng.normal() * 3.5
        bend, tall = rng.normal() * 17, 88 + rng.random() * 44
        q = [(x0 + bend * (t / 14) ** 1.8, y0 - tall * t / 14) for t in range(15)]
        depth = 0.55 + 0.5 * (y0 - by + 6) / 12
        for t in range(14):
            limb(c, rng, *q[t], *q[t + 1], 2.4 - 1.1 * t / 14, 2.3 - 1.1 * t / 14, shade((106, 100, 58), depth))
            c.line(q[t][0] - 1, q[t][1], q[t][0] + 1, q[t][1], 0.6, (30, 28, 16))
            if t > 4:
                for _ in range(5):
                    a, reach = rng.random() * 7, 5 + rng.random() * 6
                    c.line(*q[t], q[t][0] + math.cos(a) * reach, q[t][1] + math.sin(a) * reach * 0.5 + reach * 0.5, 0.95,
                           shade((82, 88, 46) if rng.random() > 0.2 else (106, 90, 50), depth * (0.45 + 0.7 * rng.random())))
    return c.result([(bx + 10, by, 32, 12, 0.45)])


def banana(rng):
    bx, by = 50, 92
    c = Canvas(100, 102)
    limb(c, rng, bx, by, bx - 1, by - 36, 8, 5, (88, 80, 50))
    for a in sorted(np.linspace(0, math.tau, 9, endpoint=False) + 0.3, key=math.sin):
        frond(c, rng, bx, by - 34, a, 34, 0.45, (74, 84, 44), 0.18)
    return c.result([(bx + 6, by, 24, 9, 0.45)])


def crop(rng, base, tip, tall):
    c = Canvas(60, 52)
    for j in range(5):
        for i in range(5):
            x, y = 30 + (i - j) * 5.2, 26 + (i + j) * 2.55
            for _ in range(10):
                a, h = rng.normal() * 0.5, tall * (0.6 + 0.6 * rng.random())
                tone = 0.4 + 0.75 * rng.random()
                sx = x + rng.normal() * 2
                c.line(sx, y, x + a * 4, y - h * 0.55, 0.75, shade(base, tone * 0.6))
                c.line(x + a * 4, y - h * 0.55, x + a * 8, y - h, 0.75, shade(base, tone))
                if tip and rng.random() < 0.6:
                    c.blob(x + a * 8, y - h, 1.0, 0.8, 0, shade(tip, tone))
    return c.result()


def ripe(rng, kind):
    """A tile of plants ready to pick, on a clear background."""
    c = Canvas(50, 25)
    spots = [((i - j) * 7.2, (i + j - 2) * 3.4) for i in range(3) for j in range(3)]
    for dx, dy in sorted(spots, key=lambda s: s[1]):
        x, y = 25 + dx + rng.normal() * 0.5, 13.5 + dy
        c.blob(x + 0.8, y + 1, 3.6, 1.7, 0, (12, 11, 7))
        for k in range(11):
            a = k / 11 * math.tau + rng.random() * 0.4
            tone = 0.62 - 0.26 * math.cos(a) - 0.2 * math.sin(a) + 0.2 * rng.random()
            c.blob(x + math.cos(a) * 2.1, y - 1.2 + math.sin(a) * 1.0, 1.9, 0.9,
                   math.atan2(math.sin(a) * 0.5, math.cos(a)), shade((74, 88, 44), tone))
        if kind == "cabbage":
            for r, tone in ((2.1, 0.62), (1.6, 0.85), (0.9, 1.08)):
                c.blob(x - (2.1 - r) * 0.45, y - 2.0 - (2.1 - r) * 0.4, r, r * 0.85, 0, shade((112, 122, 72), tone))
    return c.result()


def flame(torch, frame, rng):
    """Put a ragged flame and a faint glow on the burnt-out torch."""
    height, width = torch.shape[:2]
    head = torch[: height // 3, :, 3] > 150
    ys, xs = np.nonzero(head)
    x0, y0 = xs[ys < ys.min() + 9].mean() + 0.5, ys.min() + 9.0
    y, x = np.mgrid[0:height, 0:width] + 0.5
    out = torch.astype(np.float32).copy()
    out[: int(y0) - 1, :, 3] = 0  # the old round bulb
    up = np.clip((y0 + 4 - y) / 15.0, 0, 1.2)
    sway = np.sin(up * 4.2 + frame * math.tau / 4) * 1.9 * up + np.sin(up * 9 - frame * math.tau / 4 * 2) * 0.7 * up
    lick = 0.86 + 0.13 * math.sin(frame * math.tau / 4 + 1)
    half = 4.1 * np.sqrt(np.clip(up * 5, 0, 1)) * np.clip(1 - up / lick, 0, 1) ** 0.75
    heat = np.clip(1 - np.abs(x - x0 - sway) / np.maximum(half, 0.05), 0, 1) * (y < y0 + 4)
    heat = np.where(half > 0.05, heat, 0)
    hot = np.stack([np.interp(heat, (0, 0.25, 0.6, 1), v) for v in ((120, 196, 246, 255), (28, 84, 158, 226), (8, 14, 44, 134))], -1)
    fire = heat > 0.02
    glow = 62 * np.clip(1 - np.hypot(x - x0, (y - y0 + 4)) / 17, 0, 1) ** 1.6
    empty = out[..., 3] < 90
    out[..., :3] = np.where(empty[..., None], (188, 92, 30), out[..., :3])
    out[..., 3] = np.where(empty, np.maximum(glow, 0), out[..., 3])
    out[..., :3] = np.where(fire[..., None], hot, out[..., :3])
    out[..., 3] = np.where(fire, 255, out[..., 3])
    return out


def litter(rng, kind):
    """Small things lying on the ground. They fit inside one tile."""
    c = Canvas(34, 20)
    cx, cy = 17, 11
    if kind == "pebbles":
        for _ in range(7):
            x, y, r = cx + rng.normal() * 6, cy + rng.normal() * 2.6, 0.8 + 1.5 * rng.random()
            c.blob(x + 0.5, y + 0.6, r * 1.2, r * 0.8, 0, (16, 14, 12))
            c.blob(x, y, r * 1.1, r * 0.75, 0, shade((78, 74, 66), 0.6 + 0.3 * rng.random()))
            c.blob(x - r * 0.3, y - r * 0.25, r * 0.55, r * 0.35, 0, shade((112, 106, 94), 0.8))
    elif kind == "bones":
        for _ in range(4):
            x, y, a = cx + rng.normal() * 5, cy + rng.normal() * 2, rng.random() * math.pi
            ex, ey = math.cos(a) * 3.6, math.sin(a) * 1.7
            c.line(x - ex, y - ey + 0.7, x + ex, y + ey + 0.7, 1.2, (18, 15, 12))
            c.line(x - ex, y - ey, x + ex, y + ey, 0.9, (134, 124, 100))
            for s in (1, -1):
                c.blob(x + ex * s, y + ey * s, 0.95, 0.75, 0, (146, 136, 112))
    elif kind == "leaves":
        for _ in range(16):
            c.blob(cx + rng.normal() * 6.5, cy + rng.normal() * 2.8, 1.3, 0.6, rng.random() * 3,
                   shade((96, 70, 38), 0.45 + 0.6 * rng.random()))
    else:  # a tuft of dead grass
        for _ in range(26):
            x, a = cx + rng.normal() * 3.4, rng.normal() * 0.7
            c.line(x, cy + 4 + rng.normal(), x + a * 5, cy - 3 - 4 * rng.random(), 0.6,
                   shade((102, 94, 54), 0.35 + 0.65 * rng.random()))
    return c.result()
