"""Build Launcher.exe and Nexodus.exe.

Usage (on Windows):
    python tools/build_release.py              # build into the project folder
    python tools/build_release.py --publish    # also upload to the GitHub
                                               # release (needs GITHUB_TOKEN)

You do NOT need this after changing the game. The .exe files contain Python and
pygame only and run the real main.py. Build again only after changing
launcher.py, launcher_window.py or adding a package to requirements.txt.
"""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
RELEASE_DIR = DIST / "release"
REPO = "Cryuis/diablo_project"
RELEASE_TAG = "latest"
# What the game's program was called before the game had its name.
OLD_EXE_NAME = "DiabloGame.exe"
EXE_NAMES = ("Launcher.exe", "Nexodus.exe")

# The game code is not inside the .exe, so PyInstaller cannot see what it
# imports. Include the whole standard library, except parts no game would use.
SKIPPED_MODULES = {
    "antigravity", "ensurepip", "idlelib", "lib2to3", "msilib", "pydoc_data",
    "test", "this", "turtledemo", "venv",
}


def standard_library():
    names = []
    for name in sorted(sys.stdlib_module_names):
        if name.startswith("_") or name in SKIPPED_MODULES:
            continue
        try:
            __import__(name)
        except Exception:  # noqa: BLE001 - e.g. Linux-only modules
            continue
        names.append(name)
    return names


def launcher_files():
    sys.path.insert(0, str(ROOT))
    import launcher_window

    return launcher_window.FILES


def build():
    options = ["--icon", str(ROOT / "assets/launcher/icon.ico")]
    # The launcher's window has to look right before the game is downloaded.
    for name in launcher_files():
        options += ["--add-data", f"{ROOT / name}{os.pathsep}{Path(name).parent.as_posix()}"]
    for name in standard_library():
        if hasattr(sys.modules[name], "__path__"):
            options += ["--collect-submodules", name]
        else:
            options += ["--hidden-import", name]
    command = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile", "--windowed", "--noupx",
        "--name", "Launcher",
        "--distpath", str(RELEASE_DIR),
        "--workpath", str(DIST / "work"),
        "--specpath", str(DIST / "specs"),
        "--collect-all", "pygame",
        "--exclude-module", "pygame.tests",
        "--exclude-module", "pygame.examples",
        "--exclude-module", "pygame.docs",
        *options,
        str(ROOT / "launcher.py"),
    ]
    subprocess.run(command, cwd=ROOT, check=True)
    # Same program; it decides what to do from its own file name.
    shutil.copy2(RELEASE_DIR / "Launcher.exe", RELEASE_DIR / "Nexodus.exe")
    for name in EXE_NAMES:
        shutil.copy2(RELEASE_DIR / name, ROOT / name)
        print(f"Built {ROOT / name} ({(ROOT / name).stat().st_size:,} bytes)")
    remove_old_program()


def remove_old_program():
    """Nexodus.exe takes the place of the program with the old name."""
    for folder in (RELEASE_DIR, ROOT):
        try:
            (folder / OLD_EXE_NAME).unlink(missing_ok=True)
        except OSError as exc:
            print(f"Could not remove {folder / OLD_EXE_NAME}: {exc}")


def api_request(method, url, token, data=None, content_type="application/json"):
    request = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "Content-Type": content_type,
            "User-Agent": "nexodus-build/2.0",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        body = response.read()
    return json.loads(body) if body else {}


def publish(token):
    api = f"https://api.github.com/repos/{REPO}/releases"
    try:
        release = api_request("GET", f"{api}/tags/{RELEASE_TAG}", token)
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise
        details = {
            "tag_name": RELEASE_TAG,
            "target_commitish": "main",
            "name": "Nexodus Launcher",
            "body": "Download Launcher.exe and open it. It keeps the game up to date.",
        }
        release = api_request("POST", api, token, json.dumps(details).encode())
    existing = {asset["name"]: asset["id"] for asset in release.get("assets", [])}
    for name in EXE_NAMES:
        if name in existing:
            api_request("DELETE", f"{api}/assets/{existing[name]}", token)
        api_request(
            "POST",
            f"https://uploads.github.com/repos/{REPO}/releases/{release['id']}"
            f"/assets?name={urllib.parse.quote(name)}",
            token,
            (RELEASE_DIR / name).read_bytes(),
            "application/octet-stream",
        )
        print(f"Published {name}")


def main():
    parser = argparse.ArgumentParser(description="Build Launcher.exe and Nexodus.exe")
    parser.add_argument("--publish", action="store_true", help="Upload to the GitHub release")
    args = parser.parse_args()
    token = os.environ.get("GITHUB_TOKEN")
    if args.publish and not token:
        parser.error("GITHUB_TOKEN is required for --publish")
    build()
    if args.publish:
        publish(token)
    return 0


if __name__ == "__main__":
    sys.exit(main())
