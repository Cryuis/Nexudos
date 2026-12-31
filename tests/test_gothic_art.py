"""Tests for the shared look of the world's pictures."""

import os
from pathlib import Path
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

import main
from animation.char.tools import HANDS
from obj.house.house import house_look
from obj.items.catalog import SHOPS
from obj.scenery.scenery import SHADOW_ANCHORS
from main import GridGame
from obj.terrain.terrain import CHUNK_SIZE, LITTER, litter_at


ROOT = Path(__file__).resolve().parents[1]


class GothicArtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.game = GridGame()

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def test_figures_have_no_box_around_them(self):
        player = self.game.player
        sheets = [s for n, s in vars(player).items() if n.endswith("_sprites")]
        sheets += [
            s
            for value in vars(player).values()
            if hasattr(value, "__dict__")
            for n, s in vars(value).items()
            if n.endswith("_sprites")
        ]
        self.assertTrue(sheets)
        for rows in sheets:
            for row in rows:
                for sprite in row:
                    self.assertEqual(0, sprite.get_at((0, 0))[3])

    def test_houses_stand_in_the_world_with_shadows(self):
        house = self.game.house
        looks = set()
        for x, y, variant in self.game.get_large_objects():
            look = house_look(variant, (x, y))
            if look is None:
                continue
            looks.add(look)
            self.assertIn(look, SHADOW_ANCHORS)
            rect = house.get_rect((0, 0), variant, (x, y))
            # The whole block it stands on lies under the picture.
            self.assertTrue(rect.left < -90 and rect.right > 90 and rect.bottom > 88)
        self.assertEqual(4, len(looks))  # three huts and the hero's own

    def test_felling_a_tree_takes_its_shadow_away(self):
        game = self.game
        x, y = next(
            (x, y)
            for y, row in enumerate(game.world["tiles"])
            for x, tile in enumerate(row)
            if 9 < x < 230 and 9 < y < 185
            and tile["tree"] and str(game.tree_kind(x, y)).startswith("jungle")
        )
        # Nothing else that casts a shadow may stand near it.
        for row in game.world["tiles"][y - 9 : y + 10]:
            for tile in row[x - 9 : x + 10]:
                tile["tree"], tile["object"] = False, None
        game.world["tiles"][y][x]["tree"] = True
        game.repaint_ground(x, y)
        center_x, center_y = game.tile_center(x, y)
        view = pygame.Rect(0, 0, 60, 20)
        view.center = center_x + 45, center_y

        def light():
            ground = pygame.Surface(view.size)
            game.ground_painter.draw(ground, game.world, view)
            return sum(pygame.transform.average_color(ground)[:3])

        before = light()
        game.world["tiles"][y][x]["tree"] = False
        game.repaint_ground(x, y)
        self.assertGreater(light(), before * 1.1)

    def test_everyone_has_a_look_of_their_own(self):
        fronts = set()
        for npc in self.game.npcs:
            self.assertEqual([8] * 8, [len(row) for row in npc.direction_frames])
            self.assertEqual([4] * 8, [len(row) for row in npc.idle_frames])
            fronts.add(pygame.image.tobytes(npc.idle_frames[0][0], "RGBA"))
            # The feet stand where the villager does, and the body is person sized.
            solid = npc.idle_frames[0][0].get_bounding_rect(min_alpha=200)
            place = npc.get_rect((0, 0))
            self.assertLess(abs(place.top + solid.bottom), 6, npc.name)
            self.assertTrue(55 <= npc.body_rect((0, 0)).height <= 85, npc.name)
        self.assertEqual(len(self.game.npcs), len(fronts))
        keepers = {shop.look for shop in SHOPS.values()}
        self.assertEqual(len(SHOPS), len(keepers))
        for look in keepers:
            self.assertTrue((ROOT / f"assets/char/npc/keeper_{look}.png").is_file(), look)

    def test_hero_has_white_hair_and_black_clothes(self):
        animation = self.game.player.animation
        for rows in (animation.idle_sprites, animation.walk_sprites):
            for sprite in (sprite for row in rows for sprite in row):
                box = pygame.mask.from_surface(sprite, 200).get_bounding_rects()
                body = max(box, key=lambda r: r.width * r.height)
                head = pygame.transform.average_color(sprite, (body.centerx - 4, body.top + 2, 8, 6))
                self.assertGreater(sum(head[:3]), 3 * 95)
                chest = pygame.transform.average_color(
                    sprite, (body.centerx - 6, body.top + 24, 12, 10)
                )
                self.assertLess(sum(chest[:3]), 3 * 90)

    def test_hero_hands_are_known_in_every_picture(self):
        animation = self.game.player.animation
        for kind, sprites in (
            ("swing", animation.till_sprites),
            ("water", animation.water_sprites),
            ("refill", animation.refill_sprites),
        ):
            self.assertEqual([len(row) for row in sprites], [len(row) for row in HANDS[kind]])
            for row, pictures in zip(HANDS[kind], sprites):
                for place, picture in zip(row, pictures):
                    self.assertTrue(picture.get_rect().collidepoint(place[:2]))

    def test_mottling_matches_the_chunks(self):
        painter = self.game.ground_painter
        self.assertEqual((CHUNK_SIZE, CHUNK_SIZE), painter._mottling.get_size())

    def test_litter_is_steady_sparse_and_has_pictures(self):
        painter = self.game.ground_painter
        for family in LITTER:
            found = [litter_at(x, y, family) for x in range(80) for y in range(80)]
            self.assertEqual(
                found, [litter_at(x, y, family) for x in range(80) for y in range(80)]
            )
            names = {name for name in found if name}
            self.assertTrue(names <= set(painter._litter))
            self.assertLess(sum(name is not None for name in found), 0.25 * len(found))
        self.assertIsNone(litter_at(3, 4, "sea"))

    def test_still_things_stay_the_same_while_the_camera_moves(self):
        game = self.game
        for npc in game.npcs:
            npc.hidden = True
        game.is_night = game.night = False
        home = game.player.x, game.player.y
        shots = []
        size = main.WORLD_PIXEL_SIZE
        try:
            for zoom in (1.0, 1.25):
                game.zoom = zoom
                game.player.x, game.player.y = 60, 100
                game.center_camera_on_player()
                left, top = game.camera_x, game.camera_y
                game.player.x, game.player.y = 10, 10  # out of the picture
                shots = []
                for step_x, step_y in ((0, 0), (7, 0), (24, 13), (31, 6)):
                    game.camera_x, game.camera_y = left + step_x, top + step_y
                    game.draw_grid()
                    width, height = (int(v) for v in game.camera_view_size())
                    corner = [v // size * size for v in (game.camera_x, game.camera_y)]
                    area = pygame.Rect(left + 40, top + 40, width - 90, height - 90)
                    area.topleft = [v // size * size for v in area.topleft]
                    area.size = [v // size * size for v in area.size]
                    part = game.world_surface.subsurface(
                        area.move(-corner[0], -corner[1])
                    )
                    shots.append(pygame.image.tobytes(game.pixelate(part), "RGB"))
                self.assertEqual(1, len(set(shots)), zoom)
        finally:
            game.zoom = 1.0
            for npc in game.npcs:
                npc.hidden = False
            game.player.x, game.player.y = home
            game.center_camera_on_player()


if __name__ == "__main__":
    unittest.main()
