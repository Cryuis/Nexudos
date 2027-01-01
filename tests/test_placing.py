"""Tests for setting things down, turning them, and taking them back."""

import os
from pathlib import Path
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

import main
from main import GridGame
from obj.items.catalog import ITEMS, STATIONS, make_item
from obj.items.placeables import ANYWHERE, INDOOR, OUTDOOR, PLACEABLES, turned_cells
from obj.items.placed import placed_picture

STEP = 1 / 60


class PlacingTests(unittest.TestCase):
    def setUp(self):
        self.game = GridGame()
        self.game.world_time = main.DAY_LENGTH_SECONDS * 9 / 24
        self.game.player.x, self.game.player.y = 60.0, 150.0

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def run_for(self, seconds):
        for _ in range(round(seconds / STEP)):
            self.game.update(STEP)

    def ready(self, name, count=1):
        hud = self.game.hud
        hud.item_slots[7] = hud._belt_item(make_item(name, count))
        hud.selected_slot = 7
        self.game.placing_shape = 0

    def click(self, tile, button=1):
        game = self.game
        game.center_camera_on_player()
        x, y = game.tile_center(*tile)
        spot = round((x - game.camera_x) * game.zoom), round((y - game.camera_y) * game.zoom)
        self.assertEqual(tile, game.pick_tile(*game.screen_to_world(spot)))
        game.handle_event(
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=button, pos=spot)
        )

    def test_every_item_can_be_made_drawn_and_named_by_place(self):
        made = {r["name"] for _, recipes in STATIONS.values() for r in recipes.values()}
        for name, item in PLACEABLES.items():
            self.assertIn(name, made)
            self.assertIn("doors", ITEMS[name]["description"])
            for shape in range(len(item.shapes)):
                for frame in range(item.frames):
                    self.assertGreater(placed_picture(name, shape, frame)[0].get_width(), 8)

    def test_workbench_recipes_are_sorted_by_place(self):
        trade = self.game.hud.trade
        trade.open_station("workbench", self.game.player)
        self.assertEqual(["Materials", "Outdoor", "Farm", "Indoor", "Anywhere"], trade.tabs())
        places = {"Outdoor": OUTDOOR, "Farm": OUTDOOR, "Indoor": INDOOR, "Anywhere": ANYWHERE}
        for tab in trade.tabs():
            trade.tab = tab
            self.game.draw_grid()
            rows = trade.shown()
            self.assertTrue(1 <= len(rows) <= 8)
            self.assertLess(trade._row(len(rows) - 1).bottom, trade.rect.bottom - 34)
            for _, recipe in rows:
                if tab in places:
                    self.assertEqual(places[tab], PLACEABLES[recipe["name"]].where)

    def test_a_fence_is_placed_turned_and_picked_up(self):
        game = self.game
        self.ready("Wooden Fence", 3)
        game.hover_tile = (61, 151)
        game.draw_grid()
        self.click((61, 151))
        self.run_for(0.1)
        fence = game.placed["outdoor"].at((61, 151))
        self.assertEqual(("Wooden Fence", 0), (fence.name, fence.shape))
        self.assertTrue(game.is_blocked(61, 151))
        self.assertEqual(2, game.hud.selected_item()["count"])
        for _ in range(3):
            game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r))
        self.click((61, 149))
        self.run_for(0.1)
        self.assertEqual(3, game.placed["outdoor"].at((61, 149)).shape)
        self.assertFalse(game.can_place_at((61, 149)))  # taken
        self.assertFalse(game.can_place_at((60, 150)))  # the hero stands there
        game.draw_grid()
        self.click((61, 151), button=3)
        self.run_for(0.1)
        self.assertIsNone(game.placed["outdoor"].at((61, 151)))
        self.assertFalse(game.is_blocked(61, 151))
        self.assertEqual(2, game.hud.selected_item()["count"])

    def test_the_hero_walks_over_to_place(self):
        game = self.game
        self.ready("Scarecrow")
        self.click((66, 152))
        self.assertIsNone(game.placed["outdoor"].at((66, 152)))
        self.run_for(4)
        self.assertEqual("Scarecrow", game.placed["outdoor"].at((66, 152)).name)
        self.assertIsNone(game.hud.selected_item())

    def test_places_are_respected(self):
        game = self.game
        self.ready("Potion Table")
        self.assertFalse(game.can_place_at((61, 151)))
        self.ready("Wooden Fence")
        self.assertTrue(game.can_place_at((61, 151)))
        self.assertFalse(game.can_place_at((95, 121)))  # the village
        self.assertFalse(game.can_place_at((80, 150)))  # off the farm
        self.assertFalse(game.can_place_at((55, 147)))  # the doorstep
        game.tilled_tiles.add((61, 151))
        self.assertFalse(game.can_place_at((61, 151)))
        game.start_at_home()
        origin = game.interior.to_world_tile((0, 0))
        room = [(origin[0] + x, origin[1] + y) for x in range(9) for y in range(13)]
        self.assertFalse(any(game.can_place_at(tile) for tile in room))
        self.ready("Potion Table")
        self.assertTrue(any(game.can_place_at(tile) for tile in room))
        self.assertFalse(game.can_place_at(game.interior.door_tile))
        game.exit_house()
        game.enter_house(tuple(game.outdoor_world["shops"]["seeds"]), "kubo")
        self.assertFalse(any(game.can_place_at(tile) for tile in room))

    def test_a_table_at_home_works_and_stays_there(self):
        game = self.game
        game.start_at_home()
        for shape in range(4):
            self.ready("Potion Table")
            game.placing_shape = shape
            spot = game.interior.to_world_tile((5, 9))
            self.assertTrue(game.can_place_at(spot), shape)
            game.set_down(spot)
            thing = game.placed["interior"].at(spot)
            self.assertEqual(2, len(thing.cells))
            self.assertTrue(all(game.is_blocked(*cell) for cell in thing.cells))
            piece = next(p for p in game.interior.furnishings if p.get("placed"))
            rect = game.interior._piece_rect(piece)
            middle = [sum(c) / 2 for c in zip(*(game.tile_center(*t) for t in thing.cells))]
            self.assertTrue(rect.collidepoint(middle), shape)
            game.draw_grid()
            game.start_service(piece)
            self.run_for(4)
            self.assertEqual("potions", game.hud.trade.station)
            game.hud.trade.close()
            game.exit_house()
            self.assertIsNone(game.placed["outdoor"].at(spot))
            game.enter_house(game.interior_anchor, "player_house")
            self.assertIs(thing, game.placed["interior"].at(spot))
            game.start_pick_up(spot)
            self.run_for(4)
            self.assertIsNone(game.placed["interior"].at(spot))
            self.assertFalse(any(p.get("placed") for p in game.interior.furnishings))

    def test_nobody_is_walled_in_at_home(self):
        game = self.game
        game.start_at_home()
        for _ in range(60):
            self.ready("Wooden Crate")
            origin = game.interior.to_world_tile((0, 0))
            free = [
                (origin[0] + x, origin[1] + y)
                for y in range(13)
                for x in range(9)
                if game.can_place_at((origin[0] + x, origin[1] + y))
            ]
            if not free:
                break
            game.set_down(free[0])
        here = round(game.player.x), round(game.player.y)
        self.assertIsNotNone(game.find_path(here, game.interior.door_tile))

    def test_turned_cells_stay_inside_their_square(self):
        for turn in range(4):
            cells = turned_cells("table", turn)
            self.assertEqual(2, len(set(cells)))
            self.assertTrue(all(0 <= v < 2 for cell in cells for v in cell))

    def test_a_forge_outside_can_be_used(self):
        game = self.game
        self.ready("Forge")
        game.set_down((62, 151))
        thing = game.placed["outdoor"].at((63, 152))
        image, anchor = placed_picture(thing.name, thing.shape)
        x, y = game.tile_center(*thing.base)
        middle = x - anchor[0] + image.get_width() / 2, y + 8
        piece = game.pick_service(middle)
        self.assertEqual(("craft", "forge"), piece["service"])
        game.start_service(piece)
        self.run_for(3)
        self.assertEqual("forge", game.hud.trade.station)

    def test_torches_light_the_night(self):
        game = self.game
        self.ready("Torch")
        game.set_down((66, 144))
        game.world_time = main.DAY_LENGTH_SECONDS * 23 / 24
        game.update(STEP)
        game.draw_grid()
        lights = game.night_lights((640, 360))
        self.assertEqual(2, len(lights))
        x, y = lights[1][0]
        near = sum(game.screen.get_at((x + 30, y + 30))[:3])
        far = sum(game.screen.get_at((x + 330, y + 60))[:3])
        self.assertGreater(near, far)

    def test_the_village_has_no_practice_dummies(self):
        game = self.game
        for y, row in enumerate(game.world["tiles"]):
            for x, tile in enumerate(row):
                if tile["practice_dummy"]:
                    self.assertFalse(game.in_village(x, y))


if __name__ == "__main__":
    unittest.main()
