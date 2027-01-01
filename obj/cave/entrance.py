"""The mouth of the cave on the island, and the short way into it."""

CAVE_OBJECT = "cave"
# Counted from the tile the cave is placed on. Its mouth is on the lower left side.
DOOR = (2, 5)
PATH = ((2, 5), (2, 6))
EXIT = (2, 8)


def cave_door_tile(grid_x, grid_y):
    return grid_x + DOOR[0], grid_y + DOOR[1]


def cave_path_tiles(grid_x, grid_y):
    """The tiles under the cave that can be walked on."""
    return {(grid_x + x, grid_y + y) for x, y in PATH}


def cave_exit_tile(grid_x, grid_y):
    return grid_x + EXIT[0], grid_y + EXIT[1]
