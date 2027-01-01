"""Tests for tools in the hero's hand and for the people of the island."""

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

import main
from animation.char.player import TILL_IMPACT_TIME
from main import GridGame, ground_family
from obj.npc.villagers import VILLAGERS, greeting

STEP = 1 / 60


class ToolAndVillagerTests(unittest.TestCase):
    def setUp(self):
        self.game = GridGame()
        self.game.world_time = main.DAY_LENGTH_SECONDS * 9 / 24

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def run_for(self, seconds):
        for _ in range(round(seconds / STEP)):
            self.game.update(STEP)

    def hold(self, name):
        item = {"name": name, "icon": "assets/HUD/axe.png", "count": 1}
        if name == "Watering Can":
            item.update(water_charges=3, filled=True)
        self.game.hud.selected_item = lambda: item
        return item

    def stand_by(self, wanted):
        """Put the hero next to the first tile that fits."""
        game = self.game
        for y, row in enumerate(game.world["tiles"]):
            for x, tile in enumerate(row):
                if (
                    wanted(x, y, tile)
                    and game.is_inside_grid(x + 1, y)
                    and not game.is_blocked(x + 1, y)
                ):
                    game.player.x, game.player.y = float(x + 1), float(y)
                    return x, y
        self.fail("no such tile")

    def test_the_axe_is_held_and_bites_only_on_contact(self):
        game = self.game
        self.hold("Axe")
        tree = self.stand_by(lambda x, y, tile: tile["tree"])
        game.start_chop(tree)
        self.run_for(TILL_IMPACT_TIME - 0.1)
        self.assertEqual("axe", game.player.animation.till_tool)
        self.assertNotIn(tree, game.tree_hits)
        self.assertFalse(game.particles)
        self.run_for(0.2)
        self.assertEqual(game._required_tree_hits(*tree) - 1, game.tree_hits[tree])
        self.assertTrue(game.particles)
        self.run_for(12)
        self.assertFalse(game.world["tiles"][tree[1]][tree[0]]["tree"])

    def test_the_pickaxe_breaks_a_stone(self):
        game = self.game
        self.hold("Pickaxe")
        rock = self.stand_by(lambda x, y, tile: game.is_mineable(x, y))
        game.start_mine(rock)
        self.run_for(0.3)
        self.assertEqual("pickaxe", game.player.animation.till_tool)
        self.assertNotIn(rock, game.rock_hits)
        self.run_for(10)
        self.assertIsNone(game.world["tiles"][rock[1]][rock[0]]["object"])

    def test_a_broken_off_swing_does_nothing(self):
        game = self.game
        self.hold("Axe")
        tree = self.stand_by(lambda x, y, tile: tile["tree"])
        game.start_chop(tree)
        self.run_for(0.2)
        game.cancel_chop()
        game.cancel_till()
        self.run_for(1.5)
        self.assertNotIn(tree, game.tree_hits)

    def test_watering_is_acted_out(self):
        game = self.game
        can = self.hold("Watering Can")
        plot = self.stand_by(
            lambda x, y, tile: ground_family(tile["ground"]) == "grass"
            and not game.is_blocked(x, y)
        )
        game.tilled_tiles.add(plot)
        self.assertTrue(game.start_water_tile(plot))
        self.run_for(0.6)
        self.assertEqual("water", game.player.animation.work_kind)
        self.assertNotIn(plot, game.watered_tiles)
        game.draw_grid()
        self.run_for(1.2)
        self.assertIsNone(game.player.animation.work_kind)
        self.assertIn(plot, game.watered_tiles)
        self.assertEqual(2, can["water_charges"])

    def test_everyone_is_on_the_island_with_a_picture(self):
        game = self.game
        self.assertEqual(len(VILLAGERS), len(game.npcs))
        self.assertEqual(len(VILLAGERS), len({v.name for v in VILLAGERS}))
        for npc, villager in zip(game.npcs, VILLAGERS):
            self.assertTrue(villager.lines)
            self.assertFalse(game.is_blocked(*npc.home_tile, include_npc=False))
            for post in villager.posts:
                self.assertIsNotNone(game.find_open_tile_near(post, 1), villager.name)

    def test_clicking_a_villager_walks_over_and_talks(self):
        game = self.game
        npc = game.npcs[1]
        spot = game.find_open_tile_near((npc.home_tile[0] + 4, npc.home_tile[1]))
        game.player.x, game.player.y = map(float, spot)
        game.start_talk(npc)
        self.run_for(6)
        self.assertIsNone(game.talk_target)
        self.assertIn(npc.speech, npc.villager.lines)
        gap = max(abs(game.player.x - npc.x), abs(game.player.y - npc.y))
        self.assertLessEqual(gap, 1)
        game.draw_grid()

    def test_night_sends_all_but_the_watch_home(self):
        game = self.game
        game.player.x, game.player.y = 88.0, 153.0
        game.foes.rise = lambda *_: None  # the player is left in peace
        self.run_for(20)
        game.world_time = main.DAY_LENGTH_SECONDS * 21.5 / 24
        self.run_for(45)
        for npc in game.npcs:
            self.assertEqual(not npc.villager.stays_up, npc.hidden, npc.name)
        game.world_time = main.DAY_LENGTH_SECONDS * 31.5 / 24
        self.run_for(1)
        self.assertFalse(any(npc.hidden for npc in game.npcs))

    def test_the_hoe_works_on_the_whole_farm_but_not_in_the_village(self):
        game = self.game
        self.hold("Hoe")
        left, top, width, height = game.world["farm"]
        plots = [
            (x, y)
            for y in range(top, top + height)
            for x in range(left, left + width)
            if game.is_tillable(x, y)
        ]
        self.assertGreater(len(plots), 200)
        self.assertFalse(game.is_tillable(95, 121))  # the town square
        self.assertFalse(game.is_tillable(left + width + 6, top + 3))  # off the farm
        plot = (60, 150)
        game.player.x, game.player.y = 59.0, 150.0
        game.start_till(plot)
        self.run_for(0.4)
        self.assertNotIn(plot, game.tilled_tiles)
        self.run_for(0.6)
        self.assertEqual({plot}, game.tilled_tiles)
        game.hud.selected_item()["power"] = 2
        game.player.y = 152.0
        self.run_for(1.1)
        game.start_till((60, 152))
        self.run_for(1.1)
        self.assertEqual({(60, 151), (60, 152), (60, 153), plot}, game.tilled_tiles)
        game.draw_grid()

    def test_the_farm_is_home_and_a_short_walk_from_town(self):
        game = self.game
        start = round(game.player.x), round(game.player.y)
        houses = [h for h in game.get_large_objects() if h[2] == "player_house"]
        self.assertEqual(1, len(houses))
        self.assertLess(abs(houses[0][0] - start[0]) + abs(houses[0][1] - start[1]), 12)
        self.assertGreater(game.npcs[0].home_tile[0] - start[0], 25)
        path = game.find_path(start, (74, 131))  # just inside the south-west gate
        self.assertIsNotNone(path)
        self.assertTrue(12 < len(path) < 45, len(path))
        # Water for the crops is close to the field.
        self.assertTrue(
            any(
                (x, y) in game.water_tile_set
                for x in range(46, 60)
                for y in range(148, 157)
            )
        )

    def test_the_game_starts_beside_the_bed_at_home(self):
        game = self.game
        game.start_at_home()
        self.assertEqual("interior", game.scene)
        self.assertEqual("player_house", game.interior_variant)
        bed = game.interior.bed_tile()
        self.assertLess(abs(bed[0] - game.player.x) + abs(bed[1] - game.player.y), 6)
        self.assertFalse(game.is_blocked(round(game.player.x), round(game.player.y)))
        self.run_for(1)
        self.assertEqual("interior", game.scene)
        game.draw_grid()
        # Walk out through the door, onto the farm.
        game.move_player_to(game.interior.door_tile)
        self.run_for(8)
        self.assertEqual("outdoor", game.scene)
        self.assertEqual("Bukid (Your Farm)", game.current_place)

    def test_greetings_follow_the_hour(self):
        self.assertIn("umaga", greeting(7))
        self.assertIn("hapon", greeting(15))
        self.assertIn("gabi", greeting(22))
        self.assertIn("gabi", greeting(2))


if __name__ == "__main__":
    unittest.main()
