"""Tests for getting into houses, and for trees in the wind."""

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

import main
from main import GridGame
from obj.house.house import house_door_exit_tile, house_door_tile
from obj.items.catalog import SHOPS
from obj.scenery.wind import WIND_STEPS, wind_step
from obj.tree.tree import fall_angle

STEP = 1 / 60


class VisitingTests(unittest.TestCase):
    def setUp(self):
        self.game = GridGame()
        self.game.world_time = main.DAY_LENGTH_SECONDS * 10 / 24
        self.game.npcs = []

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def stand(self, x, y):
        self.game.player.x, self.game.player.y = float(x), float(y)
        self.game.center_camera_on_player()
        self.game.draw_grid()

    def click(self, spot):
        self.game.handle_event(
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=spot)
        )
        self.game.handle_event(
            pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=spot)
        )

    def run_until_inside(self, seconds=12):
        for _ in range(round(seconds / STEP)):
            self.game.update(STEP)
            if self.game.scene == "interior":
                return True
        return False

    def on_screen(self, x, y):
        game = self.game
        return round((x - game.camera_x) * game.zoom), round((y - game.camera_y) * game.zoom)

    def shops(self):
        return {key: tuple(a) for key, a in self.game.outdoor_world["shops"].items()}

    def test_a_click_on_the_roof_goes_into_every_shop(self):
        for key, anchor in self.shops().items():
            game = self.game
            exit_x, exit_y = house_door_exit_tile(*anchor, "kubo")
            self.stand(exit_x, exit_y)
            rect = game.large_object_rect(*anchor, "kubo")
            spot = self.on_screen(rect.centerx - 20, rect.top + 70)
            self.assertEqual(house_door_tile(*anchor, variant="kubo"), game.pick_house(spot), key)
            self.click(spot)
            self.assertTrue(self.run_until_inside(), key)
            self.assertEqual(SHOPS[key], game.interior.shop and SHOPS[key])
            game.exit_house()

    def test_a_click_on_the_name_plate_goes_in(self):
        game = self.game
        anchor = self.shops()["general"]
        x, y = house_door_exit_tile(*anchor, "kubo")
        self.stand(x + 1, y)
        self.assertTrue(game.door_labels)
        door = house_door_tile(*anchor, variant="kubo")
        place = next(rect for rect, target in game.door_labels if target == door)
        self.click(place.center)
        self.assertTrue(self.run_until_inside())

    def test_walking_into_the_wall_beside_a_door_goes_in(self):
        game = self.game
        door = house_door_tile(*self.shops()["general"], variant="kubo")
        for beside in (-1, 0, 1):
            start = door[0] + 1, door[1] + beside
            if game.is_blocked(*start):
                continue
            self.stand(*start)
            game.move_player_to((start[0] - 1, start[1]))
            self.assertTrue(self.run_until_inside(4), beside)
            game.exit_house()

    def test_closed_houses_stay_closed(self):
        game = self.game
        x, y, variant = next(
            house for house in game.get_large_objects() if house[2] == "closed_kubo"
        )
        self.stand(x + 6, y + 6)
        rect = game.large_object_rect(x, y, variant)
        self.assertIsNone(game.pick_house(self.on_screen(rect.centerx, rect.bottom - 90)))

    def test_wind_moves_the_crown_and_not_the_foot(self):
        game = self.game
        tree = game.tree
        pictures = []
        for step in range(WIND_STEPS):
            surface = pygame.Surface((300, 300), pygame.SRCALPHA)
            tree.draw(surface, (150, 260), "jungle_0", wind=step)
            pictures.append(surface)
        crowns = {pygame.image.tobytes(p.subsurface((0, 60, 300, 90)), "RGBA") for p in pictures}
        feet = {pygame.image.tobytes(p.subsurface((0, 250, 300, 20)), "RGBA") for p in pictures}
        self.assertGreater(len(crowns), 12)
        self.assertEqual(1, len(feet))
        # Neighbors do not swing as one.
        self.assertGreater(len({wind_step(1.0, x, 5) for x in range(12)}), 5)

    def test_a_felled_tree_speeds_up_and_stays_on_its_foot(self):
        angles = [fall_angle(i / 40) for i in range(25)]
        gains = [b - a for a, b in zip(angles, angles[1:])]
        self.assertEqual(sorted(gains), gains)
        self.assertAlmostEqual(88.0, fall_angle(1.0))
        tree = self.game.tree
        still, falling = (pygame.Surface((300, 300), pygame.SRCALPHA) for _ in range(2))
        tree.draw(still, (150, 260), "jungle_0")
        tree.draw_falling(falling, (150, 260), 0.0, 1, "jungle_0")
        a, b = (s.get_bounding_rect() for s in (still, falling))
        self.assertLessEqual(max(abs(a.x - b.x), abs(a.bottom - b.bottom)), 2)


if __name__ == "__main__":
    unittest.main()
