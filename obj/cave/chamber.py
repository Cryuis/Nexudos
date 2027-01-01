"""What the hall of portals and the first place of Act 1 have in common.

Both are walked through like the rooms of a house, so they answer the same
questions as obj.house.interior.HouseInterior does.
"""

from world_editor.world_data import (
    GRID_HEIGHT,
    HALF_TILE_HEIGHT,
    HALF_TILE_WIDTH,
    new_world,
)


def tile_center(grid_x, grid_y):
    return (
        (grid_x - grid_y) * HALF_TILE_WIDTH + GRID_HEIGHT * HALF_TILE_WIDTH,
        (grid_x + grid_y + 1) * HALF_TILE_HEIGHT,
    )


class Chamber:
    shop = "portals"  # not the player's own, so nothing can be set down here
    chest_piece = station_piece = bed_piece = None
    seen_whole = False  # whether the camera holds still to show all of it
    has_daylight = False
    picture_rect = None  # the camera stays inside this part of the world
    origin = (0, 0)

    def __init__(self):
        self.world = new_world()
        self.draw_origin = (0, 0)
        self.time = 0.0
        self.viewer = (0.0, 0.0)  # where the player stands
        self.open_tiles = set()
        self.pieces = []  # things to click
        self.exits = frozenset()
        self.spawn_tile = self.door_tile = self.origin

    def to_world_tile(self, local_tile):
        return self.origin[0] + local_tile[0], self.origin[1] + local_tile[1]

    def is_blocked(self, grid_x, grid_y):
        return (grid_x, grid_y) not in self.open_tiles

    def _on_surface(self, point):
        return round(point[0] - self.draw_origin[0]), round(point[1] - self.draw_origin[1])

    # ---- what only houses have ---------------------------------------------
    def set_placed(self, pieces):
        pass

    def chest_rect(self):
        return None

    station_rect = bed_rect = bed_tile = station_tile = chest_rect

    # ---- clicking and drawing ----------------------------------------------
    def _piece_rect(self, piece):
        return piece["rect"]

    def service_at(self, position):
        for piece in self.pieces:
            rect = piece["rect"]
            if not rect.collidepoint(position):
                continue
            spot = int(position[0] - rect.left), int(position[1] - rect.top)
            if piece["shape"].get_at(spot)[3] > 60:
                return piece
        return None

    def draw_backdrop(self, surface):
        """Everything that always lies behind the player."""

    def draw_walls(self, surface):
        pass

    def draw_furnishings(self, surface, player_position, before_player):
        pass

    def draw_firelight(self, surface):
        pass

    def labels(self, hovered):
        """Name plates to show, as (name, text, place in the world)."""
        return ()
