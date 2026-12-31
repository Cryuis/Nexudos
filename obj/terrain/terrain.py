"""Ground drawing for maps too large to keep as one picture.

The ground is painted in square chunks the first time each comes into view, and
the chunks used longest ago are forgotten. Neighboring kinds of ground fade into
each other, and the sea gets surf along its shores.
"""

from collections import OrderedDict
import math

import pygame

from obj.house.house import HOUSE_VARIANTS, house_look
from obj.rock.rock import SMALL_ROCK_OBJECT, boulder_look
from obj.scenery.scenery import (
    CROP_VARIANTS,
    SCENERY_VARIANTS,
    SHADOW_ANCHORS,
    Scenery,
    load_world_art,
)
from obj.tree.tree import tree_variant
from world_editor.world_data import (
    GRID_HEIGHT,
    GRID_WIDTH,
    HALF_TILE_HEIGHT,
    HALF_TILE_WIDTH,
    WATER_FRAME_COUNT,
    ground_family,
    is_water_ground,
    tile_reference_key,
    water_frame_asset,
)


CHUNK_SIZE = 512
MAX_CHUNKS = 110
SHADOW_REACH = (310, 210)  # no shadow falls farther than this from its tile
VOID_COLOR = "#080707"
EMPTY_TILE_COLOR = "#0d0c0b"
# Higher ground spills over the edges of lower ground.
FADE_ORDER = {
    "sea_deep": 0,
    "sea": 1,
    "reef": 2,
    "sea_shallow": 3,
    "river": 3,
    "sand": 4,
    "rock": 5,
    "plaza": 6,
    "road": 7,
    "grass": 8,
    "jungle_floor": 9,
}
SURF_GROUND = frozenset(("sea", "sea_shallow", "reef"))
# Small things lying about, by kind of ground: (picture, tiles out of 1000).
LITTER = {
    "grass": (("tuft", 45), ("leaves", 30), ("pebbles", 16), ("bones", 3)),
    "jungle_floor": (("leaves", 90), ("tuft", 45), ("pebbles", 12), ("bones", 5)),
    "road": (("pebbles", 45), ("leaves", 22), ("tuft", 14), ("bones", 3)),
    "sand": (("pebbles", 14), ("tuft", 10), ("bones", 4)),
    "rock": (("pebbles", 60), ("tuft", 25), ("bones", 8)),
    "plaza": (("leaves", 14), ("pebbles", 10), ("tuft", 10)),
}
LITTER_PICTURES = 2
# Tile sides in the order of the edge pictures, with the tile beyond each.
SIDES = ((0, -1), (1, 0), (0, 1), (-1, 0))


# Colors of the overview map.
OVERVIEW_VOID = (22, 18, 16)
OVERVIEW_OLD_GROUND = (78, 68, 54)
OVERVIEW_GROUND = {
    "sea_deep": (16, 28, 34),
    "sea": (26, 44, 50),
    "sea_shallow": (52, 74, 70),
    "reef": (48, 62, 58),
    "river": (38, 62, 64),
    "old_water": (38, 56, 62),
    "sand": (134, 114, 82),
    "road": (98, 76, 50),
    "plaza": (104, 94, 80),
    "rock": (82, 78, 70),
    "grass": (58, 60, 32),
    "jungle_floor": (42, 44, 26),
    "field_soil": (74, 54, 36),
    "fallow": (58, 40, 26),
    "paddy": (60, 70, 44),
    "dock_x": (92, 68, 46),
    "dock_y": (92, 68, 46),
}
OVERVIEW_TREE = (30, 36, 20)
OVERVIEW_HOUSE = (150, 108, 62)
OVERVIEW_WALL = (84, 54, 34)
OVERVIEW_ROCK = (112, 108, 98)
OVERVIEW_CROPS = {
    "rice_green": (70, 78, 38),
    "rice_gold": (132, 106, 58),
    "taro": (82, 58, 48),
}
ROCK_SCENERY = frozenset(
    (
        "mountain_large",
        "mountain_medium",
        "mountain_small",
        "crag",
        "crag_small",
        "cave",
    )
)


def build_overview(world):
    """A small picture of the whole world, one pixel for each tile."""
    tiles = world["tiles"]
    image = pygame.Surface((len(tiles[0]), len(tiles)))
    marks = []
    for grid_y, row in enumerate(tiles):
        for grid_x, tile in enumerate(row):
            if tile["tree"]:
                color = OVERVIEW_TREE
            elif tile["ground"] is None:
                color = OVERVIEW_VOID
            else:
                color = OVERVIEW_GROUND.get(
                    ground_family(tile["ground"]), OVERVIEW_OLD_GROUND
                )
            image.set_at((grid_x, grid_y), color)
            if tile["object"] is not None:
                marks.append((grid_x, grid_y, tile["object"]))
    for grid_x, grid_y, name in marks:
        size = (1, 1)
        if name in HOUSE_VARIANTS:
            color, size = OVERVIEW_HOUSE, HOUSE_VARIANTS[name]["footprint"]
        elif name in OVERVIEW_CROPS:
            color = OVERVIEW_CROPS[name]
        elif name == "waterfall":
            continue
        elif name in SCENERY_VARIANTS:
            color = OVERVIEW_ROCK if name in ROCK_SCENERY else OVERVIEW_WALL
            size = (SCENERY_VARIANTS[name]["footprint"],) * 2
        elif name in ("rock", "small_rock"):
            color = OVERVIEW_ROCK
        else:
            continue
        image.fill(color, ((grid_x, grid_y), size))
    return image


def tile_center(grid_x, grid_y):
    return (
        (grid_x - grid_y) * HALF_TILE_WIDTH + GRID_HEIGHT * HALF_TILE_WIDTH,
        (grid_x + grid_y + 1) * HALF_TILE_HEIGHT,
    )


def tiles_in_rect(rect, inside_only=True):
    """Yield (x, y) of the tiles centered in a world rectangle, back to front."""
    first_sum = math.ceil(rect.top / HALF_TILE_HEIGHT) - 1
    last_sum = math.floor(rect.bottom / HALF_TILE_HEIGHT) - 1
    first_gap = math.ceil(rect.left / HALF_TILE_WIDTH) - GRID_HEIGHT
    last_gap = math.floor(rect.right / HALF_TILE_WIDTH) - GRID_HEIGHT
    for total in range(first_sum, last_sum + 1):
        start = first_gap + ((first_gap + total) & 1)
        for gap in range(start, last_gap + 1, 2):
            grid_x = (total + gap) // 2
            grid_y = total - grid_x
            if not inside_only or (
                0 <= grid_x < GRID_WIDTH and 0 <= grid_y < GRID_HEIGHT
            ):
                yield grid_x, grid_y


def litter_at(grid_x, grid_y, family):
    """Which bit of litter lies on a tile, as a picture name, or None."""
    pick = (grid_x * 73856093 ^ grid_y * 19349663 ^ (grid_x * grid_y + 7) * 83492791)
    pick = (pick ^ (pick >> 13)) & 0xFFFFFF
    chance = pick % 1000
    for name, share in LITTER.get(family, ()):
        if chance < share:
            return f"litter_{name}_{(pick // 1000) % LITTER_PICTURES}"
        chance -= share
    return None


class GroundPainter:
    def __init__(self, get_tile_image, scenery=None):
        self.get_tile_image = get_tile_image
        self.scenery = scenery or Scenery()
        self.world = None
        self.chunks = OrderedDict()
        self._wet_chunks = {}
        self._edges = [load_world_art(f"edge_{side}.png") for side in range(4)]
        self._surf = [
            [load_world_art(f"surf_{side}_{frame}.png") for frame in range(3)]
            for side in range(4)
        ]
        self._spill_cache = {}
        self._shadows = {}
        # Stains and worn patches on the scale of the land. The picture repeats
        # without a seam and is exactly as large as a chunk.
        self._mottling = load_world_art("mottling.png").convert()
        self._litter = {
            f"litter_{name}_{i}": load_world_art(f"litter_{name}_{i}.png")
            for name in {name for kinds in LITTER.values() for name, _ in kinds}
            for i in range(LITTER_PICTURES)
        }

    def forget(self):
        self.chunks.clear()
        self._wet_chunks.clear()

    def forget_tile(self, grid_x, grid_y):
        """Repaint the chunks around a tile that was edited."""
        center_x, center_y = tile_center(grid_x, grid_y)
        near = pygame.Rect(0, 0, 2 * SHADOW_REACH[0], 2 * SHADOW_REACH[1])
        near.center = (center_x, center_y)
        for key in list(self.chunks):
            area = pygame.Rect(
                key[0] * CHUNK_SIZE, key[1] * CHUNK_SIZE, CHUNK_SIZE, CHUNK_SIZE
            )
            if area.colliderect(near):
                del self.chunks[key]
                self._wet_chunks.pop(key[:2], None)

    def draw(self, surface, world, view, water_frame=0):
        """Paint the part of the world inside view at the surface's top left."""
        if world is not self.world:
            self.world = world
            self.forget()
        frame = water_frame % WATER_FRAME_COUNT
        columns = range(view.left // CHUNK_SIZE, (view.right - 1) // CHUNK_SIZE + 1)
        rows = range(view.top // CHUNK_SIZE, (view.bottom - 1) // CHUNK_SIZE + 1)
        visible = [(column, row) for row in rows for column in columns]
        for column, row in visible:
            surface.blit(
                self._chunk(column, row, frame),
                (column * CHUNK_SIZE - view.left, row * CHUNK_SIZE - view.top),
            )
        # Paint one upcoming chunk per frame, so that waves and walking never
        # have to wait for many new chunks at once.
        ahead = [(c, r, f) for f in range(WATER_FRAME_COUNT) for c, r in visible]
        ahead += [
            (column, row, frame)
            for row in range(rows.start - 1, rows.stop + 1)
            for column in range(columns.start - 1, columns.stop + 1)
        ]
        for column, row, later in ahead:
            if self._key(column, row, later) not in self.chunks:
                self._chunk(column, row, later)
                break
        while len(self.chunks) > MAX_CHUNKS:
            self.chunks.popitem(last=False)

    def _key(self, column, row, frame):
        # Chunks without water look the same in every frame.
        return (column, row, frame if self._wet_chunks.get((column, row), True) else 0)

    def _chunk(self, column, row, frame):
        key = self._key(column, row, frame)
        chunk = self.chunks.get(key)
        if chunk is None:
            chunk, wet = self._paint(column, row, frame)
            self._wet_chunks[(column, row)] = wet
            key = self._key(column, row, frame)
            self.chunks[key] = chunk
        self.chunks.move_to_end(key)
        return chunk

    def shows_water(self, x, y):
        """Whether water, and not the ragged bank over it, is seen at a place."""
        if self.world is None:
            return True
        wet = 0
        for step_x, step_y in ((0, 0), (-6, 0), (6, 0), (0, -3), (0, 3)):
            at_x, at_y = round(x) + step_x, round(y) + step_y
            chunk = self._chunk(at_x // CHUNK_SIZE, at_y // CHUNK_SIZE, 0)
            red, _green, blue, _ = chunk.get_at((at_x % CHUNK_SIZE, at_y % CHUNK_SIZE))
            wet += blue > red
        return wet >= 3

    def _ground(self, grid_x, grid_y):
        # Beyond the edge the last tile carries on, so the world has no rim.
        row = self.world["tiles"][max(0, min(GRID_HEIGHT - 1, grid_y))]
        return row[max(0, min(GRID_WIDTH - 1, grid_x))]["ground"]

    def _spill(self, reference, side):
        """A neighbor's ground, fading out from one side of the tile."""
        key = (tile_reference_key(reference), side)
        if key not in self._spill_cache:
            image = self.get_tile_image(reference).convert_alpha()
            image.blit(
                self._edges[side], (0, 0), special_flags=pygame.BLEND_RGBA_MULT
            )
            self._spill_cache[key] = image
        return self._spill_cache[key]

    def _paint_shadows(self, chunk, left, top):
        """Lay down the shadows and trodden earth of everything that stands here."""
        dark = pygame.Surface(chunk.get_size(), pygame.SRCALPHA)
        area = pygame.Rect(left, top, CHUNK_SIZE, CHUNK_SIZE)
        for grid_x, grid_y in tiles_in_rect(
            area.inflate(2 * SHADOW_REACH[0], 2 * SHADOW_REACH[1])
        ):
            tile = self.world["tiles"][grid_y][grid_x]
            name, target, how = None, dark, pygame.BLEND_RGBA_MAX
            if tile["tree"]:
                name = tree_variant(grid_x, grid_y, ground_family(tile["ground"]))
            elif tile["object"] == SMALL_ROCK_OBJECT:
                name = boulder_look(grid_x, grid_y)
            elif tile["object"] in HOUSE_VARIANTS:
                name = house_look(tile["object"], (grid_x, grid_y))
                target, how = chunk, 0
            if name not in SHADOW_ANCHORS:
                continue
            if name not in self._shadows:
                self._shadows[name] = load_world_art(f"{name}_ground.png")
            x, y = tile_center(grid_x, grid_y)
            anchor_x, anchor_y = SHADOW_ANCHORS[name]
            target.blit(
                self._shadows[name],
                (x - left - anchor_x, y - top - anchor_y),
                special_flags=how,
            )
        # Shadows that overlap are no darker than one, as under a real forest.
        chunk.blit(dark, (0, 0))

    def _paint(self, column, row, frame):
        left, top = column * CHUNK_SIZE, row * CHUNK_SIZE
        chunk = pygame.Surface((CHUNK_SIZE, CHUNK_SIZE)).convert()
        chunk.fill(VOID_COLOR)
        area = pygame.Rect(left, top, CHUNK_SIZE, CHUNK_SIZE).inflate(60, 40)
        wet = False
        for grid_x, grid_y in tiles_in_rect(area, inside_only=False):
            ground = self._ground(grid_x, grid_y)
            center_x, center_y = tile_center(grid_x, grid_y)
            center = (center_x - left, center_y - top)
            if ground is None:
                if 0 <= grid_x < GRID_WIDTH and 0 <= grid_y < GRID_HEIGHT:
                    pygame.draw.polygon(
                        chunk,
                        EMPTY_TILE_COLOR,
                        (
                            (center[0], center[1] - HALF_TILE_HEIGHT),
                            (center[0] + HALF_TILE_WIDTH, center[1]),
                            (center[0], center[1] + HALF_TILE_HEIGHT),
                            (center[0] - HALF_TILE_WIDTH, center[1]),
                        ),
                    )
                continue
            water = is_water_ground(ground)
            if water:
                wet = True
                ground = water_frame_asset(ground, frame + grid_x + grid_y * 2)
            image = self.get_tile_image(ground)
            rect = image.get_rect(center=center)
            chunk.blit(image, rect)
            family = ground_family(ground)
            level = FADE_ORDER.get(family)
            if level is not None:
                for side, (step_x, step_y) in enumerate(SIDES):
                    other = self._ground(grid_x + step_x, grid_y + step_y)
                    other_family = ground_family(other)
                    other_level = FADE_ORDER.get(other_family)
                    if other_level is None or other_level <= level:
                        continue
                    if is_water_ground(other):
                        other = water_frame_asset(other, frame)
                    elif family in SURF_GROUND:
                        chunk.blit(self._surf[side][frame], rect)
                    chunk.blit(self._spill(other, side), rect)
            if 0 <= grid_x < GRID_WIDTH and 0 <= grid_y < GRID_HEIGHT:
                overlay = self.world["tiles"][grid_y][grid_x]["overlay"]
                if overlay is not None:
                    image = self.get_tile_image(overlay)
                    chunk.blit(image, image.get_rect(center=center))
        chunk.blit(self._mottling, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        for grid_x, grid_y in tiles_in_rect(area):
            tile = self.world["tiles"][grid_y][grid_x]
            if tile["overlay"] is None:
                name = litter_at(grid_x, grid_y, ground_family(tile["ground"]))
                if name is not None:
                    center_x, center_y = tile_center(grid_x, grid_y)
                    image = self._litter[name]
                    chunk.blit(
                        image, image.get_rect(center=(center_x - left, center_y - top))
                    )
        self._paint_shadows(chunk, left, top)
        # Crops are taller than a tile, so they go on after all the soil.
        for grid_x, grid_y in tiles_in_rect(area.inflate(40, 60)):
            crop = self.world["tiles"][grid_y][grid_x].get("object")
            if crop in CROP_VARIANTS:
                center_x, center_y = tile_center(grid_x, grid_y)
                self.scenery.draw(chunk, (center_x - left, center_y - top), crop)
        return chunk, wet
