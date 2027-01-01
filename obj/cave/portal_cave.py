"""The portal hall behind the cave: a great gateway to every act, each a window into
its world.

Halls of stone hang in the dark, joined by stairs and bridges. Whoever walks into the
cave on the island steps out of a gateway in the lowest hall, and leaves through it again.

tools/portal_cave paints the pictures. What is seen inside the gateways stands
still; only a few motes of light float up before them.
"""

import json
import math
from pathlib import Path

import pygame

from obj.cave.chamber import Chamber, tile_center
from obj.cave.portals import ACTS, BY_NUMBER
from obj.interior.hearth import FIRE_FRAMES, FIRE_SPEED, fire_frames
from world_editor.world_data import GRID_HEIGHT, GRID_WIDTH

ART = Path(__file__).resolve().parents[2] / "assets/cave"
# All tiles below are counted from the first tile of the great hall. The game is flat: a
# hall that looks raised by 24 pixels is walked on one tile further up. The hall of Act 4
# is raised five such steps and the hall of arrival is as much lower.
ORIGIN = (GRID_WIDTH // 2 - 8, GRID_HEIGHT // 2 - 8)
RISE = 5
# First and last tile that can be walked on, across and down.
FLOORS = (
    (1, 1, 15, 15),  # the great hall
    (-13, 9, -7, 18), (23, 9, 30, 17), (7, -21, 17, -13), (3, 29, 12, 37),  # the small ones
    (-7, 13, 1, 15), (15, 12, 23, 14),  # bridges
)
STAIR_ROWS = 6  # how long a stair was built
DOWNSTAIRS = (3, 6, 16.5)  # first and last column, and where it begins
UPSTAIRS = (13, 15, -6.5)
SPAWN = (5, 33)
WAY_OUT = ((2, 33), (2, 32), (2, 34))
# The doorstep of each act, where stepping on it means going through.
DOORSTEPS = {
    1: ((0, 7), (0, 6), (0, 8)),
    2: ((7, 0), (6, 0), (8, 0)),
    3: ((-14, 14), (-14, 13), (-14, 15)),
    4: ((12, -22), (11, -22), (13, -22)),
    5: ((26, 8), (25, 8), (27, 8)),
}
# Where the player comes out again, for each act.
RETURN = {1: (3, 7), 2: (7, 3), 3: (-11, 14), 4: (12, -19), 5: (26, 11)}
POOL = {1: (1.8, 6.6), 2: (6.6, 1.6), 3: (-12.4, 14.0), 4: (12.5, -20.4), 5: (26.5, 9.6)}
BRAZIERS = (
    (3, 1), (1, 3), (0, 11), (15, 15), (2, 15), (7, 15), (15, 1),
    (-13, 10), (-13, 18), (-7, 18), (23, 9), (30, 9), (30, 17),
    (8, -21), (17, -21), (17, -13), (3, 29), (3, 37), (12, 37), (12, 29),
)
# Which railings stand before the player: along x or y, up to which place.
RAILS = (
    ("y", 16.3), ("y", 16.3), ("x", 16.3), ("x", 16.3), ("y", 19.3), ("x", -5.7), ("x", -5.7),
    ("y", 15.7), ("y", 18.3), ("x", 31.3), ("y", 15.3), ("y", -11.7), ("x", 18.3), ("y", 38.3),
    ("x", 13.3), ("y", -0.4), ("y", 27.6),
)
ARRIVAL_SECONDS = 1.1
WAY_OUT_LIGHT = (150, 200, 235)
MOTES = 11  # for each gateway
MOTE_SECONDS = 6.5  # how long one takes to float up


def load_art(name):
    image = pygame.image.load(str(ART / name))
    return image.convert_alpha() if pygame.display.get_surface() is not None else image


class Portal:
    """One gateway: the still view through it, and its chains."""

    def __init__(self, act, corner, eyes, chains=None):
        strip = load_art(f"view_{act.number}.png")
        width = strip.get_width() // eyes
        self.act = act
        # The strip holds views from several sides; the one from straight ahead is shown.
        self.view = strip.subsurface((eyes // 2 * width, 0, width, strip.get_height())).copy()
        self.rect = self.view.get_rect(topleft=corner)
        self.chains = chains  # (picture, corner) while the act is locked


class PortalCave(Chamber):
    look_ahead = 50  # the gateways are above, so more is shown there
    origin = ORIGIN

    def __init__(self):
        super().__init__()
        places = json.loads((ART / "cave.json").read_text(encoding="utf-8"))
        middle = tile_center(*ORIGIN)

        def corner(place):
            return middle[0] + place[0], middle[1] + place[1]

        picture = pygame.image.load(str(ART / "cave.png"))
        self.picture = picture.convert() if pygame.display.get_surface() is not None else picture
        self.picture_rect = self.picture.get_rect(topleft=corner(places["cave"]))
        self.portals = {}
        for act, view in zip(ACTS, places["views"]):
            chains = None
            if not act.is_open:
                chains = load_art(f"chains_{act.number}.png"), corner(places["chains"][act.number - 2])
            self.portals[act.number] = Portal(act, corner(view), places["eyes"], chains)
        # The way out looks through the mouth of the cave at the island.
        self.island = load_art("way_out.png")
        self.island_rect = self.island.get_rect(topleft=corner(places["way_out"]))
        # What can stand before the player, as (name, picture, its place).
        self.things = []
        for name, place in places["things"].items():
            image = load_art(f"{name}.png")
            self.things.append((name, image, image.get_rect(topleft=corner(place))))
        self._fire = [pygame.transform.smoothscale(frame, (28, 42)) for frame in fire_frames()]
        self._pools = {}
        self.sparks = [(*corner(place), i * 2.4) for i, place in enumerate(places["sparks"])]
        self.arrived = -10.0  # when the player last came in from the island

        steps = {tile for tiles in DOORSTEPS.values() for tile in tiles} | set(WAY_OUT)
        floor = {
            (x, y)
            for x in range(-16, 34)
            for y in range(-24, 40)
            if self._is_floor(x, y) and (x, y) not in BRAZIERS
        }
        self.open_tiles = {self.to_world_tile(tile) for tile in floor | steps}
        self.exits = frozenset(self.to_world_tile(tile) for tile in WAY_OUT)
        self.door_tile = self.to_world_tile(WAY_OUT[0])
        self.spawn_tile = self.to_world_tile(SPAWN)
        self.steps = {
            self.to_world_tile(tile): number
            for number, tiles in DOORSTEPS.items()
            for tile in tiles
        }
        for number, portal in self.portals.items():
            self.pieces.append(
                {
                    "name": f"portal_{number}", "rect": portal.rect, "shape": portal.view,
                    "service": ("portal", number),
                    "reach": [self.to_world_tile(tile) for tile in DOORSTEPS[number]],
                }
            )
        self.pieces.append(
            {
                "name": "way_out", "rect": self.island_rect, "shape": self.island,
                "service": ("leave", None), "reach": [self.to_world_tile(tile) for tile in WAY_OUT],
            }
        )

    @staticmethod
    def _is_floor(x, y):
        if any(x0 <= x <= x1 and y0 <= y <= y1 for x0, y0, x1, y1 in FLOORS):
            return True
        # On a stair, every row that was built looks almost two tiles long, and the
        # steps drift sideways on the map while they run straight on the screen.
        slope = RISE / STAIR_ROWS
        for (first, last, top), raised in ((DOWNSTAIRS, 0), (UPSTAIRS, RISE)):
            down = (y + raised - top) / (1 + slope)
            if -1 <= down <= STAIR_ROWS + 1:
                sunk = slope * max(0, min(STAIR_ROWS, down)) - raised
                if first - 0.3 <= x - sunk <= last + 0.3:
                    return True
        return False

    def return_tile(self, number):
        return self.to_world_tile(RETURN[number])

    # ---- drawing -----------------------------------------------------------
    def draw_backdrop(self, surface):
        surface.blit(self.picture, self._on_surface(self.picture_rect.topleft))
        seen = surface.get_clip()
        for portal in self.portals.values():
            place = portal.rect.move(self._on_surface((0, 0)))
            if not place.inflate(60, 60).colliderect(seen):
                continue
            surface.blit(portal.view, place)
            if portal.chains is not None:
                image, corner = portal.chains
                surface.blit(image, self._on_surface(corner))
        surface.blit(self.island, self._on_surface(self.island_rect.topleft))
        self._draw_motes(surface)
        self._draw_sparks(surface)
        self._draw_pools(surface)
        self._draw_arrival(surface)
        for i in range(len(BRAZIERS)):
            self._draw_flame(surface, i)

    def _draw_motes(self, surface):
        """A few slow motes of light that float up out of every gateway."""
        gateways = [(portal.rect, portal.act.light) for portal in self.portals.values()]
        gateways.append((self.island_rect, WAY_OUT_LIGHT))
        seen = surface.get_clip()
        for g, (rect, light) in enumerate(gateways):
            place = rect.move(self._on_surface((0, 0)))
            if not place.inflate(80, 80).colliderect(seen):
                continue
            # The gateways on the left face right, and the other way round.
            slant = 1 if g in (1, 3, 4) else -1
            for i in range(MOTES):
                start = (i * 0.618 + g * 0.27) % 1
                age = (self.time / MOTE_SECONDS * (0.8 + 0.4 * start) + i * 0.37 + g * 0.13) % 1
                across = (i * 0.382 + 0.11 * g) % 1 - 0.5
                x = place.centerx + across * (place.width - 14) + 5 * math.sin(self.time * 0.8 + i * 2.1)
                # They rise from the doorstep, which runs aslant on the screen.
                foot = place.bottom - 24 + slant * across * 46
                y = foot - age * (70 + 75 * start)
                level = math.sin(age * math.pi) * (0.65 + 0.35 * math.sin(self.time * 2.3 + i * 1.7))
                if level < 0.06:
                    continue
                spot = round(x), round(y)
                soft = tuple(round(c * 0.28 * level) for c in light)
                surface.fill(soft, (spot[0] - 1, spot[1] - 1, 4, 4), special_flags=pygame.BLEND_RGB_ADD)
                bright = tuple(round((c * 0.5 + 110) * level) for c in light)
                surface.fill(bright, (*spot, 2, 2), special_flags=pygame.BLEND_RGB_ADD)

    def _draw_sparks(self, surface):
        """Lights that wander in the dark."""
        for x, y, phase in self.sparks:
            level = math.sin(self.time * 0.7 + phase)
            if level > 0.05:
                place = self._on_surface(
                    (x + 14 * math.sin(self.time * 0.23 + phase), y - 9 * math.sin(self.time * 0.31 + phase * 2))
                )
                color = round(86 * level), round(70 * level), round(150 * level)
                surface.fill(color, (*place, 2, 2), special_flags=pygame.BLEND_RGB_ADD)

    def _draw_arrival(self, surface):
        """A ring of light that runs over the floor from whoever has just arrived."""
        age = (self.time - self.arrived) / ARRIVAL_SECONDS
        if not 0 <= age < 1:
            return
        x, y = self._on_surface(tile_center(*self.spawn_tile))
        ring = pygame.Surface((420, 202))
        for k in range(3):
            reach = max(0.0, age - k * 0.12)
            size = pygame.Rect(0, 0, round(400 * reach), round(192 * reach))
            size.center = ring.get_rect().center
            level = (1 - age) ** 1.5 / (k + 1)
            if size.width > 8:
                pygame.draw.ellipse(ring, tuple(round(c * level) for c in (70, 150, 255)), size, 4)
        surface.blit(ring, ring.get_rect(center=(x, y)), special_flags=pygame.BLEND_RGB_ADD)

    def _draw_flame(self, surface, i):
        frame = self._fire[(int(self.time * FIRE_SPEED) + i * 5) % FIRE_FRAMES]
        x, y = tile_center(*self.to_world_tile(BRAZIERS[i]))
        surface.blit(frame, frame.get_rect(midbottom=self._on_surface((x, y - 40))))

    def _draw_pools(self, surface):
        """The light on the floor is painted; this is only how it wavers."""
        for number, spot in POOL.items():
            wave = 0.5 + 0.3 * math.sin(self.time * 1.3 + number * 1.9) \
                + 0.2 * math.sin(self.time * 2.9 + number)
            self._draw_pool(surface, spot, BY_NUMBER[number].light, 160 if number == 1 else 110, wave)
        wave = 0.5 + 0.5 * math.sin(self.time * 2.1)
        self._draw_pool(surface, (3.4, 33.0), WAY_OUT_LIGHT, 140, wave)
        self._draw_pool(surface, (8.5, 8.5), (255, 40, 24), 130, 0.5 + 0.5 * math.sin(self.time * 1.6))
        for i, spot in enumerate(BRAZIERS):
            wave = 0.5 + 0.3 * math.sin(self.time * 9.1 + i * 2) + 0.2 * math.sin(self.time * 14.7 + i)
            self._draw_pool(surface, spot, (255, 140, 52), 110, wave)

    def _draw_pool(self, surface, local, color, reach, wave):
        level = max(0, min(8, round(wave * 8)))
        key = color, reach, level
        if key not in self._pools:
            small = pygame.Surface((reach // 2, reach // 4))
            for k in range(30):
                near = k / 30
                power = 0.34 * near ** 1.5 * level / 8
                size = small.get_width() * (1 - near), small.get_height() * (1 - near)
                pygame.draw.ellipse(
                    small, tuple(round(c * power) for c in color),
                    pygame.Rect((small.get_width() - size[0]) / 2, (small.get_height() - size[1]) / 2, *size),
                )
            self._pools[key] = pygame.transform.smoothscale(small, (reach * 2, reach))
        light = self._pools[key]
        spot = light.get_rect(center=self._on_surface(tile_center(ORIGIN[0] + local[0], ORIGIN[1] + local[1])))
        shown = spot.clip(surface.get_clip())
        if not shown.width or not shown.height:
            return
        lit = surface.subsurface(shown).copy()
        lit.blit(light, (spot.x - shown.x, spot.y - shown.y), special_flags=pygame.BLEND_RGB_MULT)
        surface.blit(lit, shown, special_flags=pygame.BLEND_RGB_ADD)

    def draw_furnishings(self, surface, player_position, before_player):
        """Only what stands nearer than the player; the rest is in the picture."""
        if before_player:
            return
        x, y = player_position[0] - ORIGIN[0], player_position[1] - ORIGIN[1]
        foot = tile_center(*player_position)
        body = pygame.Rect(0, 0, 130, 130)
        body.midbottom = round(foot[0]), round(foot[1]) + 20
        for name, image, rect in self.things:
            if not rect.colliderect(body):
                continue
            kind, number = name.split("_")
            number = int(number)
            if kind == "brazier":
                if sum(BRAZIERS[number]) > x + y:
                    surface.blit(image, self._on_surface(rect.topleft))
                    self._draw_flame(surface, number)
            elif kind == "rail":
                along, place = RAILS[number]
                if (x if along == "x" else y) < place:
                    surface.blit(image, self._on_surface(rect.topleft))
            elif y < 7.5:  # the gateway of Act 5 rises before the stairs
                surface.blit(image, self._on_surface(rect.topleft))

    def labels(self, hovered):
        for portal in self.portals.values():
            words = "Open" if portal.act.is_open else "Locked"
            down = 36 if portal.act.number == 4 else -24  # clear of the calendar
            yield portal.act.name, words, (portal.rect.centerx, portal.rect.top + down)
        if math.dist(self.viewer, self.door_tile) < 9:
            yield "Way out", None, (self.island_rect.centerx, self.island_rect.top - 24)
