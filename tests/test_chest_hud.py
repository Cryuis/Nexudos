import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from obj.hud.hud import LOG_AREA, PACK_SIZE, _wrap_text
from obj.hud.hud import HUD_BUTTONS, Hud
from obj.interior.chest import CHEST_LOOT


class ChestHudTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((1280, 720))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def make_hud(self):
        hud = Hud(self.screen)
        hud.open_chest(CHEST_LOOT)
        return hud

    def test_chest_holds_the_five_tools_and_supplies(self):
        hud = self.make_hud()
        self.assertTrue(hud.chest_panel.is_open)
        self.assertEqual(
            [
                "Pickaxe",
                "Axe",
                "Hoe",
                "Spinach Seeds",
                "Watering Can",
            ],
            [item["name"] for item in hud.chest_panel.items],
        )
        for item in hud.chest_panel.items:
            self.assertTrue(os.path.isfile(item["icon"]))

    def test_take_all_moves_loot_into_pack_and_belt(self):
        hud = self.make_hud()
        hud.take_all_chest()
        self.assertEqual([], hud.chest_panel.items)
        self.assertEqual(
            [
                "Pickaxe",
                "Axe",
                "Hoe",
                "Spinach Seeds",
                "Watering Can",
            ],
            [item["name"] for item in hud.inventory],
        )
        hud.chest_panel.close()

        # Replace Cabbage Seeds on the belt with the chest's Spinach Seeds.
        hud.selected_slot = 3
        hud.move_to_belt(3)
        self.assertEqual("Spinach Seeds", hud.item_slots[3]["name"])
        self.assertIsNotNone(hud.handle_event(
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_4)
        ))
        self.assertEqual("Spinach Seeds", hud.selected_item()["name"])

    def test_keyboard_slot_selection_and_chest_event_consumption(self):
        hud = self.make_hud()
        # While the chest window is open, key events belong to the chest.
        self.assertTrue(hud.handle_event(
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_1)
        ))
        self.assertIsNone(hud.selected_slot)
        hud.chest_panel.close()
        self.assertTrue(hud.handle_event(
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_1)
        ))
        self.assertEqual("Hoe", hud.selected_item()["name"])

    def test_chest_grid_matches_the_painted_slot_cells(self):
        from obj.hud import chest_panel

        self.assertEqual((36, 466, 418, 168), tuple(chest_panel.GRID_RECT))
        hud = self.make_hud()
        panel = hud.chest_panel
        panel.layout(self.screen, hud.hud_height)
        cells = [panel.cell_rect(i) for i in range(40)]
        for i, cell in enumerate(cells):
            self.assertLessEqual(abs(cell.width - cells[0].width), 1)
            self.assertLessEqual(abs(cell.height - cells[0].height), 1)
            if i % chest_panel.GRID_COLUMNS:
                self.assertEqual(cells[i - 1].right, cell.left)
            if i >= chest_panel.GRID_COLUMNS:
                self.assertEqual(
                    cells[i - chest_panel.GRID_COLUMNS].bottom, cell.top
                )
        self.assertTrue(
            panel._scaled_rect(chest_panel.GRID_RECT).contains(cells[-1])
        )
        for i in range(len(panel.items)):
            self.assertEqual(i, panel.cell_at(cells[i].center))

    def test_chest_icons_keep_their_edges_and_fit_their_cells(self):
        from obj.hud.chest_panel import loot_icon

        can = loot_icon("assets/HUD/watered can.png")
        self.assertEqual((1024, 1024), can.get_size())
        self.assertGreater(can.get_at((9, 453))[3], 0)

        hud = self.make_hud()
        panel = hud.chest_panel
        panel.layout(self.screen, hud.hud_height)
        cell = panel.cell_rect(0)
        for item in panel.items:
            icon = panel._fitted_icon(item["icon"], cell)
            self.assertLessEqual(icon.get_width(), cell.width)
            self.assertLessEqual(icon.get_height(), cell.height)


class HudVisualStateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((1280, 720))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def make_hud(self):
        from types import SimpleNamespace

        hud = Hud(self.screen)
        player = SimpleNamespace(
            health=50,
            max_health=50,
            mana=50,
            max_mana=50,
            energy=50,
            max_energy=50,
            level=1,
            damage_text="1 - 2",
            gold=0,
            experience=0,
        )
        return hud, player

    def test_eight_slots_live_in_the_hud_panel(self):
        hud, player = self.make_hud()
        self.assertEqual(8, len(hud._item_slot_rects))
        self.assertEqual(8, len(hud.slot_selected_faces))
        self.assertEqual(hud.height, hud.hud_height)
        for rect in hud._item_slot_rects:
            self.assertTrue(hud.rect.contains(rect))
            self.assertTrue(hud.is_over_ui(rect.center))
            self.assertIsNotNone(hud.item_slot_at(rect.center))
        hud.open_chest(CHEST_LOOT)
        hud.draw(self.screen, player, None, None)
        self.assertLessEqual(hud.chest_panel.rect.bottom, hud.rect.top)

    def test_selected_slot_uses_its_selected_face(self):
        hud, player = self.make_hud()
        hud.draw(self.screen, player, None, None)
        rect = hud._item_slot_rects[0]
        idle = [self.screen.get_at((x, y))[:3]
                for y in range(rect.top, rect.bottom)
                for x in range(rect.left, rect.right)]
        hud.selected_slot = 0
        hud.draw(self.screen, player, None, None)
        selected = [self.screen.get_at((x, y))[:3]
                    for y in range(rect.top, rect.bottom)
                    for x in range(rect.left, rect.right)]
        self.assertNotEqual(idle, selected)
        self.assertIsNotNone(hud.slot_selected_faces[0])

    def test_button_rects_align_with_the_painted_frames(self):
        expected = {
            "char": (8, 6, 76, 26),
            "quests": (8, 31, 76, 27),
            "map": (8, 72, 76, 26),
            "menu": (8, 97, 76, 27),
            "inv": (559, 6, 76, 26),
            "spells": (559, 31, 76, 27),
        }
        self.assertEqual(
            {key: rect for key, _, rect in HUD_BUTTONS}, expected
        )

    def test_loot_stacks_but_tools_do_not(self):
        hud, _ = self.make_hud()
        for _ in range(3):
            hud.add_item({"name": "Logs", "count": 1, "icon": None})
            hud.add_item({"name": "Axe", "count": 1, "icon": None})
        self.assertEqual(
            [("Logs", 3), ("Axe", 1), ("Axe", 1), ("Axe", 1)],
            [(item["name"], item["count"]) for item in hud.inventory],
        )

    def test_belt_stack_grows_instead_of_taking_another_slot(self):
        hud, _ = self.make_hud()
        hud.add_item({"name": "Cabbage Seeds", "count": 4, "icon": None})
        hud.selected_slot = None
        hud.move_to_belt(0)
        self.assertEqual(9, hud.item_slots[3]["count"])
        self.assertEqual([], hud.inventory)

    def test_full_pack_leaves_loot_in_the_chest(self):
        hud, _ = self.make_hud()
        for _ in range(PACK_SIZE):
            hud.add_item({"name": "Axe", "count": 1, "icon": None})
        hud.chest_panel.items = [{"name": "Hoe", "count": 1, "icon": None}]
        hud.take_all_chest()
        self.assertEqual(["Hoe"], [i["name"] for i in hud.chest_panel.items])
        self.assertEqual(PACK_SIZE, len(hud.inventory))

    def test_long_messages_wrap_inside_the_log(self):
        hud, _ = self.make_hud()
        text = "You swap the cabbage seeds for the watering can."
        lines = _wrap_text(hud.log_font, text, LOG_AREA.width)
        self.assertGreater(len(lines), 1)
        self.assertEqual(text, " ".join(lines))
        for line in lines:
            self.assertLessEqual(hud.log_font.size(line)[0], LOG_AREA.width)

    def test_globes_fill_and_drain_with_health_and_mana(self):
        hud, player = self.make_hud()
        points = [
            (center[0], center[1] - hud.orb_radius // 2)
            for center in (hud.health_orb_center, hud.mana_orb_center)
        ]
        hud.draw(self.screen, player, None, None)
        full = [sum(self.screen.get_at(point)[:3]) for point in points]
        player.health = player.mana = 5
        hud.draw(self.screen, player, None, None)
        drained = [sum(self.screen.get_at(point)[:3]) for point in points]
        for before, after in zip(full, drained):
            self.assertGreater(before, after + 60)

    def test_messages_fit_between_the_belt_and_the_weaving(self):
        hud, _ = self.make_hud()
        self.assertGreaterEqual(LOG_AREA.height // 4, hud.log_font.get_ascent())

    def test_closing_a_panel_forgets_its_hovered_button(self):
        hud, player = self.make_hud()
        hud.toggle_panel("menu")
        hud.draw(self.screen, player, None, None)
        hud.hovered_panel_button = "quit"
        hud.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        self.assertIsNone(hud.hovered_panel_button)
        self.assertEqual([], hud._panel_buttons)

    def test_button_selected_and_hover_states(self):
        hud, player = self.make_hud()
        hud.draw(self.screen, player, None, None)
        inv_rect = next(r for key, _, r in hud.buttons if key == "inv")
        idle = [self.screen.get_at((x, y))[:3]
                for y in range(inv_rect.top, inv_rect.bottom)
                for x in range(inv_rect.left, inv_rect.right)]
        hud.hovered_button = "inv"
        hud.draw(self.screen, player, None, None)
        hover = [self.screen.get_at((x, y))[:3]
                 for y in range(inv_rect.top, inv_rect.bottom)
                 for x in range(inv_rect.left, inv_rect.right)]
        self.assertNotEqual(idle, hover)
        hud.panel_key = "inv"
        hud.draw(self.screen, player, None, None)
        selected = [self.screen.get_at((x, y))[:3]
                    for y in range(inv_rect.top, inv_rect.bottom)
                    for x in range(inv_rect.left, inv_rect.right)]
        self.assertNotEqual(hover, selected)
        self.assertIn(("inv", "selected"), hud._button_state_cache)

    def test_belt_item_icons_have_transparent_backgrounds(self):
        from obj.hud.chest_panel import loot_icon

        hud, player = self.make_hud()
        for item in hud.item_slots:
            if item is None:
                continue
            icon = loot_icon(item["icon"])
            corners = (
                (0, 0),
                (icon.get_width() - 1, 0),
                (0, icon.get_height() - 1),
                (icon.get_width() - 1, icon.get_height() - 1),
            )
            self.assertTrue(
                all(icon.get_at(point)[3] == 0 for point in corners),
                f"{item['name']} icon has an opaque background",
            )

    def test_black_backed_jpeg_is_made_transparent(self):
        from obj.hud.chest_panel import loot_icon

        icon = loot_icon("assets/HUD/cabbage.jpeg")
        self.assertEqual(0, icon.get_at((0, 0))[3])
        self.assertEqual(0, icon.get_at((icon.get_width() - 1, 0))[3])
        self.assertGreater(icon.get_at((icon.get_width() // 2, icon.get_height() // 2))[3], 200)


if __name__ == "__main__":
    unittest.main()
