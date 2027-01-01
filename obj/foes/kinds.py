"""What hunts on the island, and how strong each of them is."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Kind:
    key: str  # assets/char/foes/<key>.png
    name: str
    health: int
    damage: int
    speed: float  # pixels a second; the player walks 100
    sight: float  # how many tiles away it notices somebody
    rest: float  # seconds between two attacks
    swing: float  # how long one attack takes
    gold: tuple
    experience: int
    blood: tuple
    eyes: tuple  # how they shine in the dark
    stride: float = 44.0  # pixels walked in one cycle of steps
    steady: bool = False  # light blows do not stop it
    undead: bool = False  # falls to dust when the sun rises


KINDS = {
    kind.key: kind
    for kind in (
        Kind("wolf", "Lobo (Wolf)", 62, 8, 128, 9, 1.15, 0.56, (3, 9), 12,
             (122, 18, 14), (255, 206, 84), stride=70),
        Kind("werewolf", "Taong-Lobo (Werewolf)", 190, 12, 122, 13, 1.25, 0.66, (18, 36), 45,
             (122, 18, 14), (255, 170, 40), stride=72, steady=True),
        Kind("aswang", "Aswang", 110, 12, 112, 13, 1.05, 0.60, (14, 28), 34,
             (96, 10, 26), (255, 50, 34), stride=54, undead=True),
        Kind("zombie", "Bangkay (Walking Dead)", 80, 8, 40, 22, 1.5, 0.90, (4, 12), 15,
             (74, 46, 22), (255, 112, 40), stride=34, undead=True),
        Kind("zombie_old", "Lumang Bangkay (Old Dead)", 100, 10, 34, 22, 1.7, 0.95, (6, 14), 18,
             (70, 52, 34), (255, 128, 60), stride=34, undead=True),
    )
}


@dataclass(frozen=True)
class Den:
    """Where a pack lives. The places are those of the map."""

    place: str  # how the place's name in world.json begins
    wolves: int
    turned: int  # how many of them become werewolves at night
    aswang: int  # how many come out at night


DENS = (
    Den("Lumang Tore", 3, 1, 0),
    Den("Lumang Templo", 3, 1, 1),
    Den("Gubat", 4, 3, 2),
)
