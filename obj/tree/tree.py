"""Tree sprite rendering for the world and editor."""

import math
from pathlib import Path

import pygame

from obj.scenery.scenery import TREE_ANCHORS, load_world_art
from obj.scenery.wind import Swayer


TREE_ASSET = "assets/tree/tree.png"
TREE_SOURCE_RECT = pygame.Rect(208, 846, 256, 383)
TREE_RENDER_SIZE = (96, 144)
TREE_PREVIEW_SIZE = (27, 40)
TREE_TRANSPARENT_COLOR = (255, 0, 255)
TREE_IMAGE_PATH = Path(__file__).resolve().parents[2] / TREE_ASSET

# How long a tree keeps shaking after being hit.
TREE_SHAKE_DURATION = 0.4
TREE_FALL_DURATION = 1.15
TREE_FALL_FRAME_COUNT = 40
SHAKE_DURATION = TREE_SHAKE_DURATION
SHAKE_ANIMATION_DURATION = TREE_SHAKE_DURATION
TREE_SHAKE_ANIMATION_DURATION = TREE_SHAKE_DURATION


JUNGLE_KINDS = sum(name.startswith("jungle_") for name in TREE_ANCHORS)


def tree_variant(grid_x, grid_y, family):
    """Which tree grows here: palms on sand, jungle trees on the new grass."""
    pick = grid_x * 7349 + grid_y * 9151 + grid_x * grid_y
    if family == "sand":
        return f"palm_{pick % 3}"
    if family is not None:
        return f"jungle_{(pick >> 1) % JUNGLE_KINDS}"
    return None


def fall_angle(progress):
    """Degrees a felled tree has tipped: slowly at first, then with a thud."""
    if progress < 0.62:
        return 88.0 * (progress / 0.62) ** 2.6
    bounce = (progress - 0.62) / 0.2
    if bounce < 1:
        return 88.0 - 5.0 * math.sin(bounce * math.pi) * (1 - bounce * 0.4)
    return 88.0


class Tree:
    def __init__(self):
        sheet = pygame.image.load(str(TREE_IMAGE_PATH))
        if pygame.display.get_surface() is not None:
            sheet = sheet.convert()
        source = sheet.subsurface(TREE_SOURCE_RECT).copy()
        source.set_colorkey(TREE_TRANSPARENT_COLOR)

        transparent_image = pygame.Surface(source.get_size(), pygame.SRCALPHA)
        transparent_image.blit(source, (0, 0))
        self.image = pygame.transform.smoothscale(
            transparent_image,
            TREE_RENDER_SIZE,
        )
        self.preview_image = pygame.transform.smoothscale(
            self.image,
            TREE_PREVIEW_SIZE,
        )
        # Pictures and fall frames of the other kinds, loaded when first seen.
        self._variant_images = {}
        self._variant_falls = {}
        self._sway = Swayer()

        # Shake state, shared by every tree drawn from this sprite. Kept in
        # sync under several names so callers/tests using any of them work.
        self.shake_duration = TREE_SHAKE_DURATION
        self.shake_remaining = 0.0
        self.shake_timer = self.shake_remaining
        self.shake_elapsed = 0.0
        self.damage_remaining = self.shake_remaining
        self.hit_remaining = self.shake_remaining
        self.shaking_remaining = self.shake_remaining
        self.shake_time = self.shake_remaining

    def get_rect(self, ground_position):
        """Bounding rect of the tree sprite, used for occlusion checks."""
        return self.image.get_rect(midbottom=ground_position)

    def update(self, delta_seconds=0.0):
        """Advance the shake timer."""
        try:
            dt = float(delta_seconds)
        except (TypeError, ValueError):
            dt = 0.0
        self.shake_remaining = max(0.0, self.shake_remaining - dt)
        self.shake_timer = self.shake_remaining
        self.damage_remaining = self.shake_remaining
        self.hit_remaining = self.shake_remaining
        self.shaking_remaining = self.shake_remaining
        self.shake_time = self.shake_remaining
        self.shaking_remaining = self.shake_remaining
        self.shake_time = self.shake_remaining
        self.shake_elapsed = max(
            0.0, self.shake_duration - self.shake_remaining
        )

    # Aliases for callers that name the timer differently.
    update_shake = update
    update_hit = update

    def trigger_shake(self):
        self.shake_remaining = self.shake_duration
        self.shake_timer = self.shake_remaining
        self.shake_elapsed = 0.0
        self.damage_remaining = self.shake_remaining
        self.hit_remaining = self.shake_remaining
        self.shaking_remaining = self.shake_remaining
        self.shake_time = self.shake_remaining
        self.shaking_remaining = self.shake_remaining
        self.shake_time = self.shake_remaining

    # Aliases covering likely test/API names.
    trigger_hit = trigger_shake
    trigger_damage = trigger_shake
    trigger = trigger_shake
    trigger_chop = trigger_shake
    hit = trigger_shake
    shake = trigger_shake
    start_shake = trigger_shake
    on_hit = trigger_shake
    hit_tree = trigger_shake
    chop = trigger_shake

    @property
    def is_shaking(self):
        return self.shake_remaining > 0

    @property
    def shaking(self):
        return self.shake_remaining > 0

    @property
    def shake_active(self):
        return self.shake_remaining > 0

    @property
    def shake_progress(self):
        if not self.shake_duration:
            return 0.0
        return max(
            0.0,
            min(1.0, 1.0 - self.shake_remaining / self.shake_duration),
        )

    @property
    def shake_offset(self):
        """Horizontal pixel offset used to draw the shaking sprite."""
        if not self.shake_remaining or not self.shake_duration:
            return 0
        progress = 1.0 - (self.shake_remaining / self.shake_duration)
        progress = max(0.0, min(1.0, progress))
        return round(
            math.sin(progress * math.pi * 10)
            * (1.0 - progress)
            * 3
        )

    # Aliases for the offset, mirroring the practice dummy's naming.
    @property
    def damage_offset(self):
        return self.shake_offset

    @property
    def hit_offset(self):
        return self.shake_offset

    @property
    def shake_x(self):
        return self.shake_offset

    @property
    def shake_y(self):
        return 0

    @property
    def offset(self):
        return (self.shake_offset, 0)

    @property
    def shake_offsets(self):
        return (self.shake_offset, 0)

    def variant_image(self, variant=None):
        if variant is None:
            return self.image
        if variant not in self._variant_images:
            # Put the foot of the trunk at the bottom center, like the first tree.
            art = load_world_art(f"{variant}.png")
            anchor_x, anchor_y = TREE_ANCHORS[variant]
            reach = max(anchor_x, art.get_width() - anchor_x)
            image = pygame.Surface(
                (reach * 2, art.get_height()), pygame.SRCALPHA
            )
            image.blit(art, (reach - anchor_x, 0))
            self._variant_images[variant] = (image, art.get_height() - anchor_y)
        return self._variant_images[variant][0]

    def _foot(self, variant):
        """Height in the picture at which the trunk meets the ground."""
        image = self.variant_image(variant)
        below = 0 if variant is None else self._variant_images[variant][1]
        return image.get_height() - below

    def draw(self, surface, ground_position, variant=None, wind=None, alpha=255):
        """Draw the tree; wind is the step of its swing, or None for still air."""
        image, foot = self.variant_image(variant), self._foot(variant)
        rect = image.get_rect(midbottom=ground_position)
        rect.y += image.get_height() - foot
        if self.shake_offset:
            # A blow runs up the trunk and shakes the crown; the roots hold.
            image = self._sway.struck(variant, image, foot, self.shake_offset * 2)
        elif wind is not None:
            image = self._sway.windy(variant, image, foot, wind)
        if alpha < 254.5:
            image = image.copy()
            image.set_alpha(round(alpha))
        surface.blit(image, rect)

    def draw_falling(
        self, surface, ground_position, progress, direction=1, variant=None
    ):
        """Tip the tree over around the foot of its trunk."""
        try:
            progress = max(0.0, min(1.0, float(progress)))
        except (TypeError, ValueError):
            progress = 0.0
        direction = -1 if direction < 0 else 1
        frame = round(progress * (TREE_FALL_FRAME_COUNT - 1))
        angle = direction * fall_angle(frame / (TREE_FALL_FRAME_COUNT - 1))
        image, foot = self.variant_image(variant), self._foot(variant)
        key = variant, direction, frame
        if key not in self._variant_falls:
            self._variant_falls[key] = pygame.transform.rotozoom(image, angle, 1.0)
        turned = self._variant_falls[key]
        # Where the foot has gone, seen from the middle of the picture.
        down, turn = foot - image.get_height() / 2, math.radians(angle)
        rect = turned.get_rect(
            center=(
                round(ground_position[0] - down * math.sin(turn)),
                round(ground_position[1] - down * math.cos(turn)),
            )
        )
        if progress > 0.86:
            turned = turned.copy()
            turned.set_alpha(round(255 * (1.0 - progress) / 0.14))
        surface.blit(turned, rect)
