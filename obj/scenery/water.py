"""Wading: the player sinks to the shins or knees, splashes, and drips afterwards."""

import math
import random

import pygame

# How far below the surface the feet are, in pixels. Deeper water cannot be entered.
WADING_DEPTH = {"sea_shallow": 9, "river": 14, "old_water": 14}
WADING_PACE = 0.62  # walking speed in water
SINK_SPEED = 80.0  # pixels a second, going in and coming out
STEP_LENGTH = 17.0  # pixels walked between two splashes
DRIP_SECONDS = 3.5  # how long the feet stay wet on land
RING_COLOR = (168, 196, 194)
DROP_COLORS = ((196, 214, 212), (150, 184, 188), (116, 158, 168))
PRINT_COLOR = (14, 16, 18)
SUBMERGED_ALPHA = 62
PHASES = 12


def wading_depth(family):
    return WADING_DEPTH.get(family, 0)


class Mark:
    """A ring on the water or a wet footprint on the ground, in world pixels."""

    __slots__ = ("x", "y", "age", "life", "size", "kind")

    def __init__(self, x, y, life, size, kind="ring"):
        self.x, self.y, self.life, self.size, self.kind = x, y, life, size, kind
        self.age = 0.0


class Wading:
    def __init__(self):
        self.depth = 0.0  # how deep the player stands now
        self.marks = []
        self.walked = 0.0
        self.still = 0.0
        self.wet = 0.0
        self.foot = 1
        self.last = None
        self._canvas = None
        self._foam = {}

    def reset(self):
        self.depth, self.wet, self.last = 0.0, 0.0, None
        self.marks.clear()

    def update(self, delta_seconds, position, depth, splash):
        """Follow the player; splash(x, y, count, force) throws up drops."""
        for mark in self.marks:
            mark.age += delta_seconds
        self.marks = [mark for mark in self.marks if mark.age < mark.life]
        x, y = position
        last, self.last = self.last or position, position
        moved = math.hypot(x - last[0], y - last[1])
        if moved > 60:  # carried somewhere else by a door or a boat
            self.reset()
            return
        was = self.depth
        step = SINK_SPEED * delta_seconds
        self.depth += max(-step, min(step, depth - self.depth))
        if was < 2 <= self.depth:
            splash(x, y, 14, 1.25)  # the first foot goes in
            self.marks.append(Mark(x, y, 0.9, 34))
        self.wet = DRIP_SECONDS if self.depth > 2 else max(0.0, self.wet - delta_seconds)
        self.walked += moved
        self.still = 0.0 if moved else self.still + delta_seconds
        if self.walked >= STEP_LENGTH:
            self.walked = 0.0
            self.foot = -self.foot
            side = 4 * self.foot
            if self.depth > 2:
                self.marks.append(Mark(x + side, y, 0.85, 22 + self.depth))
                splash(x + side, y, 7, 0.75 + self.depth / 40)
            elif self.wet > 0:
                self.marks.append(Mark(x + side, y + 1, 2.6 * self.wet / DRIP_SECONDS, 7, "print"))
                splash(x + side, y - 6, 2, 0.25)
        elif self.depth > 2 and self.still > 1.3:
            self.still = 0.0
            self.marks.append(Mark(x, y, 1.5, 30))

    def draw_marks(self, surface, left, top):
        for mark in self.marks:
            t = mark.age / mark.life
            x, y = round(mark.x - left), round(mark.y - top)
            if mark.kind == "print":
                spot = pygame.Surface((mark.size, 4), pygame.SRCALPHA)
                pygame.draw.ellipse(spot, (*PRINT_COLOR, round(120 * (1 - t))), spot.get_rect())
                surface.blit(spot, spot.get_rect(center=(x, y)))
                continue
            wide = round(8 + (mark.size - 8) * t ** 0.7)
            ring = pygame.Surface((wide + 2, wide // 2 + 2), pygame.SRCALPHA)
            pygame.draw.ellipse(
                ring, (*RING_COLOR, round(170 * (1 - t) ** 1.4)), (1, 1, wide, wide // 2), 1 if t > 0.4 else 2
            )
            surface.blit(ring, ring.get_rect(center=(x, y)))

    def draw_figure(self, surface, ground_position, draw, time):
        """Draw the player sunk into the water, with the legs dim below it."""
        sink = round(self.depth)
        if sink <= 0:
            draw(surface, ground_position)
            return
        if self._canvas is None:
            self._canvas = pygame.Surface((260, 260), pygame.SRCALPHA)
        canvas = self._canvas
        canvas.fill((0, 0, 0, 0))
        foot = 130, 190
        draw(canvas, (foot[0], foot[1] + sink))
        # Only the legs go under; tools held out over the water stay clear.
        under = pygame.Rect(foot[0] - 22, foot[1], 44, sink + 14)
        legs = canvas.subsurface(under).copy()
        canvas.fill((0, 0, 0, 0), under)
        legs.fill((120, 170, 190, SUBMERGED_ALPHA), special_flags=pygame.BLEND_RGBA_MULT)
        left, top = round(ground_position[0]) - foot[0], round(ground_position[1]) - foot[1]
        surface.blit(legs, (left + under.left, top + under.top))
        surface.blit(canvas, (left, top))
        # A line of foam where the water closes round the legs.
        wide = 20 + round(1.5 * math.sin(time * 5))
        foam = pygame.Surface((wide + 2, 9), pygame.SRCALPHA)
        pygame.draw.arc(foam, (*DROP_COLORS[0], 190), (1, -1, wide, 9), math.pi, math.tau, 1)
        surface.blit(foam, foam.get_rect(center=(round(ground_position[0]), round(ground_position[1]) + 1)))

    def draw_foam(self, surface, center, size, time):
        """The water moving round something that stands in it."""
        phase = int(time * 7) % PHASES
        key = size, phase
        if key not in self._foam:
            wide, high = size
            foam = pygame.Surface((wide + 26, high + 14), pygame.SRCALPHA)
            for k in range(2):
                t = (phase / PHASES + k * 0.5) % 1.0
                w, h = wide + round(22 * t), high + round(11 * t)
                pygame.draw.ellipse(
                    foam, (*RING_COLOR, round(96 * math.sin(math.pi * min(1, t + 0.15)) * (1 - t * 0.6))),
                    pygame.Rect(0, 0, w, h).move((foam.get_width() - w) // 2, (foam.get_height() - h) // 2), 1,
                )
            self._foam[key] = foam
        foam = self._foam[key]
        surface.blit(foam, foam.get_rect(center=(round(center[0]), round(center[1]))))


def drops(x, y, count, force):
    """(x, y, vx, vy, life, color, size) for a splash."""
    for _ in range(count):
        yield (
            x + random.uniform(-6, 6), y + random.uniform(-2, 2),
            random.uniform(-46, 46) * force, random.uniform(-105, -45) * force,
            random.uniform(0.28, 0.5), random.choice(DROP_COLORS), random.choice((1, 2, 2)),
        )
