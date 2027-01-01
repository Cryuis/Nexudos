"""Tests for waking up at home, the bed, and the fire in the hearth."""

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from main import GridGame
from obj.interior.hearth import FIRE_FRAMES, fire_frames


class HomeRoomTests(unittest.TestCase):
    def setUp(self):
        self.game = GridGame()
        self.game.start_at_home()

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def test_a_new_game_begins_in_the_open(self):
        game = self.game
        room = game.interior
        x, y = round(game.player.x), round(game.player.y)
        self.assertEqual((x, y), room.wake_tile)
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                self.assertFalse(room.is_blocked(x + i, y + j))
        # Nothing drawn after the player covers him.
        body = pygame.Rect(0, 0, 24, 60)
        body.midbottom = game.tile_center(x, y)
        door = room.door_image.get_rect(midbottom=room.door_position)
        hidden = body.clip(door)
        self.assertLess(hidden.width * hidden.height, 40)
        self.assertFalse(body.colliderect(room.bed_rect()))
        self.assertIsNotNone(game.find_path((x, y), room.door_tile))

    def test_nobody_stands_inside_the_bed(self):
        room = self.game.interior
        bed = room.bed_rect()
        middle = bed.centerx, bed.bottom - 26
        tile = self.game.pick_tile(*middle)
        self.assertTrue(room.is_blocked(*tile))
        self.assertTrue(self.game.move_player_into_attack_range(room.bed_tile()))

    def test_the_fire_burns_and_lights_the_room(self):
        game = self.game
        self.assertEqual(FIRE_FRAMES, len(fire_frames()))
        looks = {pygame.image.tobytes(frame, "RGBA") for frame in fire_frames()}
        self.assertEqual(FIRE_FRAMES, len(looks))
        floor = pygame.Surface((1280, 720))
        floor.fill((40, 32, 24))
        room = game.interior
        room.draw_origin = game.camera_x, game.camera_y
        room.draw_firelight(floor)
        hearth = next(p for p in room.furnishings if p["name"] == "hearth")
        x, y = game.tile_center(*hearth["tiles"][-1])
        near = floor.get_at((round(x - game.camera_x) + 40, round(y - game.camera_y) + 10))
        self.assertGreater(near[0], 50)
        self.assertGreater(near[0] - 40, near[2] - 24)
        self.assertEqual((40, 32, 24), tuple(floor.get_at((1270, 700)))[:3])

    def test_the_whole_room_is_seen(self):
        game = self.game
        for tile in ((0, 0), (8, 0), (0, 12), (8, 12)):
            x, y = game.tile_center(*game.interior.to_world_tile(tile))
            self.assertTrue(30 < x - game.camera_x < 1250)
            self.assertTrue(130 < y - game.camera_y < 590)


if __name__ == "__main__":
    unittest.main()
