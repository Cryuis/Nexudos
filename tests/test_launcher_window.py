"""Tests for the launcher's window: update notes, updating, and playing."""

import os
from pathlib import Path
import sys
import time
import unittest
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

import launcher
import launcher_window as window
import test_launcher

OLD = b"# Changelog\n\n## [0.1.9] - May 1, 2026\n\n### Added\n\n- A tree.\n"
NEW = OLD.replace(
    b"## [0.1.9]",
    b"## [0.1.10] - May 2, 2026\n\n### Fixed\n\n- **Rocks** fall (`obj/rock.py`),\n  and stay.\n  - Even small ones.\n\n## [0.1.9]",
)


class NotesTests(unittest.TestCase):
    def test_changelog_is_read_for_players(self):
        updates = window.parse_changelog(NEW.decode())
        self.assertEqual(["0.1.10", "0.1.9"], [version for version, _, _ in updates])
        self.assertEqual("May 2, 2026", updates[0][1])
        self.assertEqual(
            [("title", 0, "Fixed"), ("item", 0, "**Rocks** fall, and stay."), ("item", 1, "Even small ones.")],
            updates[0][2],
        )
        self.assertEqual("0.1.10", window.newest_version(NEW.decode()))

    def test_the_real_changelog_has_every_update(self):
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        updates = window.parse_changelog(text)
        self.assertEqual(text.count("\n## ["), len(updates))
        self.assertTrue(all(blocks for _, _, blocks in updates))

    def test_everything_the_window_needs_is_packed(self):
        for name in window.FILES:
            self.assertTrue((ROOT / name).is_file(), name)
        self.assertTrue((ROOT / "assets/launcher/icon.ico").is_file())


class WindowTests(test_launcher.LauncherTests):
    """The window, with the pretend GitHub of the launcher's own tests."""

    def setUp(self):
        super().setUp()
        self.github.files["CHANGELOG.md"] = OLD
        self.addCleanup(pygame.quit)

    def open(self, **options):
        shown = window.Window(**options)
        self.settle(shown)
        return shown

    def settle(self, shown):
        for _ in range(400):
            shown.step(1 / 60)
            if not shown.busy or shown.done:
                break
            time.sleep(0.005)
        self.assertIsNone(shown.busy)
        shown.step(1 / 60)

    def click(self, shown, rect):
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center))
        shown.step(1 / 60)

    def test_first_start_installs_and_plays(self):
        shown = self.open()
        self.assertEqual("INSTALL", shown.play_label())
        self.assertFalse(launcher.is_installed())  # nothing without a click
        self.assertIsNone(shown.skip_rect())
        self.click(shown, window.PLAY)
        self.settle(shown)
        self.assertTrue(launcher.is_installed())
        self.assertEqual((True, "latest"), (shown.done, shown.choice))

    def test_new_update_is_shown_before_it_is_downloaded(self):
        launcher.update_game()
        shown = self.open()
        self.assertEqual("PLAY", shown.play_label())
        self.github.push("b", files={"main.py": b"print('two')\n", "CHANGELOG.md": NEW})
        self.click(shown, window.CHECK)
        self.settle(shown)
        self.assertEqual("UPDATE & PLAY", shown.play_label())
        self.assertIn("0.1.10", shown.message()[0])
        self.assertIn("NEW", [line[2] for line in shown.pages["Update Notes"].lines])
        self.assertEqual(b"print('one')\n", self.game("main.py").read_bytes())
        self.click(shown, window.PLAY)
        self.settle(shown)
        self.assertEqual(b"print('two')\n", self.game("main.py").read_bytes())
        self.assertEqual("latest", shown.choice)

    def test_can_play_without_updating(self):
        launcher.update_game()
        self.github.push("b", files={"main.py": b"print('two')\n"})
        shown = self.open()
        self.click(shown, shown.skip_rect())
        self.assertEqual("latest", shown.choice)
        self.assertEqual(b"print('one')\n", self.game("main.py").read_bytes())

    def test_offline(self):
        with mock.patch.object(launcher, "fetch_latest_commit", side_effect=OSError("no network")):
            shown = self.open()
            self.assertIn("Could not reach", shown.message()[0])
            self.click(shown, window.PLAY)  # tries to install, and says why not
            self.settle(shown)
            self.assertFalse(shown.done)
        launcher.update_game()
        with mock.patch.object(launcher, "fetch_latest_commit", side_effect=OSError("no network")):
            shown = self.open()
            self.assertIn("you can still play", shown.message()[0])
            self.click(shown, window.PLAY)
            self.assertEqual("latest", shown.choice)

    def test_own_folder_can_be_chosen_and_is_remembered(self):
        self.assertEqual("latest", self.open().profile)
        (self.root / "main.py").write_text("")
        (self.root / "CHANGELOG.md").write_bytes(NEW)
        shown = self.open()
        self.assertEqual(("local", "0.1.10"), (shown.profile, shown.installed))
        self.click(shown, window.PROFILE)
        self.assertTrue(shown.menu_open)
        self.click(shown, shown.menu_rects()["latest"])
        self.assertEqual("latest", self.open().profile)
        shown.profile = "local"
        self.click(shown, window.PLAY)
        self.assertEqual("local", shown.choice)

    def test_auto_play_updates_and_starts(self):
        shown = window.Window(auto_play=True)
        for _ in range(600):
            shown.step(1 / 60)
            if shown.done:
                break
            time.sleep(0.005)
        self.assertEqual("latest", shown.choice)
        self.assertTrue(launcher.is_installed())

    def test_pages_scroll_and_updates_can_be_picked(self):
        self.github.files["CHANGELOG.md"] = (ROOT / "CHANGELOG.md").read_bytes()
        shown = self.open()
        for tab in range(len(window.TABS)):
            self.click(shown, shown.tab_rect(tab))
            self.assertEqual(window.TABS[tab], shown.tab)
        row = shown.side_rows()[3]
        self.click(shown, row[0])
        for _ in range(90):
            shown.step(1 / 60)
        self.assertEqual("Update Notes", shown.tab)
        self.assertAlmostEqual(shown.pages[shown.tab].marks[row[1]], shown.scroll[shown.tab], delta=2)
        shown.scroll_by(1e9)
        self.assertEqual(shown.scroll_limit(), shown.goal[shown.tab])

    def test_closing_the_window_plays_nothing(self):
        shown = self.open()
        pygame.event.post(pygame.event.Event(pygame.QUIT))
        shown.step(1 / 60)
        self.assertEqual((True, None), (shown.done, shown.choice))


# Only this file's tests, not the borrowed ones again.
for _name in [n for n in dir(test_launcher.LauncherTests) if n.startswith("test_")]:
    setattr(WindowTests, _name, None)
del _name


if __name__ == "__main__":
    unittest.main()
