"""Tests for the big island: its file, its ground, and getting around it."""

from collections import deque
import os
from pathlib import Path
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from main import GridGame, WINDOW_HEIGHT, WINDOW_WIDTH
from obj.scenery.scenery import SCENERY_VARIANTS, Scenery, scenery_tiles
from obj.terrain.terrain import tile_center, tiles_in_rect
from world_editor.world_data import (
    GRID_HEIGHT,
    GRID_WIDTH,
    ground_family,
    is_water_ground,
    load_world,
    save_world,
    water_frame_asset,
)

SEA = "assets/tiles/world/sea_2_f0.png"


class BigMapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.game = GridGame()

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def test_saving_and_loading_keeps_everything(self):
        world = load_world()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "world.json"
            save_world(world, path)
            self.assertEqual(world, load_world(path))
            self.assertLess(path.stat().st_size, 500_000)

    def test_ground_names(self):
        self.assertEqual("sea", ground_family(SEA))
        self.assertEqual("sea_shallow", ground_family("assets/tiles/world/sea_shallow_0_f0.png"))
        self.assertTrue(is_water_ground("assets/tiles/water1.png"))
        self.assertFalse(is_water_ground("assets/tiles/world/sand_3.png"))
        self.assertIsNone(ground_family({"asset": "x", "rect": []}))
        self.assertEqual("assets/tiles/world/sea_2_f2.png", water_frame_asset(SEA, 5))

    def test_tiles_in_rect_finds_exactly_the_tiles_inside(self):
        rect = pygame.Rect(5200, 2100, 333, 210)
        expected = {
            (x, y)
            for y in range(GRID_HEIGHT)
            for x in range(GRID_WIDTH)
            if rect.left <= tile_center(x, y)[0] <= rect.right
            and rect.top <= tile_center(x, y)[1] <= rect.bottom
        }
        self.assertEqual(expected, set(tiles_in_rect(rect)))

    def test_clicks_pick_the_tile_under_the_cursor(self):
        for tile in ((0, 0), (94, 125), (239, 194), (10, 190)):
            self.assertEqual(tile, self.game.pick_tile(*self.game.tile_center(*tile)))
        self.assertIsNone(self.game.pick_tile(0, 0))

    def test_every_place_and_door_can_be_reached(self):
        game = self.game
        start = (round(game.player.x), round(game.player.y))
        seen, queue = {start}, deque([start])
        while queue:
            x, y = queue.popleft()
            steps = [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
            if (x, y) in game.travel_points:
                steps.append(tuple(game.travel_points[(x, y)]["to"]))
            for step in steps:
                if (
                    step not in seen
                    and game.is_inside_grid(*step)
                    and not game.is_blocked(*step, include_npc=False)
                ):
                    seen.add(step)
                    queue.append(step)
        for place in game.world["places"]:
            x, y = place["at"]
            self.assertTrue(
                any(abs(a - x) + abs(b - y) <= 3 for a, b in seen), place["name"]
            )
        for door in game.outdoor_house_doors():
            self.assertIn(door, seen)
        for route in game.world["travel"]:
            self.assertIn(tuple(route["from"]), seen)
            self.assertNotIn(tuple(route["to"]), game.travel_points)

    def test_scenery_and_water_block_but_rice_does_not(self):
        checked = set()
        for y, row in enumerate(self.game.world["tiles"]):
            for x, tile in enumerate(row):
                name = tile["object"]
                if name in SCENERY_VARIANTS and name not in checked:
                    checked.add(name)
                    for cell in scenery_tiles(x, y, name):
                        if cell in self.game.cave_paths:
                            continue  # the cave can be walked into
                        self.assertTrue(self.game.is_blocked(*cell), name)
                    if name == "rice_green":
                        self.assertFalse(self.game.is_blocked(x, y))
        self.assertIn("mountain_large", checked)
        self.assertIn("rice_green", checked)

    def test_every_scenery_picture_loads(self):
        scenery = Scenery()
        for name, spec in SCENERY_VARIANTS.items():
            self.assertEqual(spec["frames"], len(scenery.frames(name)))

    def test_only_the_view_is_kept_in_memory(self):
        width, height = self.game.world_surface.get_size()
        self.assertLess(width, WINDOW_WIDTH * 1.5)
        self.assertLess(height, WINDOW_HEIGHT * 1.5)
        self.game.draw_grid()
        self.assertLess(len(self.game.ground_painter.chunks), 60)


if __name__ == "__main__":
    unittest.main()
