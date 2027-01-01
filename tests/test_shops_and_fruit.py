"""Tests for the shops, the crafting tables, the fruit, and the village rules."""

import os
from pathlib import Path
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

import main
from main import DAY_LENGTH_SECONDS, DAYS_PER_SEASON, SEASONS, GridGame
from obj.house.house import house_door_tile
from obj.items.catalog import (
    CROPS,
    FRUITS,
    ITEMS,
    SHOPS,
    STATIONS,
    UPGRADES,
    VEGETABLES,
    make_item,
)

ROOT = Path(__file__).resolve().parents[1]
STEP = 1 / 60


class CatalogTests(unittest.TestCase):
    def test_everything_named_exists_and_has_a_picture(self):
        self.assertEqual(35, len(FRUITS))
        for name, item in ITEMS.items():
            self.assertTrue((ROOT / item["icon"]).is_file(), name)
        for crop in FRUITS:
            self.assertTrue((ROOT / f"assets/crops/{crop.key}.png").is_file())
            self.assertIn(crop.seed_name, SHOPS["seeds"].stock)
        for crop in VEGETABLES:
            self.assertIn(crop.seed_name, SHOPS["vegetables"].stock)
        for shop in SHOPS.values():
            self.assertLessEqual(len(shop.stock), 40)
            for name in shop.stock:
                self.assertGreater(ITEMS[name]["buy"], 0, name)

    def test_nothing_makes_money_without_work(self):
        cheapest = {name: item["buy"] for name, item in ITEMS.items() if item["buy"]}
        # What can be made from bought goods alone, and for how much.
        for _ in range(6):
            for _, recipes in STATIONS.values():
                for recipe in recipes.values():
                    if recipe["upgrade"] or any(
                        name not in cheapest for name, _ in recipe["ingredients"]
                    ):
                        continue
                    cost = sum(cheapest[n] * c for n, c in recipe["ingredients"])
                    each = cost / recipe["makes"]
                    name = recipe["name"]
                    cheapest[name] = min(cheapest.get(name, each), each)
        for name, cost in cheapest.items():
            self.assertLessEqual(ITEMS[name]["sell"], cost, name)

    def test_every_crop_repays_its_seed(self):
        for crop in CROPS.values():
            picks = 4 if crop.regrows else 1
            self.assertGreater(crop.price * crop.harvest * picks, crop.seed_price, crop.key)

    def test_ingredients_and_upgrades_are_known(self):
        for _, recipes in STATIONS.values():
            for recipe in recipes.values():
                for name, count in recipe["ingredients"]:
                    self.assertIn(name, ITEMS)
                    self.assertGreater(count, 0)
                if recipe["upgrade"]:
                    self.assertIn(UPGRADES[recipe["upgrade"]][0], ITEMS)
                else:
                    self.assertIn(recipe["name"], ITEMS)


class ShopGameTests(unittest.TestCase):
    def setUp(self):
        self.game = GridGame()
        self.game.world_time = main.DAY_LENGTH_SECONDS * 9 / 24

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def run_for(self, seconds):
        for _ in range(round(seconds / STEP)):
            self.game.update(STEP)

    def visit(self, shop):
        anchor = tuple(self.game.outdoor_world["shops"][shop])
        self.game.enter_house(anchor, "kubo")

    def service(self, kind):
        return next(
            piece
            for piece in self.game.interior.furnishings
            if piece.get("service") and piece["service"][0] == kind
        )

    def ready(self, name, count=1):
        hud = self.game.hud
        hud.item_slots[7] = hud._belt_item(make_item(name, count))
        hud.selected_slot = 7
        return hud.item_slots[7]

    def test_every_shop_can_be_walked_to_and_into(self):
        game = self.game
        for key, anchor in game.outdoor_world["shops"].items():
            door = house_door_tile(*anchor, variant="kubo")
            game.player.x, game.player.y = 95.0, 121.0
            game.npc_tiles = set()
            self.assertIsNotNone(game.find_path((95, 121), door), key)
            game.player.x, game.player.y = map(float, door)
            game.update_scene_transitions()
            self.assertEqual(("interior", key), (game.scene, game.interior.shop))
            game.draw_grid()
            for kind in ("shop", "craft"):
                piece = self.service(kind)
                game.reset_scene(game.interior.spawn_tile)
                game.start_service(piece)
                self.run_for(4)
                self.assertTrue(game.hud.trade.is_open, (key, kind))
                game.draw_grid()
                game.hud.trade.close()
            game.exit_house()
            self.assertIsNone(game.interior.shop)

    def test_buying_and_selling(self):
        game = self.game
        self.visit("seeds")
        trade, hud = game.hud.trade, game.hud
        trade.open_shop(SHOPS["seeds"], game.player, game.record_items_sold)
        game.player.gold = 160
        self.assertEqual(1, trade.buy("Kalamansi Seeds"))
        self.assertEqual(90, game.player.gold)
        self.assertEqual(1, trade.buy("Kalamansi Seeds", 5))
        self.assertEqual(0, trade.buy("Durian Seeds"))
        hud.add_to_inventory(make_item("Mangga", 3))
        hud.add_to_inventory(make_item("Stone", 2))
        mango = next(i for i in hud.inventory if i["name"] == "Mangga")
        stone = next(i for i in hud.inventory if i["name"] == "Stone")
        self.assertEqual(2, trade.sell(mango, 2))
        self.assertEqual(20 + 2 * ITEMS["Mangga"]["sell"], game.player.gold)
        self.assertEqual(2, game.daily_items_sold)
        self.assertEqual(0, trade.sell(stone))  # not in a seed shop
        self.assertEqual(9, trade.sell(mango, 9) + 8)
        self.assertNotIn(mango, hud.inventory)

    def test_clicks_reach_the_shop_window(self):
        game = self.game
        self.visit("vegetables")
        trade = game.hud.trade
        trade.open_shop(SHOPS["vegetables"], game.player)
        game.draw_grid()
        spot = trade._cell(0, 0).center
        click = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=spot)
        self.assertTrue(game.handle_event(click))
        self.assertEqual(1, game.hud.item_count("Spinach Seeds"))
        game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        self.assertFalse(trade.is_open)

    def test_making_things_and_better_tools(self):
        game, hud = self.game, self.game.hud
        trade = hud.trade
        trade.open_station("workbench", game.player)
        self.assertFalse(trade.craft())
        hud.add_to_inventory(make_item("Logs", 1))
        self.assertTrue(trade.craft())
        self.assertEqual((0, 2), (hud.item_count("Logs"), hud.item_count("Planks")))
        trade.open_station("anvil", game.player)
        trade.recipe = list(STATIONS["anvil"][1]).index("steel_axe")
        hud.add_to_inventory(make_item("Iron Ingot", 9))
        hud.add_to_inventory(make_item("Planks", 9))
        self.assertTrue(trade.craft())
        axe = next(i for i in hud.item_slots if i and i["name"] == "Axe")
        self.assertEqual(("Steel Axe", 2), (axe["title"], axe["power"]))
        self.assertFalse(trade.craft())  # the only axe is steel already
        hud.selected_slot = hud.item_slots.index(axe)
        self.assertEqual(2, game.tool_power())
        for _ in range(2):  # off the belt and back, still steel
            entry = hud._belt_item(axe)
            hud.inventory.clear()
            hud.add_to_inventory(entry)
            axe = hud.inventory[-1]
        self.assertEqual("Steel Axe", axe["title"])

    def test_every_fruit_grows_is_drawn_and_is_picked(self):
        game = self.game
        game.player.x, game.player.y = 60.0, 150.0
        game.center_camera_on_player()
        for crop in FRUITS:
            plot = (61, 150)
            game.tilled_tiles.add(plot)
            self.ready(crop.seed_name)
            season = next(i for i, name in enumerate(SEASONS) if crop.grows_in(name))
            game.world_time = DAY_LENGTH_SECONDS * (DAYS_PER_SEASON * season + 0.4)
            self.assertTrue(game.seeds_ready(), crop.key)
            game.plant_cooldown = 0
            game.start_seed(plot)
            self.run_for(1.3)
            self.assertEqual(crop.key, game.planted_tiles[plot])
            for stage in range(7):
                game.plant_age[plot] = float(stage)
                self.assertEqual(stage, game.crop_stage(plot))
                game.draw_grid()
            self.assertTrue(game.is_crop_ready(plot))
            self.assertTrue(game.start_harvest(plot))
            game.update_harvest()
            self.assertEqual(crop.harvest, game.hud.item_count(crop.name))
            self.assertEqual(crop.regrows, plot in game.planted_tiles)
            game.planted_tiles.clear()
            game.plant_age.clear()
            game.hud.inventory.clear()
            self.run_for(1.1)

    def test_compost_and_food(self):
        game = self.game
        plot = (61, 150)
        game.player.x, game.player.y = 60.0, 150.0
        game.tilled_tiles.add(plot)
        game.planted_tiles[plot] = "saging"
        game.plant_age[plot] = 0.0
        self.ready("Compost", 2)
        game.start_seed(plot)
        self.run_for(0.2)
        self.assertEqual(1, game.plant_age[plot])
        self.assertFalse(game.is_compostable(plot))  # once is enough
        self.assertEqual(1, game.hud.selected_item()["count"])
        self.ready("Mangga", 2)
        game.player.health = 50.0
        self.assertTrue(game.drink_ready_potion())
        self.assertEqual(58.0, game.player.health)
        game.player.health = game.player.max_health
        game.player.mana = game.player.max_mana
        self.assertFalse(game.drink_ready_potion())  # full: walk instead
        self.assertEqual(1, game.hud.selected_item()["count"])

    def test_the_village_is_only_for_talking_and_trading(self):
        game = self.game
        for inside in ((95, 121), (75, 112), (110, 135), (104, 126)):
            self.assertTrue(game.in_village(*inside), inside)
        for outside in ((56, 147), (60, 150), (154, 109), (72, 142), (90, 95)):
            self.assertFalse(game.in_village(*outside), outside)
        can = self.ready("Watering Can")
        can.update(water_charges=5, filled=True)
        checked = 0
        for y, row in enumerate(game.world["tiles"]):
            for x, tile in enumerate(row):
                if game.in_village(x, y):
                    checked += 1
                    self.assertFalse(game.is_tillable(x, y))
                    self.assertFalse(game.is_choppable(x, y))
                    self.assertFalse(game.is_mineable(x, y))
                    self.assertFalse(game.can_use_watering_can_on((x, y)))
        self.assertGreater(checked, 1000)

    def test_home_has_a_workbench(self):
        game = self.game
        game.start_at_home()
        self.assertEqual(("craft", "workbench"), self.service("craft")["service"])
        game.start_service(self.service("craft"))
        self.run_for(5)
        self.assertEqual("workbench", game.hud.trade.station)


if __name__ == "__main__":
    unittest.main()
