"""Ground tiles whose edges always match, whichever variants sit side by side.

Every texture is painted on a torus (one tile wide in both grid directions).
What lies near a tile's border is the same in every variant of that ground, and
only the middle differs, so there are no seams and no visible grid.
"""

import math

import cv2
import numpy as np
from scipy import ndimage

from common import finish


TILE = (50, 25)
SS = 6  # samples along each axis of a pixel


def tile_uv(ss=SS):
    y, x = np.mgrid[0 : TILE[1] * ss, 0 : TILE[0] * ss]
    dx = ((x + 0.5) / ss - 25) / 25
    dy = ((y + 0.5) / ss - 12.5) / 12
    return (dx + dy) / 2 + 0.5, (dy - dx) / 2 + 0.5


U, V = tile_uv()
N = 192


def _noise(rng, cells):
    grid = rng.random((cells, cells))
    return ndimage.zoom(np.pad(grid, 4, mode="wrap"), N / cells, order=3, mode="grid-wrap", grid_mode=True)[
        4 * N // cells : 4 * N // cells + N, 4 * N // cells : 4 * N // cells + N]


def fbm(rng, cells, octaves=3, gain=0.55):
    total, weight, size = 0, 1, 0
    for o in range(octaves):
        c = cells * 2**o
        if N % c:
            break
        total = total + weight * _noise(rng, c)
        size += weight
        weight *= gain
    return np.clip(total / size, 0, 1)


_a = (np.arange(N) + 0.5) / N
_edge = np.minimum(_a, 1 - _a)
_edge = np.minimum(_edge[None], _edge[:, None])
MIDDLE = np.clip((_edge - 0.10) / 0.16, 0, 1)


class Variant:
    """Random textures that agree with their siblings along the borders."""

    def __init__(self, family, number):
        self.shared = np.random.default_rng([family, 0])
        self.own = np.random.default_rng([family, number + 1])

    def fbm(self, cells, octaves=3):
        a, b = fbm(self.shared, cells, octaves), fbm(self.own, cells, octaves)
        return a * (1 - MIDDLE) + b * MIDDLE

    def loose(self, chance, most):
        """A few things well inside the tile, different in every variant."""
        points = self.own.random((most, 5))[self.own.random(most) < chance]
        points[:, :2] = 0.22 + points[:, :2] * 0.56
        return points

    def points(self, count, border=0.16):
        """Scattered points; the ones by the border are common to all."""
        a, b = self.shared.random((count, 5)), self.own.random((count, 5))
        near = lambda p: np.minimum(np.minimum(p[:, 0], 1 - p[:, 0]), np.minimum(p[:, 1], 1 - p[:, 1])) < border
        return np.concatenate((a[near(a)], b[~near(b)]))


def mix(a, b, t):
    return np.array(a, float) * (1 - t[..., None]) + np.array(b, float) * t[..., None]


def sample(texture):
    return cv2.remap(texture.astype(np.float32), ((U % 1) * N).astype(np.float32) - 0.5,
                     ((V % 1) * N).astype(np.float32) - 0.5, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)


def strokes(image, points, draw):
    """Draw at every point, and again in each neighboring copy of the tile."""
    order = []
    for p in points:
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                u, v = p[0] + i, p[1] + j
                order.append((u + v, (u - v) * 25 + 25, (u + v - 1) * 12 + 12.5, p))
    for _, x, y, p in sorted(order, key=lambda o: (o[0], o[1])):
        if -8 < x < 58 and -8 < y < 34:
            draw(image, x * SS, y * SS, p)


def shrink(image):
    return cv2.resize(image.astype(np.float32), TILE, interpolation=cv2.INTER_AREA)


def blades(low, high, tall, lean=0.8):
    def draw(image, x, y, p):
        tone = 0.35 + 0.8 * p[2]
        color = (np.array(low) * (1 - p[3]) + np.array(high) * p[3]) * tone
        dx, dy = (p[4] - 0.5) * lean * tall * SS, -tall * (0.5 + 0.7 * p[2]) * SS
        cv2.line(image, (round(x), round(y)), (round(x + dx), round(y + dy)), color.tolist(), max(1, SS * 5 // 6), cv2.LINE_AA)
    return draw


def stones(image, x, y, p):
    r = (0.4 + 0.8 * p[2]) * SS
    tone = 0.55 + 0.35 * p[3]
    cv2.ellipse(image, (round(x + r * 0.4), round(y + r * 0.45)), (round(r * 1.2), round(r * 0.8)), 0, 0, 360, (15, 13, 10), -1, cv2.LINE_AA)
    cv2.ellipse(image, (round(x), round(y)), (round(r * 1.1), round(r * 0.7)), 0, 0, 360, (72 * tone, 66 * tone, 57 * tone), -1, cv2.LINE_AA)
    cv2.ellipse(image, (round(x - r * 0.3), round(y - r * 0.2)), (max(1, round(r * 0.5)), max(1, round(r * 0.3))), 0, 0, 360, (104 * tone, 96 * tone, 82 * tone), -1, cv2.LINE_AA)


def grass(t):
    base = mix((24, 24, 13), (46, 44, 24), t.fbm(6)) * (0.6 + 0.8 * t.fbm(48, 1))[..., None]
    image = sample(base).copy()
    strokes(image, t.points(210), blades((38, 44, 20), (74, 74, 36), 3.4))
    return image


def jungle_floor(t):
    base = mix((20, 19, 12), (42, 36, 22), t.fbm(6)) * (0.55 + 0.9 * t.fbm(48, 1))[..., None]
    image = sample(base).copy()

    def leaf(image, x, y, p):
        tone = 0.4 + 0.75 * p[2]
        color = np.array((74, 52, 30) if p[3] > 0.55 else (48, 50, 26)) * tone
        cv2.ellipse(image, (round(x), round(y)), (round(1.3 * SS), round(0.55 * SS)), p[4] * 180, 0, 360, color.tolist(), -1, cv2.LINE_AA)

    strokes(image, t.points(85), leaf)
    strokes(image, t.points(45), blades((34, 42, 20), (56, 62, 30), 3.6))
    return image


def road(t):
    f = t.fbm(6)
    base = mix((44, 33, 22), (82, 64, 43), f) * (0.62 + 0.75 * t.fbm(24, 2))[..., None]
    base = base * (1 - 0.35 * np.clip((0.42 - f) * 5, 0, 1))[..., None]
    image = sample(base).copy()
    strokes(image, t.loose(0.3, 6), stones)
    return image


def sand(t):
    ripple = 0.5 + 0.5 * np.sin((np.arange(N) / N * 6 + 0) * math.tau)[None] * np.ones((N, 1))
    image = sample(mix((84, 70, 50), (122, 104, 76), t.fbm(6)) * (0.74 + 0.4 * t.fbm(48, 1) + 0.08 * ripple)[..., None]).copy()
    strokes(image, t.loose(0.12, 3), stones)
    return image


def rock(t):
    f = t.fbm(6)
    crack = np.abs(t.fbm(12, 2) - 0.5)
    tone = (0.55 + 0.85 * t.fbm(24, 2)) * (0.35 + 0.65 * np.clip(crack * 22, 0, 1))
    image = sample(mix((40, 38, 35), (80, 75, 67), f) * tone[..., None]).copy()
    strokes(image, t.loose(0.5, 8), stones)
    return image


def plaza(t):
    """Worn cobbles, set by hand. Border stones are the same in every tile."""
    cells = 4
    pick = np.random.default_rng([91, 0])
    own = t.own
    seeds = []
    for j in range(cells):
        for i in range(cells):
            a, b = pick.random(4), own.random(4)
            r = a if i in (0, cells - 1) or j in (0, cells - 1) else b
            seeds.append(((i + 0.5 + (r[0] - 0.5) * 0.62) / cells, (j + 0.5 + (r[1] - 0.5) * 0.62) / cells, r[2], r[3]))
    seeds = np.array(seeds)
    y, x = np.mgrid[0:N, 0:N] / N
    d = []
    for su, sv, _, _ in seeds:
        dx, dy = np.abs(x - su), np.abs(y - sv)
        d.append(np.hypot(np.minimum(dx, 1 - dx), np.minimum(dy, 1 - dy)))
    d = np.array(d)
    order = np.argsort(d, 0)[:2]
    d1, d2 = np.take_along_axis(d, order, 0)
    gap = np.clip((d2 - d1) * cells * 5.0, 0, 1)
    who = seeds[order[0]]
    # Rounded tops: lit on the upper left, which is the low-v side on screen.
    slope = ((who[..., 0] - x + 0.5) % 1 - 0.5) * 0.4 + ((y - who[..., 1] + 0.5) % 1 - 0.5) * 0.25
    slope = slope + ((who[..., 1] - y + 0.5) % 1 - 0.5) * 0.45
    tone = (0.72 + 0.36 * who[..., 2]) * (1 + slope * 3.0) * (0.8 + 0.4 * t.fbm(48, 1))
    base = mix((70, 62, 50), (84, 70, 50), who[..., 3]) * tone[..., None]
    mortar = np.array((22, 19, 14)) * (0.7 + 0.8 * t.fbm(24, 1))[..., None]
    return sample(mortar * (1 - gap[..., None]) + base * gap[..., None])


def field_soil(t):
    row = 0.5 + 0.5 * np.sin(np.arange(N) / N * 6 * math.tau)[None] * np.ones((N, 1))
    image = sample(mix((22, 15, 10), (74, 54, 36), row) * (0.5 + 0.95 * t.fbm(24, 2))[..., None])
    return image


def seeds(image, x, y, p):
    tone = 0.6 + 0.5 * p[3]
    cv2.ellipse(image, (round(x), round(y)), (round(0.75 * SS), round(0.5 * SS)), 0, 0, 360,
                (128 * tone, 108 * tone, 70 * tone), -1, cv2.LINE_AA)


def sprout(size):
    def draw(image, x, y, p):
        for k in range(3 + size):
            a = k / (3 + size) * math.tau + p[4]
            tone = 0.6 - 0.25 * math.cos(a) + 0.35 * p[3]
            reach = (0.7 + 0.42 * size) * SS
            cv2.ellipse(image, (round(x + math.cos(a) * reach * 0.8), round(y - size * 1.5 + math.sin(a) * reach * 0.4)),
                        (max(1, round(reach * 0.75)), max(1, round(reach * 0.36))),
                        math.degrees(math.atan2(math.sin(a) * 0.5, math.cos(a))), 0, 360,
                        (72 * tone, 86 * tone, 42 * tone), -1, cv2.LINE_AA)
    return draw


def make_plots():
    """Yield the hand-tilled soil in each stage from bare to nearly ripe."""
    grid = np.array([((i + 0.5) / 4, (j + 0.5) / 4, 0.5, ((i * 7 + j * 3) % 5) / 5, i + j) for i in range(4) for j in range(4)])
    few = np.array([((i + 0.5) / 3, (j + 0.5) / 3, 0.5, ((i * 7 + j * 3) % 5) / 5, i + j) for i in range(3) for j in range(3)])
    stages = {
        "tilled": (1.0, None, None), "tilled_wet": (0.62, None, None),
        "seeded": (1.0, grid, seeds), "tilled_seeded": (1.0, grid, seeds),
        "tilled_seed_tile": (1.0, grid, seeds), "wetted_seed_tile": (0.62, grid, seeds),
        "spinach_growing_tile": (0.9, few, sprout(0)),
        "spinach_growing1": (0.9, few, sprout(1)), "spinach_growing2": (0.9, few, sprout(2)),
    }
    for name, (tone, points, draw) in stages.items():
        image = (field_soil(Variant(7, 0)) * tone).copy()
        if points is not None:
            strokes(image, points, draw)
        yield f"{name}.png", shrink(image)


def fallow(t):
    """Good dark soil that has not been worked yet: clods and a few weeds."""
    base = mix((34, 24, 16), (66, 48, 32), t.fbm(6)) * (0.55 + 0.85 * t.fbm(24, 2))[..., None]
    image = sample(base).copy()

    def clod(image, x, y, p):
        r, tone = (0.7 + 0.9 * p[2]) * SS, 0.75 + 0.5 * p[3]
        cv2.ellipse(image, (round(x), round(y + r * 0.35)), (round(r * 1.2), round(r * 0.7)), 0, 0, 360, (20, 14, 9), -1, cv2.LINE_AA)
        cv2.ellipse(image, (round(x), round(y)), (round(r), round(r * 0.6)), 0, 0, 360, (74 * tone, 54 * tone, 36 * tone), -1, cv2.LINE_AA)

    strokes(image, t.points(24), clod)
    strokes(image, t.loose(0.5, 7), blades((46, 48, 24), (78, 76, 38), 3.0))
    return image


def paddy(t):
    f = t.fbm(6)
    glint = np.clip((t.fbm(12, 2) - 0.62) * 9, 0, 1)
    return sample(mix((22, 28, 24), (42, 48, 38), f) * (0.75 + 0.45 * t.fbm(24, 1))[..., None] + glint[..., None] * np.array((18, 22, 20)))


def planks(t, across):
    boards = 8
    a = np.arange(N) / N * boards
    number = a.astype(int) % boards
    pick = np.random.default_rng([77, 5]).random(boards)
    grain = ndimage.zoom(t.own.random((6, 96)), (N / 6, 2), order=1, mode="grid-wrap", grid_mode=True)
    seam = np.clip((np.abs(a % 1 - 0.5) - 0.40) * 14, 0, 1)
    bevel = 1.12 - 0.3 * (a % 1)
    tone = (0.62 + 0.55 * pick[number]) * bevel * (1 - 0.85 * seam)
    image = np.array((86, 66, 46)) * (tone[None] * (0.55 + 0.75 * grain))[..., None]
    image *= (0.72 + 0.5 * t.fbm(6, 2))[..., None]
    if not across:
        image = image.transpose(1, 0, 2)
    return sample(image)


def water(family, number, frame, deep, light, foam, reef=False):
    t = Variant(family, number)
    base = t.fbm(6, 2)
    waves = [t.fbm(c, 1) for c in (12, 12, 16)]
    phase = frame * math.tau / 3
    swell = sum(np.sin(math.tau * w * 2 + phase + k * 2.1) for k, w in enumerate(waves)) / 3
    image = mix(deep, light, np.clip(0.25 + 0.5 * base + 0.42 * swell, 0, 1))
    if reef:
        coral = np.clip((t.fbm(12, 2) - 0.55) * 9, 0, 1)
        image = image * (1 - 0.55 * coral[..., None]) + 0.55 * coral[..., None] * mix((58, 44, 34), (74, 62, 42), t.fbm(24, 1))
    crest = np.clip(1 - np.abs(swell - 0.42) * 16, 0, 1)
    return sample(image + foam * crest[..., None] * np.array((0.9, 1, 0.95)))


GROUNDS = {
    "grass": (grass, 8), "jungle_floor": (jungle_floor, 6), "road": (road, 6),
    "sand": (sand, 6), "rock": (rock, 6), "plaza": (plaza, 6),
    "field_soil": (field_soil, 4), "paddy": (paddy, 4),
    "dock_x": (lambda t: planks(t, True), 3), "dock_y": (lambda t: planks(t, False), 3),
    "fallow": (fallow, 4),
}
WATERS = {
    "sea_deep": ((9, 15, 17), (20, 31, 33), 10),
    "sea": ((14, 24, 26), (32, 47, 46), 18),
    "sea_shallow": ((28, 45, 44), (55, 74, 66), 26),
    "reef": ((20, 35, 37), (40, 60, 57), 18),
    "river": ((15, 28, 29), (36, 54, 50), 26),
}


def make_tiles():
    """Yield (file name, RGB picture) for every ground tile of the big map."""
    for index, (name, (paint, count)) in enumerate(GROUNDS.items()):
        for i in range(count):
            yield f"{name}_{i}.png", shrink(paint(Variant(index + 1, i)))
    for index, (name, (deep, light, foam)) in enumerate(WATERS.items()):
        for i in range(4):
            for frame in range(3):
                yield f"{name}_{i}_f{frame}.png", shrink(
                    water(index + 40, i, frame, deep, light, foam, name == "reef"))


def mottling(size=512, seed=5):
    """A seamless picture of stains and worn patches, multiplied over the land."""
    rng = np.random.default_rng(seed)
    fy, fx = np.fft.fftfreq(size)[:, None], np.fft.fftfreq(size)[None]
    # Isometric ground: patches are twice as wide as they are tall.
    radius = np.hypot(fx * 1.0, fy * 0.5) * size

    def field(low, high):
        spectrum = np.fft.fft2(rng.normal(size=(size, size)))
        band = np.exp(-((radius / high) ** 2)) * (1 - np.exp(-((radius / low) ** 2)))
        out = np.fft.ifft2(spectrum * band).real
        return out / out.std()

    broad, fine = field(1.5, 4), field(6, 16)
    light = np.clip(0.86 + 0.10 * broad + 0.055 * fine, 0.5, 1)
    warm = np.clip(field(1.5, 3) * 0.03, -0.06, 0.06)
    return np.dstack((light * (1 + warm), light, light * (1 - warm))).clip(0, 1) * 255
