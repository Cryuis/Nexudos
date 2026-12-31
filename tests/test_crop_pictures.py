"""Tests for how crops look while they grow, when ripe, and after picking."""

import os
from pathlib import Path
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

import main
from main import FIRST_PLANT_STAGE, GridGame
from obj.items.catalog import CROPS, ITEMS

ROOT = Path(__file__).resolve().parents[1]
PLOT = (60, 150)


class CropPictureTests(unittest.TestCase):
    def setUp(self):
        self.game = GridGame()

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def plant(self, kind, stage):
        game = self.game
        game.tilled_tiles.add(PLOT)
        game.planted_tiles[PLOT] = kind
        game.plant_age[PLOT] = game.stage_seconds(kind) * stage

    def test_every_crop_has_a_plant_for_every_stage(self):
        ripe = set()
        for kind, crop in CROPS.items():
            heights = []
            for stage in range(FIRST_PLANT_STAGE, 7):
                self.plant(kind, stage)
                image = self.game.plant_image(PLOT)
                heights.append(image.get_bounding_rect(min_alpha=200).height)
            self.assertLess(heights[0], heights[-1], kind)
            self.assertTrue(self.game.is_crop_ready(PLOT))
            ripe.add(pygame.image.tobytes(image, "RGBA"))
            for name in (crop.name, crop.seed_name):
                self.assertTrue((ROOT / ITEMS[name]["icon"]).is_file(), name)
        self.assertEqual(len(CROPS), len(ripe))  # no two look the same

    def test_seeds_show_no_plant_yet(self):
        self.plant("mangga", 1)
        self.assertIsNone(self.game.plant_image(PLOT))

    def test_a_picked_tree_stays_tall_and_bears_again(self):
        game = self.game
        game.player.x, game.player.y = PLOT[0] + 1.0, float(PLOT[1])
        self.plant("mangga", 6)
        tall = game.plant_image(PLOT).get_bounding_rect(min_alpha=200).height
        self.assertTrue(game.start_harvest(PLOT))
        for _ in range(120):
            game.update(1 / 60)
        self.assertIn(PLOT, game.picked_tiles)
        self.assertFalse(game.is_crop_ready(PLOT))
        picked = game.plant_image(PLOT).get_bounding_rect(min_alpha=200).height
        self.assertLess(abs(tall - picked), 6)
        game.draw_grid()
        self.assertIn("Mangga", [i["name"] for i in game.hud.inventory if i])

    def test_lasting_plants_have_a_picked_picture(self):
        for kind, crop in CROPS.items():
            file = ROOT / f"assets/crops/{kind}_picked.png"
            self.assertEqual(crop.regrows, file.is_file(), kind)


if __name__ == "__main__":
    unittest.main()
