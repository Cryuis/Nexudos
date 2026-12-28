"""Launcher for the Diablo project.

This one file becomes two Windows programs (see tools/build_release.py):

* ``Launcher.exe``   - downloads the newest code pushed to GitHub into the
  ``game`` folder beside it, then runs ``game/main.py``.
* ``DiabloGame.exe`` - runs ``main.py`` directly, without updating. It uses the
  ``main.py`` beside the .exe if there is one, otherwise ``game/main.py``.

The .exe files only contain Python and pygame. The game code is never baked in:
it is read from the real .py files on every start, so changing the game does not
require exporting again.

Options:
    --play       Start the game as soon as the update check finishes.
    --check      Print whether an update is available, then exit.
    --no-gui     Update without a window (combine with --play to start it too).
    --run        Run the game without checking for updates.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import queue
import runpy
import shutil
import sys
import threading
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zipfile

REPO = "Cryuis/diablo_project"
BRANCH = "main"
USER_AGENT = "diablo-project-launcher/2.0"
HTTP_TIMEOUT = 30
CHUNK_SIZE = 1024 * 256
# Above this size one zip is quicker than fetching the changed files singly.
MAX_INCREMENTAL_BYTES = 40 * 1024 * 1024
MAX_INCREMENTAL_FILES = 150

FROZEN = getattr(sys, "frozen", False)
BASE_DIR = Path(sys.executable if FROZEN else __file__).resolve().parent
GAME_DIR = BASE_DIR / "game"
STAGE_DIR = BASE_DIR / "updates"
VERSION_PATH = BASE_DIR / "game_version.json"
ERROR_LOG = BASE_DIR / "error.log"

# Parts of the repository that players do not need.
SKIPPED_FOLDERS = {".git", ".github", ".history", "dist", "screenshot", "tests", "tools"}
SKIPPED_SUFFIXES = {".exe", ".zip", ".pyc"}


# --------------------------------------------------------------------------
# GitHub
# --------------------------------------------------------------------------


def open_url(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(request, timeout=HTTP_TIMEOUT)


def parse_branch_commit(refs, branch=BRANCH):
    """Find a branch's commit in git's ref listing."""
    wanted = f"refs/heads/{branch}".encode()
    for line in refs.split(b"\n"):
        parts = line.split(b"\0")[0].split()
        if len(parts) == 2 and parts[1] == wanted:
            # Each line starts with a 4-character length before the commit.
            return parts[0][-40:].decode("ascii")
    raise RuntimeError(f"The '{branch}' branch was not found on GitHub")


def fetch_latest_commit():
    # This is the address `git fetch` uses. Unlike the GitHub API it has no
    # limit of 60 requests an hour, and it changes the moment a push lands.
    url = f"https://github.com/{REPO}.git/info/refs?service=git-upload-pack"
    with open_url(url) as response:
        return parse_branch_commit(response.read())


def fetch_file_list(commit):
    """Return {path: {"sha", "size"}} for the game files in a commit."""
    url = f"https://api.github.com/repos/{REPO}/git/trees/{commit}?recursive=1"
    with open_url(url) as response:
        tree = json.loads(response.read())
    if tree.get("truncated"):
        raise RuntimeError("GitHub returned an incomplete file list")
    return {
        item["path"]: {"sha": item["sha"], "size": item.get("size", 0)}
        for item in tree["tree"]
        if item["type"] == "blob"
        and item["mode"] != "120000"
        and is_game_file(item["path"])
    }


def fetch_file(commit, path):
    quoted = urllib.parse.quote(path)
    url = f"https://raw.githubusercontent.com/{REPO}/{commit}/{quoted}"
    with open_url(url) as response:
        return response.read()


def fetch_zip(commit, destination, progress):
    url = f"https://codeload.github.com/{REPO}/zip/{commit}"
    done = 0
    with open_url(url) as response, open(destination, "wb") as handle:
        while chunk := response.read(CHUNK_SIZE):
            handle.write(chunk)
            done += len(chunk)
            progress(f"Downloading game: {done / 1048576:.0f} MB", None)


# --------------------------------------------------------------------------
# Updating
# --------------------------------------------------------------------------


def is_game_file(path):
    parts = PurePosixPath(path).parts
    if not parts or "\\" in path or ":" in path or path.startswith("/") or ".." in parts:
        return False
    return (
        parts[0] not in SKIPPED_FOLDERS
        and PurePosixPath(path).suffix.lower() not in SKIPPED_SUFFIXES
    )


def blob_sha(data):
    """The hash git itself gives a file with this content."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def load_version():
    try:
        version = json.loads(VERSION_PATH.read_text(encoding="utf-8"))
        return version if isinstance(version.get("files"), dict) else {}
    except (OSError, ValueError, AttributeError):
        return {}


def save_version(commit, files):
    temporary = VERSION_PATH.with_suffix(".tmp")
    temporary.write_text(
        json.dumps({"commit": commit, "files": files}, indent=1), encoding="utf-8"
    )
    os.replace(temporary, VERSION_PATH)


def is_installed():
    return (GAME_DIR / "main.py").is_file()


def is_complete(version):
    return is_installed() and all(
        (GAME_DIR / path).is_file() for path in version.get("files", {})
    )


def stage_changed_files(commit, version, progress):
    """Download only what changed. Return the new {path: sha} listing."""
    remote = fetch_file_list(commit)
    known = version.get("files", {})
    changed = [
        path
        for path, info in remote.items()
        if known.get(path) != info["sha"] or not (GAME_DIR / path).is_file()
    ]
    if (
        len(changed) > MAX_INCREMENTAL_FILES
        or sum(remote[path]["size"] for path in changed) > MAX_INCREMENTAL_BYTES
    ):
        raise RuntimeError("Large update")
    for number, path in enumerate(changed, 1):
        progress(f"Updating {path}", number / len(changed))
        data = fetch_file(commit, path)
        if blob_sha(data) != remote[path]["sha"]:
            raise RuntimeError(f"{path} was damaged while downloading")
        target = STAGE_DIR / "files" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return {path: info["sha"] for path, info in remote.items()}


def stage_everything(commit, progress):
    """Download the whole game. Return the new {path: sha} listing."""
    archive_path = STAGE_DIR / "game.zip"
    fetch_zip(commit, archive_path, progress)
    files = {}
    with zipfile.ZipFile(archive_path) as archive:
        members = []
        for info in archive.infolist():
            # GitHub puts everything inside one "<repo>-<commit>" folder.
            path = info.filename.partition("/")[2]
            if path and not info.is_dir() and is_game_file(path):
                members.append((info, path))
        for number, (info, path) in enumerate(members, 1):
            progress("Unpacking game", number / len(members))
            data = archive.read(info)
            files[path] = blob_sha(data)
            target = STAGE_DIR / "files" / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    return files


def apply_staged(commit, files, old_files):
    """Move finished downloads into the game folder."""
    # Until this succeeds the install is marked unfinished, so an interrupted
    # update is simply repeated next time.
    save_version(None, old_files)
    staged = STAGE_DIR / "files"
    for source in sorted(staged.rglob("*")):
        if source.is_file():
            target = GAME_DIR / source.relative_to(staged)
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(source, target)
    for path in set(old_files) - set(files):
        if is_game_file(path):
            (GAME_DIR / path).unlink(missing_ok=True)
    save_version(commit, files)


def update_game(progress=lambda message, fraction: None):
    """Install the newest push. Return True if anything was downloaded."""
    progress("Checking GitHub for updates...", None)
    commit = fetch_latest_commit()
    version = load_version()
    if version.get("commit") == commit and is_complete(version):
        progress("Up to date.", 1)
        return False

    shutil.rmtree(STAGE_DIR, ignore_errors=True)
    (STAGE_DIR / "files").mkdir(parents=True)
    try:
        files = None
        if version.get("files") and is_installed():
            try:
                files = stage_changed_files(commit, version, progress)
            except (OSError, RuntimeError, ValueError, KeyError):
                # Too large, or GitHub's API limit was hit: get the full zip.
                shutil.rmtree(STAGE_DIR / "files", ignore_errors=True)
                (STAGE_DIR / "files").mkdir(parents=True)
        if files is None:
            files = stage_everything(commit, progress)
        if "main.py" not in files:
            raise RuntimeError("The latest push has no main.py")
        progress("Installing update", None)
        apply_staged(commit, files, version.get("files", {}))
    finally:
        shutil.rmtree(STAGE_DIR, ignore_errors=True)
    progress("Update installed.", 1)
    return True


# --------------------------------------------------------------------------
# Running the game
# --------------------------------------------------------------------------


def find_game(prefer_local):
    """Return the folder whose main.py should run."""
    folders = [BASE_DIR, GAME_DIR] if prefer_local else [GAME_DIR]
    for folder in folders:
        if (folder / "main.py").is_file():
            return folder
    raise RuntimeError(
        "main.py was not found. Open Launcher.exe once while online to "
        "download the game."
    )


def run_game(folder):
    """Run main.py from its source file, exactly like `python main.py`."""
    folder = Path(folder)
    os.chdir(folder)
    sys.path.insert(0, str(folder))
    sys.argv = [str(folder / "main.py")]
    sys.dont_write_bytecode = True
    runpy.run_path(sys.argv[0], run_name="__main__")


def show_error(message):
    print(message, file=sys.stderr)
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Diablo Project", message)
        root.destroy()
    except Exception:  # noqa: BLE001 - no display available
        pass


def play(prefer_local=False):
    """Run the game and explain any crash. Return an exit code."""
    try:
        run_game(find_game(prefer_local))
    except Exception as exc:  # noqa: BLE001 - shown to the player
        details = traceback.format_exc()
        try:
            ERROR_LOG.write_text(details, encoding="utf-8")
            where = f"\n\nFull details: {ERROR_LOG}"
        except OSError:
            where = ""
        if isinstance(exc, ModuleNotFoundError) and FROZEN:
            where = (
                "\n\nIf this is a new package, add it to requirements.txt and "
                "build the .exe files again (build_exe.bat)." + where
            )
        show_error(f"The game stopped with an error:\n\n{type(exc).__name__}: {exc}{where}")
        return 1
    return 0


# --------------------------------------------------------------------------
# Window
# --------------------------------------------------------------------------


def run_window(auto_play=False):
    """Show the launcher. Return True if the player chose to play."""
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title("Diablo Project Launcher")
    root.geometry("440x190")
    root.resizable(False, False)

    status = tk.StringVar(value="Checking GitHub for updates...")
    version_text = tk.StringVar()
    ttk.Label(root, text="Diablo Project", font=("Segoe UI", 16, "bold")).pack(pady=(16, 4))
    ttk.Label(root, textvariable=status, wraplength=400, justify="center").pack()
    bar = ttk.Progressbar(root, length=380, maximum=1.0)
    bar.pack(pady=10)
    buttons = ttk.Frame(root)
    buttons.pack()
    play_button = ttk.Button(buttons, text="Play")
    check_button = ttk.Button(buttons, text="Check for Updates")
    play_button.pack(side="left", padx=6)
    check_button.pack(side="left", padx=6)
    ttk.Label(root, textvariable=version_text, foreground="gray").pack(side="bottom", pady=6)

    # The download thread must not touch the window, so it leaves messages here.
    events = queue.Queue()
    state = {"play": False, "busy": False}

    def worker():
        try:
            update_game(lambda message, fraction: events.put(("progress", message, fraction)))
            events.put(("done", None, None))
        except Exception as exc:  # noqa: BLE001 - shown to the player
            events.put(("done", str(exc) or type(exc).__name__, None))

    def start_check():
        state["busy"] = True
        play_button.state(["disabled"])
        check_button.state(["disabled"])
        threading.Thread(target=worker, daemon=True).start()

    def start_playing():
        state["play"] = True
        root.destroy()

    def finish(error):
        state["busy"] = False
        bar.stop()
        bar.configure(mode="determinate", value=0 if error else 1)
        check_button.state(["!disabled"])
        commit = load_version().get("commit")
        version_text.set(f"Version {commit[:7]}" if commit else "")
        if is_installed():
            play_button.state(["!disabled"])
            play_button.focus_set()
        if error:
            suffix = " You can still play the installed version." if is_installed() else ""
            status.set(f"Could not update: {error}.{suffix}")
        else:
            status.set("Up to date. Ready to play.")
            if auto_play:
                start_playing()

    def poll():
        latest = None
        while True:
            try:
                event = events.get_nowait()
            except queue.Empty:
                break
            if event[0] == "done":
                finish(event[1])
                latest = None
                break
            latest = event
        if latest:
            _, message, fraction = latest
            status.set(message)
            if fraction is None:
                if str(bar.cget("mode")) != "indeterminate":
                    bar.configure(mode="indeterminate")
                    bar.start(12)
            else:
                bar.stop()
                bar.configure(mode="determinate", value=fraction)
        if not state["play"]:
            root.after(60, poll)

    play_button.configure(command=start_playing)
    check_button.configure(command=start_check)
    start_check()
    poll()
    root.mainloop()
    return state["play"]


def main():
    # A windowed .exe has no console; give print() somewhere harmless to go.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")

    parser = argparse.ArgumentParser(description="Diablo Project launcher")
    parser.add_argument("--play", action="store_true", help="Start the game after updating")
    parser.add_argument("--check", action="store_true", help="Check for updates and exit")
    parser.add_argument("--no-gui", action="store_true", help="Update without a window")
    parser.add_argument("--run", action="store_true", help="Run the game without updating")
    args = parser.parse_args()

    if args.run or (FROZEN and Path(sys.executable).stem.lower().startswith("diablogame")):
        return play(prefer_local=True)

    if args.check:
        try:
            latest = fetch_latest_commit()
        except OSError as exc:
            print(f"Update check failed: {exc}")
            return 1
        installed = load_version().get("commit")
        print(f"Installed: {installed} | Latest: {latest} | Update: {installed != latest}")
        return 0

    if args.no_gui:
        try:
            update_game(lambda message, fraction: print(message))
        except Exception as exc:  # noqa: BLE001
            print(f"Could not update: {exc}")
            if not (args.play and is_installed()):
                return 1
        return play() if args.play else 0

    return play() if run_window(auto_play=args.play) else 0


if __name__ == "__main__":
    sys.exit(main())
