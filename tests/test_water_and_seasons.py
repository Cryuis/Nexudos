"""Tests for wading, trees with room around them, and crops in their seasons."""

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from main import DAY_LENGTH_SECONDS, DAYS_PER_SEASON, SEASONS, GridGame
from obj.items.catalog import CROP_BY_SEED, CROPS, make_item
from world_editor.world_data import ground_family

PLOT = (60, 150)


class LandTests(unittest.TestCase):
    def setUp(self):
        self.game = GridGame()
        if self.game.scene != "outdoor":
            self.game.exit_house()

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def run_for(self, seconds):
        for _ in range(round(seconds * 60)):
            self.game.update(1 / 60)

    def set_season(self, name, day=1):
        days = DAYS_PER_SEASON * SEASONS.index(name) + day - 1
        self.game.world_time = DAY_LENGTH_SECONDS * (days + 0.4)
        self.game.update(1 / 60)

    def plant(self, kind, stage=6, tile=PLOT):
        game = self.game
        game.tilled_tiles.add(tile)
        game.planted_tiles[tile] = kind
        game.plant_age[tile] = game.stage_seconds(kind) * stage

    def find(self, family):
        """A tile of this ground with the same all round it."""
        tiles = self.game.world["tiles"]
        for y in range(2, len(tiles) - 2):
            for x in range(2, len(tiles[0]) - 2):
                around = [tiles[y + j][x + i] for i in (-1, 0, 1) for j in (-1, 0, 1)]
                if all(ground_family(t["ground"]) == family and not t["object"] for t in around):
                    if not self.game.is_blocked(x, y) or family.startswith("sea"):
                        return x, y
        self.fail(family)

    # ---- water ----
    def test_shallows_can_be_waded_and_the_deep_cannot(self):
        game = self.game
        self.assertFalse(game.is_blocked(*self.find("river")))
        self.assertFalse(game.is_blocked(*self.find("sea_shallow")))
        for deep in ("sea", "sea_deep"):
            self.assertTrue(game.is_blocked(*self.find(deep)))

    def test_townsfolk_keep_their_feet_dry(self):
        river = self.find("river")
        self.game._npc_pathfinding = True
        self.assertTrue(self.game.is_blocked(*river))

    def test_wading_is_slow_wet_and_splashes(self):
        game = self.game
        x, y = self.find("river")
        game.player.x, game.player.y = float(x), float(y)
        self.run_for(0.5)
        self.assertGreater(game.wading.depth, 10)
        self.assertLess(game.player.pace, 1)
        game.particles.clear()
        game.player.move_to((x + 1, y))
        self.run_for(0.4)
        self.assertTrue(game.wading.marks)
        self.assertTrue(game.particles)
        game.draw_grid()
        game.player.x, game.player.y = 56.0, 150.0
        game.player.move_target = None
        self.run_for(0.5)
        self.assertEqual(0, game.wading.depth)
        self.assertEqual(1, game.player.pace)

    # ---- trees ----
    def test_trees_have_room(self):
        game = self.game
        seen = []
        for y, row in enumerate(game.world["tiles"]):
            for x, tile in enumerate(row):
                if tile["tree"]:
                    kind = game.tree_kind(x, y)
                    image = game.tree.variant_image(kind)
                    rect = image.get_rect(midbottom=game.tile_center(x, y))
                    rect.y += image.get_height() - game.tree._foot(kind)
                    seen.append((pygame.mask.from_surface(image, 200), rect))
        self.assertGreater(len(seen), 400)
        for i, (mask, rect) in enumerate(seen):
            for other, place in seen[i + 1:]:
                if rect.colliderect(place):
                    shared = mask.overlap_area(other, (place.x - rect.x, place.y - rect.y))
                    self.assertLess(shared, 0.13 * min(mask.count(), other.count()))

    def test_a_tree_before_the_player_turns_thin(self):
        game = self.game
        x, y = next(
            (x, y)
            for y in range(60, 140)
            for x in range(20, 100)
            if game.world["tiles"][y][x]["tree"] and not game.is_blocked(x - 2, y - 2)
        )
        game.player.x, game.player.y = x - 2.0, y - 2.0
        self.run_for(0.6)
        self.assertLess(game.plant_alpha[(x, y)], 120)
        game.draw_grid()
        game.player.x, game.player.y = 56.0, 150.0
        self.run_for(0.6)
        self.assertNotIn((x, y), game.plant_alpha)

    # ---- seasons ----
    def test_a_tree_withers_out_of_season_and_comes_back(self):
        game = self.game
        self.set_season("Spring")
        self.plant("mangga")
        self.assertTrue(game.is_crop_ready(PLOT))
        self.set_season("Fall")
        self.assertIn(PLOT, game.withered_tiles)
        self.assertFalse(game.is_crop_ready(PLOT))
        age = game.plant_age[PLOT]
        for _ in range(4):
            game.process_sleep_crops()
        self.assertEqual(age, game.plant_age[PLOT])
        self.assertIn(PLOT, game.planted_tiles)
        game.draw_grid()
        game.world_time = DAY_LENGTH_SECONDS * (DAYS_PER_SEASON * 4 + 0.4)
        game.update(1 / 60)  # next spring
        self.assertNotIn(PLOT, game.withered_tiles)
        self.assertFalse(game.is_crop_ready(PLOT))  # the old fruit has fallen
        game.plant_age[PLOT] = game.ripe_age("mangga")
        self.assertTrue(game.is_crop_ready(PLOT))

    def test_a_dead_vegetable_is_cleared_away(self):
        game = self.game
        self.set_season("Spring")
        self.plant("cabbage")
        self.set_season("Summer")
        self.assertTrue(game.is_dead_crop(PLOT))
        game.draw_grid()
        game.player.x, game.player.y = PLOT[0] + 1.0, float(PLOT[1])
        self.assertTrue(game.start_harvest(PLOT))
        self.run_for(0.5)
        self.assertNotIn(PLOT, game.planted_tiles)
        self.assertEqual(0, game.hud.item_count("Cabbage"))
        self.assertTrue(game.is_seedable(*PLOT))

    def test_seeds_are_only_sown_in_season(self):
        game = self.game
        self.set_season("Spring")
        game.tilled_tiles.add(PLOT)
        game.player.x, game.player.y = PLOT[0] + 1.0, float(PLOT[1])
        for name, grows in (("Lanzones Seeds", False), ("Mangga Seeds", True)):
            self.assertEqual(grows, CROP_BY_SEED[name].grows_in("Spring"))
            game.hud.item_slots[7] = game.hud._belt_item(make_item(name, 1))
            game.hud.selected_slot = 7
            game.plant_cooldown = 0
            game.start_seed(PLOT)
            self.run_for(0.4)
            self.assertEqual(grows, PLOT in game.planted_tiles)

    def test_the_last_day_warns(self):
        self.set_season("Spring")
        self.plant("caimito")
        self.set_season("Spring", day=DAYS_PER_SEASON)
        self.assertTrue(any("Caimito" in text for text, _ in self.game.hud.messages))

    def test_every_season_has_plenty_to_grow(self):
        for season in SEASONS:
            self.assertGreater(sum(c.grows_in(season) for c in CROPS.values()), 12)
            for kind, crop in CROPS.items():
                if not crop.grows_in(season):
                    self.game.withered_tiles = {PLOT}
                    for stage in (3, 4, 5):
                        self.plant(kind, stage)
                        self.assertIsNotNone(self.game.plant_image(PLOT), kind)


if __name__ == "__main__":
    unittest.main()
