"""Wind in the leaves.

A plant keeps its foot where it is while its crown leans, and a ripple runs
through the leaves. The bent pictures are made from the still one the first time
they are needed, by sliding its rows and columns by whole pixels.
"""

import math

import pygame


WIND_STEPS = 24  # pictures in one swing to and fro
WIND_SECONDS = 4.2  # how long that swing takes
# Things in scenery.json that give way to the wind.
SWAYING = frozenset(("bamboo", "banana"))


def wind_step(time, grid_x, grid_y):
    """Which picture a plant on this tile shows now. Gusts cross the island."""
    ahead = (grid_x * 0.9 + grid_y * 0.35 + (grid_x * 7 + grid_y * 11) % 5 * 0.5) * 1.3
    return int(time / WIND_SECONDS * WIND_STEPS - ahead) % WIND_STEPS


def bend(image, foot, lean, step=0, ripple=1.0):
    """The picture with its crown moved sideways by lean pixels.

    foot is the height in the picture where the plant meets the ground.
    """
    width, height = image.get_size()
    turn = math.tau * step / WIND_STEPS
    rows = pygame.Surface((width, height), pygame.SRCALPHA)
    band = 3
    for y in range(0, height, band):
        up = max(0.0, (foot - y) / foot)
        shift = lean * up**1.7
        if up > 0.4:
            shift += ripple * 1.1 * (up - 0.4) * math.sin(y * 0.21 + turn * 2)
        rows.blit(image, (round(shift), y), (0, y, width, band))
    if not ripple:
        return rows
    # Columns of the crown lift and settle a little, each in its own time.
    crown = round(foot * 0.6)
    result = rows.copy()
    result.fill((0, 0, 0, 0), (0, 0, width, crown))
    band = 5
    for x in range(0, width, band):
        lift = round(ripple * 0.9 * math.sin(x * 0.33 - turn * 2 + 1.0))
        result.blit(rows, (x, max(0, lift)), (x, max(0, -lift), band, crown - abs(lift)))
        if lift:  # close the gap this leaves at the lower end
            edge = crown - abs(lift) if lift < 0 else 0
            if lift < 0:
                result.blit(rows, (x, edge), (x, edge, band, -lift))
    return result


class Swayer:
    """Keeps the bent pictures of every kind of plant."""

    def __init__(self):
        self._pictures = {}

    def windy(self, key, image, foot, step, strength=1.0):
        name = key, "wind", step
        if name not in self._pictures:
            turn = math.tau * step / WIND_STEPS
            # It leans with the wind, and swings back only halfway.
            lean = strength * (1.2 + 2.4 * math.sin(turn) + 0.7 * math.sin(turn * 2 + 0.8))
            self._pictures[name] = bend(image, foot, lean, step, strength)
        return self._pictures[name]

    def struck(self, key, image, foot, lean):
        name = key, "struck", lean
        if name not in self._pictures:
            self._pictures[name] = bend(image, foot, lean, lean % WIND_STEPS)
        return self._pictures[name]
