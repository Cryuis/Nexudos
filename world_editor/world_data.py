"""Shared world format and asset loading for the editor and game."""

import json
from pathlib import Path
import re

import pygame

from obj.fence.fence import FENCE_VARIANTS
from obj.house.house import HOUSE_VARIANTS
from obj.rock.rock import ROCK_OBJECT, SMALL_ROCK_OBJECT
from obj.scenery.scenery import SCENERY_VARIANTS
from obj.statue.statue import STATUE_VARIANTS
from obj.tent.tent import TENT_VARIANTS
from obj.weed.weed import WEED_OBJECT


PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORLD_PATH = PROJECT_ROOT / "world.json"
WORLD_FORMAT = "nexodus-world"
# Worlds saved before the game had its name still open.
WORLD_FORMATS = (WORLD_FORMAT, "diablo-remake-world")
WORLD_VERSION = 1
OUTDOOR_ATLAS_ASSET = "assets/tiles/outdoor.png"
OUTDOOR_ATLAS_WIDTH = 1601
OUTDOOR_ATLAS_HEIGHT = 4768
OUTDOOR_2_ATLAS_ASSET = "assets/tiles/outdoor_2.png"
OUTDOOR_2_ATLAS_WIDTH = 800
OUTDOOR_2_ATLAS_HEIGHT = 2959
OUTDOOR_TILE_WIDTH = 160
OUTDOOR_TILE_HEIGHT = 80
ATLAS_SIZES = {
    OUTDOOR_ATLAS_ASSET: (OUTDOOR_ATLAS_WIDTH, OUTDOOR_ATLAS_HEIGHT),
    OUTDOOR_2_ATLAS_ASSET: (OUTDOOR_2_ATLAS_WIDTH, OUTDOOR_2_ATLAS_HEIGHT),
}
PLAYER_TENT_OBJECT = "player_tent"
SUPPORTED_WORLD_OBJECTS = (
    frozenset(FENCE_VARIANTS)
    | frozenset(STATUE_VARIANTS)
    | frozenset(TENT_VARIANTS)
    | frozenset(HOUSE_VARIANTS)
    | frozenset(SCENERY_VARIANTS)
    | {PLAYER_TENT_OBJECT}
    | {ROCK_OBJECT}
    | {SMALL_ROCK_OBJECT}
    | {WEED_OBJECT}
)

GRID_WIDTH = 240
GRID_HEIGHT = 195
TILE_WIDTH = 50
TILE_HEIGHT = 25
HALF_TILE_WIDTH = TILE_WIDTH // 2
HALF_TILE_HEIGHT = TILE_HEIGHT // 2

# The compact file format written since the big map. In memory a world always
# has the same shape as before: rows of tile dictionaries.
COMPACT_FILE_VERSION = 2
# Extra information about the map that is kept as it is.
WORLD_DETAILS = ("spawn", "npc_home", "places", "travel", "farm", "village", "shops")

# Every water picture comes in this many frames.
WATER_FRAME_COUNT = 3
RIVER_FRAMES = tuple(f"assets/tiles/water{i}.png" for i in range(1, 4))
WATER_FAMILIES = frozenset(
    ("sea_deep", "sea", "sea_shallow", "reef", "river", "old_water")
)
# Ground that cannot be walked on, besides water.
SOLID_FAMILIES = frozenset(("rock",))
_FAMILY_PATTERN = re.compile(r"assets/tiles/world/(.+?)_\d(?:_f\d)?\.png$")

_SOURCE_IMAGES = {}
_VALID_REFERENCES = set()
_FAMILIES = {}


def ground_family(tile_reference):
    """The kind of ground, such as "sand" or "sea"; None for older tiles."""
    if not isinstance(tile_reference, str):
        return None
    if tile_reference not in _FAMILIES:
        match = _FAMILY_PATTERN.match(tile_reference)
        _FAMILIES[tile_reference] = (
            match.group(1)
            if match
            else "old_water" if tile_reference in RIVER_FRAMES else None
        )
    return _FAMILIES[tile_reference]


def is_water_ground(tile_reference):
    return ground_family(tile_reference) in WATER_FAMILIES


def is_solid_ground(tile_reference):
    return ground_family(tile_reference) in SOLID_FAMILIES


def water_frame_asset(tile_reference, frame):
    """The picture of a water tile in one frame of its animation."""
    frame %= WATER_FRAME_COUNT
    if tile_reference in RIVER_FRAMES:
        return RIVER_FRAMES[frame]
    return f"{tile_reference[:-5]}{frame}.png"


def new_world():
    return {
        "format": WORLD_FORMAT,
        "version": WORLD_VERSION,
        "width": GRID_WIDTH,
        "height": GRID_HEIGHT,
        "tiles": [
            [
                {
                    "ground": None,
                    "overlay": None,
                    "tree": False,
                    "practice_dummy": False,
                    "object": None,
                }
                for _ in range(GRID_WIDTH)
            ]
            for _ in range(GRID_HEIGHT)
        ],
    }


def resolve_tile_path(asset_path):
    if not isinstance(asset_path, str):
        raise ValueError("Tile asset path must be a string.")

    relative_path = Path(asset_path)
    if (
        relative_path.is_absolute()
        or ".." in relative_path.parts
        or relative_path.parts[:2] != ("assets", "tiles")
    ):
        raise ValueError(f"Tile asset must be inside assets/tiles: {asset_path}")

    resolved_path = (PROJECT_ROOT / relative_path).resolve()
    if PROJECT_ROOT not in resolved_path.parents:
        raise ValueError(f"Tile asset must be inside the project: {asset_path}")
    if not resolved_path.is_file():
        raise FileNotFoundError(f"Tile asset does not exist: {asset_path}")
    return resolved_path


def validate_tile_reference(tile_reference):
    """Check a tile reference, remembering the ones that are fine."""
    key = (
        tile_reference_key(tile_reference)
        if isinstance(tile_reference, (str, dict))
        else None
    )
    if key in _VALID_REFERENCES:
        return
    _check_tile_reference(tile_reference)
    _VALID_REFERENCES.add(key)


def _check_tile_reference(tile_reference):
    if isinstance(tile_reference, str):
        resolve_tile_path(tile_reference)
        return

    if not isinstance(tile_reference, dict) or set(tile_reference) != {
        "asset",
        "rect",
    }:
        raise ValueError("Tile reference must be an asset path or atlas crop.")
    atlas_size = ATLAS_SIZES.get(tile_reference["asset"])
    if atlas_size is None:
        raise ValueError(
            "Atlas crops must use one of: " + ", ".join(ATLAS_SIZES) + "."
        )
    atlas_width, atlas_height = atlas_size

    rect = tile_reference["rect"]
    if (
        not isinstance(rect, list)
        or len(rect) != 4
        or any(type(value) is not int for value in rect)
    ):
        raise ValueError("Atlas crop rectangle must contain four integers.")

    x, y, width, height = rect
    if (
        x < 0
        or y < 0
        or width != OUTDOOR_TILE_WIDTH
        or height != OUTDOOR_TILE_HEIGHT
        or x % OUTDOOR_TILE_WIDTH
        or y % OUTDOOR_TILE_HEIGHT
        or x + width > atlas_width
        or y + height > atlas_height
    ):
        raise ValueError("Atlas crop rectangle is outside the outdoor tile grid.")
    resolve_tile_path(tile_reference["asset"])


def tile_reference_key(tile_reference):
    if isinstance(tile_reference, str):
        return tile_reference
    return json.dumps(tile_reference, sort_keys=True, separators=(",", ":"))


def load_tile_image(tile_reference):
    validate_tile_reference(tile_reference)
    asset_path = (
        tile_reference
        if isinstance(tile_reference, str)
        else tile_reference["asset"]
    )
    resolved_path = resolve_tile_path(asset_path)

    if isinstance(tile_reference, str):
        image = pygame.image.load(str(resolved_path)).convert_alpha()
    else:
        if resolved_path not in _SOURCE_IMAGES:
            _SOURCE_IMAGES[resolved_path] = pygame.image.load(
                str(resolved_path)
            ).convert_alpha()
        x, y, width, height = tile_reference["rect"]
        image = _SOURCE_IMAGES[resolved_path].subsurface(
            (x, y, width, height)
        ).copy()
        pixels = pygame.PixelArray(image)
        pixels.replace(
            image.map_rgb((255, 255, 255)),
            image.map_rgb((255, 0, 255)),
        )
        del pixels
        image.set_colorkey((255, 0, 255))

    return pygame.transform.scale(image, (TILE_WIDTH, TILE_HEIGHT))


def validate_world(world):
    if not isinstance(world, dict):
        raise ValueError("World data must be a JSON object.")
    if world.get("format") not in WORLD_FORMATS:
        raise ValueError("World file has an unsupported format.")
    if world.get("version") != WORLD_VERSION:
        raise ValueError(f"World file version must be {WORLD_VERSION}.")
    if world.get("width") != GRID_WIDTH or world.get("height") != GRID_HEIGHT:
        raise ValueError(
            f"World dimensions must be {GRID_WIDTH} by {GRID_HEIGHT}."
        )

    tiles = world.get("tiles")
    if not isinstance(tiles, list) or len(tiles) != GRID_HEIGHT:
        raise ValueError(f"World must contain {GRID_HEIGHT} tile rows.")

    for row in tiles:
        if not isinstance(row, list) or len(row) != GRID_WIDTH:
            raise ValueError(f"Each world row must contain {GRID_WIDTH} tiles.")
        for cell in row:
            if not isinstance(cell, dict):
                raise ValueError("Each tile must contain ground and overlay data.")
            for obstacle in ("tree", "practice_dummy"):
                if obstacle not in cell:
                    cell[obstacle] = False
                elif type(cell[obstacle]) is not bool:
                    raise ValueError(
                        f"Each tile's {obstacle} value must be a boolean."
                    )
            if cell["tree"] and cell["practice_dummy"]:
                raise ValueError(
                    "A tile cannot contain both a tree and a practice dummy."
                )
            world_object = cell.get("object")
            if "object" not in cell:
                cell["object"] = None
            elif world_object is not None:
                if (
                    not isinstance(world_object, str)
                    or world_object not in SUPPORTED_WORLD_OBJECTS
                ):
                    raise ValueError(f"Unsupported world object: {world_object}")
                if cell["tree"] or cell["practice_dummy"]:
                    raise ValueError(
                        "A tile cannot combine an object with a tree or practice dummy."
                    )
            for layer in ("ground", "overlay"):
                tile_reference = cell.get(layer)
                if tile_reference is not None:
                    validate_tile_reference(tile_reference)
    return world


def expand_world(data):
    """Turn a compact map file into rows of tile dictionaries."""
    if data.get("format") not in WORLD_FORMATS:
        raise ValueError("World file has an unsupported format.")
    if data.get("width") != GRID_WIDTH or data.get("height") != GRID_HEIGHT:
        raise ValueError(
            f"World dimensions must be {GRID_WIDTH} by {GRID_HEIGHT}."
        )
    world = new_world()
    tiles = world["tiles"]
    palette = data["palette"]
    if len(data["ground"]) != GRID_HEIGHT or any(
        len(row) != GRID_WIDTH for row in data["ground"]
    ):
        raise ValueError("World ground does not match its dimensions.")
    for tile_row, ground_row in zip(tiles, data["ground"]):
        for tile, index in zip(tile_row, ground_row):
            tile["ground"] = palette[index]
    for x, y, index in data["overlays"]:
        tiles[y][x]["overlay"] = palette[index]
    for x, y in data["trees"]:
        tiles[y][x]["tree"] = True
    for x, y in data["practice_dummies"]:
        tiles[y][x]["practice_dummy"] = True
    for name, places in data["objects"].items():
        for x, y in places:
            tiles[y][x]["object"] = name
    for key in WORLD_DETAILS:
        if key in data:
            world[key] = data[key]
    return world


def compact_world(world):
    """The opposite of expand_world."""
    palette, numbers = [], {}

    def number(reference):
        key = None if reference is None else tile_reference_key(reference)
        if key not in numbers:
            numbers[key] = len(palette)
            palette.append(reference)
        return numbers[key]

    ground, overlays, trees, dummies, objects = [], [], [], [], {}
    for y, row in enumerate(world["tiles"]):
        ground.append([number(tile["ground"]) for tile in row])
        for x, tile in enumerate(row):
            if tile["overlay"] is not None:
                overlays.append([x, y, number(tile["overlay"])])
            if tile["tree"]:
                trees.append([x, y])
            if tile["practice_dummy"]:
                dummies.append([x, y])
            if tile["object"] is not None:
                objects.setdefault(tile["object"], []).append([x, y])
    data = {
        "format": WORLD_FORMAT,
        "version": COMPACT_FILE_VERSION,
        "width": GRID_WIDTH,
        "height": GRID_HEIGHT,
    }
    data.update({key: world[key] for key in WORLD_DETAILS if key in world})
    data.update(
        palette=palette,
        ground=ground,
        overlays=overlays,
        trees=trees,
        practice_dummies=dummies,
        objects=dict(sorted(objects.items())),
    )
    return data


def load_world(path=WORLD_PATH):
    path = Path(path)
    if not path.exists():
        return new_world()

    world = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(world, dict) and world.get("version") == COMPACT_FILE_VERSION:
        try:
            world = expand_world(world)
        except (KeyError, IndexError, TypeError) as error:
            raise ValueError(f"World file is damaged: {error!r}") from error
    return validate_world(world)


def save_world(world, path=WORLD_PATH):
    validate_world(world)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    temporary_path.write_text(
        _compact_text(compact_world(world)),
        encoding="utf-8",
    )
    temporary_path.replace(path)


def _compact_text(data):
    """Write one line per map row, which keeps the file small but diffable."""
    lines = []
    for key, value in data.items():
        if key == "ground":
            rows = ",\n".join(json.dumps(row, separators=(",", ":")) for row in value)
            text = f"[\n{rows}\n]"
        elif key == "objects":
            rows = ",\n".join(
                f"{json.dumps(name)}:{json.dumps(places, separators=(',', ':'))}"
                for name, places in value.items()
            )
            text = f"{{\n{rows}\n}}"
        else:
            text = json.dumps(value, separators=(",", ":"))
        lines.append(f"{json.dumps(key)}:{text}")
    return "{\n" + ",\n".join(lines) + "\n}\n"
