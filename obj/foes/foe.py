"""One creature that hunts: how it looks, walks, bites, staggers and dies.

tools/gothic/fighters.py draws them: for each of 8 facings there are pictures of
standing, walking, attacking and dying, and the JSON beside them says where the eyes are.
"""

import json
import math
from pathlib import Path
import random

import pygame

from obj.foes.kinds import KINDS

ART = Path(__file__).resolve().parents[2] / "assets/char/foes"
HALF_WIDTH, HALF_HEIGHT = 25, 12
BLOW_AT = 0.52  # the part of an attack after which it lands
REACH = 1.62  # tiles
DEATH_SECONDS = 0.75
LIE_SECONDS = 7.0
FADE_SECONDS = 1.5
AROUND = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))

_art = {}


class Art:
    def __init__(self, key):
        about = json.loads((ART / f"{key}.json").read_text(encoding="utf-8"))
        sheet = pygame.image.load(str(ART / f"{key}.png"))
        if pygame.display.get_surface() is not None:
            sheet = sheet.convert_alpha()
        wide, high = about["cell"]
        self.foot = about["foot"]
        self.eyes = about["eyes"]
        self.frames, first = {}, 0
        for move, count in about["moves"].items():
            self.frames[move] = [
                [sheet.subsurface(((first + i) * wide, row * high, wide, high)) for i in range(count)]
                for row in range(8)
            ]
            first += count
        self._lit = {}

    def lit(self, picture, amount):
        """The same picture brighter, for a moment after a blow or under the mouse."""
        key = id(picture), amount
        if key not in self._lit:
            if len(self._lit) > 160:
                self._lit.clear()
            image = picture.copy()
            image.fill((*amount, 0), special_flags=pygame.BLEND_RGBA_ADD)
            self._lit[key] = image
        return self._lit[key]


def art_of(key):
    if key not in _art:
        _art[key] = Art(key)
    return _art[key]


def facing(dx, dy, now=0):
    """The row of a sheet for somebody who looks along (dx, dy) on the map."""
    right, down = (dx - dy) * HALF_WIDTH, (dx + dy) * HALF_HEIGHT
    if abs(right) < 1e-6 and abs(down) < 1e-6:
        return now
    return round(math.atan2(-right, down) / (math.pi / 4)) % 8


def distance(a, b):
    return math.hypot(a.x - b.x, a.y - b.y)


class Foe:
    def __init__(self, kind, tile, den=None):
        self.x, self.y = float(tile[0]), float(tile[1])
        self.home = tile
        self.den = den
        self.goal = None  # a place it is set on, such as the village
        self.become(kind)
        self.row = random.randrange(8)
        self.target = None
        self.clock = random.uniform(0, 3)
        self.step_from = self.step_to = None
        self.step_done = self.step_long = 0.0
        self.path = []
        self.think = random.uniform(0, 0.3)
        self.rest = 0.0
        self.attack = None  # seconds into the attack
        self.struck = False
        self.stagger = 0.0
        self.flash = 0.0
        self.push = [0.0, 0.0]
        self.walked = 0.0
        self.roam = random.uniform(1.0, 5.0)
        self.dead = None  # seconds since it fell
        self.gone = False
        self.seen = 1.0  # how much of it the light shows
        self.hurt_for = 99.0  # seconds since it was last hit

    def become(self, key):
        """Turn into another kind, as good as new."""
        self.kind = KINDS[key]
        self.art = art_of(key)
        self.health = float(self.kind.health)

    # ---- what others need to know --------------------------------------------
    @property
    def alive(self):
        return self.dead is None

    @property
    def tile(self):
        return round(self.x), round(self.y)

    def claims(self):
        """The tiles nobody else may step on."""
        if not self.alive:
            return ()
        return (self.tile,) if self.step_to is None else (self.tile, self.step_to)

    # ---- being hit ------------------------------------------------------------
    def take_damage(self, amount, source=None, heavy=False):
        if not self.alive:
            return 0
        dealt = min(self.health, amount)
        self.health -= dealt
        self.flash, self.hurt_for = 0.09, 0.0
        if source is not None:
            away = self.x - source.x, self.y - source.y
            long = math.hypot(*away) or 1.0
            force = 15 if heavy else 7
            if self.kind.steady:
                force *= 0.5
            self.push = [
                (away[0] - away[1]) / long * force * 0.8, (away[0] + away[1]) / long * force * 0.45,
            ]
            if self.target is None or random.random() < 0.5:
                self.target = source
        if heavy or not self.kind.steady:
            self.stagger = 0.42 if heavy else 0.24
            self.attack = None
        if self.health <= 0:
            self.fall()
        return round(dealt)

    def fall(self):
        self.dead = 0.0
        self.attack = self.target = self.step_to = None
        self.path = []

    # ---- moving ----------------------------------------------------------------
    def _free(self, game, tile, taken):
        return game.is_inside_grid(*tile) and tile not in taken and not game.foes.is_wall(tile)

    def _step(self, game, tile):
        dx, dy = tile[0] - self.x, tile[1] - self.y
        long = math.hypot((dx - dy) * HALF_WIDTH, (dx + dy) * HALF_HEIGHT)
        if long < 0.5:
            return
        self.row = facing(dx, dy, self.row)
        self.step_from, self.step_to = (self.x, self.y), tile
        self.step_done, self.step_long = 0.0, long

    def _towards(self, game, goal, taken, near=0.0):
        """Take the next step to a place, round whatever stands in the way."""
        x, y = self.tile
        if self.path:
            tile = self.path[0]
            if max(abs(tile[0] - x), abs(tile[1] - y)) <= 1 and self._free(game, tile, taken):
                self.path.pop(0)
                self._step(game, tile)
                return True
            self.path = []
        here = math.hypot(goal[0] - x, goal[1] - y)
        best = None
        for dx, dy in AROUND:
            tile = x + dx, y + dy
            far = math.hypot(goal[0] - tile[0], goal[1] - tile[1])
            if far >= here - 0.2 or not self._free(game, tile, taken):
                continue
            if dx and dy and (game.foes.is_wall((x + dx, y)) or game.foes.is_wall((x, y + dy))):
                continue
            if best is None or far < best[0]:
                best = far, tile
        if best is not None and game.foes.sees((x, y), goal, 9):
            self._step(game, best[1])
            return True
        path = game.foes.ask_path(self, goal)
        if path:
            self.path = path
            return self._towards(game, goal, taken) if self._free(game, path[0], taken) else False
        if best is not None:
            self._step(game, best[1])
            return True
        return False

    def _walk(self, delta):
        speed = self.kind.speed * (0.42 if self.target is None and self.goal is None else 1.0)
        move = min(speed * delta, self.step_long - self.step_done)
        self.step_done += move
        self.walked += move
        t = self.step_done / self.step_long
        self.x = self.step_from[0] + (self.step_to[0] - self.step_from[0]) * t
        self.y = self.step_from[1] + (self.step_to[1] - self.step_from[1]) * t
        if t >= 1 - 1e-6:
            self.x, self.y = map(float, self.step_to)
            self.step_to = None

    # ---- living ------------------------------------------------------------------
    def update(self, game, delta, taken):
        self.clock += delta
        self.hurt_for += delta
        self.flash = max(0.0, self.flash - delta)
        self.push = [v * max(0.0, 1 - 9 * delta) for v in self.push]
        if not self.alive:
            self.dead += delta
            self.gone = self.dead > DEATH_SECONDS + LIE_SECONDS + FADE_SECONDS
            return
        self.rest = max(0.0, self.rest - delta)
        if self.stagger > 0:
            self.stagger -= delta
            return
        if self.attack is not None:
            self._attack(game, delta)
            return
        if self.step_to is not None:
            self._walk(delta)
            if self.step_to is not None:
                return
        self.think -= delta
        if self.think <= 0 or self.target is None or not game.foes.can_hunt(self.target):
            self.think = 0.35
            self.target = game.foes.prey_for(self)
        prey = self.target
        if prey is not None:
            if distance(self, prey) <= REACH:
                self.row = facing(prey.x - self.x, prey.y - self.y, self.row)
                if self.rest <= 0:
                    self.attack, self.struck = 0.0, False
                return
            self._towards(game, (round(prey.x), round(prey.y)), taken)
            return
        if self.goal is not None:
            if math.hypot(self.goal[0] - self.x, self.goal[1] - self.y) > 2.5:
                self._towards(game, self.goal, taken)
            else:
                self.home, self.goal = self.tile, None
            return
        self.roam -= delta
        if self.roam <= 0:
            self.roam = random.uniform(1.2, 5.0)
            reach = 5
            spot = self.home[0] + random.randint(-reach, reach), self.home[1] + random.randint(-reach, reach)
            far = math.hypot(self.home[0] - self.x, self.home[1] - self.y) > 7
            self._towards(game, self.home if far else spot, taken)
            if self.step_to is not None and random.random() < 0.7:
                self.roam = 0.0  # and on

    def _attack(self, game, delta):
        before = self.attack
        self.attack += delta
        at = self.kind.swing * BLOW_AT
        if before < at <= self.attack and not self.struck:
            self.struck = True
            prey = self.target
            if prey is not None and game.foes.can_hunt(prey) and distance(self, prey) <= REACH + 0.45:
                game.foes.hit(self, prey)
        if self.attack >= self.kind.swing:
            self.attack = None
            self.rest = self.kind.rest * random.uniform(0.85, 1.2)

    # ---- drawing -----------------------------------------------------------------
    def frame(self):
        """Which move, and which picture of it, is shown now."""
        frames = self.art.frames
        if not self.alive:
            count = len(frames["death"][0])
            return "death", min(count - 1, int(self.dead / DEATH_SECONDS * count))
        if self.attack is not None:
            count = len(frames["attack"][0])
            return "attack", min(count - 1, int(self.attack / self.kind.swing * count))
        if self.step_to is not None and self.stagger <= 0:
            count = len(frames["walk"][0])
            return "walk", int(self.walked / self.kind.stride * count) % count
        count = len(frames["idle"][0])
        return "idle", int(self.clock * 3.2) % count

    def rect(self, ground):
        foot = self.art.foot
        image = self.art.frames["idle"][0][0]
        return image.get_rect(
            topleft=(round(ground[0] + self.push[0]) - foot[0], round(ground[1] + self.push[1]) - foot[1])
        )

    def body_rect(self, ground):
        """What can be clicked."""
        tall = {"wolf": 42, "werewolf": 76}.get(self.kind.key, 66)
        rect = pygame.Rect(0, 0, 52 if self.kind.key in ("wolf", "werewolf") else 36, tall)
        rect.midbottom = round(ground[0]), round(ground[1]) + 5
        return rect

    def opacity(self):
        if self.alive:
            return 255 * self.seen
        left = (DEATH_SECONDS + LIE_SECONDS + FADE_SECONDS - self.dead) / FADE_SECONDS
        return 255 * self.seen * max(0.0, min(1.0, left))

    def draw(self, surface, ground, pointed=False):
        alpha = self.opacity()
        if alpha < 6:
            return
        move, i = self.frame()
        image = self.art.frames[move][self.row][i]
        if self.flash > 0:
            image = self.art.lit(image, (48, 42, 38))
        elif pointed and self.alive:
            image = self.art.lit(image, (34, 18, 12))
        if alpha < 250:
            image = image.copy()
            image.set_alpha(round(alpha))
        rect = self.rect(ground)
        surface.blit(image, rect)
        if self.alive and self.health < self.kind.health and alpha > 120:
            bar = pygame.Rect(0, 0, 34, 4)
            bar.midbottom = rect.left + self.art.foot[0], self.body_rect(ground).top - 7
            pygame.draw.rect(surface, (22, 12, 10), bar)
            bar.inflate_ip(-2, -2)
            bar.width = max(1, round(bar.width * self.health / self.kind.health))
            pygame.draw.rect(surface, (176, 42, 30), bar)

    def eye_spots(self, ground):
        """Where its eyes are in the world, as far as they can be seen from here."""
        if not self.alive:
            return ()
        move, i = self.frame()
        rect = self.rect(ground)
        return [(rect.left + x, rect.top + y) for x, y in self.art.eyes[move][self.row][i]]
