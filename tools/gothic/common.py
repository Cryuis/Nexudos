"""The one dark palette and finish that every picture in the game shares.

Diablo-era games drew everything with a single 256-color palette, which is much
of why their art hangs together. PALETTE below is an original set of muted
ramps, and finish() moves a picture onto it with a little ordered dithering.
"""

import numpy as np


# Each ramp runs from near black through a middle tone to its lightest tone.
RAMPS = (
    ((8, 7, 7), (72, 68, 62), (176, 168, 150)),  # stone and bone
    ((7, 8, 9), (56, 60, 62), (138, 144, 142)),  # cold iron
    ((9, 6, 4), (78, 56, 37), (168, 132, 92)),  # timber and earth
    ((10, 7, 3), (98, 76, 42), (190, 158, 98)),  # straw, rope and sand
    ((6, 8, 4), (46, 52, 26), (120, 122, 66)),  # olive leaves
    ((5, 8, 6), (32, 46, 32), (86, 104, 72)),  # deep forest
    ((12, 4, 3), (96, 28, 20), (178, 82, 56)),  # dried blood
    ((10, 5, 3), (92, 52, 34), (170, 112, 78)),  # clay and skin
    ((4, 8, 10), (32, 50, 56), (104, 130, 130)),  # murky water
    ((18, 6, 2), (182, 84, 18), (255, 214, 112)),  # fire and gold
)
PER_RAMP = 25


def _build_palette():
    colors = []
    for low, middle, high in RAMPS:
        for t in np.linspace(0, 1, PER_RAMP):
            a, b, k = (low, middle, t * 2) if t < 0.5 else (middle, high, t * 2 - 1)
            colors.append(np.array(a) * (1 - k) + np.array(b) * k)
    return np.array(colors, np.float32)


PALETTE = _build_palette()
_BAYER = np.array(
    [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32
) / 16 - 0.47
_WEIGHT = np.sqrt(np.array((0.30, 0.55, 0.15), np.float32))


def _lookup():
    """Nearest palette entry for every color, at 5 bits a channel."""
    from scipy.spatial import cKDTree

    axis = (np.arange(32) * 8 + 4).astype(np.float32)
    grid = np.stack(np.meshgrid(axis, axis, axis, indexing="ij"), -1).reshape(-1, 3)
    _, index = cKDTree(PALETTE * _WEIGHT).query(grid * _WEIGHT)
    return PALETTE[index].reshape(32, 32, 32, 3)


_LOOKUP = None


def to_palette(rgb, dither=7.0):
    global _LOOKUP
    if _LOOKUP is None:
        _LOOKUP = _lookup()
    height, width = rgb.shape[:2]
    dither *= 0.35  # just enough to hide the steps between colors
    pattern = np.tile(_BAYER, (height // 4 + 1, width // 4 + 1))[:height, :width]
    index = np.clip(rgb + pattern[..., None] * dither, 0, 255).astype(np.uint8) >> 3
    return _LOOKUP[index[..., 0], index[..., 1], index[..., 2]]


def grade(rgb, exposure=1.0, saturation=0.72, contrast=1.12):
    """Fade the colors, deepen the shadows and hold the highlights down."""
    rgb = rgb.astype(np.float32)
    gray = (rgb @ np.array((0.30, 0.59, 0.11), np.float32))[..., None]
    rgb = gray + (rgb - gray) * saturation
    light = gray / 255
    curve = exposure * (light + 1e-3) ** (contrast - 1) * (1 - 0.18 * light)
    rgb = rgb * curve
    # Shadows lean brown, as if everything were lit by fire and dusk.
    return np.clip(rgb * np.array((1.03, 1.0, 0.94), np.float32), 0, 255)


def finish(picture, exposure=1.0, saturation=0.72, contrast=1.12, dither=7.0, palette=True):
    """Grade an RGBA array and put its solid pixels on the shared palette."""
    picture = picture.astype(np.float32)
    rgb = grade(picture[..., :3], exposure, saturation, contrast)
    alpha = picture[..., 3]
    solid = alpha > 150
    if palette:
        rgb = np.where(solid[..., None], to_palette(rgb, dither), rgb)
    # Crisp pixel edges, but keep soft ground shadows soft.
    shadow = picture[..., :3].max(2) < 14
    crisp = np.clip((alpha - 60) * 1.6, 0, 255)
    alpha = np.where(shadow, alpha, crisp)
    return np.dstack((rgb, alpha)).clip(0, 255).astype(np.uint8)
