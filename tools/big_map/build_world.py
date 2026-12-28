"""Lay out the big island in world.json.

Positions are tiles on the 240 x 195 grid laid over the concept picture of the
map. forest.png marks where that picture shows dense forest.

WARNING: this replaces world.json, including anything painted in the editor.

    python tools/big_map/build_world.py
"""

from collections import deque
import math
import os
from pathlib import Path
import random
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import pygame

from obj.house.house import collision_tiles, house_door_tile
from obj.scenery.scenery import SCENERY_VARIANTS, scenery_tiles
from world_editor.world_data import (
    GRID_HEIGHT as H,
    GRID_WIDTH as W,
    is_water_ground,
    new_world,
    save_world,
)

rng = random.Random(1521)
forest = pygame.image.load(str(Path(__file__).with_name("forest.png")))

COAST = [
    (181, 0), (171, 5), (164, 12), (168, 18), (178, 23), (184, 22), (188, 17),
    (197, 18), (202, 26), (210, 28), (210, 33), (201, 37), (194, 41), (199, 46),
    (191, 50), (182, 47), (175, 53), (171, 60), (175, 67), (184, 74), (193, 78),
    (203, 74), (209, 81), (210, 90), (204, 98), (196, 103), (200, 112), (198, 121),
    (188, 124), (183, 120), (184, 112), (178, 107), (170, 108), (165, 111),
    (152, 112), (147, 117), (139, 120), (132, 117), (128, 113), (124, 114),
    (126, 122), (131, 130), (127, 137), (121, 143), (118, 151), (112, 158),
    (103, 164), (92, 167), (84, 163), (72, 162), (62, 166), (52, 173), (44, 180),
    (35, 186), (28, 200), (-5, 200), (-5, -5), (181, -5),
]
ISLANDS = [(207, 157, 19, 13), (167, 172, 12, 7), (216, 60, 11, 7)]
REEFS = [(154, 183, 17, 8), (228, 152, 6, 14), (216, 110, 10, 8), (58, 185, 14, 6),
         (186, 186, 12, 5), (140, 168, 8, 6), (222, 176, 9, 6)]
RIVERS = [
    ([(42, -2), (50, 10), (58, 20), (66, 28), (71, 38), (72, 46), (75, 52), (79, 58),
      (81, 68), (81, 78), (84, 88), (92, 94), (101, 99), (110, 103), (119, 107),
      (126, 114), (134, 123)], 2.4),
    ([(128, 71), (125, 82), (121, 93), (118, 106)], 1.5),
    ([(98, 78), (97, 88), (97, 97)], 1.5),
]
ROADS = [
    [(-1, 159), (14, 159), (26, 152), (34, 143), (45, 139), (60, 140), (70, 139), (73, 132), (84, 126), (94, 121)],
    [(94, 121), (80, 117), (66, 113), (60, 104), (53, 97), (47, 91), (51, 83), (59, 74), (58, 66), (66, 59), (73, 50), (83, 49), (92, 52), (100, 55), (106, 60), (114, 68), (109, 77)],
    [(62, 140), (52, 129), (43, 118), (34, 116), (22, 116), (11, 116), (-1, 116)],
    [(43, 118), (39, 108), (38, 99), (47, 91)],
    [(94, 121), (110, 116), (121, 110), (130, 107), (138, 104), (146, 99), (148, 92), (140, 88), (146, 81), (141, 74), (131, 75), (120, 78), (109, 77)],
    [(138, 104), (145, 109), (162, 108), (170, 104), (177, 93), (185, 85), (180, 74), (168, 62), (161, 53), (164, 44), (178, 38), (181, 29), (173, 21), (163, 10), (163, -1)],
    [(141, 74), (145, 72)],
    [(58, 66), (52, 56), (49, 53)],
    [(51, 83), (43, 77), (36, 73)],
    [(100, 55), (99, 47), (96, 42)],
    [(73, 132), (75, 146), (90, 154), (107, 152), (117, 143)],
]
# x0, y0, x1, y1, crop, soil
FIELDS = [
    (0, 104, 9, 114, "rice_green", "paddy"), (12, 104, 21, 114, "rice_green", "paddy"),
    (24, 101, 35, 112, "rice_green", "paddy"), (45, 101, 56, 109, "rice_gold", "field_soil"),
    (47, 112, 58, 121, "rice_green", "paddy"), (0, 119, 9, 127, "rice_green", "paddy"),
    (12, 119, 19, 127, "taro", "field_soil"), (0, 130, 18, 140, None, "field_soil"),
    (30, 122, 41, 131, "rice_green", "paddy"), (16, 90, 33, 98, "rice_gold", "paddy"),
    (101, 65, 107, 74, "rice_gold", "field_soil"), (90, 70, 97, 76, "rice_green", "paddy"),
    (112, 71, 122, 76, "rice_gold", "field_soil"), (102, 80, 115, 87, "taro", "field_soil"),
    (110, 63, 121, 66, "rice_green", "paddy"),
]
TOWN = [(65, 107), (74, 101), (84, 101), (96, 105), (107, 108), (117, 112), (123, 117),
        (123, 132), (112, 139), (96, 142), (84, 140), (74, 134), (65, 124)]
MOUNTAINS = {
    "mountain_large": [(28, 14), (14, 50), (107, 14), (141, 16), (134, 45), (12, 6), (78, 7), (36, 27)],
    "mountain_medium": [
        (38, 9), (47, 19), (54, 30), (20, 28), (24, 58), (8, 63), (18, 67), (98, 23),
        (115, 22), (90, 31), (121, 32), (111, 34), (84, 20), (152, 20), (159, 29),
        (131, 28), (146, 31), (123, 48), (151, 59), (155, 68), (62, 6), (93, 6), (122, 7),
        (152, 5), (6, 30), (100, 35), (143, 47), (199, 82), (57, 41),
    ],
    "mountain_small": [
        (28, 68), (6, 75), (34, 62), (62, 32), (80, 32), (115, 54), (157, 77), (158, 85),
        (195, 23), (202, 30), (191, 45), (205, 89), (195, 114), (190, 118), (195, 107), (66, 68),
        (73, 74), (89, 60), (74, 84), (63, 42), (4, 42), (30, 40), (45, 42), (135, 57), (155, 41),
        (43, 63), (86, 40), (170, 30), (189, 29),
    ],
}
SEA_ROCKS = {
    "mountain_medium": [(216, 21), (227, 70), (216, 90)],
    "mountain_small": [(221, 173), (42, 171), (60, 187), (225, 78)],
    "crag": [(229, 34), (224, 92), (178, 125), (88, 171), (187, 147), (220, 101), (134, 134), (53, 181)],
    "crag_small": [(221, 97), (186, 129), (196, 127), (203, 118), (48, 184), (84, 173), (129, 170), (232, 60), (213, 170), (161, 124), (176, 182)],
}

world = new_world()
tiles = world["tiles"]
taken = set()      # tiles that something already stands on
reserved = set()   # roads, gates and doorsteps, kept free


def inside(x, y):
    return 0 <= x < W and 0 <= y < H


def pick(name, count, x, y):
    return f"assets/tiles/world/{name}_{rng.randrange(count)}.png"


COUNTS = {"grass": 8, "field_soil": 4, "paddy": 4, "dock_x": 3, "dock_y": 3}


def ground(x, y, name):
    if not inside(x, y):
        return
    if name in ("sea_deep", "sea", "sea_shallow", "reef", "river"):
        tiles[y][x]["ground"] = f"assets/tiles/world/{name}_{rng.randrange(4)}_f0.png"
    else:
        tiles[y][x]["ground"] = pick(name, COUNTS.get(name, 6), x, y)


def kind(x, y):
    name = tiles[y][x]["ground"].split("/")[-1][:-4]
    return name[:-5] if name.endswith("_f0") else name[:-2]


def in_polygon(x, y, points):
    result, j = False, len(points) - 1
    for i, (xi, yi) in enumerate(points):
        xj, yj = points[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            result = not result
        j = i
    return result


def to_line(x, y, points):
    best = 1e9
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        dx, dy = bx - ax, by - ay
        t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
        best = min(best, math.hypot(x - ax - t * dx, y - ay - t * dy))
    return best


_grid = [[random.Random(9 + i * 997 + j).random() for i in range(64)] for j in range(64)]


def wobble(x, y, size):
    x, y = x / size + 5, y / size + 5
    i, j = int(x), int(y)
    a, b = x - i, y - j
    a, b = a * a * (3 - 2 * a), b * b * (3 - 2 * b)
    g = lambda p, q: _grid[q % 64][p % 64]
    return (g(i, j) * (1 - a) + g(i + 1, j) * a) * (1 - b) + (
        g(i, j + 1) * (1 - a) + g(i + 1, j + 1) * a
    ) * b - 0.5


# --- land and sea ---------------------------------------------------------------
land = [[False] * W for _ in range(H)]
for y in range(H):
    for x in range(W):
        u, v = x + 3 * wobble(x, y, 7), y + 3 * wobble(x + 90, y, 7)
        land[y][x] = in_polygon(u, v, COAST) or any(
            ((u - cx) / rx) ** 2 + ((v - cy) / ry) ** 2 < 1 for cx, cy, rx, ry in ISLANDS
        )


def distance_from(test):
    steps = [[None] * W for _ in range(H)]
    queue = deque()
    for y in range(H):
        for x in range(W):
            if test(x, y):
                steps[y][x] = 0
                queue.append((x, y))
    while queue:
        x, y = queue.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if inside(x + dx, y + dy) and steps[y + dy][x + dx] is None:
                steps[y + dy][x + dx] = steps[y][x] + 1
                queue.append((x + dx, y + dy))
    return steps


offshore = distance_from(lambda x, y: land[y][x])
inland = distance_from(lambda x, y: not land[y][x])
for y in range(H):
    for x in range(W):
        w = 5 * wobble(x, y, 9)
        if not land[y][x]:
            depth = offshore[y][x] + w
            name = "sea_shallow" if depth < 4 else "sea" if depth < 15 else "sea_deep"
            if any(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 < 1 + w / 6 for cx, cy, rx, ry in REEFS):
                name = "reef" if wobble(x, y, 3) > -0.18 else "sea_shallow"
            ground(x, y, name)
            continue
        south_beach = 6 if y > 138 else 0
        beach = inland[y][x] < 5 + south_beach + w
        # Cliffs, not beaches, between the coves of the east coast.
        rocky = (183 < x < 212 and 78 < y < 126) or (186 < x < 214 and 14 < y < 36)
        if beach and not (rocky and inland[y][x] > 1):
            ground(x, y, "sand")
        elif forest.get_at((x, y))[0] > 128 or (y < 24 and wobble(x, y, 11) > -0.05):
            ground(x, y, "jungle_floor")
        else:
            ground(x, y, "grass")

for points, width in RIVERS:
    for y in range(H):
        for x in range(W):
            if land[y][x] and to_line(x, y, points) < width + 0.8 * wobble(x, y, 5):
                ground(x, y, "river")


def wet(x, y):
    return inside(x, y) and is_water_ground(tiles[y][x]["ground"])


# --- fields, town square, roads and bridges -----------------------------------------
for x0, y0, x1, y1, crop, soil in FIELDS:
    for y in range(y0, y1):
        for x in range(x0, x1):
            if inside(x, y) and not wet(x, y):
                ground(x, y, soil)
                taken.add((x, y))
                if crop and x not in (x0, x1 - 1) and y not in (y0, y1 - 1):
                    tiles[y][x]["object"] = crop

for y in range(H):
    for x in range(W):
        if in_polygon(x, y, TOWN) and not wet(x, y):
            ground(x, y, "plaza" if to_line(x, y, [(86, 121), (106, 121)]) < 11 + 4 * wobble(x, y, 6) else "road" if wobble(x, y, 6) > 0.12 else "grass")

for points in ROADS:
    for y in range(H):
        for x in range(W):
            distance = to_line(x, y, points)
            if distance < 1.45:
                reserved.add((x, y))
                if (x, y) in taken:
                    tiles[y][x]["object"] = None
                if wet(x, y):
                    ground(x, y, "dock_y")
                elif not in_polygon(x, y, TOWN) or kind(x, y) != "plaza":
                    ground(x, y, "road")
            elif distance < 2.4:
                reserved.add((x, y))


# --- things that stand on the ground ------------------------------------------------
def fits(cells):
    return all(inside(*cell) and cell not in taken and cell not in reserved for cell in cells)


def put(name, x, y, force=False):
    cells = scenery_tiles(x, y, name)
    if not force and not fits(cells):
        return False
    for cx, cy in cells:
        if inside(cx, cy):
            tiles[cy][cx]["tree"] = False
            tiles[cy][cx]["object"] = None
    taken.update(cells)
    tiles[y][x]["object"] = name
    return True


def put_centered(name, x, y):
    half = SCENERY_VARIANTS[name]["footprint"] // 2
    # Nudge it a little when a road or the river is in the way.
    for radius in range(0, 6):
        spots = [(x + dx, y + dy) for dx in range(-radius, radius + 1) for dy in range(-radius, radius + 1) if max(abs(dx), abs(dy)) == radius]
        rng.shuffle(spots)
        for cx, cy in spots:
            cells = scenery_tiles(cx - half, cy - half, name)
            if fits(cells) and not any(kind(*cell) == "river" for cell in cells):
                return put(name, cx - half, cy - half)
    return False


# Waterfalls sit in the river, which runs on below them.
for x, y in ((72, 35), (81, 63), (121, 91), (97, 88)):
    put("waterfall", x - 2, y - 2, force=True)
put("cave", 142, 62, force=True)

placed = 0
for name, spots in MOUNTAINS.items():
    for x, y in spots:
        placed += put_centered(name, x, y)
for name, spots in SEA_ROCKS.items():
    for x, y in spots:
        half = SCENERY_VARIANTS[name]["footprint"] // 2
        put(name, x - half, y - half)

# The edge of the farm plateau, and scree at the feet of the mountains.
for points in ([(85, 66), (86, 74), (88, 82), (94, 88)], [(101, 90), (110, 91), (118, 91)], [(125, 90), (132, 89), (138, 91)], [(104, 60), (96, 62), (88, 66)], [(124, 68), (132, 66), (139, 68)], [(133, 80), (139, 82)]):
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        steps = max(1, round(math.hypot(bx - ax, by - ay) / 2.6))
        for i in range(steps + 1):
            t = i / steps
            x, y = round(ax + (bx - ax) * t), round(ay + (by - ay) * t)
            put(rng.choice(("crag", "crag", "crag_small")), x - 1, y - 1) or put("crag_small", x, y)
for y in range(H):
    for x in range(W):
        if land[y][x] and tiles[y][x]["object"] in ("mountain_large", "mountain_medium", "mountain_small"):
            size = SCENERY_VARIANTS[tiles[y][x]["object"]]["footprint"]
            for dx in range(-1, size + 1):
                for dy in range(-1, size + 1):
                    cx, cy = x + dx, y + dy
                    if inside(cx, cy) and not wet(cx, cy) and (cx, cy) not in reserved and kind(cx, cy) not in ("field_soil", "paddy") and rng.random() < 0.8:
                        ground(cx, cy, "rock")
            for _ in range(4):
                put("crag_small", x + rng.randint(-3, size + 2), y + rng.randint(-3, size + 2))


def wall(points, closed):
    """A palisade that steps from tile to tile, with gates where roads cross."""
    path = []
    ends = list(zip(points, points[1:] + points[:1])) if closed else list(zip(points, points[1:]))
    for (ax, ay), (bx, by) in ends:
        x, y = ax, ay
        while (x, y) != (bx, by):
            path.append((x, y))
            # Move along whichever axis is further behind the straight line.
            if abs(bx - x) * abs(by - ay) >= abs(by - y) * abs(bx - ax) and x != bx:
                x += 1 if bx > x else -1
            else:
                y += 1 if by > y else -1
    path.append(ends[-1][1])
    road = {(x, y) for x, y in path if any(to_line(x, y, points) < 1.6 for points in ROADS)}
    for i, (x, y) in enumerate(path):
        if (x, y) in road or wet(x, y):
            continue
        before, after = path[i - 1], path[(i + 1) % len(path)]
        if before in road or after in road:
            put("gate_post", x, y, force=True)
        else:
            put("palisade_x" if after[1] == y and after != (x, y) or before[1] == y else "palisade_y", x, y, force=True)


wall(TOWN, True)
wall([(37, 96), (44, 92), (52, 88), (60, 85)], False)
wall([(85, 57), (93, 55), (101, 53), (108, 53)], False)
wall([(167, 88), (177, 92), (186, 98), (191, 104)], False)
for x, y in ((67, 105), (118, 113), (119, 130), (97, 137), (75, 130), (67, 121), (84, 102),
             (43, 87), (55, 82), (95, 56), (104, 55), (171, 91), (182, 97), (131, 82)):
    put("guard_tower", x, y)

put("lookout", 85, 106)
put("granary", 106, 111)
for name, x, y in (("stall_red", 88, 117), ("stall_blue", 93, 114), ("stall_red", 98, 115), ("stall_blue", 89, 124), ("stall_red", 95, 125), ("stall_blue", 101, 123)):
    put(name, x, y)
for x, y in ((92, 120), (86, 122), (104, 119), (99, 129), (90, 129)):
    put("torch", x, y)
put("anito", 96, 119, force=True)


def put_house(name, x, y):
    cells = collision_tiles(x, y, name)
    doorway = {(house_door_tile(x, y, name)[0] + dx, house_door_tile(x, y, name)[1] + dy) for dx in range(3) for dy in (-1, 0, 1)}
    if not fits(cells) or any(cell in taken or wet(*cell) for cell in doorway) or any(wet(*cell) for cell in cells):
        return False
    taken.update(cells)
    reserved.update(doorway)
    tiles[y][x]["object"] = name
    return True


def put_house_near(name, x, y, reach=8):
    for radius in range(reach):
        for dx in range(-radius, radius + 1):
            for dy in range(-radius, radius + 1):
                if max(abs(dx), abs(dy)) == radius and put_house(name, x + dx, y + dy):
                    return True
    return False


if not put_house_near("player_house", 78, 124):
    raise SystemExit("No room for the player's house")
houses = 0
spots = [(x, y) for x in range(64, 122) for y in range(100, 140)]
# Fill the town from the wall inwards, so the market square stays open.
spots.sort(key=lambda s: -math.hypot(s[0] + 2 - 95, (s[1] + 2 - 121) * 1.3))
for x, y in spots:
    if in_polygon(x - 1, y - 1, TOWN) and in_polygon(x + 7, y + 5, TOWN) and in_polygon(x, y + 6, TOWN) and in_polygon(x + 6, y, TOWN) and math.hypot(x + 2 - 95, (y + 2 - 121) * 1.2) > 10:
        houses += put_house("kubo" if houses % 3 == 0 else "closed_kubo", x, y)
for name, x, y in (("closed_kubo", 36, 100), ("closed_kubo", 21, 121), ("kubo", 23, 105), ("closed_kubo", 63, 88), ("closed_kubo", 56, 76), ("kubo", 124, 57), ("closed_kubo", 113, 56), ("kubo", 141, 101), ("closed_kubo", 149, 101), ("closed_kubo", 159, 100), ("closed_kubo", 17, 82)):
    houses += put_house_near(name, x, y)

# --- docks and boats ------------------------------------------------------------------
def pier(x0, y0, x1, y1, name):
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if inside(x, y) and wet(x, y):
                ground(x, y, name)
            reserved.add((x, y))


for x, y in ((145, 104), (152, 104)):
    put("boathouse", x, y)
pier(141, 110, 168, 112, "dock_x")
pier(143, 113, 144, 125, "dock_y")
pier(155, 113, 156, 125, "dock_y")
pier(166, 113, 167, 120, "dock_y")
pier(112, 143, 134, 144, "dock_x")
pier(182, 157, 192, 158, "dock_x")
pier(150, 171, 159, 172, "dock_x")
pier(201, 61, 209, 62, "dock_x")
for name, x, y in (("balangay_y", 146, 116), ("balangay_y", 158, 115), ("bangka_y", 169, 115), ("bangka_y", 139, 119), ("balangay_x", 125, 146), ("bangka_x", 122, 139), ("bangka_x", 184, 160), ("bangka_x", 151, 174), ("bangka_x", 203, 64), ("balangay_x", 128, 165), ("balangay_x", 201, 47), ("bangka_x", 187, 60), ("bangka_y", 166, 142), ("bangka_x", 224, 128), ("bangka_y", 178, 8)):
    if all(inside(*c) and wet(*c) for c in scenery_tiles(x, y, name)):
        put(name, x, y)

# --- ruins --------------------------------------------------------------------------------
for x, y, radius in ((49, 52, 6), (34, 72, 5), (96, 40, 6), (207, 150, 6)):
    put("ruin_gate", x - 1, y - 3) or put("ruin_gate", x + 2, y - 2)
    for i in range(22):
        a = math.tau * i / 22
        cx, cy = round(x + math.cos(a) * radius), round(y + math.sin(a) * radius * 0.8)
        if inside(cx, cy) and not wet(cx, cy) and rng.random() < 0.62:
            put("ruin_wall", cx, cy)
    for _ in range(6):
        put("burial_jar", x + rng.randint(-4, 4), y + rng.randint(-3, 3))
    for _ in range(40):
        cx, cy = x + rng.randint(-5, 5), y + rng.randint(-4, 4)
        if inside(cx, cy) and not wet(cx, cy) and (cx, cy) not in taken and kind(cx, cy) != "road":
            ground(cx, cy, "plaza")

# --- places, boats to the islands and the start -----------------------------------------------
world["spawn"] = [93, 128]
world["npc_home"] = [99, 119]
world["places"] = [
    {"name": name, "at": [x, y], "radius": radius}
    for name, x, y, radius in (
        ("Bayan (Town)", 95, 121, 24), ("Daungan (Docks)", 154, 109, 14),
        ("Palayan (Rice Fields)", 24, 114, 26), ("Talampas (Farm Plateau)", 109, 74, 16),
        ("Yungib (Cave)", 145, 71, 6), ("Lumang Tore (Old Tower)", 49, 52, 9),
        ("Lumang Templo (Old Temple)", 96, 40, 9), ("Gubat (Forest Ruins)", 34, 72, 9),
        ("Dalampasigan (South Beach)", 88, 153, 18), ("Look (East Cove)", 168, 60, 12),
        ("Isla ng Guho (Ruin Island)", 207, 157, 19), ("Munting Isla (Little Island)", 167, 172, 13),
        ("Hilagang Isla (North Island)", 216, 60, 12),
    )
]
routes = (
    ((155, 125), (182, 157), "Isla ng Guho", "Daungan"),
    ((134, 143), (150, 171), "Munting Isla", "Bayan"),
    ((166, 120), (201, 61), "Hilagang Isla", "Daungan"),
)
world["travel"] = []
for port, island, there, back in routes:
    # Each landing is one tile before the boarding tile, so nobody sails twice.
    before_port = [port[0], port[1] - 2] if port[0] != 134 else [port[0] - 2, port[1]]
    world["travel"].append({"from": list(port), "to": [island[0] + 2, island[1]], "label": there})
    world["travel"].append({"from": list(island), "to": before_port, "label": back})
for route in world["travel"]:
    x, y = route["from"]
    for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
        if wet(x + dx, y + dy) and put("torch", x + dx, y + dy, force=True):
            break

for x, y in ((102, 131), (105, 131)):
    if (x, y) not in taken:
        tiles[y][x]["practice_dummy"] = True
        taken.add((x, y))

# --- plants -----------------------------------------------------------------------------------
for y in range(H):
    for x in range(W):
        if (x, y) in taken or (x, y) in reserved or wet(x, y) or tiles[y][x]["object"]:
            continue
        name = kind(x, y)
        in_town = in_polygon(x, y, TOWN)
        chance = {"jungle_floor": 0.3, "grass": 0.02 if in_town else 0.055, "sand": 0.016}.get(name, 0)
        if name == "sand" and inland[y][x] > 5:
            chance = 0.05
        if ((x - 109) / 17) ** 2 + ((y - 75) / 13) ** 2 < 1:
            chance *= 0.2  # The plateau is farmland.
        if any(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 < 0.4 for cx, cy, rx, ry in ISLANDS):
            chance = 0.14
        roll = rng.random()
        if roll < chance:
            if name != "sand" and rng.random() < 0.16:
                tiles[y][x]["object"] = rng.choice(("bamboo", "banana"))
            else:
                tiles[y][x]["tree"] = True
        elif roll > 0.965 and name in ("grass", "jungle_floor"):
            tiles[y][x]["object"] = "weed"
        elif not in_town and name in ("grass", "jungle_floor", "sand") and roll > (0.985 if name == "sand" else 0.957):
            tiles[y][x]["object"] = "small_rock"
for x, y in ((55, 128), (52, 133), (44, 128), (47, 134)):
    for _ in range(9):
        cx, cy = x + rng.randint(-3, 3), y + rng.randint(-3, 3)
        if (cx, cy) not in taken and (cx, cy) not in reserved and not tiles[cy][cx]["tree"]:
            tiles[cy][cx]["object"] = "bamboo"

save_world(world)
print(f"{placed} mountains, {houses + 1} houses, {sum(t['tree'] for r in tiles for t in r)} trees")
