"""Pictures for the launcher, cut from the game's own panels and world.

    python tools/gothic/launcher_art.py

Writes assets/launcher: the harbor at dusk, the wood, the woven bands, the sun,
the anito and the program's icon.
"""

import os
from pathlib import Path
import sys

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "assets/launcher"
HUD = ROOT / "assets/HUD/precolonial"
BACKDROP = (1000, 530)
# Where the harbor's big sail boat stands in the picture.
BOAT_TILE, BOAT_AT = (157, 116), (806, 62)


def picture(name):
    return np.array(Image.open(HUD / name).convert("RGBA"))


def cut_out(part, dark):
    """Keep the one lit thing in a picture and clear the dark wood around it."""
    lit = (part[..., :3].max(2) > dark).astype(np.uint8)
    lit = cv2.morphologyEx(lit, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    _, labels, stats, _ = cv2.connectedComponentsWithStats(lit)
    keep = (labels == 1 + stats[1:, cv2.CC_STAT_AREA].argmax()).astype(np.uint8)
    # Eyes, folds and other holes inside it belong to it.
    edges, _ = cv2.findContours(keep, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(keep, edges, -1, 1, -1)
    part = part.copy()
    part[..., 3] = keep * 255
    return part


def double(part, times=2):
    return part.repeat(times, 0).repeat(times, 1)


def sun():
    """The sun of the date panel with the flower of the HUD at its heart."""
    size, middle = 112, 56
    part = picture("date.png")[68 - middle : 68 + middle, 68 - middle : 68 + middle].copy()
    y, x = np.mgrid[0:size, 0:size] + 0.5
    far = np.hypot(x - middle, y - middle)
    gold = part[..., :3].max(2) > 62
    part[..., 3] = np.where((far < 40) | (gold & (far < 52.5)), 255, 0)
    part[far < 35, :3] = (28, 14, 10)
    flower = picture("panel.png")[95:134, 578:617]
    r = flower.shape[0] // 2
    y, x = np.mgrid[0 : flower.shape[0], 0 : flower.shape[1]]
    lit = (np.hypot(x - r, y - r) < 20) & (flower[..., :3].max(2) > 45)
    big = cv2.resize(np.where(lit[..., None], flower, 0).astype(np.uint8), (62, 62), interpolation=cv2.INTER_NEAREST)
    spot = part[middle - 31 : middle + 31, middle - 31 : middle + 31]
    spot[big[..., 3] > 0] = big[big[..., 3] > 0]
    return part


def wood(width=256, height=128):
    """Dark planks that repeat without a seam."""
    rng = np.random.default_rng(7)
    noise = np.zeros((height, width))
    for across, share in ((3, 0.5), (12, 0.3), (40, 0.2)):
        fine = rng.random((height, across))
        fine = np.concatenate((fine, fine[:, :1]), 1)
        noise += share * np.array([
            np.interp(np.linspace(0, across, width, endpoint=False), range(across + 1), row) for row in fine
        ])
    noise = (noise - noise.mean()) / noise.std()
    tone = np.clip(0.5 + 0.17 * noise, 0, 1)[..., None]
    rgb = np.array((34, 21, 14)) * (1 - tone) + np.array((86, 54, 34)) * tone
    for y in range(0, height, 32):  # gaps between the planks
        rgb[y] *= 0.35
        rgb[y + 1] = rgb[y + 1] * 1.15 + 8
    return np.dstack((rgb, np.full((height, width), 255))).clip(0, 255).astype(np.uint8)


def backdrop():
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    sys.path.insert(0, str(ROOT))
    import pygame

    import main

    game = main.GridGame()
    game.hud.draw = lambda *a, **k: None
    game.draw_speech = lambda *a, **k: None
    game.cursor_image.fill((0, 0, 0, 0))
    game.cursor_interact_image.fill((0, 0, 0, 0))
    game.player.x, game.player.y = 60.0, 100.0
    game.world_time = main.DAY_LENGTH_SECONDS * 12 / 24
    game.update(1 / 60)
    x, y = game.tile_center(*BOAT_TILE)
    game.camera_x, game.camera_y = x - BOAT_AT[0], y - BOAT_AT[1]
    game.draw_grid()
    rgb = pygame.surfarray.array3d(game.screen).swapaxes(0, 1)[: BACKDROP[1], : BACKDROP[0]].astype(float)
    # Dusk: blue shadows, and every torch in its own warm light.
    flame = (rgb[..., 0] > 200) & (rgb[..., 1] > 90) & (rgb[..., 2] < 110)
    _, _, stats, spots = cv2.connectedComponentsWithStats(flame.astype(np.uint8))
    yy, xx = np.mgrid[0 : BACKDROP[1], 0 : BACKDROP[0]]
    light = np.zeros(BACKDROP[::-1])
    for (cx, cy), info in zip(spots[1:], stats[1:]):
        if info[cv2.CC_STAT_AREA] >= 6:
            light = np.maximum(light, np.clip(1 - np.hypot(xx - cx, (yy - cy - 14) * 1.5) / 150, 0, 1) ** 1.6)
    night = rgb * np.array((0.86, 0.88, 1.1))
    warm = rgb * np.array((1.75, 1.3, 0.8)) + np.array((16, 8, 0))
    rgb = night * (1 - light[..., None]) + warm * light[..., None]
    fade = np.clip((yy - 150) / 160, 0, 1)[..., None]  # darker behind the pages
    return np.dstack((rgb * (1 - 0.55 * fade), np.full(BACKDROP[::-1], 255))).clip(0, 255).astype(np.uint8)


def main():
    OUT.mkdir(exist_ok=True)
    panel, date = picture("panel.png"), picture("date.png")
    pictures = {
        "wood": wood(),
        "weave": double(panel[130:142, 196:212]),
        "zigzag": double(date[13:20, 136:144]),
        "sun": sun(),
        "anito": double(cut_out(panel[74:145, 122:157], 47)),
        "backdrop": backdrop(),
    }
    for name, image in pictures.items():
        Image.fromarray(image).save(OUT / f"{name}.png", optimize=True)
    icon = Image.fromarray(pictures["sun"])
    icon.resize((256, 256), Image.LANCZOS).save(
        OUT / "icon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)]
    )


if __name__ == "__main__":
    main()
