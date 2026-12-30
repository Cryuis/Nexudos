"""Hero sprite loading, 8-way facing, and animation rendering."""

import math
from pathlib import Path

import pygame

from animation.char.tools import (
    HeldTools,
    draw_pouring,
    draw_ripples,
)


HERO_SHEET_ASSET = "assets/char/hero.png"

DIRECTION_COUNT = 8
DIRECTION_NAMES = ("s", "sw", "w", "nw", "n", "ne", "e", "se")

# The sheet has one row for every facing, and pictures of 128 x 128 pixels in
# which the hero stands at (64, 116). tools/gothic/hero.py draws it.
CELL = 128
FEET = (64, 116)
# First picture, number of pictures, and the part of the picture that is used.
WHOLE = (0, 0, 128, 128)
MIDDLE = (16, 32, 96, 96)
IDLE_SPEC = (0, 10, MIDDLE)
WALK_SPEC = (10, 8, MIDDLE)
ATTACK_SPEC = (18, 16, WHOLE)
SWING_SPEC = (34, 16, WHOLE)
WATER_SPEC = (50, 6, WHOLE)
REFILL_SPEC = (56, 6, WHOLE)

IDLE_FRAME_COUNT = IDLE_SPEC[1]
IDLE_FRAME_RATE = 10
WALK_FRAME_COUNT = WALK_SPEC[1]
WALK_CYCLE_DISTANCE = 52.0
WALK_FRAME_RATE = 8
WALK_DIRECTION_COUNT = DIRECTION_COUNT
WALK_DIRECTIONS = DIRECTION_NAMES
ATTACK_DIRECTION_COUNT = DIRECTION_COUNT
ATTACK_FRAME_COUNT = ATTACK_SPEC[1]
ATTACK_FRAME_RATE = 28
ATTACK_DURATION = ATTACK_FRAME_COUNT / ATTACK_FRAME_RATE
TILL_FRAME_COUNT = SWING_SPEC[1]
# When each frame of a tool's swing begins: a slow lift, a quick blow, a moment
# with the tool in the wood, and a slow return.
TILL_FRAME_STARTS = (
    0.0, 0.10, 0.19, 0.27, 0.34, 0.40, 0.45, 0.49,
    0.53, 0.56, 0.59, 0.64, 0.76, 0.84, 0.91, 0.96,
)
TILL_IMPACT_TIME = TILL_FRAME_STARTS[10]
TILL_DURATION = 1.0


class PlayerAnimation:
    work_kind = None
    till_tool = None
    impact = False

    def __setattr__(self, name, value):
        super().__setattr__(name, value)
        if name == "animation_frame":
            super().__setattr__("walk_frame", value)
        elif name == "walk_frame":
            super().__setattr__("animation_frame", value)
        elif name == "direction_row":
            super().__setattr__("walk_direction_row", value)
        elif name == "walk_direction_row":
            super().__setattr__("direction_row", value)
    def __init__(self, tile_width, tile_height):
        self.half_tile_width = tile_width // 2
        self.half_tile_height = tile_height // 2

        sheet_path = Path(__file__).resolve().parents[2] / HERO_SHEET_ASSET
        sheet = pygame.image.load(str(sheet_path))
        if pygame.display.get_surface() is not None:
            sheet = sheet.convert_alpha()
        self.sprite_sheet = sheet

        self.idle_sprites, self.idle_anchor = self._load_block(IDLE_SPEC)
        self.walk_sprites, self.walk_anchor = self._load_block(WALK_SPEC)
        self.attack_sprites, self.attack_anchor = self._load_block(ATTACK_SPEC)
        self.till_sprites, self.till_anchor = self._load_block(SWING_SPEC)
        self.water_sprites, self.work_anchor = self._load_block(WATER_SPEC)
        self.refill_sprites, _ = self._load_block(REFILL_SPEC)

        self.direction_row = 0
        self.facing = DIRECTION_NAMES[self.direction_row]
        self.walking = False
        self.idle_elapsed = 0.0
        self.idle_frame = 0
        self.animation_distance = 0.0
        self.animation_frame = 0
        self.attack_remaining = 0.0
        self.attack_frame = None
        self.attack_direction_row = 0
        self.till_remaining = 0.0
        self.till_frame = None
        self.till_direction_row = 0
        self.held_tools = HeldTools()
        self.till_tool = None
        self.impact = False
        self.work_kind = None
        self.work_elapsed = 0.0
        self.work_duration = 1.0
        self.work_row = 0
        self.work_offset = (0, 0)

    def start_work(self, kind, dx, dy, duration):
        """Water a tile ("water") or fill the can ("refill"), facing it."""
        self.stop()
        self.direction_row = self.work_row = self.direction_row_for_delta(dx, dy)
        self.facing = DIRECTION_NAMES[self.work_row]
        self.till_remaining = self.attack_remaining = 0.0
        self.till_frame = self.attack_frame = None
        self.work_kind = kind
        self.work_elapsed = 0.0
        self.work_duration = duration
        self.work_offset = (
            (dx - dy) * self.half_tile_width,
            (dx + dy) * self.half_tile_height,
        )

    def stop_work(self):
        self.work_kind = None

    def _work_lean(self):
        """How far into the pose the body is, from 0 to 1."""
        t = self.work_elapsed / self.work_duration
        return max(0.0, min(1.0, t / 0.22, (1.0 - t) / 0.18))

    def take_impact(self):
        """True once for every swing, at the moment the tool lands."""
        impact, self.impact = self.impact, False
        return impact

    def _load_block(self, spec):
        first, count, (left, top, width, height) = spec
        rows = [
            [
                self.sprite_sheet.subsurface(
                    ((first + frame) * CELL + left, row * CELL + top, width, height)
                )
                for frame in range(count)
            ]
            for row in range(DIRECTION_COUNT)
        ]
        return rows, (FEET[0] - left, FEET[1] - top)

    def direction_row_for_delta(self, dx, dy):
        screen_dx = (dx - dy) * self.half_tile_width
        screen_dy = (dx + dy) * self.half_tile_height
        if screen_dx == 0 and screen_dy == 0:
            return getattr(self, "direction_row", 0)
        # Rows in the sheet run clockwise from screen South:
        # 0:S, 1:SW, 2:W, 3:NW, 4:N, 5:NE, 6:E, 7:SE.
        angle = math.atan2(-screen_dx, screen_dy)
        return round(angle / (math.pi / 4)) % DIRECTION_COUNT

    def direction_for_delta(self, dx, dy):
        return DIRECTION_NAMES[self.direction_row_for_delta(dx, dy)]

    def start_walking(self, dx, dy):
        self.direction_row = self.direction_row_for_delta(dx, dy)
        self.facing = DIRECTION_NAMES[self.direction_row]
        self.walking = True
        frame_distance = WALK_CYCLE_DISTANCE / WALK_FRAME_COUNT
        self.animation_frame = (
            int(self.animation_distance / frame_distance) % WALK_FRAME_COUNT
        )

    def advance(self, distance):
        self.walking = True
        self.animation_distance = (
            self.animation_distance + distance
        ) % WALK_CYCLE_DISTANCE
        frame_distance = WALK_CYCLE_DISTANCE / WALK_FRAME_COUNT
        self.animation_frame = (
            int(self.animation_distance / frame_distance) % WALK_FRAME_COUNT
        )

    def stop(self):
        self.walking = False
        self.animation_frame = 0
        self.animation_distance = 0.0
        self.idle_elapsed = 0.0
        self.idle_frame = 0

    def start_attack(self, dx, dy):
        row = self.direction_row_for_delta(dx, dy)
        self.direction_row = row
        self.attack_direction_row = row
        self.facing = DIRECTION_NAMES[row]
        self.stop_work()
        self.till_remaining = 0.0
        self.till_frame = None
        self.attack_remaining = ATTACK_DURATION
        self.attack_frame = 0
        self.idle_elapsed = 0.0
        self.idle_frame = 0

    def start_till(self, dx, dy, tool=None):
        self.stop_work()
        self.till_tool = tool
        self.impact = False
        row = self.direction_row_for_delta(dx, dy)
        self.direction_row = row
        self.till_direction_row = row
        self.facing = DIRECTION_NAMES[row]
        self.attack_remaining = 0.0
        self.attack_frame = None
        self.till_remaining = TILL_DURATION
        self.till_frame = 0
        self.idle_elapsed = 0.0
        self.idle_frame = 0

    def update(self, delta_seconds):
        if self.work_kind is not None:
            self.work_elapsed += delta_seconds
            if self.work_elapsed >= self.work_duration:
                self.stop_work()
        before = TILL_DURATION - getattr(self, "till_remaining", 0.0)
        self.till_remaining = max(
            0.0,
            getattr(self, "till_remaining", 0.0) - delta_seconds,
        )
        if self.till_remaining:
            elapsed = TILL_DURATION - self.till_remaining
            self.till_frame = max(
                frame
                for frame, start in enumerate(TILL_FRAME_STARTS)
                if start <= elapsed + 1e-9
            )
            if before < TILL_IMPACT_TIME <= elapsed:
                self.impact = True
        else:
            self.till_frame = None
        self.attack_remaining = max(
            0.0,
            self.attack_remaining - delta_seconds,
        )
        if self.attack_remaining:
            elapsed = ATTACK_DURATION - self.attack_remaining
            self.attack_frame = min(
                int(elapsed * ATTACK_FRAME_RATE + 1e-9),
                ATTACK_FRAME_COUNT - 1,
            )
        elif self.till_frame is not None:
            self.attack_frame = None
        else:
            self.attack_frame = None
            idle_duration = 1.0 / IDLE_FRAME_RATE
            idle_elapsed = getattr(self, "idle_elapsed", 0.0) + delta_seconds
            idle_frame = getattr(self, "idle_frame", 0)
            while idle_elapsed >= idle_duration:
                idle_elapsed -= idle_duration
                idle_frame = (idle_frame + 1) % IDLE_FRAME_COUNT
            self.idle_elapsed = idle_elapsed
            self.idle_frame = idle_frame

    def current_sprite(self, walking):
        """Return the sprite and its anchor for the frame being shown."""
        if self.work_kind is not None:
            sheet = self.water_sprites if self.work_kind == "water" else self.refill_sprites
            return sheet[self.work_row][self._work_frame()], self.work_anchor
        till_frame = getattr(self, "till_frame", None)
        if till_frame is not None:
            sprite = self.till_sprites[
                getattr(self, "till_direction_row", self.direction_row)
            ][till_frame]
            return sprite, self.till_anchor
        if self.attack_frame is not None:
            sprite = self.attack_sprites[self.attack_direction_row][
                self.attack_frame
            ]
            return sprite, self.attack_anchor
        if walking:
            sprite = self.walk_sprites[self.direction_row][
                self.animation_frame
            ]
            return sprite, self.walk_anchor
        sprite = self.idle_sprites[self.direction_row][self.idle_frame]
        return sprite, self.idle_anchor

    def _work_frame(self):
        return round((WATER_SPEC[1] - 1) * self._work_lean())

    def _draw_work(self, screen, ground, origin):
        row, lean = self.work_row, self._work_lean()
        filling = self.work_kind == "refill"
        target = ground[0] + self.work_offset[0], ground[1] + self.work_offset[1]
        sway = math.sin(self.work_elapsed * 9.0)
        spout = self.held_tools.draw_can(
            screen,
            origin,
            self.work_kind,
            row,
            self._work_frame(),
            (18 + 4 * sway) * lean if filling else (34 + 5 * sway) * lean,
        )
        return spout, target, lean

    def get_rect(self, ground_position, walking=False):
        sprite, (anchor_x, anchor_y) = self.current_sprite(walking)
        return sprite.get_rect(
            topleft=(
                round(ground_position[0]) - anchor_x,
                round(ground_position[1]) - anchor_y,
            )
        )

    def draw(self, screen, ground_position, walking):
        center_x = round(ground_position[0])
        center_y = round(ground_position[1])
        sprite, (anchor_x, anchor_y) = self.current_sprite(walking)
        origin = center_x - anchor_x, center_y - anchor_y
        if self.work_kind is not None:
            ground = center_x, center_y
            behind = self.held_tools.is_behind(
                self.work_kind, self.work_row, self._work_frame()
            )
            if not behind:
                screen.blit(sprite, origin)
            spout, target, lean = self._draw_work(screen, ground, origin)
            if self.work_kind == "refill":
                if lean > 0.8:
                    draw_ripples(screen, target, self.work_elapsed)
            else:
                draw_pouring(screen, spout, target, self.work_elapsed, (lean - 0.5) * 2)
            if behind:
                screen.blit(sprite, origin)
            return
        if self.till_frame is not None and self.till_tool is not None:
            swing = screen, origin, self.till_tool, self.till_direction_row, self.till_frame
            if self.held_tools.is_behind(
                "swing", self.till_direction_row, self.till_frame
            ):
                self.held_tools.draw_swing(*swing)
                screen.blit(sprite, origin)
            else:
                screen.blit(sprite, origin)
                self.held_tools.draw_swing(*swing)
            return
        screen.blit(sprite, origin)


PlayerAnimation.start_walk = PlayerAnimation.start_walking
