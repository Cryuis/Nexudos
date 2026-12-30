"""Tests for the launcher: updating from GitHub and running main.py."""

import io
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import launcher


class FakeGitHub:
    """Stands in for the GitHub addresses that the launcher reads."""

    def __init__(self):
        self.commit = "a" * 40
        self.files = {}
        self.downloads = []
        self.api_works = True
        self.damage = False

    def push(self, commit, **changes):
        self.commit = commit * 40
        for path, data in changes.pop("files").items():
            if data is None:
                self.files.pop(path)
            else:
                self.files[path] = data
        self.downloads = []

    def fetch_file_list(self, commit):
        if not self.api_works:
            raise OSError("rate limit exceeded")
        return {
            path: {"sha": launcher.blob_sha(data), "size": len(data)}
            for path, data in self.files.items()
            if launcher.is_game_file(path)
        }

    def fetch_file(self, commit, path):
        self.downloads.append(path)
        return b"damaged" if self.damage else self.files[path]

    def fetch_zip(self, commit, destination, progress):
        self.downloads.append("zip")
        with zipfile.ZipFile(destination, "w") as archive:
            for path, data in self.files.items():
                archive.writestr(f"diablo_project-{commit}/{path}", data)


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="nexodus-launcher-test-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.github = FakeGitHub()
        self.github.files = {
            "main.py": b"print('one')\n",
            "obj/tree.py": b"tree = 1\n",
            "tests/test_x.py": b"",
            "Launcher.exe": b"MZ",
        }
        patcher = mock.patch.multiple(
            launcher,
            BASE_DIR=self.root,
            GAME_DIR=self.root / "game",
            STAGE_DIR=self.root / "updates",
            VERSION_PATH=self.root / "game_version.json",
            ERROR_LOG=self.root / "error.log",
            fetch_latest_commit=lambda: self.github.commit,
            fetch_file_list=self.github.fetch_file_list,
            fetch_file=self.github.fetch_file,
            fetch_zip=self.github.fetch_zip,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def game(self, path):
        return self.root / "game" / path

    def test_first_start_installs_everything_players_need(self):
        self.assertTrue(launcher.update_game())
        self.assertEqual(b"print('one')\n", self.game("main.py").read_bytes())
        self.assertTrue(self.game("obj/tree.py").is_file())
        self.assertFalse(self.game("tests").exists())
        self.assertFalse(self.game("Launcher.exe").exists())
        self.assertFalse((self.root / "updates").exists())

    def test_second_start_downloads_nothing(self):
        launcher.update_game()
        self.github.downloads = []
        self.assertFalse(launcher.update_game())
        self.assertEqual([], self.github.downloads)

    def test_push_downloads_only_changed_files_and_removes_deleted_ones(self):
        launcher.update_game()
        self.github.push("b", files={
            "main.py": b"print('two')\n", "obj/tree.py": None, "obj/new.py": b"new = 1\n",
        })
        self.assertTrue(launcher.update_game())
        self.assertEqual(["main.py", "obj/new.py"], sorted(self.github.downloads))
        self.assertEqual(b"print('two')\n", self.game("main.py").read_bytes())
        self.assertFalse(self.game("obj/tree.py").exists())

    def test_falls_back_to_zip_when_api_is_limited(self):
        launcher.update_game()
        self.github.push("b", files={"main.py": b"print('two')\n"})
        self.github.api_works = False
        self.assertTrue(launcher.update_game())
        self.assertEqual(["zip"], self.github.downloads)
        self.assertEqual(b"print('two')\n", self.game("main.py").read_bytes())

    def test_missing_file_is_restored(self):
        launcher.update_game()
        self.game("obj/tree.py").unlink()
        self.assertTrue(launcher.update_game())
        self.assertTrue(self.game("obj/tree.py").is_file())

    def test_push_without_main_leaves_the_installed_game_alone(self):
        launcher.update_game()
        self.github.push("b", files={"main.py": None})
        with self.assertRaises(RuntimeError):
            launcher.update_game()
        self.assertEqual(b"print('one')\n", self.game("main.py").read_bytes())
        self.assertEqual("a" * 40, launcher.load_version()["commit"])

    def test_files_beside_the_launcher_are_never_touched(self):
        (self.root / "main.py").write_text("my unpushed work")
        launcher.update_game()
        self.assertEqual("my unpushed work", (self.root / "main.py").read_text())

    def test_unsafe_paths_are_rejected(self):
        for path in ("../main.py", "/main.py", "C:/main.py", "a\\..\\main.py", ".git/config"):
            self.assertFalse(launcher.is_game_file(path), path)

    def test_reads_commit_from_git_ref_listing(self):
        first, second = "1" * 40, "2" * 40
        refs = (
            f"001e# service=git-upload-pack\n0000015b{first} HEAD\0multi_ack\n"
            f"003f{second} refs/heads/main\n0044{first} refs/heads/main2\n0000"
        ).encode()
        self.assertEqual(second, launcher.parse_branch_commit(refs))

    def test_runs_the_current_main_py_each_time(self):
        output = self.root / "output.txt"
        main_py = self.root / "main.py"
        old = (list(sys.path), list(sys.argv), Path.cwd(), sys.dont_write_bytecode)
        try:
            for text in ("one", "two"):
                main_py.write_text(f"open('output.txt', 'w').write('{text}')")
                self.assertEqual(0, launcher.play(prefer_local=True))
                self.assertEqual(text, output.read_text())
        finally:
            import os
            sys.path[:], sys.argv[:] = old[0], old[1]
            os.chdir(old[2])
            sys.dont_write_bytecode = old[3]

    def test_building_replaces_the_program_with_the_old_name(self):
        sys.path.insert(0, str(ROOT / "tools"))
        import build_release

        (self.root / build_release.OLD_EXE_NAME).write_bytes(b"MZ")
        (self.root / "Nexodus.exe").write_bytes(b"MZ")
        with mock.patch.multiple(build_release, ROOT=self.root, RELEASE_DIR=self.root / "dist"):
            build_release.remove_old_program()
        self.assertEqual(["Nexodus.exe"], [path.name for path in self.root.iterdir()])

    def test_crash_is_reported_and_logged(self):
        (self.root / "main.py").write_text("raise ValueError('oops')")
        import os
        old = (list(sys.path), list(sys.argv), Path.cwd(), sys.dont_write_bytecode)
        try:
            with mock.patch.object(launcher, "show_error") as show_error:
                self.assertEqual(1, launcher.play(prefer_local=True))
        finally:
            sys.path[:], sys.argv[:] = old[0], old[1]
            os.chdir(old[2])
            sys.dont_write_bytecode = old[3]
        self.assertIn("oops", show_error.call_args[0][0])
        self.assertIn("ValueError", (self.root / "error.log").read_text())


if __name__ == "__main__":
    unittest.main()
