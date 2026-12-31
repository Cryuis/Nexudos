"""Scenery for the big map: mountains, walls, towers, boats, ruins and crops.

The sprites and their anchors live in assets/world and are listed in
assets/world/scenery.json. An anchor is the pixel that sits on the center of the
object's first (top) tile, so a sprite of any size lands in the right place.
"""

import json
from pathlib import Path

import pygame

from obj.scenery.wind import Swayer


WORLD_ART = Path(__file__).resolve().parents[2] / "assets" / "world"
_CATALOG = json.loads((WORLD_ART / "scenery.json").read_text(encoding="utf-8"))
SCENERY_VARIANTS = _CATALOG["scenery"]
TREE_ANCHORS = _CATALOG["trees"]
HOUSE_ANCHORS = _CATALOG["houses"]
BOULDER_ANCHORS = _CATALOG["boulders"]
# What houses, trees and boulders cast on the ground, as NAME_ground.png. It is
# painted with the ground, so it always lies under everybody's feet.
SHADOW_ANCHORS = _CATALOG["shadows"]
# Crops lie flat on the ground: they never block and are painted with the soil.
CROP_VARIANTS = frozenset(
    name for name, spec in SCENERY_VARIANTS.items() if spec["kind"] == "crop"
)
SCENERY_FRAME_SECONDS = 0.16


def scenery_tiles(grid_x, grid_y, variant):
    """Tiles that a piece of scenery stands on."""
    if variant in CROP_VARIANTS:
        return []
    size = SCENERY_VARIANTS[variant]["footprint"]
    return [
        (grid_x + offset_x, grid_y + offset_y)
        for offset_y in range(size)
        for offset_x in range(size)
    ]


def load_world_art(name):
    image = pygame.image.load(str(WORLD_ART / name))
    if pygame.display.get_surface() is not None:
        image = image.convert_alpha()
    return image


def sprite_covers(image, rect, other):
    """Whether the solid part of a sprite hides the middle of another one."""
    for part in (0.25, 0.5, 0.75):
        x = other.centerx - rect.left
        y = other.top + round(other.height * part) - rect.top
        if (
            0 <= x < rect.width
            and 0 <= y < rect.height
            and image.get_at((x, y))[3] > 200
        ):
            return True
    return False


class Scenery:
    """Draws the big map's scenery. Pictures load the first time they are seen."""

    def __init__(self):
        self._frames = {}
        self._previews = {}
        self._sway = Swayer()

    def frames(self, variant):
        if variant not in self._frames:
            count = SCENERY_VARIANTS[variant]["frames"]
            self._frames[variant] = (
                [load_world_art(f"{variant}.png")]
                if count == 1
                else [load_world_art(f"{variant}_{i}.png") for i in range(count)]
            )
        return self._frames[variant]

    def preview_image(self, variant, max_size=(80, 40)):
        if variant not in self._previews:
            image = self.frames(variant)[0]
            scale = min(
                1, max_size[0] / image.get_width(), max_size[1] / image.get_height()
            )
            self._previews[variant] = pygame.transform.smoothscale(
                image,
                (
                    max(1, round(image.get_width() * scale)),
                    max(1, round(image.get_height() * scale)),
                ),
            )
        return self._previews[variant]

    def get_rect(self, ground_position, variant):
        anchor_x, anchor_y = SCENERY_VARIANTS[variant]["anchor"]
        return self.frames(variant)[0].get_rect(
            topleft=(
                round(ground_position[0]) - anchor_x,
                round(ground_position[1]) - anchor_y,
            )
        )

    def draw(self, surface, ground_position, variant, alpha=255, time=0.0, wind=None):
        frames = self.frames(variant)
        image = frames[int(time / SCENERY_FRAME_SECONDS) % len(frames)]
        if wind is not None:
            foot = SCENERY_VARIANTS[variant]["anchor"][1]
            image = self._sway.windy(variant, image, foot, wind, 0.8)
        if alpha < 254.5:
            image = image.copy()
            image.set_alpha(max(0, round(alpha)))
        surface.blit(image, self.get_rect(ground_position, variant))
