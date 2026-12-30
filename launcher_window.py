"""The launcher's window: news on wooden panels, and a big button to play.

It is drawn with pygame, from the game's own pictures. launcher.py does the
actual updating; this file only shows it.
"""

from collections import deque
import json
import os
from pathlib import Path
import queue
import re
import sys
import threading
import time
import webbrowser

import pygame

import launcher

SIZE = WIDTH, HEIGHT = 1000, 680
TABS = ("Update Notes", "Launcher Log", "About")
TAB_BAR = 36
BAR_TOP = 566
PAGE = pygame.Rect(20, 186, 678, 364)
SIDE = pygame.Rect(712, 186, 268, 364)
PLAY = pygame.Rect(350, 593, 300, 62)
PROFILE = pygame.Rect(22, 616, 250, 30)
CHECK = pygame.Rect(282, 616, 30, 30)
LINE = 22

GOLD = (214, 176, 84)
PALE = (226, 208, 166)
TEXT = (204, 190, 160)
DIM = (146, 128, 98)
RED = (196, 66, 44)
GREEN = (142, 168, 84)
CODE = (168, 176, 150)
DARK = (14, 9, 7)

# What the window needs before the game itself has been downloaded. The build
# packs these into the .exe under the same names.
FILES = (
    *(f"assets/launcher/{name}.png" for name in ("backdrop", "wood", "weave", "zigzag", "sun", "anito")),
    "assets/HUD/precolonial/window.png",
    "assets/HUD/precolonial/panel.png",
    "font/caesar-dressing.ttf",
    "font/kurale.ttf",
    "font/noto-sans-tagalog.ttf",
)

LATEST, LOCAL = "latest", "local"
PROFILES = {LATEST: "Latest from GitHub", LOCAL: "This folder (my changes)"}
SITE = f"https://github.com/{launcher.REPO}"
ABOUT = """
### Nexodus

An isometric adventure on an island of the old Philippines, before the galleons
came. Farm, craft, trade in the bayan, and explore.

### The two versions

- **Latest from GitHub** is the game everyone gets. It is kept in the `game`
  folder, and only the files that changed are downloaded.
- **This folder (my changes)** runs the `main.py` beside the launcher, with work
  that is not on GitHub yet. It is only offered where there is one.

### Keys

- **Mouse wheel or arrow keys:** scroll the page.
- **Tab:** the next page. **Enter:** play. **F5:** look for updates again.
"""


# --------------------------------------------------------------------------
# Update notes
# --------------------------------------------------------------------------


def version_key(name):
    """A version such as 0.1.9 as numbers, so that 0.1.10 comes after it."""
    return tuple(int(part) for part in re.findall(r"\d+", name or ""))


def for_players(text):
    """Leave out the names of code files that only a programmer needs."""
    text = re.sub(r"\s*\((?:`[^`]*`(?:,\s*|\s+and\s+)?)+\)", "", text)
    return re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text).strip()


def parse_blocks(lines):
    """Join wrapped lines into ("title" | "item" | "text", depth, words)."""
    blocks = []
    for line in lines:
        bare = line.strip()
        if not bare or set(bare) == {"-"}:
            blocks.append(None)
            continue
        depth = (len(line) - len(line.lstrip())) // 2
        if bare.startswith("#"):
            blocks.append(["title", 0, bare.lstrip("# ")])
        elif bare[:2] in ("- ", "* "):
            blocks.append(["item", min(depth, 2), bare[2:]])
        elif blocks and blocks[-1] and blocks[-1][0] != "title":
            blocks[-1][2] += " " + bare
        else:
            blocks.append(["text", 0, bare])
    return [(kind, depth, for_players(words)) for kind, depth, words in filter(None, blocks)]


def parse_changelog(text):
    """Return [(version, date, blocks)], in the order of the file."""
    updates = []
    lines = None
    for line in text.splitlines():
        if line.startswith("## "):
            found = re.match(r"##\s*\[?v?(\d[\w.]*)\]?\s*[-–—]?\s*(.*)", line)
            lines = [] if found else None
            if found:
                updates.append((found[1], found[2].strip(), lines))
        elif lines is not None:
            lines.append(line)
    return [(version, date, parse_blocks(lines)) for version, date, lines in updates]


def read_notes(folder):
    try:
        return (folder / "CHANGELOG.md").read_text(encoding="utf-8")
    except OSError:
        return ""


def newest_version(notes):
    updates = parse_changelog(notes or "")
    return max((version for version, _, _ in updates), key=version_key, default="")


# --------------------------------------------------------------------------
# What the player chose last time
# --------------------------------------------------------------------------


def settings_path():
    return launcher.BASE_DIR / "launcher_settings.json"


def has_local_game():
    return (launcher.BASE_DIR / "main.py").is_file()


def load_profile():
    try:
        chosen = json.loads(settings_path().read_text(encoding="utf-8")).get("profile")
    except (OSError, ValueError, AttributeError):
        chosen = None
    if not has_local_game():
        return LATEST
    return chosen if chosen in PROFILES else LOCAL


def save_profile(profile):
    try:
        settings_path().write_text(json.dumps({"profile": profile}), encoding="utf-8")
    except OSError:
        pass


# --------------------------------------------------------------------------
# Drawing
# --------------------------------------------------------------------------


def find_file(name):
    """A picture or font: inside the .exe, beside it, or in the game folder."""
    folders = [getattr(sys, "_MEIPASS", None), Path(__file__).resolve().parent,
               launcher.BASE_DIR, launcher.GAME_DIR]
    for folder in filter(None, folders):
        if (Path(folder) / name).is_file():
            return str(Path(folder) / name)
    raise FileNotFoundError(f"The launcher is missing {name}")


class Art:
    def __init__(self):
        load = pygame.image.load
        for name in ("wood", "backdrop"):
            setattr(self, name, load(find_file(f"assets/launcher/{name}.png")).convert())
        for name in ("weave", "zigzag", "sun", "anito"):
            setattr(self, name, load(find_file(f"assets/launcher/{name}.png")).convert_alpha())
        self.window = load(find_file("assets/HUD/precolonial/window.png")).convert_alpha()
        panel = load(find_file("assets/HUD/precolonial/panel.png")).convert_alpha()
        self.button = panel.subsurface((561, 26, 72, 21)).copy()
        self.button.fill((24, 15, 10), (5, 5, 62, 12))  # it has a word on it
        self.shade = pygame.Surface((WIDTH, TAB_BAR), pygame.SRCALPHA)
        self.shade.fill((0, 0, 0, 170))
        self.fonts, self.words, self.frames, self.suns = {}, {}, {}, {}

    def font(self, face, size):
        if (face, size) not in self.fonts:
            self.fonts[face, size] = pygame.font.Font(find_file(f"font/{face}.ttf"), size)
        return self.fonts[face, size]

    def text(self, words, color, size=17, face="kurale"):
        key = words, color, size, face
        if key not in self.words:
            if len(self.words) > 1500:
                self.words.clear()
            self.words[key] = self.font(face, size).render(words, True, color)
        return self.words[key]

    def nine(self, image, size, edge, scale=1):
        """An image stretched to a size while its frame keeps its shape."""
        key = id(image), size, edge, scale
        if key in self.frames:
            return self.frames[key]
        if scale > 1:
            image = pygame.transform.scale_by(image, scale)
        e = edge * scale
        w, h = image.get_size()
        out = pygame.Surface(size, pygame.SRCALPHA)
        xs = ((0, e, 0, e), (e, w - 2 * e, e, size[0] - 2 * e), (w - e, e, size[0] - e, e))
        ys = ((0, e, 0, e), (e, h - 2 * e, e, size[1] - 2 * e), (h - e, e, size[1] - e, e))
        for sx, sw, dx, dw in xs:
            for sy, sh, dy, dh in ys:
                # Repeat the pattern instead of stretching it.
                part = image.subsurface((sx, sy, sw, sh))
                out.set_clip((dx, dy, dw, dh))
                for x in range(dx, dx + dw, sw):
                    for y in range(dy, dy + dh, sh):
                        out.blit(part, (x, y))
        out.set_clip(None)
        self.frames[key] = out
        return out

    def sun_turned(self, angle, size):
        key = round(angle / 3) % 120, size
        if key not in self.suns:
            self.suns[key] = pygame.transform.rotozoom(self.sun, key[0] * 3, size / self.sun.get_width())
        return self.suns[key]


def styled_words(words):
    """Split **bold** and `code` into single words, each with its color."""
    result = []
    for part in re.split(r"(\*\*.+?\*\*|`[^`]+`)", words):
        if part.startswith("**"):
            color, part = GOLD, part.strip("*")
        elif part.startswith("`"):
            color, part = CODE, part.strip("`")
        else:
            color = TEXT
        # A word knows whether a space comes before it.
        for space, word in re.findall(r"(\s*)(\S+)", part):
            result.append([bool(space), word, color])
        if part[-1:].isspace() and result:
            result.append([True, "", color])
    return result


class Page:
    """Text laid out in lines, of which only those in view are drawn."""

    def __init__(self, art, width):
        self.art, self.width = art, width
        self.lines = []  # (y, x, words, color, size, face)
        self.rules = []
        self.tags = []
        self.marks = {}
        self.height = 0

    def put(self, x, words, color, size=17, face="kurale"):
        self.lines.append((self.height, x, words, color, size, face))

    def paragraph(self, words, left=0):
        font = self.art.font("kurale", 17)
        space = font.size(" ")[0]
        x, gap = left, False
        for spaced, word, color in styled_words(words):
            gap = gap or spaced
            if not word:
                continue
            width = font.size(word)[0]
            step = space if gap and x > left else 0
            if x + step + width > self.width and x > left:
                x, step = left, 0
                self.height += LINE
            self.put(x + step, word, color)
            x += step + width
            gap = False
        self.height += LINE

    def blocks(self, blocks):
        for kind, depth, words in blocks:
            if kind == "title":
                self.height += 6
                color = {"Added": GREEN, "Fixed": (122, 158, 164)}.get(words, GOLD)
                self.put(0, words, color, 19, "caesar-dressing")
                self.height += 25
            elif kind == "item":
                left = 18 + depth * 18
                self.tags.append((self.height + 11, left - 12, GOLD if depth == 0 else DIM))
                self.paragraph(words, left)
                self.height += 3
            else:
                self.paragraph(words)
                self.height += 4

    def update(self, version, date, blocks, is_new):
        self.marks[version] = self.height
        # The carved letters have an 8 that is hard to read, so numbers are written.
        self.put(0, "Update", PALE, 27, "caesar-dressing")
        x = self.art.font("caesar-dressing", 27).size("Update ")[0]
        self.lines.append((self.height - 1, x, version, PALE, 25, "kurale"))
        x += self.art.font("kurale", 25).size(version)[0] + 14
        if is_new:
            self.lines.append((self.height + 5, x, "NEW", RED, 20, "caesar-dressing"))
        date_width = self.art.font("kurale", 15).size(date)[0]
        self.lines.append((self.height + 9, self.width - date_width, date, DIM, 15, "kurale"))
        self.height += 36
        self.rules.append(self.height - 2)
        self.height += 14
        self.blocks(blocks)
        self.height += 26

    def draw(self, screen, area, scroll):
        screen.set_clip(area)
        top = area.top - scroll
        weave = self.art.zigzag
        for y in self.rules:
            if area.top - 20 < top + y < area.bottom:
                for x in range(area.left, area.left + self.width, weave.get_width()):
                    screen.blit(weave, (x, top + y), (0, 0, area.left + self.width - x, 14))
        for y, x, color in self.tags:
            if area.top - 10 < top + y < area.bottom + 10:
                cx, cy = area.left + x, top + y
                pygame.draw.polygon(screen, color, ((cx - 4, cy), (cx, cy - 4), (cx + 4, cy), (cx, cy + 4)))
        for y, x, words, color, size, face in self.lines:
            if area.top - 40 < top + y < area.bottom:
                screen.blit(self.art.text(words, color, size, face), (area.left + x, top + y))
        screen.set_clip(None)


# --------------------------------------------------------------------------
# The window
# --------------------------------------------------------------------------


class Window:
    def __init__(self, auto_play=False):
        self.auto_play = auto_play
        self.profile = LATEST if auto_play else load_profile()
        self.tab = TABS[0]
        self.scroll = {tab: 0.0 for tab in TABS}
        self.goal = {tab: 0.0 for tab in TABS}
        self.log_lines = deque(maxlen=400)
        self.events = queue.Queue()  # the download thread leaves messages here
        self.busy = None  # "check" or "update"
        self.found = None  # what the last look at GitHub found
        self.error = None
        self.status = ""
        self.fraction = None
        self.menu_open = False
        self.dragging = False
        self.choice = None
        self.done = False
        self.mouse = (-1, -1)
        self.clock = 0.0

        pygame.display.init()
        pygame.font.init()
        pygame.display.set_caption("Nexodus Launcher")
        icon = pygame.image.load(find_file("assets/launcher/sun.png"))
        pygame.display.set_icon(pygame.transform.smoothscale(icon, (64, 64)))
        self.screen = pygame.display.set_mode(SIZE)
        self.art = Art()
        self.pages = {}
        self.show_notes()
        self.log("Launcher opened.")
        try:
            if launcher.ERROR_LOG.is_file():
                last = launcher.ERROR_LOG.read_text(encoding="utf-8").strip().splitlines()[-1]
                self.log(f"The game's last crash: {last}")
        except (OSError, IndexError):
            pass
        self.start("check")

    # ---- what is known ----------------------------------------------------
    @property
    def update_ready(self):
        """Whether GitHub has something that is not installed."""
        return bool(self.found and not self.found["current"])

    def installed_version(self):
        if self.profile == LOCAL:
            return newest_version(read_notes(launcher.BASE_DIR))
        return newest_version(read_notes(launcher.GAME_DIR)) if launcher.is_installed() else ""

    def notes(self):
        if self.profile == LOCAL:
            return read_notes(launcher.BASE_DIR)
        online = self.found and self.found["notes"]
        return online or read_notes(launcher.GAME_DIR) or read_notes(launcher.BASE_DIR)

    def show_notes(self):
        self.installed = self.installed_version()
        width = PAGE.width - 84
        page = Page(self.art, width)
        self.updates = parse_changelog(self.notes())
        fresh = self.profile == LATEST and launcher.is_installed()
        for version, date, blocks in self.updates:
            is_new = fresh and version_key(version) > version_key(self.installed)
            page.update(version, date, blocks, is_new)
        if not self.updates:
            page.blocks([("text", 0, "The update notes appear here once the launcher has reached GitHub.")])
        self.pages["Update Notes"] = page
        about = Page(self.art, width)
        about.blocks(parse_blocks(ABOUT.splitlines()))
        self.pages["About"] = about
        self.scroll["Update Notes"] = self.goal["Update Notes"] = 0.0

    def log(self, words):
        self.log_lines.append(f"[{time.strftime('%H:%M:%S')}]  {words}")
        page = Page(self.art, PAGE.width - 84)
        for line in self.log_lines:
            page.paragraph(line)
        self.pages["Launcher Log"] = page
        self.goal["Launcher Log"] = max(0, page.height - self.page_area().height)

    # ---- updating ---------------------------------------------------------
    def start(self, job):
        if self.busy:
            return
        self.busy, self.error, self.fraction = job, None, None
        self.status = "Looking for updates..." if job == "check" else "Starting the download..."
        self.log(self.status)
        threading.Thread(target=self.work, args=(job,), daemon=True).start()

    def work(self, job):
        try:
            if job == "check":
                self.events.put(("found", launcher.check_for_update()))
            else:
                launcher.update_game(lambda message, part: self.events.put(("progress", message, part)))
                self.events.put(("updated",))
        except Exception as exc:  # noqa: BLE001 - shown to the player
            self.events.put(("failed", str(exc) or type(exc).__name__))

    def take_events(self):
        while True:
            try:
                kind, *rest = self.events.get_nowait()
            except queue.Empty:
                return
            if kind == "progress":
                message, self.fraction = rest
                if message != self.status and not message.startswith("Downloading game"):
                    self.log(message)
                self.status = message
                continue
            job, self.busy = self.busy, None
            if kind == "failed":
                self.error = rest[0]
                self.log(f"Could not {'reach GitHub' if job == 'check' else 'update'}: {rest[0]}")
            elif kind == "found":
                self.found = rest[0]
                self.log("An update is ready." if self.update_ready else "The game is up to date.")
                self.show_notes()
            else:
                self.found = {**(self.found or {"notes": ""}), "current": True}
                self.log("Update installed.")
                self.show_notes()
                self.play()
            if self.auto_play and not self.busy:
                self.auto_play = False
                self.press_play()

    # ---- playing ----------------------------------------------------------
    def play_label(self):
        if self.busy == "update":
            return "UPDATING"
        if self.profile == LOCAL:
            return "PLAY"
        if self.busy and not launcher.is_installed():
            return "PLEASE WAIT"
        if not launcher.is_installed():
            return "INSTALL"
        return "UPDATE & PLAY" if self.update_ready else "PLAY"

    def can_play(self):
        if self.busy == "update":
            return False
        return self.profile == LOCAL or launcher.is_installed() or not self.busy

    def press_play(self):
        if not self.can_play():
            return
        if self.profile == LATEST and (self.update_ready or not launcher.is_installed()):
            self.start("update")
        else:
            self.play()

    def play(self):
        self.log("Starting the game...")
        self.choice, self.done = self.profile, True

    def message(self):
        """The line on the right, and its color."""
        if self.busy == "check":
            return "Looking for updates...", TEXT
        if self.busy:
            return "Downloading the update", TEXT
        if self.profile == LOCAL:
            return f"Ready to play {self.installed or 'your changes'}", GREEN
        if self.error:
            return ("Offline - you can still play" if launcher.is_installed() else "Could not reach GitHub"), RED
        if not launcher.is_installed():
            return "Ready to install", GOLD
        if self.update_ready:
            newest = newest_version(self.found["notes"])
            if version_key(newest) > version_key(self.installed):
                return f"Update {newest} is ready", GOLD
            return "A small update is ready", GOLD
        return f"Ready to play {self.installed}", GREEN

    # ---- places on the window ---------------------------------------------
    @staticmethod
    def page_area():
        return PAGE.inflate(-72, -56).move(-8, 0)

    @staticmethod
    def tab_rect(index):
        return pygame.Rect(18 + index * 156, 6, 150, 31)

    def side_rows(self):
        """The buttons of the right panel as (rect, words, action)."""
        rows = []
        y = SIDE.top + 112
        for version, date, _ in self.updates[:5]:
            rows.append((pygame.Rect(SIDE.left + 26, y, SIDE.width - 52, 21), version, ("jump", version, date)))
            y += 22
        y = SIDE.bottom - 103
        for words, target in (
            ("The game on GitHub", SITE),
            ("Report a problem", f"{SITE}/issues"),
            ("Open the game folder", None),
        ):
            rows.append((pygame.Rect(SIDE.left + 26, y, SIDE.width - 52, 23), words, ("open", target)))
            y += 24
        return rows

    def menu_rects(self):
        return {
            profile: pygame.Rect(PROFILE.left, PROFILE.top - 32 * (len(PROFILES) - i), PROFILE.width, 32)
            for i, profile in enumerate(PROFILES)
        }

    def skip_rect(self):
        """The small words under the button to play without updating."""
        if self.busy or self.profile == LOCAL or not (self.update_ready and launcher.is_installed()):
            return None
        return pygame.Rect(PLAY.left + 50, PLAY.bottom + 2, PLAY.width - 100, 20)

    def scroll_limit(self):
        return max(0, self.pages[self.tab].height - self.page_area().height)

    def handle_rect(self):
        area = self.page_area()
        limit = self.scroll_limit()
        if not limit:
            return None
        height = max(34, round(area.height * area.height / (area.height + limit)))
        y = area.top + (area.height - height) * self.scroll[self.tab] / limit
        return pygame.Rect(area.right + 14, round(y), 9, height)

    # ---- input ------------------------------------------------------------
    def scroll_by(self, amount):
        self.goal[self.tab] = min(self.scroll_limit(), max(0, self.goal[self.tab] + amount))

    def drag_to(self, y):
        area, handle = self.page_area(), self.handle_rect()
        if handle:
            share = (y - area.top - handle.height / 2) / max(1, area.height - handle.height)
            self.goal[self.tab] = min(1, max(0, share)) * self.scroll_limit()
            self.scroll[self.tab] = self.goal[self.tab]

    def click(self, at):
        if self.menu_open:
            self.menu_open = False
            for profile, rect in self.menu_rects().items():
                if rect.collidepoint(at):
                    self.profile = profile
                    save_profile(profile)
                    self.log(f"Version chosen: {PROFILES[profile]}")
                    self.show_notes()
            return
        for i, tab in enumerate(TABS):
            if self.tab_rect(i).collidepoint(at):
                self.tab = tab
                return
        skip = self.skip_rect()
        if PLAY.collidepoint(at):
            self.press_play()
        elif skip and skip.collidepoint(at):
            self.play()
        elif CHECK.collidepoint(at):
            self.start("check")
        elif PROFILE.collidepoint(at) and has_local_game() and self.busy != "update":
            self.menu_open = True
        elif self.handle_rect() and pygame.Rect(
            self.page_area().right + 10, self.page_area().top, 26, self.page_area().height
        ).collidepoint(at):
            self.dragging = True
            self.drag_to(at[1])
        for rect, _, action in self.side_rows():
            if rect.collidepoint(at):
                if action[0] == "jump":
                    self.tab = TABS[0]
                    mark = self.pages[TABS[0]].marks[action[1]]
                    self.goal[self.tab] = min(self.scroll_limit(), mark)
                else:
                    self.open(action[1])

    def open(self, target):
        try:
            if target:
                webbrowser.open(target)
            else:
                folder = launcher.BASE_DIR if self.profile == LOCAL else launcher.GAME_DIR
                folder = folder if folder.is_dir() else launcher.BASE_DIR
                if hasattr(os, "startfile"):
                    os.startfile(folder)
                else:
                    webbrowser.open(folder.as_uri())
        except OSError as exc:
            self.log(f"Could not open it: {exc}")

    def handle(self, event):
        if event.type == pygame.QUIT:
            self.done = True
        elif event.type == pygame.MOUSEMOTION:
            self.mouse = event.pos
            if self.dragging:
                self.drag_to(event.pos[1])
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.mouse = event.pos
            self.click(event.pos)
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.dragging = False
        elif event.type == pygame.MOUSEWHEEL:
            self.scroll_by(-event.y * 66)
        elif event.type == pygame.KEYDOWN:
            page = self.page_area().height - LINE
            steps = {pygame.K_DOWN: 44, pygame.K_UP: -44, pygame.K_PAGEDOWN: page,
                     pygame.K_PAGEUP: -page, pygame.K_HOME: -1e9, pygame.K_END: 1e9}
            if event.key in steps:
                self.scroll_by(steps[event.key])
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.press_play()
            elif event.key == pygame.K_TAB:
                self.tab = TABS[(TABS.index(self.tab) + 1) % len(TABS)]
            elif event.key == pygame.K_F5:
                self.start("check")
            elif event.key == pygame.K_ESCAPE:
                self.menu_open = False

    # ---- drawing ----------------------------------------------------------
    def tile(self, image, area):
        self.screen.set_clip(area)
        for x in range(area.left, area.right, image.get_width()):
            for y in range(area.top, area.bottom, image.get_height()):
                self.screen.blit(image, (x, y))
        self.screen.set_clip(None)

    def write(self, words, color, size=17, face="kurale", shadow=True, **place):
        picture = self.art.text(words, color, size, face)
        rect = picture.get_rect(**place)
        if shadow:
            self.screen.blit(self.art.text(words, DARK, size, face), rect.move(1, 2))
        self.screen.blit(picture, rect)
        return rect

    def frame(self, rect):
        self.screen.blit(self.art.nine(self.art.window, rect.size, 24), rect)

    def draw_button(self, rect, words, size, enabled=True, bright=False):
        hover = enabled and rect.collidepoint(self.mouse) and not self.menu_open
        scale = 2 if rect.height > 40 else 1
        self.screen.blit(self.art.nine(self.art.button, rect.size, 5, scale), rect)
        inner = rect.inflate(-10 * scale, -10 * scale)
        if bright and enabled:
            low, high = ((142, 44, 26), (84, 22, 14)) if hover else ((112, 32, 20), (62, 16, 11))
            for y in range(inner.height):
                t = y / inner.height
                color = [round(a + (b - a) * t) for a, b in zip(low, high)]
                pygame.draw.line(self.screen, color, (inner.left, inner.top + y), (inner.right - 1, inner.top + y))
            pygame.draw.line(self.screen, (186, 92, 58), inner.topleft, (inner.right - 1, inner.top))
        else:
            pygame.draw.rect(self.screen, (56, 37, 23) if hover else (24, 15, 10), inner)
        color = DIM if not enabled else (250, 224, 150) if hover else GOLD
        self.write(words, color, size, "caesar-dressing", center=(rect.centerx, rect.centery + 1))

    def draw_header(self):
        self.tile(self.art.wood, pygame.Rect(0, 0, WIDTH, TAB_BAR))
        self.screen.blit(self.art.shade, (0, 0))
        self.screen.blit(self.art.backdrop, (0, TAB_BAR))
        for i, tab in enumerate(TABS):
            rect = self.tab_rect(i)
            chosen, hover = tab == self.tab, rect.collidepoint(self.mouse)
            self.tile(self.art.wood, rect)
            shade = pygame.Surface(rect.size, pygame.SRCALPHA)
            shade.fill((0, 0, 0, 0 if chosen else 70 if hover else 120))
            self.screen.blit(shade, rect)
            pygame.draw.lines(self.screen, GOLD if chosen else (92, 70, 40), False,
                              (rect.bottomleft, rect.topleft, rect.topright, rect.bottomright), 2)
            self.write(tab, PALE if chosen else DIM, 18, "caesar-dressing", center=(rect.centerx, rect.centery + 1))
        # The name of the game, between two carved ancestors
        title = 100
        middle = 372
        for depth, color in ((5, (10, 5, 4)), (3, (74, 24, 14)), (1, (126, 62, 26))):
            self.write("Nexodus", color, title, "caesar-dressing", False, center=(middle, 99 + depth))
        rect = self.write("Nexodus", (232, 188, 88), title, "caesar-dressing", False, center=(middle, 99))
        for flip, x in ((False, rect.left - 46), (True, rect.right + 46)):
            image = pygame.transform.flip(self.art.anito, flip, False)
            self.screen.blit(image, image.get_rect(midbottom=(x, 176)))
        # "Bayani ng Isla", hero of the island, in the old script of the islands
        self.write("ᜊᜌᜈᜒ ᜈᜅ᜔ ᜁᜐ᜔ᜎ", PALE, 23, "noto-sans-tagalog", center=(middle, 158))

    def draw_side(self):
        self.frame(SIDE)
        left, right = SIDE.left + 30, SIDE.right - 30
        y = SIDE.top + 26
        newest = newest_version(self.found["notes"]) if self.found else ""
        for name, value, color in (
            ("Installed", self.installed or "nothing yet", PALE),
            ("Newest", newest or ("offline" if self.error else "..."),
             GOLD if version_key(newest) > version_key(self.installed) else PALE),
        ):
            self.write(name, DIM, 17, topleft=(left, y))
            self.write(value, color, 18, topright=(right, y - 1))
            y += 23
        self.write("Updates", GOLD, 20, "caesar-dressing", topleft=(left, SIDE.top + 83))
        self.write("Links", GOLD, 20, "caesar-dressing", topleft=(left, SIDE.bottom - 131))
        for rect, words, action in self.side_rows():
            hover = rect.collidepoint(self.mouse) and not self.menu_open
            if hover:
                pygame.draw.rect(self.screen, (52, 34, 20), rect)
            color = (250, 224, 150) if hover else TEXT
            self.write(words, color, 16, midleft=(rect.left + 4, rect.centery))
            if action[0] == "jump":
                short = re.sub(r"(\w{3})\w* (\d+),.*", r"\1 \2", action[2])
                self.write(short, DIM, 14, midright=(rect.right - 4, rect.centery))

    def draw_bar(self):
        bar = pygame.Rect(0, BAR_TOP, WIDTH, HEIGHT - BAR_TOP)
        self.tile(self.art.wood, bar)
        self.tile(self.art.weave, pygame.Rect(0, BAR_TOP, WIDTH, self.art.weave.get_height()))
        if self.busy == "update":
            track = pygame.Rect(20, BAR_TOP - 13, WIDTH - 40, 10)
            pygame.draw.rect(self.screen, DARK, track)
            pygame.draw.rect(self.screen, (120, 92, 44), track, 1)
            inside = track.inflate(-4, -4)
            if self.fraction is None:  # nobody knows how long: a light runs along
                x = inside.left + (self.clock * 420) % (inside.width + 160) - 160
                glow = pygame.Rect(x, inside.top, 160, inside.height).clip(inside)
            else:
                glow = pygame.Rect(inside.left, inside.top, round(inside.width * self.fraction), inside.height)
            pygame.draw.rect(self.screen, (206, 118, 34), glow)
            if glow.width:
                pygame.draw.line(self.screen, (250, 204, 104), glow.topleft, (glow.right - 1, glow.top))
        self.write("Version to play", TEXT, 16, topleft=(PROFILE.left + 2, PROFILE.top - 22))
        self.draw_button(PROFILE, "", 18, has_local_game())
        self.write(PROFILES[self.profile], PALE, 17, midleft=(PROFILE.left + 14, PROFILE.centery))
        if has_local_game():
            x, y = PROFILE.right - 20, PROFILE.centery
            pygame.draw.polygon(self.screen, GOLD, ((x - 5, y + 3), (x + 5, y + 3), (x, y - 4)))
        self.draw_button(CHECK, "", 18, not self.busy)
        angle = -self.clock * 140 if self.busy else 0
        sun = self.art.sun_turned(angle, 22)
        self.screen.blit(sun, sun.get_rect(center=CHECK.center))
        self.draw_button(PLAY, self.play_label(), 40 if len(self.play_label()) < 9 else 31, self.can_play(), True)
        skip = self.skip_rect()
        if skip:
            hover = skip.collidepoint(self.mouse)
            self.write("play without updating", PALE if hover else DIM, 15, center=skip.center)
        self.write("Mabuhay, bayani!", PALE, 21, "caesar-dressing", topright=(WIDTH - 24, BAR_TOP + 34))
        words, color = self.message()
        self.write(words, color, 17, topright=(WIDTH - 24, BAR_TOP + 62))
        detail = self.status if self.busy == "update" else ""
        if detail:
            while len(detail) > 12 and self.art.font("kurale", 14).size(detail)[0] > 300:
                detail = detail[:-5] + "..."
            self.write(detail, DIM, 14, topright=(WIDTH - 24, BAR_TOP + 86))

    def draw_menu(self):
        rects = self.menu_rects()
        whole = list(rects.values())[0].unionall(list(rects.values()))
        pygame.draw.rect(self.screen, DARK, whole.inflate(4, 4))
        for profile, rect in rects.items():
            hover = rect.collidepoint(self.mouse)
            pygame.draw.rect(self.screen, (66, 42, 25) if hover else (34, 22, 14), rect)
            chosen = profile == self.profile
            self.write(PROFILES[profile], GOLD if chosen else TEXT, 17, midleft=(rect.left + 14, rect.centery))
        pygame.draw.rect(self.screen, (142, 108, 52), whole.inflate(4, 4), 2)

    def draw(self):
        self.draw_header()
        self.frame(PAGE)
        self.pages[self.tab].draw(self.screen, self.page_area(), round(self.scroll[self.tab]))
        handle = self.handle_rect()
        if handle:
            area = self.page_area()
            pygame.draw.rect(self.screen, (32, 21, 14), (handle.left, area.top, handle.width, area.height))
            lit = self.dragging or handle.collidepoint(self.mouse)
            pygame.draw.rect(self.screen, GOLD if lit else (138, 104, 52), handle)
        self.draw_side()
        self.draw_bar()
        if self.menu_open:
            self.draw_menu()

    def step(self, seconds):
        """One moment of the window."""
        self.clock += seconds
        for event in pygame.event.get():
            self.handle(event)
        self.take_events()
        for tab in TABS:
            self.scroll[tab] += (self.goal[tab] - self.scroll[tab]) * min(1, seconds * 16)
        self.draw()
        pygame.display.flip()


def run(auto_play=False):
    """Show the launcher. Return the version to play, or None if it was closed."""
    window = Window(auto_play)
    clock = pygame.time.Clock()
    try:
        while not window.done:
            window.step(clock.tick(60) / 1000)
    finally:
        pygame.quit()
    return window.choice
