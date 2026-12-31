"""The banded storage chest."""

from obj.interior.prop import InteriorProp


# The tools and supplies stored in the cottage chest. Taking them puts them in
# the INV pack, where clicking a belt slot and then the pack item equips them.
CHEST_LOOT = (
    {
        "name": "Pickaxe",
        "count": 1,
        "description": "A miner's pickaxe. Good for breaking stone.",
        "icon": "assets/HUD/pickaxe.png",
    },
    {
        "name": "Axe",
        "count": 1,
        "description": "A hand axe. Good for chopping trees.",
        "icon": "assets/HUD/axe.png",
    },
    {
        "name": "Hoe",
        "count": 1,
        "description": "An iron hoe. Good for working the soil.",
        "icon": "assets/HUD/hoe.png",
    },
    {
        "name": "Spinach Seeds",
        "count": 5,
        "description": "Plant them in tilled soil.",
        "icon": "assets/items/spinach_seeds.png",
    },
    {
        "name": "Watering Can",
        "count": 1,
        "description": "An empty watering can. Refill it at the river.",
        "icon": "assets/HUD/watering can.png",
        "filled": False,
        "water_charges": 0,
    },
)


class Chest(InteriorProp):
    """An iron-bound chest tucked into a corner."""

    sprite = "chest"
    height = 58
    footprint = (1, 1)
    blocks = True
