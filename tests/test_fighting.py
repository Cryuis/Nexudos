"""Tests for the sword, the creatures that hunt, the night, and the guards."""

import os
import random
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

import main
from animation.char.player import STRIKES
from main import GridGame
from obj.foes.fighting import BLOWS, COMBO
from obj.foes.foe import Foe, art_of
from obj.foes.kinds import KINDS

STEP = 1 / 30
SQUARE = (97, 122)


class FightingTests(unittest.TestCase):
    def setUp(self):
        random.seed(5)
        self.game = GridGame()
        self.set_hour(10)
        self.game._sync_time_state()
        self.game.foes.dens = []  # only the creatures of each test
        self.place(*SQUARE)

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def set_hour(self, hour, day=0):
        self.game.world_time = main.DAY_LENGTH_SECONDS * (day + hour / 24)

    def place(self, x, y):
        self.game.player.x, self.game.player.y = float(x), float(y)
        self.game.center_camera_on_player()

    def take_sword(self):
        slots = self.game.hud.item_slots
        self.game.hud.selected_slot = next(
            i for i, item in enumerate(slots) if item and item["name"] == "Kampilan"
        )

    def add(self, kind, tile):
        foe = Foe(kind, tile)
        self.game.foes.all.append(foe)
        return foe

    def run_for(self, seconds, until=lambda: False):
        for _ in range(round(seconds / STEP)):
            if until():
                return True
            self.game.update(STEP)
        return until()

    def remove_guards(self):
        self.game.npcs = []

    def test_every_creature_has_all_its_pictures(self):
        for key in KINDS:
            art = art_of(key)
            self.assertEqual({"idle", "walk", "attack", "death"}, set(art.frames))
            for rows in art.frames.values():
                self.assertEqual(8, len(rows))
                for row in rows:
                    for picture in row:
                        self.assertGreater(picture.get_bounding_rect(min_alpha=200).width, 10)

    def test_the_sword_is_on_the_belt_and_in_the_hand(self):
        self.take_sword()
        self.game.update(STEP)
        self.assertTrue(self.game.player.animation.armed)
        self.game.hud.selected_slot = 1
        self.game.update(STEP)
        self.assertFalse(self.game.player.animation.armed)

    def test_the_blows_differ_and_each_lands_once(self):
        self.assertEqual(set(STRIKES), set(BLOWS))
        self.assertGreaterEqual(len(set(COMBO)), 4)
        self.take_sword()
        animation = self.game.player.animation
        for move in STRIKES:
            self.game.player.strike(move, 1, 0)
            landed = 0
            for _ in range(60):
                animation.update(STEP)
                landed += animation.take_strike()
            self.assertEqual(1, landed, move)
            self.assertIsNone(animation.attack_frame)

    def test_a_click_on_a_wolf_fights_it_to_the_end(self):
        self.remove_guards()
        self.take_sword()
        game = self.game
        wolf = self.add("wolf", (100, 120))
        gold = game.player.gold
        x, y = game.tile_center(wolf.x, wolf.y)
        spot = round(x - game.camera_x), round(y - 20 - game.camera_y)
        game.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=spot))
        self.assertIs(wolf, game.foe_target)
        self.assertTrue(self.run_for(12, lambda: not wolf.alive))
        self.assertGreater(game.player.gold, gold)
        self.assertEqual(KINDS["wolf"].experience, game.player.experience)
        self.assertEqual(1, game.daily_enemy_kills)
        game.draw_grid()
        self.assertTrue(self.run_for(12, lambda: wolf not in game.foes.all))

    def test_space_strikes_the_nearest(self):
        self.remove_guards()
        self.take_sword()
        near, far = self.add("zombie", (98, 122)), self.add("zombie", (95, 122))
        self.game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
        self.assertIs(near, self.game.foe_target)
        self.run_for(1)
        self.assertLess(near.health, near.kind.health)
        self.assertTrue(far.alive)

    def test_a_wolf_hunts_and_bites(self):
        self.remove_guards()
        wolf = self.add("wolf", (102, 122))
        self.assertTrue(self.run_for(8, lambda: self.game.player.health < 95))
        self.assertLess(abs(wolf.x - self.game.player.x), 2.2)

    def test_the_player_who_falls_wakes_at_home(self):
        self.remove_guards()
        game = self.game
        foe = self.add("werewolf", (98, 122))
        game.player.health, game.player.gold = 3.0, 100
        self.assertTrue(self.run_for(5, lambda: game.player_down))
        game.draw_grid()
        self.assertTrue(self.run_for(5, lambda: not game.player_down))
        self.assertEqual("interior", game.scene)
        self.assertEqual(90, game.player.gold)
        self.assertGreater(game.player.health, 50)
        self.assertIsNone(foe.target)

    def test_wolves_live_in_the_ruins_and_change_with_the_night(self):
        game = self.game
        game.foes = type(game.foes)(game)
        self.remove_guards()
        game.update(STEP)
        self.assertEqual(3, len(game.foes.dens))
        kinds = [foe.kind.key for foe in game.foes.all]
        self.assertEqual(["wolf"] * 10, kinds)
        forest = next(at for den, at in game.foes.dens if den.place == "Gubat")
        self.set_hour(21)
        game.update(STEP)
        at_night = [foe.kind.key for foe in game.foes.all if foe.den == forest]
        self.assertEqual(3, at_night.count("werewolf"))
        self.assertEqual(2, at_night.count("aswang"))
        self.set_hour(8, day=1)
        game.update(STEP)
        left = [foe.kind.key for foe in game.foes.all if foe.alive]
        self.assertEqual(["wolf"] * 10, sorted(left))

    def test_the_dead_rise_beyond_the_light_and_come_closer(self):
        self.remove_guards()
        game = self.game
        self.place(*game.find_open_tile_near((120, 92)))
        self.set_hour(21)
        game._sync_time_state()
        self.assertTrue(self.run_for(40, lambda: game.foes.all))
        dead = game.foes.all[0]
        start = abs(dead.x - game.player.x) + abs(dead.y - game.player.y)
        self.assertTrue(dead.kind.undead)
        self.assertGreater(start, 9)
        self.assertLess(dead.seen, 0.5)
        self.assertIsNone(game.pick_foe(game.tile_center(dead.x, dead.y)))
        game.draw_grid()
        self.run_for(9)
        self.assertLess(abs(dead.x - game.player.x) + abs(dead.y - game.player.y), start)

    def test_torches_keep_the_dead_away(self):
        game = self.game
        torch = next(
            (x, y) for y, row in enumerate(game.world["tiles"]) for x, tile in enumerate(row)
            if tile["object"] == "torch" and not game.in_village(x, y)
        )
        self.assertFalse(game.foes.is_dark(torch))

    def test_a_raid_reaches_the_village_and_the_guards_end_it(self):
        game = self.game
        self.set_hour(21)
        game.update(STEP)
        game.foes.hunter_in = game.foes.raid_in = 999
        game.foes.raid()
        raiders = list(game.foes.all)
        self.assertEqual(3, len(raiders))
        for foe in raiders:
            self.assertFalse(game.in_village(*foe.tile))
            self.assertIsNotNone(foe.goal)
        self.assertTrue(self.run_for(120, lambda: not any(foe.alive for foe in raiders)))
        self.assertEqual(0, game.daily_enemy_kills)  # it was not the player
        self.assertFalse(any(npc.watch.winded > 0 for npc in game.npcs if npc.keeps_watch))

    def test_a_guard_goes_back_to_his_round(self):
        game = self.game
        guard = next(npc for npc in game.npcs if npc.keeps_watch)
        foe = self.add("zombie", (round(guard.x) + 3, round(guard.y)))
        self.assertTrue(self.run_for(12, lambda: not foe.alive))
        self.assertTrue(self.run_for(40, lambda: guard.move_target is not None))

    def test_the_royal_sword_cuts_deeper(self):
        self.take_sword()
        random.seed(1)
        plain = sum(self.game.blow_damage() for _ in range(200))
        self.game.hud.selected_item()["power"] = 2
        random.seed(1)
        self.assertAlmostEqual(1.5, sum(self.game.blow_damage() for _ in range(200)) / plain)

    def test_blows_take_energy_and_not_mana(self):
        self.take_sword()
        player = self.game.player
        self.game._swing(1, 0)
        self.assertLess(player.energy, player.max_energy)
        self.assertEqual(player.max_mana, player.mana)
        player.energy = 10.0
        self.run_for(0.5)
        slow = player.energy - 10
        self.run_for(1.5)
        player.energy = 10.0
        self.run_for(0.5)
        self.assertGreater(player.energy - 10, slow * 2)  # rest brings it back faster

    def test_magic_takes_more_mana_than_energy(self):
        player = self.game.player
        self.assertTrue(player.cast(20))
        self.assertEqual((80, 95), (player.mana, player.energy))
        player.mana = 5.0
        self.assertFalse(player.cast(20))
        self.assertEqual((5, 95), (player.mana, player.energy))

    def test_a_tired_arm_strikes_weakly(self):
        self.remove_guards()
        self.take_sword()
        game = self.game
        wounds = []
        for energy in (100.0, 0.0):
            total = 0
            for _ in range(25):
                foe = self.add("werewolf", (98, 122))
                game.player.energy = energy
                game.tire("slash")
                game.land_blow("slash", game.player.animation.direction_row_for_delta(1, 0))
                total += foe.kind.health - foe.health
                game.foes.all.clear()
            wounds.append(total)
        self.assertLess(wounds[1], wounds[0] * 0.7)

    def test_tools_need_energy(self):
        player = self.game.player
        for tool in ("hoe", "axe", "pickaxe"):
            player.energy = 50.0
            self.assertTrue(self.game.can_work(tool))
            self.assertLess(player.energy, 50)
            player.energy = 1.0
            self.assertFalse(self.game.can_work(tool))
            self.assertEqual(1, player.energy)

    def test_food_brings_energy_back(self):
        game = self.game
        slots = game.hud.item_slots
        slots[7] = game.hud._belt_item(main.make_item("Mangga", 2))
        game.hud.selected_slot = 7
        game.player.energy = 20.0
        self.assertTrue(game.drink_ready_potion())
        self.assertGreaterEqual(game.player.energy, 35)


if __name__ == "__main__":
    unittest.main()
