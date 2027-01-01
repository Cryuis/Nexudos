"""Tests for the hall of portals, its locked acts, and the way to Act 1 and back."""

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

import main
from main import GridGame
from obj.cave.act_one import ActOne
from obj.cave.portal_cave import DOORSTEPS, PortalCave
from obj.cave.portals import ACTS

STEP = 1 / 30


class PortalCaveTests(unittest.TestCase):
    def setUp(self):
        self.game = GridGame()
        self.game.world_time = main.DAY_LENGTH_SECONDS * 10 / 24
        self.game.npcs = []
        self.door = next(
            door for door, house in self.game.outdoor_house_doors().items() if house[2] == "cave"
        )

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def run_until(self, done, seconds=25):
        for _ in range(round(seconds / STEP)):
            if done():
                return True
            self.game.update(STEP)
        return done()

    def words(self):
        return [message[0] for message in self.game.hud.messages]

    def test_walking_into_the_cave_and_out_again(self):
        game = self.game
        game.player.x, game.player.y = 145.0, 71.0
        game.start_visit(self.door)
        self.assertTrue(self.run_until(lambda: game.scene == "interior"))
        self.assertIsInstance(game.interior, PortalCave)
        game.draw_grid()
        game.move_player_to(game.interior.door_tile)
        self.assertTrue(self.run_until(lambda: game.scene == "outdoor"))
        here = round(game.player.x), round(game.player.y)
        self.assertFalse(game.is_blocked(*here))
        self.assertNotEqual(self.door, here)
        self.assertIsNotNone(game.find_path(here, self.door))

    def test_clicking_the_cave_goes_in(self):
        game = self.game
        game.player.x, game.player.y = 145.0, 71.0
        game.center_camera_on_player()
        x, y = game.tile_center(*self.door)
        spot = round(x - game.camera_x), round(y - 12 - game.camera_y)
        self.assertEqual(self.door, game.pick_house(spot))

    def test_only_act_one_is_open(self):
        self.assertEqual([1], [act.number for act in ACTS if act.is_open])
        game = self.game
        game.enter_portal_cave()
        cave = game.interior
        for act in ACTS[1:]:
            self.assertIsNotNone(cave.portals[act.number].chains)
            game.hud.messages.clear()
            game.move_player_to(cave.to_world_tile(DOORSTEPS[act.number][1]))
            self.assertTrue(self.run_until(lambda: self.words()))
            for _ in range(30):
                game.update(STEP)
            self.assertIs(cave, game.interior)
            self.assertEqual([f"{act.name}: opens soon."], self.words())
        self.assertIsNone(cave.portals[1].chains)

    def test_through_the_first_portal_and_back(self):
        game = self.game
        game.enter_portal_cave()
        cave = game.interior
        game.start_service(cave.pieces[0])
        self.assertTrue(self.run_until(lambda: isinstance(game.interior, ActOne)))
        here = game.interior.spawn_tile
        self.assertFalse(game.is_blocked(*here))
        self.assertIsNotNone(game.find_path(here, game.interior.gate_tile))
        game.draw_grid()
        game.move_player_to(game.interior.door_tile)
        self.assertTrue(self.run_until(lambda: game.interior is cave))
        for _ in range(30):
            game.update(STEP)
        self.assertIs(cave, game.interior)

    def test_every_part_of_the_floor_can_be_reached(self):
        game = self.game
        for place in (game.portal_cave(), game.act_place(1)):
            game.enter_chamber(place, place.spawn_tile)
            seen, line = {place.spawn_tile}, [place.spawn_tile]
            while line:
                x, y = line.pop()
                for tile in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if tile in place.open_tiles and tile not in seen:
                        seen.add(tile)
                        line.append(tile)
            self.assertTrue(place.exits <= seen)
            self.assertGreater(len(seen), 0.95 * len(place.open_tiles))

    def test_the_inside_of_the_portals_stands_still(self):
        game = self.game
        game.enter_portal_cave()
        hall = game.interior
        hall._draw_motes = lambda surface: None
        surface = pygame.Surface((1280, 720))
        looks = set()
        for time, place in ((3.0, (4, 7)), (7.7, (12, 12))):
            hall.time, hall.viewer = time, hall.to_world_tile(place)
            rect = hall.portals[1].rect
            hall.draw_origin = rect.centerx - 640, rect.centery - 300
            hall.draw_backdrop(surface)
            inside = pygame.Rect(0, 0, 40, 60)
            inside.center = 640, 290
            looks.add(pygame.image.tobytes(surface.subsurface(inside), "RGB"))
        # Without the few motes before it, nothing changes.
        self.assertEqual(1, len(looks))
        # The corners lie outside a pointed arch.
        for portal in hall.portals.values():
            self.assertEqual(0, portal.view.get_at((0, 0))[3])

    def test_a_few_motes_float_before_the_portals(self):
        hall = self.game.portal_cave()
        rect = hall.portals[1].rect
        hall.draw_origin = rect.centerx - 640, rect.centery - 360
        looks = []
        for hall.time in (2.0, 3.0):
            dark = pygame.Surface((1280, 720))
            hall._draw_motes(dark)
            lit = pygame.mask.from_threshold(dark, (255, 255, 255), (215, 215, 215)).count()
            self.assertTrue(4 < lit < 400)
            looks.append(pygame.image.tobytes(dark, "RGB"))
        self.assertNotEqual(*looks)

    def test_all_halls_can_be_walked_to(self):
        game = self.game
        game.enter_portal_cave()
        hall = game.interior
        for act in ACTS:
            for tile in DOORSTEPS[act.number]:
                there = hall.to_world_tile(tile)
                self.assertIsNotNone(game.find_path(hall.spawn_tile, there), act.name)
            self.assertFalse(game.is_blocked(*hall.return_tile(act.number)))

    def test_night_does_not_darken_the_cave(self):
        game = self.game
        game.enter_portal_cave()
        self.assertTrue(game.is_underground())
        game.enter_chamber(game.act_place(1), game.act_place(1).spawn_tile)
        self.assertFalse(game.is_underground())
        game.night_lights((0, 0))


if __name__ == "__main__":
    unittest.main()
