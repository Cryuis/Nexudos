"""What the guards do when something hunts in or near the village.

They run to it and fight with the spear: a long thrust, or a wide sweep when more than one
is close. tools/gothic/fighters.py draws both.
"""

import json
import math
from pathlib import Path
import random

import pygame

from obj.foes.foe import AROUND, HALF_HEIGHT, HALF_WIDTH, distance, facing

ART = Path(__file__).resolve().parents[2] / "assets/char/npc"
SIGHT = 17  # tiles at which a guard notices a creature
LEASH = 24  # how far from his post he follows it
RUN = 112.0  # pixels a second
REACH = 2.1  # a spear is long
HEALTH = 240
HEAL = 7.0  # a second, out of a fight
WINDED_SECONDS = 9.0
THRUST = ("thrust", 0.46, 0.44, (58, 74))  # move, seconds, when it lands, damage
SWEEP = ("sweep", 0.60, 0.50, (42, 54))
REST = 0.20
CRIES = ("For Bayan!", "Back to your graves!", "Hold the gate!", "Stand behind me!")

_sheets = {}


def sheet_of(look):
    if look not in _sheets:
        about = json.loads((ART / f"fight_{look}.json").read_text(encoding="utf-8"))
        sheet = pygame.image.load(str(ART / f"fight_{look}.png"))
        if pygame.display.get_surface() is not None:
            sheet = sheet.convert_alpha()
        frames, first, size = {}, 0, sheet.get_height() // 8
        for move, count in about["moves"].items():
            frames[move] = [
                [sheet.subsurface(((first + i) * size, row * size, size, size)) for i in range(count)]
                for row in range(8)
            ]
            first += count
        _sheets[look] = frames, about["feet"], about["blades"]
    return _sheets[look]


class Watch:
    """The fighting half of a guard. The other half is an ordinary villager."""

    def __init__(self, guard):
        self.guard = guard
        self.frames, self.feet, self.blades = sheet_of(guard.villager.look)
        self.health = float(HEALTH)
        self.foe = None
        self.move = None  # the blow he is striking
        self.elapsed = 0.0
        self.landed = False
        self.rest = 0.0
        self.winded = 0.0
        self.flash = 0.0
        self.row = 0
        self.step_from = self.step_to = None
        self.step_done = self.step_long = 0.0
        self.path = []
        self.cried = -99.0

    def choose(self, game):
        """The nearest creature that is his to fight."""
        guard = self.guard
        best = None
        for foe in game.foes.near(guard.x, guard.y, SIGHT):
            at_home = math.hypot(foe.x - guard.home_tile[0], foe.y - guard.home_tile[1]) <= LEASH
            if at_home and (game.in_village(*foe.tile) or distance(foe, guard) <= 9):
                best = foe
                break
        return best

    def update(self, game, delta):
        """Fight if there is anything to fight. True while he is busy with it."""
        guard = self.guard
        self.flash = max(0.0, self.flash - delta)
        self.rest = max(0.0, self.rest - delta)
        if self.winded > 0:
            self.winded -= delta
            if self.winded <= 0:
                self.health = HEALTH * 0.6
            return False
        if self.move is not None:
            self._strike(game, delta)
            return True
        if self.step_to is not None:
            self._walk(delta)
            return True
        if self.foe is None or not self.foe.alive or random.random() < 0.05:
            self.foe = self.choose(game)
            if self.foe is not None and game.water_animation_time - self.cried > 14:
                self.cried = game.water_animation_time
                if not any(npc.speech for npc in game.npcs):
                    guard.say(random.choice(CRIES), 2.2)
        foe = self.foe
        if foe is None:
            self.health = min(HEALTH, self.health + HEAL * delta)
            return False
        # He drops whatever he was doing.
        guard.move_path, guard.move_target = [], None
        guard.state, guard.idle_timer = "idle", 1.0
        if distance(guard, foe) <= REACH:
            guard.look_at(foe.x, foe.y)
            if self.rest <= 0:
                crowd = len(game.foes.near(guard.x, guard.y, REACH + 0.2)) > 1
                self.move = SWEEP if crowd else THRUST
                self.elapsed, self.landed = 0.0, False
                self.row = facing(foe.x - guard.x, foe.y - guard.y, self.row)
            else:
                guard._update_animation(delta, False)
            return True
        if not self._step(game, foe):
            self.foe = None
            return False
        return True

    def _strike(self, game, delta):
        name, seconds, lands, (low, high) = self.move
        self.elapsed += delta
        if not self.landed and self.elapsed >= seconds * lands:
            self.landed = True
            guard = self.guard
            crowd = game.foes.near(guard.x, guard.y, REACH + 0.4)
            hit = crowd if name == "sweep" else [f for f in crowd if f is self.foe] or crowd[:1]
            for foe in hit:
                game.strike_foe(foe, random.randint(low, high), guard, heavy=True)
        if self.elapsed >= seconds:
            self.move = None
            self.rest = REST

    def _step(self, game, foe):
        guard = self.guard
        x, y = round(guard.x), round(guard.y)
        taken = game.foes.tiles() | {
            (round(npc.x), round(npc.y)) for npc in game.npcs if npc is not guard and not npc.hidden
        }
        taken.add((round(game.player.x), round(game.player.y)))
        goal = foe.tile

        def free(tile):
            return tile not in taken and not game.foes.is_wall(tile)

        if self.path and (max(abs(self.path[0][0] - x), abs(self.path[0][1] - y)) > 1 or not free(self.path[0])):
            self.path = []
        if not self.path and game.foes.sees((x, y), goal, 8):
            here = math.hypot(goal[0] - x, goal[1] - y)
            steps = [
                (math.hypot(goal[0] - x - dx, goal[1] - y - dy), (x + dx, y + dy))
                for dx, dy in AROUND
                if free((x + dx, y + dy))
                and not (dx and dy and (game.foes.is_wall((x + dx, y)) or game.foes.is_wall((x, y + dy))))
            ]
            if steps and min(steps)[0] < here:
                self.path = [min(steps)[1]]
        if not self.path:
            before, game._npc_pathfinding = getattr(game, "_npc_pathfinding", False), True
            try:
                self.path = (game.find_path((x, y), goal) or [])[:6]
            finally:
                game._npc_pathfinding = before
            if not self.path or not free(self.path[0]):
                self.path = []
                return bool(distance(guard, foe) < 4)
        tile = self.path.pop(0)
        dx, dy = tile[0] - guard.x, tile[1] - guard.y
        self.step_from, self.step_to = (guard.x, guard.y), tile
        self.step_done = 0.0
        self.step_long = max(1.0, math.hypot((dx - dy) * HALF_WIDTH, (dx + dy) * HALF_HEIGHT))
        guard.look_at(*tile)
        return True

    def _walk(self, delta):
        guard = self.guard
        move = min(RUN * delta, self.step_long - self.step_done)
        self.step_done += move
        t = self.step_done / self.step_long
        guard.x = self.step_from[0] + (self.step_to[0] - self.step_from[0]) * t
        guard.y = self.step_from[1] + (self.step_to[1] - self.step_from[1]) * t
        guard._advance_walk(move)
        guard._update_animation(delta, True)
        if t >= 1 - 1e-6:
            guard.x, guard.y = map(float, self.step_to)
            self.step_to = None

    def take_damage(self, game, amount, foe):
        self.health -= amount
        self.flash = 0.13
        if self.foe is None:
            self.foe = foe
        if self.health <= 0:
            self.winded, self.move, self.foe = WINDED_SECONDS, None, None
            self.guard.say("I need a moment...", 2.5)

    def picture(self):
        """The blow he is striking and where his feet are in it, or None."""
        if self.move is None:
            return None
        name, seconds = self.move[:2]
        frames = self.frames[name][self.row]
        return frames[min(len(frames) - 1, int(self.elapsed / seconds * len(frames)))], self.feet
