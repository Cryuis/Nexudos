"""The axe, pickaxe, hoe and watering can in the hero's hand.

The hero is drawn with empty hands. This module knows where they are in each
picture, and turns a tool around that point.
"""

import json
import math
from pathlib import Path

import pygame


ROOT = Path(__file__).resolve().parents[2]
# Where the hands are in every picture of the hero, written along with the sheet
# by tools/gothic/hero.py. A swing has (x, y, angle of the tool, hidden by the
# body); pouring and filling have (x, y, hidden). An angle of 0 is right, -90 up.
HANDS = json.loads((ROOT / "assets/char/hero_hands.json").read_text(encoding="utf-8"))
RIGHT_HANDED = frozenset((4, 5, 6, 7))  # facings that swing to the right

# file, grip and head (as parts of the picture's longer side), length in pixels
TOOLS = {
    "axe": ("assets/HUD/axe.png", (0.585, 0.75), (0.31, 0.18), 27),
    "pickaxe": ("assets/HUD/pickaxe.png", (0.29, 0.77), (0.61, 0.25), 28),
    "hoe": ("assets/HUD/hoe.png", (0.13, 0.66), (0.39, 0.12), 32),
}
CAN = ("assets/HUD/watering can.png", (0.59, 0.11), (0.145, 0.37), 15)


class _Picture:
    """A picture that can be drawn turned about its grip."""

    def __init__(self, path, grip, other, size, brighten=1.0):
        image = pygame.image.load(str(ROOT / path))
        if pygame.display.get_surface() is not None:
            image = image.convert_alpha()
        side = max(image.get_size())
        # Work at four times the final size; turning then stays clean.
        reach = math.hypot(grip[0] - other[0], grip[1] - other[1])
        scale = size * 4 / (side * reach)
        image = pygame.transform.smoothscale(
            image, [max(1, round(v * scale)) for v in image.get_size()]
        )
        if brighten > 1:
            extra = round(255 * (brighten - 1))
            light = image.copy()
            light.fill((extra, extra, extra, 255), special_flags=pygame.BLEND_RGBA_MULT)
            image.blit(light, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        self.image = image
        self.grip = tuple(v * side * scale for v in grip)
        self.other = tuple(v * side * scale for v in other)
        self._turned = {}

    def _place(self, point, flip, angle):
        """Where a point of the picture ends up, measured from the middle."""
        width, height = self.image.get_size()
        x, y = point[0] - width / 2, point[1] - height / 2
        if flip:
            x = -x
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        return (x * c + y * s) / 4, (-x * s + y * c) / 4

    def draw(self, surface, hand, flip, angle, alpha=255):
        """Draw with the grip in the hand. Return where the other end is."""
        angle = round(angle / 5) * 5 % 360
        key = (flip, angle)
        if key not in self._turned:
            source = pygame.transform.flip(self.image, True, False) if flip else self.image
            self._turned[key] = pygame.transform.rotozoom(source, angle, 0.25)
        image = self._turned[key]
        grip = self._place(self.grip, flip, angle)
        other = self._place(self.other, flip, angle)
        if alpha < 255:
            image = image.copy()
            image.set_alpha(alpha)
        center = hand[0] - grip[0], hand[1] - grip[1]
        surface.blit(image, image.get_rect(center=(round(center[0]), round(center[1]))))
        return center[0] + other[0], center[1] + other[1]


class HeldTools:
    def __init__(self):
        self.pictures = {name: _Picture(*spec, 1.35) for name, spec in TOOLS.items()}
        self.can = _Picture(*CAN, 1.3)

    @staticmethod
    def is_behind(kind, row, frame):
        """Whether the hero's body hides what he holds."""
        return bool(HANDS[kind][row][frame][-1])

    @staticmethod
    def swing(row, frame, origin):
        """The hand and the angle of the tool, also between two pictures."""
        frames = HANDS["swing"][row]
        first = max(0, min(len(frames) - 1, math.floor(frame)))
        a, b = frames[first], frames[min(first + 1, len(frames) - 1)]
        t = frame - first
        angle = a[2] + ((b[2] - a[2] + 180) % 360 - 180) * t
        x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
        return (origin[0] + x, origin[1] + y), angle

    def draw_swing(self, surface, origin, tool, row, frame):
        picture = self.pictures[tool]
        flip = row in RIGHT_HANDED
        points = math.degrees(
            math.atan2(
                picture.other[1] - picture.grip[1],
                (picture.other[0] - picture.grip[0]) * (-1 if flip else 1),
            )
        )
        if 8 <= frame <= 10:  # a blur trailing the blow
            for back, alpha in ((1.4, 45), (0.7, 85)):
                hand, angle = self.swing(row, frame - back, origin)
                picture.draw(surface, hand, flip, points - angle, alpha)
        hand, angle = self.swing(row, frame, origin)
        return picture.draw(surface, hand, flip, points - angle)

    def draw_can(self, surface, origin, kind, row, frame, tilt):
        flip = row in RIGHT_HANDED
        x, y = HANDS[kind][row][frame][:2]
        hand = origin[0] + x, origin[1] + y
        return self.can.draw(surface, hand, flip, -tilt if flip else tilt)


def draw_pouring(surface, spout, target, elapsed, strength):
    """Water falling from the can's rose onto the soil, and its splashes."""
    for i in range(16):
        t = (elapsed * 2.3 + i * 0.6180) % 1.0
        if (i + 1) / 16 > strength:
            continue
        spread = ((i * 37) % 11 - 5) * 1.5
        x = spout[0] + (target[0] + spread - spout[0]) * t
        y = spout[1] + (target[1] + abs(spread) * 0.3 - spout[1]) * t * t
        color = ((96, 132, 142), (134, 166, 170), (70, 104, 118))[i % 3]
        pygame.draw.line(surface, color, (x, y), (x, y + 3), 2)
    if strength > 0.6:
        for i in range(5):
            t = (elapsed * 3.1 + i * 0.37) % 1.0
            x = target[0] + ((i * 53) % 21 - 10)
            y = target[1] + (i % 3) * 2 - 6 * t * (1 - t) * 4 * 0.5
            pygame.draw.rect(surface, (118, 150, 154), (round(x), round(y), 2, 2))


def draw_ripples(surface, center, elapsed):
    """Rings on the water where the can dips in."""
    for i in range(2):
        t = (elapsed * 1.1 + i * 0.5) % 1.0
        width, height = round(8 + 26 * t), round(4 + 13 * t)
        ring = pygame.Surface((width + 4, height + 4), pygame.SRCALPHA)
        pygame.draw.ellipse(ring, (150, 176, 172, round(150 * (1 - t))), (2, 2, width, height), 2)
        surface.blit(ring, ring.get_rect(center=(round(center[0]), round(center[1]))))
