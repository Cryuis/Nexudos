"""Paint and export isometric worlds using the project's individual tile assets."""

import sys
from pathlib import Path

import pygame


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from obj.fence.fence import FENCE_VARIANTS, Fence
from obj.house.house import (
    HOUSE_VARIANTS,
    House,
    collision_tiles,
)
from obj.player_tent.player_tent import PlayerTent
from obj.pr_dummy.pr_dummy import (
    PRACTICE_DUMMY_ASSET,
    PracticeDummy,
)
from obj.rock.rock import (
    ROCK_ASSET,
    ROCK_OBJECT,
    ROCK_OBJECTS,
    SMALL_ROCK_OBJECT,
    Rock,
    rock_collision_tiles,
)
from obj.scenery.scenery import (
    CROP_VARIANTS,
    SCENERY_VARIANTS,
    Scenery,
    scenery_tiles,
)
from obj.statue.statue import STATUE_VARIANTS, Statue
from obj.tent.tent import TENT_VARIANTS, Tent
from obj.terrain.terrain import GroundPainter, build_overview, tiles_in_rect
from obj.tree.tree import TREE_ASSET, Tree, tree_variant
from obj.weed.weed import WEED_OBJECT, Weed, weed_variant
from world_editor.world_data import (
    GRID_HEIGHT,
    GRID_WIDTH,
    HALF_TILE_HEIGHT,
    HALF_TILE_WIDTH,
    OUTDOOR_2_ATLAS_ASSET,
    OUTDOOR_2_ATLAS_HEIGHT,
    OUTDOOR_2_ATLAS_WIDTH,
    OUTDOOR_ATLAS_ASSET,
    OUTDOOR_ATLAS_HEIGHT,
    OUTDOOR_ATLAS_WIDTH,
    OUTDOOR_TILE_HEIGHT,
    OUTDOOR_TILE_WIDTH,
    PLAYER_TENT_OBJECT,
    PROJECT_ROOT as DATA_ROOT,
    WORLD_PATH,
    ground_family,
    load_tile_image,
    load_world,
    new_world,
    save_world,
    tile_reference_key,
)


MAP_WIDTH = (GRID_WIDTH + GRID_HEIGHT) * HALF_TILE_WIDTH
MAP_HEIGHT = (GRID_WIDTH + GRID_HEIGHT) * HALF_TILE_HEIGHT
SIDEBAR_WIDTH = 320
MAP_VIEW_WIDTH = 960
WINDOW_HEIGHT = 720
WINDOW_WIDTH = MAP_VIEW_WIDTH + SIDEBAR_WIDTH
MAP_VIEW_RECT = pygame.Rect(0, 0, MAP_VIEW_WIDTH, WINDOW_HEIGHT)
PAN_STEP = 40
FAST_PAN_STEP = 400
PAN_KEYS = {
    pygame.K_LEFT: (-1, 0),
    pygame.K_RIGHT: (1, 0),
    pygame.K_UP: (0, -1),
    pygame.K_DOWN: (0, 1),
}
PALETTE_COLUMNS = 3
PALETTE_CELL_HEIGHT = 68
PALETTE_GAP = 6


class WorldEditor:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
        pygame.display.set_caption(
            "World Editor | Left-click: paint/select | Right-click: erase | Ctrl+S: export"
        )
        self.clock = pygame.time.Clock()
        # Holds just the visible part of the map.
        self.map_surface = pygame.Surface((MAP_VIEW_WIDTH, WINDOW_HEIGHT)).convert()
        self.overview = None
        self.camera_x = 0
        self.camera_y = 0
        self.panning = False
        self.title_font = pygame.font.SysFont("arial", 22, bold=True)
        self.font = pygame.font.SysFont("arial", 15)
        self.small_font = pygame.font.SysFont("arial", 12)

        self.sidebar_x = MAP_VIEW_WIDTH
        self.palette_search_rect = pygame.Rect(
            self.sidebar_x + 16,
            104,
            288,
            24,
        )
        self.palette_search = ""
        self.search_focused = False
        self.palette_area = pygame.Rect(self.sidebar_x + 16, 134, 288, 264)
        self.export_button = pygame.Rect(self.sidebar_x + 16, 456, 288, 36)
        self.load_button = pygame.Rect(self.sidebar_x + 16, 500, 288, 36)
        self.clear_button = pygame.Rect(self.sidebar_x + 16, 544, 288, 36)
        self.palette_scroll = 0
        self.tile_images = {}
        self.tree = Tree()
        self.rock = Rock()
        self.weed = Weed()
        self.practice_dummy = PracticeDummy()
        self.fence = Fence()
        self.statue = Statue()
        self.house = House()
        self.tent = Tent(sheet=self.fence.sheet)
        self.player_tent = PlayerTent(self.tent.images["tent"])
        self.scenery = Scenery()
        self.ground_painter = GroundPainter(self.get_tile_image, self.scenery)
        self.palette = self.load_palette()
        self.selected_index = next(
            (
                index
                for index, item in enumerate(self.palette)
                if item["layer"] == "ground"
            ),
            None,
        )
        self.world = load_world()
        self.center_camera()
        self.hover_tile = None
        self.status = f"Export writes {WORLD_PATH.name}; main.py loads it on startup."

    def load_palette(self):
        tile_directory = DATA_ROOT / "assets" / "tiles"
        palette = [
            {
                "asset": TREE_ASSET,
                "name": "Tree (blocks)",
                "layer": "tree",
                "image": self.tree.preview_image,
            },
            {
                "asset": ROCK_OBJECT,
                "name": "Rock (blocks)",
                "layer": "object",
                "image": self.rock.preview_image,
            },
            {
                "asset": SMALL_ROCK_OBJECT,
                "name": "Small rock (blocks)",
                "layer": "object",
                "image": self.rock.small_preview_image,
            },
            {
                "asset": WEED_OBJECT,
                "name": "Weeds (decorative)",
                "layer": "object",
                "image": self.weed.preview_image,
            },
            {
                "asset": PRACTICE_DUMMY_ASSET,
                "name": "Practice dummy",
                "layer": "practice_dummy",
                "image": self.practice_dummy.preview_image,
            },
        ]
        for variant_name, spec in FENCE_VARIANTS.items():
            palette.append(
                {
                    "asset": variant_name,
                    "name": spec["label"],
                    "layer": "object",
                    "image": self.fence.preview_images[variant_name],
                }
            )
        for variant_name, spec in STATUE_VARIANTS.items():
            palette.append(
                {
                    "asset": variant_name,
                    "name": spec["label"],
                    "layer": "object",
                    "image": self.statue.preview_images[variant_name],
                }
            )
        for variant_name, spec in TENT_VARIANTS.items():
            palette.append(
                {
                    "asset": variant_name,
                    "name": spec["label"],
                    "layer": "object",
                    "image": self.tent.preview_images[variant_name],
                }
            )
        for variant_name, spec in HOUSE_VARIANTS.items():
            palette.append(
                {
                    "asset": variant_name,
                    "name": spec["label"],
                    "layer": "object",
                    "image": self.house.preview_images[variant_name],
                }
            )
        for variant_name, spec in SCENERY_VARIANTS.items():
            palette.append(
                {
                    "asset": variant_name,
                    "name": spec["label"],
                    "layer": "object",
                    "image": self.scenery.preview_image(variant_name),
                }
            )
        palette.append(
            {
                "asset": PLAYER_TENT_OBJECT,
                "name": "Player tent (enterable)",
                "layer": "object",
                "image": self.player_tent.preview_image,
            }
        )
        for asset_path in sorted(tile_directory.rglob("*.png")):
            if asset_path == DATA_ROOT / ROCK_ASSET:
                continue
            if asset_path.stat().st_size > 2_000_000:
                continue
            if asset_path.stem.endswith(("_f1", "_f2")):
                continue  # Later frames of an animated water tile.
            image = pygame.image.load(str(asset_path)).convert_alpha()
            if image.get_width() > 256 or image.get_height() > 256:
                continue

            relative_path = asset_path.relative_to(DATA_ROOT).as_posix()
            name = asset_path.stem
            layer = (
                "overlay"
                if name.lower().startswith(("wall_", "object_", "prop_"))
                else "ground"
            )
            palette.append(
                {
                    "asset": relative_path,
                    "name": name,
                    "layer": layer,
                    "image": self.get_tile_image(relative_path),
                }
            )

        atlases = (
            (
                OUTDOOR_ATLAS_ASSET,
                OUTDOOR_ATLAS_WIDTH,
                OUTDOOR_ATLAS_HEIGHT,
                "outdoor",
            ),
            (
                OUTDOOR_2_ATLAS_ASSET,
                OUTDOOR_2_ATLAS_WIDTH,
                OUTDOOR_2_ATLAS_HEIGHT,
                "outdoor 2",
            ),
        )
        for atlas_asset, atlas_width, atlas_height, label in atlases:
            for row in range(atlas_height // OUTDOOR_TILE_HEIGHT):
                for column in range(atlas_width // OUTDOOR_TILE_WIDTH):
                    asset = {
                        "asset": atlas_asset,
                        "rect": [
                            column * OUTDOOR_TILE_WIDTH,
                            row * OUTDOOR_TILE_HEIGHT,
                            OUTDOOR_TILE_WIDTH,
                            OUTDOOR_TILE_HEIGHT,
                        ],
                    }
                    image = self.get_tile_image(asset)
                    if pygame.mask.from_surface(image).count() < 12:
                        continue
                    palette.append(
                        {
                            "asset": asset,
                            "name": f"{label} {column + 1},{row + 1}",
                            "layer": "ground",
                            "image": image,
                        }
                    )
        return palette

    def get_tile_image(self, asset_path):
        cache_key = tile_reference_key(asset_path)
        if cache_key not in self.tile_images:
            self.tile_images[cache_key] = load_tile_image(asset_path)
        return self.tile_images[cache_key]

    def camera_limits(self):
        return (
            max(0, MAP_WIDTH - MAP_VIEW_WIDTH),
            max(0, MAP_HEIGHT - WINDOW_HEIGHT),
        )

    def clamp_camera(self, camera_x, camera_y):
        limit_x, limit_y = self.camera_limits()
        return (
            max(0, min(limit_x, round(camera_x))),
            max(0, min(limit_y, round(camera_y))),
        )

    def center_camera(self):
        self.camera_x, self.camera_y = self.clamp_camera(
            (MAP_WIDTH - MAP_VIEW_WIDTH) / 2,
            (MAP_HEIGHT - WINDOW_HEIGHT) / 2,
        )

    def pan_camera(self, delta_x, delta_y):
        self.camera_x, self.camera_y = self.clamp_camera(
            self.camera_x + delta_x,
            self.camera_y + delta_y,
        )

    def tile_center(self, grid_x, grid_y):
        return (
            (grid_x - grid_y) * HALF_TILE_WIDTH
            + GRID_HEIGHT * HALF_TILE_WIDTH,
            (grid_x + grid_y + 1) * HALF_TILE_HEIGHT,
        )

    @staticmethod
    def is_inside_grid(grid_x, grid_y):
        return 0 <= grid_x < GRID_WIDTH and 0 <= grid_y < GRID_HEIGHT

    def pick_tile(self, screen_x, screen_y):
        if not MAP_VIEW_RECT.collidepoint(screen_x, screen_y):
            return None
        screen_x += self.camera_x
        screen_y += self.camera_y
        gap = screen_x / HALF_TILE_WIDTH - GRID_HEIGHT
        total = screen_y / HALF_TILE_HEIGHT - 1
        near_x, near_y = round((total + gap) / 2), round((total - gap) / 2)
        candidates = sorted(
            (
                (near_x + offset_x, near_y + offset_y)
                for offset_x in (-1, 0, 1)
                for offset_y in (-1, 0, 1)
            ),
            key=lambda tile: (tile[0] + tile[1], tile[1]),
            reverse=True,
        )
        for grid_x, grid_y in candidates:
            if not self.is_inside_grid(grid_x, grid_y):
                continue
            center_x, center_y = self.tile_center(grid_x, grid_y)
            if (
                abs(screen_x - center_x) / HALF_TILE_WIDTH
                + abs(screen_y - center_y) / HALF_TILE_HEIGHT
                <= 1
            ):
                return grid_x, grid_y
        return None

    def palette_rect(self, index):
        cell_width = (
            self.palette_area.width
            - PALETTE_GAP * (PALETTE_COLUMNS - 1)
        ) // PALETTE_COLUMNS
        row, column = divmod(index, PALETTE_COLUMNS)
        return pygame.Rect(
            self.palette_area.x + column * (cell_width + PALETTE_GAP),
            self.palette_area.y
            + row * (PALETTE_CELL_HEIGHT + PALETTE_GAP)
            - self.palette_scroll,
            cell_width,
            PALETTE_CELL_HEIGHT,
        )

    def max_palette_scroll(self):
        palette_indices = self.filtered_palette_indices()
        rows = (len(palette_indices) + PALETTE_COLUMNS - 1) // PALETTE_COLUMNS
        content_height = rows * (PALETTE_CELL_HEIGHT + PALETTE_GAP)
        return max(0, content_height - self.palette_area.height)

    def filtered_palette_indices(self):
        query = self.palette_search.strip().casefold()
        if not query:
            return list(range(len(self.palette)))
        matches = []
        for index, item in enumerate(self.palette):
            searchable_text = (
                f"{item['name']} {item['layer']} {item['asset']}".casefold()
            )
            if query in searchable_text:
                matches.append(index)
        return matches

    def palette_index_at(self, position):
        for display_index, palette_index in enumerate(
            self.filtered_palette_indices()
        ):
            if self.palette_rect(display_index).collidepoint(position):
                return palette_index
        return None

    def clear_footprint_objects_at(self, grid_x, grid_y):
        """Remove buildings whose footprint covers the tile being repainted."""
        for anchor_y, row in enumerate(self.world["tiles"]):
            for anchor_x, tile in enumerate(row):
                variant = tile.get("object")
                if variant in HOUSE_VARIANTS:
                    covered = collision_tiles(anchor_x, anchor_y, variant)
                elif variant in SCENERY_VARIANTS:
                    covered = scenery_tiles(anchor_x, anchor_y, variant)
                else:
                    continue
                if (grid_x, grid_y) in covered:
                    tile["object"] = None
                    self.ground_painter.forget_tile(anchor_x, anchor_y)

    def house_placement_is_clear(self, grid_x, grid_y, variant="house"):
        """Return whether a cottage can fit without covering another object."""
        footprint = set(collision_tiles(grid_x, grid_y, variant))
        for anchor_y, row in enumerate(self.world["tiles"]):
            for anchor_x, tile in enumerate(row):
                world_object = tile.get("object")
                if world_object is None or (anchor_x, anchor_y) == (grid_x, grid_y):
                    continue
                if world_object in HOUSE_VARIANTS:
                    if footprint.intersection(
                        collision_tiles(anchor_x, anchor_y, world_object)
                    ):
                        return False
                elif world_object in ROCK_OBJECTS:
                    if footprint.intersection(
                        rock_collision_tiles(anchor_x, anchor_y, world_object)
                    ):
                        return False
                elif (anchor_x, anchor_y) in footprint:
                    return False

        return all(
            (tile_x, tile_y) == (grid_x, grid_y)
            or not (
                self.world["tiles"][tile_y][tile_x]["tree"]
                or self.world["tiles"][tile_y][tile_x]["practice_dummy"]
            )
            for tile_x, tile_y in footprint
        )

    def rock_placement_is_clear(self, grid_x, grid_y, rock_object):
        footprint = set(rock_collision_tiles(grid_x, grid_y, rock_object))
        for tile_x, tile_y in footprint:
            if not (0 <= tile_x < GRID_WIDTH and 0 <= tile_y < GRID_HEIGHT):
                return False
            tile = self.world["tiles"][tile_y][tile_x]
            if (tile_x, tile_y) != (grid_x, grid_y) and (
                tile["tree"]
                or tile["practice_dummy"]
                or tile.get("object") is not None
            ):
                return False

        for anchor_y, row in enumerate(self.world["tiles"]):
            for anchor_x, tile in enumerate(row):
                world_object = tile.get("object")
                if (anchor_x, anchor_y) == (grid_x, grid_y):
                    continue
                if world_object in HOUSE_VARIANTS:
                    other_footprint = set(
                        collision_tiles(anchor_x, anchor_y, world_object)
                    )
                elif world_object in ROCK_OBJECTS:
                    other_footprint = set(
                        rock_collision_tiles(anchor_x, anchor_y, world_object)
                    )
                else:
                    continue
                if footprint.intersection(other_footprint):
                    return False
        return True

    def paint_tile(self, location):
        if location is None or self.selected_index is None:
            return
        grid_x, grid_y = location
        selected = self.palette[self.selected_index]
        selected_rock = (
            selected["layer"] == "object"
            and selected["asset"] in ROCK_OBJECTS
        )
        if selected_rock and not self.rock_placement_is_clear(
            grid_x,
            grid_y,
            selected["asset"],
        ):
            self.status = "Clear the rock footprint before placing it."
            return
        if selected["layer"] in ("tree", "practice_dummy", "object") and not selected_rock:
            for anchor_y, row in enumerate(self.world["tiles"]):
                for anchor_x, tile in enumerate(row):
                    world_object = tile.get("object")
                    if world_object not in ROCK_OBJECTS:
                        continue
                    if (
                        (grid_x, grid_y) != (anchor_x, anchor_y)
                        and (grid_x, grid_y)
                        in rock_collision_tiles(anchor_x, anchor_y, world_object)
                    ):
                        self.status = "That tile is inside a rock's solid base."
                        return
        if selected["layer"] == "object" and selected["asset"] in HOUSE_VARIANTS:
            for tile_x, tile_y in collision_tiles(
                grid_x, grid_y, selected["asset"]
            ):
                if not (0 <= tile_x < GRID_WIDTH and 0 <= tile_y < GRID_HEIGHT):
                    self.status = "House does not fit inside the map."
                    return
            if not self.house_placement_is_clear(
                grid_x, grid_y, selected["asset"]
            ):
                self.status = "Clear the house footprint before placing it."
                return
        if selected["layer"] == "object" and selected["asset"] in SCENERY_VARIANTS:
            for tile_x, tile_y in scenery_tiles(grid_x, grid_y, selected["asset"]):
                if not self.is_inside_grid(tile_x, tile_y):
                    self.status = "That does not fit inside the map."
                    return
                tile = self.world["tiles"][tile_y][tile_x]
                if (tile_x, tile_y) != (grid_x, grid_y) and (
                    tile["tree"] or tile["practice_dummy"] or tile["object"]
                ):
                    self.status = "Clear the ground before placing it."
                    return
        if selected["layer"] in ("tree", "practice_dummy", "object"):
            self.clear_footprint_objects_at(grid_x, grid_y)
        tile = self.world["tiles"][grid_y][grid_x]
        if selected["layer"] in ("tree", "practice_dummy"):
            tile["tree"] = selected["layer"] == "tree"
            tile["practice_dummy"] = selected["layer"] == "practice_dummy"
            tile["object"] = None
        elif selected["layer"] == "object":
            tile["object"] = selected["asset"]
            tile["tree"] = False
            tile["practice_dummy"] = False
        else:
            tile[selected["layer"]] = selected["asset"]
        self.ground_painter.forget_tile(grid_x, grid_y)

    def erase_tile(self, location):
        if location is None:
            return
        grid_x, grid_y = location
        self.clear_footprint_objects_at(grid_x, grid_y)
        self.world["tiles"][grid_y][grid_x] = {
            "ground": None,
            "overlay": None,
            "tree": False,
            "practice_dummy": False,
            "object": None,
        }
        self.ground_painter.forget_tile(grid_x, grid_y)

    def export_world(self):
        try:
            save_world(self.world)
        except (OSError, ValueError) as error:
            self.status = f"Export failed: {error}"
        else:
            self.status = f"Exported {WORLD_PATH.name}."

    def load_exported_world(self):
        try:
            self.world = load_world()
        except (OSError, ValueError) as error:
            self.status = f"Load failed: {error}"
        else:
            self.status = f"Loaded {WORLD_PATH.name}."

    def overview_rect(self):
        scale = min(
            (MAP_VIEW_WIDTH - 40) / GRID_WIDTH, (WINDOW_HEIGHT - 40) / GRID_HEIGHT
        )
        rect = pygame.Rect(0, 0, round(GRID_WIDTH * scale), round(GRID_HEIGHT * scale))
        rect.center = MAP_VIEW_RECT.center
        return rect

    def jump_from_overview(self, position):
        """Move the camera to the spot clicked on the whole-map view."""
        rect = self.overview_rect()
        if rect.collidepoint(position):
            center = self.tile_center(
                (position[0] - rect.left) * GRID_WIDTH / rect.width,
                (position[1] - rect.top) * GRID_HEIGHT / rect.height,
            )
            self.camera_x, self.camera_y = self.clamp_camera(
                center[0] - MAP_VIEW_WIDTH / 2, center[1] - WINDOW_HEIGHT / 2
            )
        self.overview = None

    def handle_event(self, event):
        if event.type == pygame.QUIT:
            return False
        if self.overview is not None:
            if event.type == pygame.MOUSEBUTTONDOWN:
                self.jump_from_overview(event.pos)
            elif event.type == pygame.KEYDOWN and event.key in (
                pygame.K_TAB,
                pygame.K_ESCAPE,
            ):
                self.overview = None
            return True
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                if self.search_focused:
                    self.search_focused = False
                else:
                    return False
            elif event.key == pygame.K_s and event.mod & pygame.KMOD_CTRL:
                self.export_world()
            elif event.key == pygame.K_TAB:
                self.overview = build_overview(self.world)
            elif self.search_focused:
                if event.key == pygame.K_BACKSPACE:
                    self.palette_search = self.palette_search[:-1]
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.search_focused = False
                elif event.unicode and event.unicode.isprintable():
                    self.palette_search += event.unicode
                self.palette_scroll = 0
            elif event.key == pygame.K_l:
                self.load_exported_world()
            elif event.key == pygame.K_n:
                self.world = new_world()
                self.status = "Started a new empty world."
            elif event.key in PAN_KEYS:
                delta_x, delta_y = PAN_KEYS[event.key]
                step = FAST_PAN_STEP if event.mod & pygame.KMOD_SHIFT else PAN_STEP
                self.pan_camera(delta_x * step, delta_y * step)
        elif event.type == pygame.MOUSEWHEEL:
            if self.palette_area.collidepoint(pygame.mouse.get_pos()):
                self.palette_scroll = max(
                    0,
                    min(
                        self.max_palette_scroll(),
                        self.palette_scroll
                        - event.y * (PALETTE_CELL_HEIGHT + PALETTE_GAP),
                    ),
                )
            elif MAP_VIEW_RECT.collidepoint(pygame.mouse.get_pos()):
                shift_held = bool(pygame.key.get_mods() & pygame.KMOD_SHIFT)
                if shift_held:
                    self.pan_camera(-event.y * PAN_STEP, 0)
                else:
                    self.pan_camera(0, -event.y * PAN_STEP)
        elif event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 2:
                self.panning = True
            elif event.button == 1:
                if self.palette_search_rect.collidepoint(event.pos):
                    self.search_focused = True
                elif self.export_button.collidepoint(event.pos):
                    self.search_focused = False
                    self.export_world()
                elif self.load_button.collidepoint(event.pos):
                    self.search_focused = False
                    self.load_exported_world()
                elif self.clear_button.collidepoint(event.pos):
                    self.search_focused = False
                    self.world = new_world()
                    self.status = "Started a new empty world."
                elif self.palette_area.collidepoint(event.pos):
                    self.search_focused = False
                    index = self.palette_index_at(event.pos)
                    if index is not None:
                        self.selected_index = index
                else:
                    self.search_focused = False
                    self.paint_tile(self.pick_tile(*event.pos))
            elif event.button == 3:
                self.search_focused = False
                self.erase_tile(self.pick_tile(*event.pos))
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 2:
            self.panning = False
        elif event.type == pygame.MOUSEMOTION:
            if self.panning:
                self.pan_camera(-event.rel[0], -event.rel[1])
            self.hover_tile = self.pick_tile(*event.pos)
        return True

    def draw_map(self):
        surface = self.map_surface
        view = pygame.Rect(
            self.camera_x, self.camera_y, MAP_VIEW_WIDTH, WINDOW_HEIGHT
        )

        def to_view(grid_x, grid_y):
            center_x, center_y = self.tile_center(grid_x, grid_y)
            return center_x - view.left, center_y - view.top

        def outline(center):
            return [
                (center[0], center[1] - HALF_TILE_HEIGHT),
                (center[0] + HALF_TILE_WIDTH, center[1]),
                (center[0], center[1] + HALF_TILE_HEIGHT),
                (center[0] - HALF_TILE_WIDTH, center[1]),
            ]

        self.ground_painter.draw(surface, self.world, view)
        for grid_x, grid_y in tiles_in_rect(view.inflate(60, 40)):
            pygame.draw.polygon(
                surface, "#514b45", outline(to_view(grid_x, grid_y)), width=1
            )
        if self.hover_tile is not None:
            pygame.draw.polygon(
                surface, "#c4a66e", outline(to_view(*self.hover_tile)), width=2
            )

        drawables = []
        # Wide enough for the largest mountain to reach in from outside.
        reach = pygame.Rect(
            view.left - 480, view.top - 260, view.width + 960, view.height + 760
        )
        for grid_x, grid_y in tiles_in_rect(reach):
            tile = self.world["tiles"][grid_y][grid_x]
            ground_position = to_view(grid_x, grid_y)
            depth = (grid_x + grid_y, grid_x)
            if tile["tree"]:
                kind = tree_variant(grid_x, grid_y, ground_family(tile["ground"]))
                drawables.append((*depth, "tree", ground_position, kind or ""))
            if tile["practice_dummy"]:
                drawables.append((*depth, "practice_dummy", ground_position, ""))
            world_object = tile.get("object")
            if world_object is None or world_object in CROP_VARIANTS:
                continue
            width = height = 1
            if world_object in HOUSE_VARIANTS:
                width, height = HOUSE_VARIANTS[world_object]["footprint"]
            elif world_object in SCENERY_VARIANTS:
                width = height = SCENERY_VARIANTS[world_object]["footprint"]
            drawables.append(
                (
                    grid_x + grid_y + (width + height) / 2 - 1,
                    grid_x + (width - 1) / 2,
                    world_object,
                    ground_position,
                    str(weed_variant(grid_x, grid_y))
                    if world_object == WEED_OBJECT
                    else f"{grid_x},{grid_y}",
                )
            )

        for _, _, drawable_type, ground_position, kind in sorted(drawables):
            if drawable_type == "tree":
                self.tree.draw(surface, ground_position, variant=kind or None)
            elif drawable_type in SCENERY_VARIANTS:
                self.scenery.draw(surface, ground_position, drawable_type)
            elif drawable_type in ROCK_OBJECTS:
                self.rock.draw(
                    surface,
                    ground_position,
                    drawable_type,
                    tuple(map(int, kind.split(","))),
                )
            elif drawable_type == WEED_OBJECT:
                self.weed.draw(surface, ground_position, int(kind))
            elif drawable_type == "practice_dummy":
                self.practice_dummy.draw(surface, ground_position)
            elif drawable_type in FENCE_VARIANTS:
                self.fence.draw(
                    surface,
                    ground_position,
                    variant=drawable_type,
                )
            elif drawable_type in STATUE_VARIANTS:
                self.statue.draw(
                    surface,
                    ground_position,
                    variant=drawable_type,
                )
            elif drawable_type in TENT_VARIANTS:
                self.tent.draw(
                    surface,
                    ground_position,
                    variant=drawable_type,
                )
            elif drawable_type in HOUSE_VARIANTS:
                self.house.draw(
                    surface,
                    ground_position,
                    variant=drawable_type,
                    tile=tuple(map(int, kind.split(","))),
                )
            elif drawable_type == PLAYER_TENT_OBJECT:
                # Draw the hut solid so the palette preview matches the game;
                # the interior only appears in play while the player is in it.
                self.player_tent.draw(surface, ground_position)

        self.screen.blit(surface, MAP_VIEW_RECT.topleft)
        if self.overview is not None:
            rect = self.overview_rect()
            pygame.draw.rect(self.screen, "#111012", MAP_VIEW_RECT)
            self.screen.blit(pygame.transform.scale(self.overview, rect.size), rect)
            pygame.draw.rect(self.screen, "#c4a66e", rect, width=2)

    def draw_palette(self):
        self.screen.fill("#211f20", (self.sidebar_x, 0, SIDEBAR_WIDTH, WINDOW_HEIGHT))
        pygame.draw.line(
            self.screen,
            "#514b45",
            (self.sidebar_x, 0),
            (self.sidebar_x, WINDOW_HEIGHT),
            2,
        )
        self.screen.blit(
            self.title_font.render("WORLD EDITOR", True, "#e5d2a3"),
            (self.sidebar_x + 16, 16),
        )
        self.screen.blit(
            self.small_font.render("Left-click: select / paint", True, "#d0c8b7"),
            (self.sidebar_x + 16, 52),
        )
        self.screen.blit(
            self.small_font.render(
                "Right-click: erase | Ctrl+S: export",
                True,
                "#d0c8b7",
            ),
            (self.sidebar_x + 16, 70),
        )
        self.screen.blit(
            self.small_font.render(
                "Tab: whole map | Shift+arrows: move faster",
                True,
                "#a9a092",
            ),
            (self.sidebar_x + 16, 88),
        )

        pygame.draw.rect(self.screen, "#111012", self.palette_search_rect)
        pygame.draw.rect(
            self.screen,
            "#c4a66e" if self.search_focused else "#514b45",
            self.palette_search_rect,
            width=1,
        )
        search_text = (
            self.palette_search
            if self.palette_search
            else "Search tiles and objects..."
        )
        search_color = "#eee5d2" if self.palette_search else "#8c8579"
        search_surface = self.small_font.render(search_text, True, search_color)
        old_clip = self.screen.get_clip()
        self.screen.set_clip(self.palette_search_rect.inflate(-12, -2))
        self.screen.blit(
            search_surface,
            (self.palette_search_rect.x + 7, self.palette_search_rect.y + 6),
        )
        self.screen.set_clip(old_clip)

        pygame.draw.rect(self.screen, "#111012", self.palette_area)
        visible_indices = self.filtered_palette_indices()
        old_clip = self.screen.get_clip()
        self.screen.set_clip(self.palette_area)
        for display_index, palette_index in enumerate(visible_indices):
            tile = self.palette[palette_index]
            rectangle = self.palette_rect(display_index)
            if (
                rectangle.bottom < self.palette_area.top
                or rectangle.top > self.palette_area.bottom
            ):
                continue
            selected = palette_index == self.selected_index
            pygame.draw.rect(
                self.screen,
                "#393531" if selected else "#292726",
                rectangle,
            )
            pygame.draw.rect(
                self.screen,
                "#c4a66e" if selected else "#514b45",
                rectangle,
                width=2 if selected else 1,
            )
            self.screen.blit(
                tile["image"],
                tile["image"].get_rect(
                    center=(rectangle.centerx, rectangle.y + 27)
                ),
            )
            label = self.small_font.render(tile["name"], True, "#ddd5c5")
            self.screen.blit(
                label,
                label.get_rect(
                    center=(rectangle.centerx, rectangle.bottom - 11)
                ),
            )
        if not visible_indices:
            no_matches = self.small_font.render(
                "No matching items",
                True,
                "#a9a092",
            )
            self.screen.blit(
                no_matches,
                no_matches.get_rect(center=self.palette_area.center),
            )
        self.screen.set_clip(old_clip)

        if self.selected_index is not None:
            selected = self.palette[self.selected_index]
            selected_text = (
                f"Selected: {selected['name']} "
                f"({selected['layer'].replace('_', ' ')})"
            )
        else:
            selected_text = "No tile images found."
        self.screen.blit(
            self.small_font.render(selected_text, True, "#e5d2a3"),
            (self.sidebar_x + 16, 408),
        )
        self.screen.blit(
            self.small_font.render(self.status, True, "#d0c8b7"),
            (self.sidebar_x + 16, 428),
        )

        self.draw_button(self.export_button, "EXPORT WORLD (Ctrl+S)")
        self.draw_button(self.load_button, "LOAD EXPORTED WORLD (L)")
        self.draw_button(self.clear_button, "NEW EMPTY WORLD (N)")

    def draw_button(self, rectangle, label):
        pygame.draw.rect(self.screen, "#393531", rectangle)
        pygame.draw.rect(self.screen, "#8f7955", rectangle, width=1)
        text = self.font.render(label, True, "#eee5d2")
        self.screen.blit(text, text.get_rect(center=rectangle.center))

    def draw(self):
        self.draw_map()
        self.draw_palette()
        pygame.display.flip()

    def run(self):
        running = True
        try:
            while running:
                delta_seconds = min(self.clock.tick(60) / 1000.0, 0.05)
                self.practice_dummy.update(delta_seconds)
                tree = getattr(self, "tree", None)
                if tree is not None:
                    updater = getattr(tree, "update", None)
                    if callable(updater):
                        updater(delta_seconds)
                for event in pygame.event.get():
                    running = self.handle_event(event) and running
                self.draw()
        except KeyboardInterrupt:
            pass
        finally:
            pygame.quit()


def main():
    WorldEditor().run()


if __name__ == "__main__":
    main()
