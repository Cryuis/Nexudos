"""The plank floor of every room, and the fire in the hearth."""

import math

import numpy as np

PERIOD = 4  # the floor repeats after this many tiles, so its grain has no seams
PLANKS = 2  # boards across one tile
FLOOR = np.array((60, 48, 36), float)
FIRE_SIZE = (40, 44)  # pixels; the logs lie at the middle of the bottom
FIRE_FRAMES = 16
FINE = 6


def floor(mask):
    """Yield (column, row, RGBA picture) of the floor; mask is a tile's outline."""
    height, width = mask.shape
    n = 5
    y, x = (np.mgrid[0 : height * n, 0 : width * n] + 0.5) / n
    # Where each point lies on the ground, in tiles, from the tile's own middle.
    a, b = (x - width / 2) / (width / 2), (y - height / 2) / (height / 2)
    across, along = (a + b) / 2 + 0.5, (b - a) / 2 + 0.5
    rng = np.random.default_rng(12)
    boards = PERIOD * PLANKS
    tone = 0.86 + 0.28 * rng.random(boards * 2)
    warm = rng.normal(size=boards * 2) * 0.03
    joint = (np.arange(boards) * 2.47 + rng.random(boards) * 0.9) % PERIOD
    seeds = rng.integers(1 << 30, size=boards)
    for column in range(PERIOD):
        for row in range(PERIOD):
            u, v = (across + column) % PERIOD, (along + row) % PERIOD
            board = np.clip((u * PLANKS).astype(int), 0, boards - 1)
            inside = u * PLANKS - board  # 0 to 1 across the board
            past = (v - joint[board]) % PERIOD
            second = (past > PERIOD * 0.52).astype(int)
            light = tone[board + boards * second]
            grain = np.zeros_like(u)
            for k in np.unique(board):
                here = np.random.default_rng(seeds[k])
                bend = 0.10 * np.sin(math.tau * v / PERIOD * 2 + here.random() * 6)
                lines = sum(
                    w * np.sin(f * (inside + bend) + here.random() * 6 + 0.7 * np.sin(math.tau * v / PERIOD * m + here.random() * 6))
                    for f, w, m in ((9, 0.05, 1), (17, 0.045, 2), (29, 0.03, 3))
                )
                grain = np.where(board == k, lines, grain)
            light = light + grain
            # A dark gap between boards, with a lit edge beside it.
            gap = np.minimum(inside, 1 - inside)
            light = light * np.interp(gap, (0.0, 0.035, 0.09), (0.36, 0.62, 1.0))
            light = light + 0.13 * np.exp(-(((inside - 0.13) / 0.05) ** 2))
            end = np.minimum(np.minimum(past, PERIOD - past), np.abs(past - PERIOD * 0.52))
            light = light * np.interp(end, (0.0, 0.022, 0.05), (0.42, 0.66, 1.0))
            nail = np.hypot(end - 0.085, (np.abs(inside - 0.5) - 0.24) / PLANKS)
            light = light * np.interp(nail, (0.0, 0.016, 0.026), (0.45, 0.55, 1.0))
            tint = warm[board + boards * second]
            rgb = FLOOR * light[..., None] * np.stack((1 + tint, np.ones_like(tint), 1 - tint), -1)
            rgb = rgb.reshape(height, n, width, n, 3).mean((1, 3))
            yield column, row, np.dstack((rgb, mask)).clip(0, 255).astype(np.uint8)


HEAT = (0.0, 0.10, 0.28, 0.52, 0.78, 1.0)
HOT = ((70, 12, 6), (150, 34, 10), (214, 84, 18), (244, 150, 40), (255, 214, 104), (255, 246, 206))


def fire():
    """Yield the frames of a wood fire that burns in a loop."""
    width, height = FIRE_SIZE
    y, x = (np.mgrid[0 : height * FINE, 0 : width * FINE] + 0.5) / FINE
    x, up = x - width / 2, height - 5 - y
    # (from the middle, height, half width, turns a loop, phase)
    tongues = (
        (-6.5, 15, 3.6, 2, 0.1), (-2.6, 23, 4.4, 1, 0.55), (1.8, 27, 4.8, 2, 0.35),
        (5.6, 18, 3.8, 1, 0.9), (8.6, 11, 2.8, 3, 0.2), (-9.2, 9, 2.6, 3, 0.7),
    )
    for frame in range(FIRE_FRAMES):
        t = frame / FIRE_FRAMES
        heat = np.zeros_like(x)
        for base, tall, wide, turns, phase in tongues:
            beat = math.sin(math.tau * (turns * t + phase))
            reach = tall * (0.84 + 0.16 * beat + 0.08 * math.sin(math.tau * (3 * t + phase * 3)))
            h = np.clip(up / reach, 0, 1)
            sway = h ** 1.4 * (2.6 * np.sin(math.tau * (turns * t + phase) - 3.2 * h) + 1.2 * np.sin(math.tau * (2 * t - phase) + 6.5 * h))
            half = wide * (1 - h) ** 0.72 * (0.62 + 0.9 * np.sqrt(np.clip(h * 3, 0, 1))) / 1.35
            tongue = np.clip(1 - np.abs(x - base * (1 - 0.35 * h) - sway) / np.maximum(half, 0.05), 0, 1)
            tongue = np.where((up > -1.5) & (h < 1), tongue ** 0.8 * (1 - 0.55 * h), 0)
            heat = 1 - (1 - heat) * (1 - 0.86 * tongue)
        # Pieces tear off and rise as the flames lick upward.
        tear = np.sin(x * 1.05 + math.tau * t * 2) * np.sin(up * 0.62 - math.tau * t * 3) * np.clip(up / 20, 0, 1)
        heat = np.clip(heat - 0.16 * np.clip(tear, 0, 1), 0, 1)
        # A bed of glowing coals under it.
        coal = np.clip(1 - np.hypot(x / 12.5, (up + 0.5) / 3.0), 0, 1) * (0.66 + 0.10 * math.sin(math.tau * t))
        heat = np.maximum(heat, coal * 0.8)
        rgb = np.stack([np.interp(heat, HEAT, [c[k] for c in HOT]) for k in range(3)], -1)
        alpha = np.interp(heat, (0.03, 0.14), (0, 1))
        for k in range(5):  # sparks
            life = (t * (1 + k % 2) + k * 0.23) % 1
            sx, sy = (k * 5.3 % 17) - 8 + 2.5 * math.sin(life * 7 + k), 8 + life * 29
            spark = np.hypot(x - sx, up - sy) < 0.62 * (1 - life * 0.5)
            rgb[spark], alpha = (255, 190, 90), np.where(spark, 1 - life ** 2, alpha)
        full = np.dstack((rgb * alpha[..., None], alpha))
        small = full.reshape(height, FINE, width, FINE, 4).mean((1, 3))
        cover = small[..., 3]
        rgb = small[..., :3] / np.maximum(cover, 1e-3)[..., None]
        yield np.dstack((rgb, cover * 255)).clip(0, 255).astype(np.uint8)
