"""Where the Act 1 portal leads: a clearing in an old forest, before a stone gate.

It is the place that is seen through the portal. The road beyond the gate is for
later, so the player can look round here and walk back to the portals.
"""

import json
import math
import random

from obj.cave.chamber import Chamber, tile_center
from obj.cave.portal_cave import ART, load_art

ORIGIN = (120, 98)  # the middle of the clearing
WOOD = 46  # how far the forest goes on, in tiles
CLEARING = 8.5
PORTAL = (-5, -4)  # the arch stands on this tile and the two beside it
GATE = (-1, -11)
ROAD_TILES = [f"assets/tiles/world/road_{i}.png" for i in range(6)]
GRASS_TILES = [f"assets/tiles/world/grass_{i}.png" for i in range(8)]
FOREST_TILES = [f"assets/tiles/world/jungle_floor_{i}.png" for i in range(6)]
SCENERY = {
    (-3, -8): "torch", (3, -8): "torch", (-6, 3): "torch", (5, 6): "torch",
    (-3, -10): "ruin_wall", (-4, -10): "ruin_wall", (3, -10): "ruin_wall", (4, -10): "ruin_wall",
    (-3, 5): "anito", (6, -3): "anito", (-4, 3): "burial_jar", (7, 3): "ruin_wall", (7, 4): "ruin_wall",
}


class ActOne(Chamber):
    has_daylight = True
    origin = ORIGIN

    def __init__(self):
        super().__init__()
        self._build()
        self.arch = load_art("way_back.png")
        anchor = json.loads((ART / "cave.json").read_text(encoding="utf-8"))["way_back"]
        # It stands along the far edge of its tiles and faces down to the right.
        foot = tile_center(*self.to_world_tile((PORTAL[0] - 0.5, PORTAL[1])))
        self.arch_corner = foot[0] - anchor[0], foot[1] - anchor[1]
        rect = self.arch.get_rect(topleft=self.arch_corner)
        self.exits = frozenset(
            self.to_world_tile(tile) for tile in ((-5, -4), (-5, -5), (-5, -3))
        )
        self.door_tile = self.to_world_tile(PORTAL)
        self.open_tiles |= self.exits
        for tile in [(x, y) for x in (-8, -7, -6) for y in range(-9, 2)] + [(-5, y) for y in (-8, -7, -6, -2, -1, 0)]:
            self.open_tiles.discard(self.to_world_tile(tile))
        self.spawn_tile = self.to_world_tile((-3, -2))
        self.pieces = [
            {
                "name": "way_back", "rect": rect, "shape": self.arch,
                "service": ("cave", None), "reach": [self.door_tile],
            }
        ]
        self.gate_tile = self.to_world_tile((0, -8))

    def _build(self):
        rng = random.Random(7)
        tiles = self.world["tiles"]
        taken = {}
        for y in range(-WOOD, WOOD + 1):
            for x in range(-WOOD, WOOD + 1):
                tile = tiles[ORIGIN[1] + y][ORIGIN[0] + x]
                far = math.hypot(x, y * 0.85 - 0.5) + 0.9 * math.sin(x * 1.3) * math.cos(y * 0.9)
                road = abs(x - 0.9 * math.sin(y * 0.45)) <= 1.2
                if road and -WOOD <= y <= 9:
                    tile["ground"] = rng.choice(ROAD_TILES)
                elif far < CLEARING + 2:
                    tile["ground"] = rng.choice(GRASS_TILES)
                else:
                    tile["ground"] = rng.choice(FOREST_TILES)
                if far < CLEARING or (road and -8 <= y <= 10):
                    self.open_tiles.add(self.to_world_tile((x, y)))
                elif not (road and y < 0) and math.hypot(x + 6, y + 5) > 4 and not (-5 <= x <= 5 and -13 <= y < -7):
                    taken[x, y] = None
        # Trees all round, as close as their crowns allow.
        spots = list(taken)
        rng.shuffle(spots)
        trees = set()
        for x, y in spots:
            # Crowns reach far up, so none may stand close below the clearing or the gate.
            if any(
                math.hypot(x - k, y - k + 1) < 6.5 or math.hypot(x - k, y - k + 9.5) < 4.5
                for k in range(5)
            ):
                continue
            if any((x + i, y + j) in trees for i in (-2, -1, 0, 1, 2) for j in (-2, -1, 0, 1, 2)):
                continue
            trees.add((x, y))
            tiles[ORIGIN[1] + y][ORIGIN[0] + x]["tree"] = True
        for local, name in SCENERY.items():
            x, y = self.to_world_tile(local)
            tiles[y][x]["object"] = name
            tiles[y][x]["tree"] = False
            self.open_tiles.discard((x, y))
        x, y = self.to_world_tile(GATE)
        tiles[y][x]["object"] = "ruin_gate"
        for i in range(3):
            for j in range(3):
                self.open_tiles.discard((x + i, y + j))

    def draw_furnishings(self, surface, player_position, before_player):
        x = self.to_world_tile(PORTAL)[0]
        behind = player_position[0] >= x - 0.4  # it stands along y
        if behind == before_player:
            surface.blit(self.arch, self._on_surface(self.arch_corner))

    def labels(self, hovered):
        x, y = self.viewer
        if hovered is not None or max(abs(x - self.door_tile[0]), abs(y - self.door_tile[1])) <= 2:
            yield "Back to the portals", None, (self.pieces[0]["rect"].centerx, self.pieces[0]["rect"].top + 10)
        if max(abs(x - self.gate_tile[0]), abs(y - self.gate_tile[1])) <= 2:
            gate = tile_center(*self.to_world_tile((0, -10)))
            yield "The old gate", "The road beyond opens soon", (gate[0], gate[1] - 96)
