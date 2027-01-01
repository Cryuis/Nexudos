"""All the creatures of the island: where they live, when they come, and whom they hunt.

By day wolves keep to the old ruins and the forest. At night those of the forest turn into
werewolves and the lesser aswang come out, while the dead rise in the dark: some follow
the player from beyond the light, others walk to the village, where the guards meet them.
"""

from collections import deque
import math
import random

from obj.foes.foe import Foe, distance
from obj.foes.kinds import DENS

NEAR = 46  # creatures further away than this, in tiles, stand still
PATH_EVERY = 1.4  # seconds between two long searches by the same creature
HUNTERS = 5  # how many dead follow the player at once
RAIDERS = 7  # and how many walk to the village
HUNTER_EVERY, RAID_EVERY = 15.0, 42.0
FIRST_HUNTER, FIRST_RAID = 9.0, 16.0  # seconds after nightfall
RISE_NEAR, RISE_FAR = 13, 18  # how many tiles away they rise: beyond the light
TORCH_KEEPS = 6  # the dead do not rise this close to a fire
VILLAGE_SIGHT = 9


class Foes:
    def __init__(self, game):
        self.game = game
        self.all = []
        self.night = False
        self.day = None
        self.dens = []
        self.hunter_in = FIRST_HUNTER
        self.raid_in = FIRST_RAID
        self.raid_told = False
        self._walls = {}
        self._asked = {}
        self._paths = 0
        places = game.outdoor_world.get("places", ())
        for den in DENS:
            at = next((p["at"] for p in places if p["name"].startswith(den.place)), None)
            if at is not None:
                self.dens.append((den, tuple(at)))

    # ---- the ground ----------------------------------------------------------
    def is_wall(self, tile):
        """Whether nothing on four or two legs can go there. Remembered for a while."""
        if tile not in self._walls:
            if len(self._walls) > 9000:
                self._walls.clear()
            game = self.game
            if not game.is_inside_grid(*tile):
                return True
            before, game._npc_pathfinding = getattr(game, "_npc_pathfinding", False), True
            try:
                self._walls[tile] = tile in game.outdoor_house_doors() or game.is_blocked(*tile)
            finally:
                game._npc_pathfinding = before
        return self._walls[tile]

    def sees(self, start, goal, far):
        """Whether a straight way lies open, over no more than so many tiles."""
        dx, dy = goal[0] - start[0], goal[1] - start[1]
        long = max(abs(dx), abs(dy))
        if long > far:
            return False
        return not any(
            self.is_wall((round(start[0] + dx * i / long), round(start[1] + dy * i / long)))
            for i in range(1, long)
        )

    def ask_path(self, foe, goal):
        """A way found by a long search; only one creature may ask in each moment."""
        now = self.game.water_animation_time
        if self._paths or now - self._asked.get(id(foe), -9.0) < PATH_EVERY:
            return None
        self._paths += 1
        self._asked[id(foe)] = now
        game = self.game
        before, game._npc_pathfinding = getattr(game, "_npc_pathfinding", False), True
        try:
            if game.is_blocked(*goal):
                goal = game.find_open_tile_near(goal, 2)
            return game.find_path(foe.tile, goal) if goal is not None else None
        finally:
            game._npc_pathfinding = before

    def open_tile(self, center, near, far, tries=24, wanted=lambda tile: True):
        for _ in range(tries):
            angle, reach = random.uniform(0, math.tau), random.uniform(near, far)
            tile = round(center[0] + math.cos(angle) * reach), round(center[1] + math.sin(angle) * reach)
            if not self.is_wall(tile) and not any(tile in foe.claims() for foe in self.all) and wanted(tile):
                return tile
        return None

    # ---- prey ------------------------------------------------------------------
    def can_hunt(self, prey):
        if prey is self.game.player:
            return not self.game.player_down
        return prey.can_be_hunted()

    def prey_for(self, foe):
        """The nearest one worth going for, or None."""
        sight = foe.kind.sight
        found = None
        player = self.game.player
        if self.can_hunt(player):
            far = distance(foe, player)
            if foe.goal is not None:
                sight = VILLAGE_SIGHT
            if foe.den is not None and foe.target is None:
                # A pack does not follow for ever.
                sight = min(sight, 24 - math.hypot(player.x - foe.den[0], player.y - foe.den[1]))
            elif foe.den is not None:
                sight = 26 - math.hypot(player.x - foe.den[0], player.y - foe.den[1])
            if far <= sight:
                found = far, player
        for guard in self.game.npcs:
            if guard.can_be_hunted() and guard.keeps_watch:
                far = distance(foe, guard) + 0.5
                if far <= VILLAGE_SIGHT and (found is None or far < found[0]):
                    found = far, guard
        return found[1] if found else None

    def hit(self, foe, prey):
        amount = max(1, round(foe.kind.damage * random.uniform(0.8, 1.2)))
        if prey is self.game.player:
            self.game.hurt_player(amount, foe)
        else:
            prey.take_damage(self.game, amount, foe)

    def near(self, x, y, reach):
        """Living creatures within so many tiles, the nearest first."""
        found = [(math.hypot(f.x - x, f.y - y), i, f) for i, f in enumerate(self.all) if f.alive]
        return [f for far, _, f in sorted(found) if far <= reach]

    def tiles(self):
        return {tile for foe in self.all for tile in foe.claims()}

    # ---- day and night ------------------------------------------------------------
    def update(self, delta):
        game = self.game
        self._paths = 0
        if int(game.water_animation_time) % 20 == 0:
            self._walls.clear()  # trees fall and fences rise
        day = int(getattr(game, "total_days", 0))
        if day != self.day:
            self.day = day
            self.fill_dens()
        night = bool(game.is_night)
        if night != self.night:
            self.night = night
            (self.dusk if night else self.dawn)()
        if night:
            self.raise_dead(delta)
        player = game.player
        taken = self.tiles() | game.npc_tiles | {(round(player.x), round(player.y))}
        if player.move_target is not None:
            taken.add(tuple(round(v) for v in player.move_target))
        for foe in self.all:
            if distance(foe, player) > NEAR and foe.goal is None and foe.alive:
                continue
            own = set(foe.claims())
            foe.update(game, delta, taken - own)
            taken |= set(foe.claims())
        self.all = [foe for foe in self.all if not foe.gone]

    def fill_dens(self):
        """Every morning the packs are whole again."""
        for den, at in self.dens:
            left = sum(foe.alive and foe.den == at and foe.kind.key in ("wolf", "werewolf") for foe in self.all)
            for _ in range(den.wolves - left):
                tile = self.open_tile(at, 1, 7)
                if tile is not None:
                    self.all.append(Foe("wolf", tile, at))

    def dusk(self):
        game = self.game
        self.hunter_in, self.raid_in, self.raid_told = FIRST_HUNTER, FIRST_RAID, False
        for den, at in self.dens:
            pack = [foe for foe in self.all if foe.alive and foe.den == at and foe.kind.key == "wolf"]
            for foe in pack[: den.turned]:
                self.turn(foe, "werewolf")
            for _ in range(den.aswang):
                tile = self.open_tile(at, 1, 7)
                if tile is not None:
                    self.all.append(Foe("aswang", tile, at))
            if pack and math.hypot(at[0] - game.player.x, at[1] - game.player.y) < 30 and den.turned:
                game.add_hud_message("The wolves howl, and rise on two legs.")

    def dawn(self):
        for foe in self.all:
            if not foe.alive:
                continue
            if foe.kind.key == "werewolf":
                self.turn(foe, "wolf")
            elif foe.kind.undead:
                foe.fall()
                self.game.puff(foe, (120, 110, 96), 14)

    def turn(self, foe, key):
        part = foe.health / foe.kind.health
        foe.become(key)
        foe.health *= part
        foe.attack = None
        self.game.puff(foe, (46, 40, 44), 18)

    def raise_dead(self, delta):
        game = self.game
        player = game.player
        self.hunter_in -= delta
        self.raid_in -= delta
        home = game.in_village(round(player.x), round(player.y))
        if self.hunter_in <= 0:
            self.hunter_in = HUNTER_EVERY * random.uniform(0.7, 1.3)
            hunters = sum(f.alive and f.kind.undead and f.den is None and f.goal is None for f in self.all)
            if not home and hunters < HUNTERS and not game.player_down:
                self.rise((player.x, player.y), random.choice((1, 1, 2)))
        if self.raid_in <= 0:
            self.raid_in = RAID_EVERY * random.uniform(0.8, 1.3)
            self.raid()

    def is_dark(self, tile):
        game = self.game
        if game.in_village(*tile):
            return False
        lights = [thing.base for thing in game.placed["outdoor"].things() if thing.light]
        x, y = tile
        for dx in range(-TORCH_KEEPS, TORCH_KEEPS + 1):
            for dy in range(-TORCH_KEEPS, TORCH_KEEPS + 1):
                if game.is_inside_grid(x + dx, y + dy) and (
                    game.outdoor_world["tiles"][y + dy][x + dx].get("object") == "torch"
                ):
                    return False
        return all(max(abs(x - a), abs(y - b)) > TORCH_KEEPS for a, b in lights)

    def rise(self, center, count):
        for _ in range(count):
            tile = self.open_tile(center, RISE_NEAR, RISE_FAR, wanted=self.is_dark)
            if tile is not None:
                self.all.append(Foe(random.choice(("zombie", "zombie", "zombie_old")), tile))

    def raid(self):
        """A band of the dead sets out for the village square."""
        game = self.game
        square = tuple(game.outdoor_world.get("npc_home", ()))
        if not square or not game.outdoor_world.get("village"):
            return
        raiders = sum(f.alive and f.kind.undead and f.goal is not None for f in self.all)
        inside = sum(f.alive and f.kind.undead and game.in_village(*f.tile) for f in self.all)
        room = RAIDERS - raiders - inside
        if room <= 0:
            return
        start = self.start_of_raid(square)
        if start is None:
            return
        for _ in range(min(3, room)):
            tile = self.open_tile(start, 0, 3)
            if tile is not None:
                foe = Foe(random.choice(("zombie", "zombie", "zombie_old")), tile)
                foe.goal = square
                self.all.append(foe)
        if not self.raid_told and math.hypot(square[0] - game.player.x, square[1] - game.player.y) < 45:
            self.raid_told = True
            game.add_hud_message("The dead are walking to the village!")

    def start_of_raid(self, square):
        """A dark place outside the wall from where the square can be reached.

        Found by walking outwards from the square through the gates.
        """
        seen, line, outside = {square}, deque([square]), []
        while line and len(seen) < 5200:
            x, y = line.popleft()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                tile = x + dx, y + dy
                if tile in seen or self.is_wall(tile):
                    continue
                seen.add(tile)
                line.append(tile)
                if not self.game.in_village(*tile):
                    outside.append(tile)
        random.shuffle(outside)
        player = self.game.player
        for tile in outside[:60]:
            if math.hypot(tile[0] - player.x, tile[1] - player.y) > RISE_NEAR and self.is_dark(tile):
                return tile
        return None
