"""Turn the cabbage seed card JPEG into a transparent item icon.

assets/HUD/cabbage.jpeg has a solid black studio background, so drawing it
directly in a HUD slot paints a black square over the slot art. This script
flood-fills the near-black background from the edges (leaving dark details
inside the cabbage intact), softens the cutout edge, trims the empty margins,
and writes assets/HUD/cabbage.png with a real alpha channel.
"""

from collections import deque
from pathlib import Path

import pygame


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets/HUD/cabbage.jpeg"
TARGET = ROOT / "assets/HUD/cabbage.png"
# Near-black pixels connected to the image border are background.
BACKGROUND_THRESHOLD = 42
# Pixels next to the cutout fade from transparent to opaque over this range.
FEATHER_MAX = 96


def make_transparent_icon():
    pygame.init()
    pygame.display.set_mode((1, 1))
    source = pygame.image.load(str(SOURCE)).convert_alpha()
    width, height = source.get_size()
    pixels = pygame.PixelArray(source)

    background = bytearray(width * height)
    queue = deque()
    for x in range(width):
        for y in (0, height - 1):
            if max(source.unmap_rgb(pixels[x, y])[:3]) <= BACKGROUND_THRESHOLD:
                background[y * width + x] = 1
                queue.append((x, y))
    for y in range(1, height - 1):
        for x in (0, width - 1):
            if max(source.unmap_rgb(pixels[x, y])[:3]) <= BACKGROUND_THRESHOLD:
                background[y * width + x] = 1
                queue.append((x, y))

    while queue:
        x, y = queue.popleft()
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= nx < width and 0 <= ny < height:
                index = ny * width + nx
                if not background[index]:
                    if max(source.unmap_rgb(pixels[nx, ny])[:3]) <= BACKGROUND_THRESHOLD:
                        background[index] = 1
                        queue.append((nx, ny))
    del pixels

    result = source.copy()
    result_pixels = pygame.PixelArray(result)
    left, top, right, bottom = width, height, 0, 0
    for y in range(height):
        for x in range(width):
            if background[y * width + x]:
                color = source.get_at((x, y))[:3]
                result_pixels[x, y] = (*color, 0)
            else:
                color = source.get_at((x, y))
                alpha = color[3]
                # Soften a one-pixel fringe left by JPEG compression.
                if (
                    x > 0 and background[y * width + x - 1]
                    or x + 1 < width and background[y * width + x + 1]
                    or y > 0 and background[(y - 1) * width + x]
                    or y + 1 < height and background[(y + 1) * width + x]
                ):
                    brightness = max(color[:3])
                    if brightness < FEATHER_MAX:
                        alpha = round(
                            alpha
                            * max(0, brightness - BACKGROUND_THRESHOLD)
                            / (FEATHER_MAX - BACKGROUND_THRESHOLD)
                        )
                result_pixels[x, y] = (*color[:3], alpha)
                if alpha > 8:
                    left = min(left, x)
                    top = min(top, y)
                    right = max(right, x)
                    bottom = max(bottom, y)
    del result_pixels

    margin = 16
    crop = pygame.Rect(
        max(0, left - margin),
        max(0, top - margin),
        min(width, right + 1 + margin) - max(0, left - margin),
        min(height, bottom + 1 + margin) - max(0, top - margin),
    )
    pygame.image.save(result.subsurface(crop), str(TARGET))
    print(f"Wrote {TARGET} ({crop.width} x {crop.height})")
    pygame.quit()


if __name__ == "__main__":
    make_transparent_icon()
