"""The land the player can add to the farm, and what each piece asks for.

A field opens at a farming level. Workers clear it in game hours: a day of 24
hours lasts DAY_LENGTH_SECONDS. Change any number here to change the game.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Field:
    key: str
    name: str
    rect: tuple  # left, top, width, height
    level: int  # the farming level that opens it
    gold: int
    planks: int
    hours: int  # game hours the workers need
    sign: tuple  # where its sign stands
    words: str
    paddy: bool = False  # always wet, and the only place for rice


FIELDS = {
    field.key: field
    for field in (
        Field("west", "West Field", (34, 143, 12, 14), 3, 1000, 10, 12, (45, 148),
              "Open ground beside your house. Good for long rows of vegetables."),
        Field("pond", "Pond Field", (40, 157, 18, 6), 5, 3000, 25, 24, (50, 157),
              "Low, wet ground. It never needs water, and rice grows only here.", True),
        Field("forest", "Forest Field", (24, 157, 16, 10), 10, 8000, 50, 48, (39, 160),
              "Deep forest soil. Room for a whole orchard."),
    )
}


def holds(field, x, y):
    left, top, width, height = field.rect
    return left <= x < left + width and top <= y < top + height


def hours_words(hours):
    """11.34 hours as "11h 20m"."""
    minutes = max(1, round(hours * 60))
    return f"{minutes // 60}h {minutes % 60:02d}m" if minutes >= 60 else f"{minutes}m"
