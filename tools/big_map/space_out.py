"""Give every tree and building on the big map its own room.

Trees were planted a tile apart, so their crowns ran together into one green
mass over the houses, cliffs, paths and people. This measures the picture of each
plant where it is drawn. One that covers too much of its neighbours is moved to
the nearest clear tile of the same ground, or taken away. Running it again on a
map that is already spaced out changes nothing.

Towers, signs and torches that stand before a house or hide behind one are moved
aside first, and small crags that poke into a building are taken away.

    python tools/big_map/space_out.py
"""

import os
from pathlib import Path
import random
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pygame

from main import GridGame
from obj.house.house import HOUSE_VARIANTS
from obj.scenery.scenery import CROP_VARIANTS, SCENERY_VARIANTS
from world_editor.world_data import ground_family, is_solid_ground, is_water_ground, save_world

PLANTS = ("bamboo", "banana")
ROCKS = ("mountain", "crag")
# How much of the smaller picture may be covered.
BY_BUILDING, BY_ROCK, BY_PLANT, BY_BUSH = 0.03, 0.10, 0.10, 0.16
CELL = 200


class Room:
    """Pictures already standing, found again by where they are."""

    def __init__(self):
        self.cells = {}

    def around(self, rect):
        for y in range(rect.top // CELL, rect.bottom // CELL + 1):
            for x in range(rect.left // CELL, rect.right // CELL + 1):
                yield x, y

    def add(self, kind, mask, rect):
        entry = kind, mask, rect
        for cell in self.around(rect):
            self.cells.setdefault(cell, []).append(entry)

    def free(self, mask, rect, limits):
        seen = set()
        for cell in self.around(rect):
            for entry in self.cells.get(cell, ()):
                kind, other, place = entry
                if id(entry) in seen or not rect.colliderect(place):
                    continue
                seen.add(id(entry))
                shared = mask.overlap_area(other, (place.x - rect.x, place.y - rect.y))
                if shared > limits[kind] * min(mask.count(), other.count()):
                    return False
        return True


def tidy_buildings(game, picture):
    """Move small things out of the way of houses, and drop crags that touch one."""
    tiles = game.world["tiles"]
    # A mountain that stands on the village wall.
    for x, y in ((87, 58), (193, 105)):
        if tiles[y][x]["object"] == "mountain_small":
            tiles[y][x]["object"] = None

    def standing(*without):
        for y, row in enumerate(tiles):
            for x, tile in enumerate(row):
                name = tile["object"]
                if (x, y) in without or name is None:
                    continue
                if name in HOUSE_VARIANTS or (name in SCENERY_VARIANTS and name not in CROP_VARIANTS):
                    yield x, y, name, *picture(x, y, name)

    def covered(spot, other):
        (mask, rect), (mask_b, rect_b) = spot, other
        if not rect.colliderect(rect_b):
            return 0.0
        shared = mask.overlap_area(mask_b, (rect_b.x - rect.x, rect_b.y - rect.y))
        return shared / min(mask.count(), mask_b.count())

    walls = ("palisade", "gate_post", "ruin", *PLANTS)
    things = list(standing())
    for x, y, name, *spot in things:
        if name != "crag_small":
            continue
        for a, b, other, *place in things:
            limit = 0.9 if other.startswith(("mountain", "crag")) else 0.1
            if (a, b) != (x, y) and not other.startswith(PLANTS) and covered(spot, place) > limit:
                tiles[y][x]["object"] = None
                break
    doors = {(x + i, y + j) for x, y in game.outdoor_house_doors() for i in range(-1, 3) for j in range(-1, 3)}
    for x, y, name, *spot in things:
        if not name.startswith(("guard_tower", "sign_", "torch")) or is_water_ground(tiles[y][x]["ground"]):
            continue
        others = [
            (other, place) for a, b, other, *place in standing((x, y)) if not other.startswith(walls)
        ]
        if max((covered(spot, place) for _, place in others), default=0) <= 0.08:
            continue
        size = SCENERY_VARIANTS[name]["footprint"]
        reach = 6 if name.startswith("sign_") else 9
        family = ground_family(tiles[y][x]["ground"])
        tiles[y][x]["object"] = None
        game.large_objects_world = game._footprint_blocked_tiles = None
        blocked = game.footprint_blocked_tiles()
        for i, j in sorted(
            ((i, j) for i in range(-reach, reach + 1) for j in range(-reach, reach + 1)),
            key=lambda step: step[0] ** 2 + step[1] ** 2,
        ):
            a, b = x + i, y + j
            cells = [(a + m, b + n) for m in range(size) for n in range(size)]
            if name.startswith("sign_"):
                shops = game.world["shops"]
                near = min(shops, key=lambda key: abs(a - shops[key][0] - 1) + abs(b - shops[key][1] - 2))
                if i + j < 0 or name != f"sign_{near}":
                    continue  # behind the hut, or beside somebody else's
            if all(
                cell not in blocked and cell not in doors and tiles[cell[1]][cell[0]]["object"] is None
                and ground_family(tiles[cell[1]][cell[0]]["ground"]) in (family, "grass", "plaza")
                for cell in cells
            ) and max((covered(picture(a, b, name), place) for _, place in others), default=0) <= 0.08:
                for m, n in cells:
                    tiles[n][m]["tree"] = False
                tiles[b][a]["object"] = name
                print(name, (x, y), "moved to", (a, b))
                break
        else:
            tiles[y][x]["object"] = name
            print(name, (x, y), "has nowhere better to go")
    game.large_objects_world = game._footprint_blocked_tiles = None


def main():
    game = GridGame()
    world = game.world
    tiles = world["tiles"]
    masks, room = {}, Room()

    def picture(x, y, name):
        """The solid part of a thing, and where it is drawn."""
        center = game.tile_center(x, y)
        if name == "tree":
            kind = game.tree_kind(x, y)
            image = game.tree.variant_image(kind)
            rect = image.get_rect(midbottom=center)
            rect.y += image.get_height() - game.tree._foot(kind)
        elif name in HOUSE_VARIANTS:
            kind = name, x, y
            image, rect = game.house.image_for(name, (x, y)), game.house.get_rect(center, name, (x, y))
        else:
            kind = name
            image, rect = game.scenery.frames(name)[0], game.scenery.get_rect(center, name)
        if kind not in masks:
            masks[kind] = pygame.mask.from_surface(image, 200)
        return masks[kind], rect

    tidy_buildings(game, picture)
    plants, keep_clear = [], set()
    for y, row in enumerate(tiles):
        for x, tile in enumerate(row):
            name = "tree" if tile["tree"] else tile["object"]
            if name == "tree" or name in PLANTS:
                plants.append((x, y, name))
            elif name in HOUSE_VARIANTS or (name in SCENERY_VARIANTS and name not in CROP_VARIANTS):
                room.add("rock" if name.startswith(ROCKS) else "building", *picture(x, y, name))
    for x, y in game.outdoor_house_doors():
        keep_clear |= {(x + i, y + j) for i in range(-1, 3) for j in range(-1, 3)}

    limits = {
        "tree": dict(building=BY_BUILDING, rock=BY_ROCK, tree=BY_PLANT, bush=BY_BUSH),
        "bush": dict(building=BY_BUILDING, rock=BY_ROCK, tree=BY_BUSH, bush=BY_BUSH),
    }

    def fits(x, y, name):
        return (x, y) not in keep_clear and room.free(
            *picture(x, y, name), limits["tree" if name == "tree" else "bush"]
        )

    dice = random.Random(7)
    dice.shuffle(plants)
    # Trees first; bamboo and bananas fill the gaps. Those already in the clear stay.
    plants.sort(key=lambda plant: plant[2] != "tree")
    crowded = []
    for x, y, name in plants:
        if fits(x, y, name):
            room.add("tree" if name == "tree" else "bush", *picture(x, y, name))
        else:
            crowded.append((x, y, name))
    for x, y, name in crowded:
        tiles[y][x].update({"tree": False} if name == "tree" else {"object": None})
    # Paths, plowed land and buildings are never planted over.
    steps = sorted(
        ((i, j) for i in range(-4, 5) for j in range(-4, 5) if (i, j) != (0, 0)),
        key=lambda step: step[0] ** 2 + step[1] ** 2,
    )
    blocked = game.footprint_blocked_tiles()
    farm = world["farm"]
    moved = 0
    for x, y, name in crowded:
        family = ground_family(tiles[y][x]["ground"])
        for i, j in steps:
            a, b = x + i, y + j
            if not game.is_inside_grid(a, b) or (a, b) in blocked:
                continue
            tile = tiles[b][a]
            if (
                ground_family(tile["ground"]) != family
                or tile["tree"] or tile["object"] or tile["overlay"] or tile["practice_dummy"]
                or is_water_ground(tile["ground"]) or is_solid_ground(tile["ground"])
                or (0 <= a - farm[0] < farm[2] and 0 <= b - farm[1] < farm[3])
                or not fits(a, b, name)
            ):
                continue
            tile.update({"tree": True} if name == "tree" else {"object": name})
            room.add("tree" if name == "tree" else "bush", *picture(a, b, name))
            moved += 1
            break
    save_world(world)
    print(f"{len(plants)} plants: {moved} moved, {len(crowded) - moved} taken away")
    print(sum(t["tree"] for r in tiles for t in r), "trees now")


if __name__ == "__main__":
    main()
