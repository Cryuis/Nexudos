"""A villager who walks about by day, talks, and goes home at night.

Who the villagers are is listed in villagers.py. Their pictures are made by
tools/gothic/villagers.py: 8 walking and 4 standing frames across and 8 facings
down, in the order front, front-right, right, back-right, back, back-left, left, front-left.
"""

import math
import random
from pathlib import Path

import pygame

from obj.npc.villagers import VILLAGERS, greeting
from obj.npc.watch import Watch


NPC_IMAGE_FOLDER = Path(__file__).resolve().parents[2] / "assets/char/npc"
NPC_FRAME_COUNT = 8
NPC_IDLE_FRAME_COUNT = 4  # one breath, after the walking frames
NPC_IDLE_FRAME_SECONDS = 0.75
NPC_FRAME_DURATION = 1.0 / 8.0
# Rows of the picture below the soles, where the shadow lies.
NPC_FEET_MARGIN = 10
NPC_DIRECTION_COUNT = 8
NPC_DIRECTIONS = ("east", "northeast", "north", "northwest",
                  "west", "southwest", "south", "southeast")
# Direction index order is E, NE, N, NW, W, SW, S, SE.
# The supplied sprite rows run front, front-right, right, back-right,
# back, back-left, left, front-left.  Convert direction index to sprite row.
NPC_ROW_FOR_DIRECTION = (2, 3, 4, 5, 6, 7, 0, 1)
NPC_HOME_TILE = (48, 27)
NPC_WALK_SPEED = 50.0
# Distance-based walk cycle, mirroring the player's animation: the walk frame
# advances by how far the NPC has actually moved on screen (not by a timer), so
# the feet stay in sync with the ground. One full 8-frame step cycle covers this
# many screen pixels. Lower = quicker steps; raise it to lengthen the stride.
# This is how far their drawn feet really travel, so they do not slide.
NPC_WALK_CYCLE_DISTANCE = 40.0
NPC_FRAME_DISTANCE = NPC_WALK_CYCLE_DISTANCE / NPC_FRAME_COUNT
# Screen projection for one grid tile (HALF_TILE_WIDTH, HALF_TILE_HEIGHT), the
# same isometric projection the player uses to measure movement distance.
NPC_SCREEN_TILE_WIDTH = 25
NPC_SCREEN_TILE_HEIGHT = 12
NPC_FADE_SPEED = 200.0
# Keep the NPC on foot: it walks, never runs.
NPC_RUN_SPEED = NPC_WALK_SPEED
# Minimum grid distance the NPC keeps from the player so it never walks into or
# gets stuck on the player.
NPC_PLAYER_MIN_DIST = 2
# Within this many tiles an idle villager looks at the player, and says hello
# once a day.
NPC_NOTICE_DIST = 5
NPC_SPEECH_SECONDS = 5.5
NPC_GREETING_SECONDS = 2.6


def _is_night(game):
    for name in ("is_night_time", "is_nighttime", "is_night"):
        value = getattr(game, name, None)
        if callable(value):
            try:
                return bool(value())
            except TypeError:
                pass
        if value is not None and not callable(value):
            try:
                return bool(value)
            except (TypeError, ValueError):
                pass
    return False


class NPC:
    def __init__(self, start_x, start_y, villager=VILLAGERS[0]):
        self.villager = villager
        self.name = villager.name
        self.direction_frames, self.idle_frames = self._load_frames(villager.look)
        self.idle_time = random.uniform(0.0, 3.0)
        # How tall the figure is, with whatever is on the head but not a spear.
        front = self.idle_frames[0][0]
        width, height = front.get_size()
        middle = front.subsurface((width // 2 - 6, 0, 12, height))
        self.tall = height - NPC_FEET_MARGIN - middle.get_bounding_rect(min_alpha=200).top
        self.speech = None
        self.speech_remaining = 0.0
        self.waiting = 0.0
        self.next_line = 0
        self.greeted_day = None
        self.glance_timer = random.uniform(2.0, 6.0)

        # Keep the common aliases so callers and tests can reach the frames.
        self.frames = self.direction_frames
        self.walk_frames = self.direction_frames
        self.animation_frames = self.direction_frames
        self.images = self.direction_frames
        self.walk_sprites = self.direction_frames
        self.rows = self.direction_frames
        self.all_frames = self.direction_frames
        self.directional_frames = self.direction_frames
        self.sprites = self.direction_frames

        # Start facing east.
        self.direction_index = 0
        self.direction_row = NPC_ROW_FOR_DIRECTION[self.direction_index]
        self.row = self.direction_row
        self.direction = NPC_DIRECTIONS[self.direction_index]
        self.facing = self.direction

        self.frame_index = 0
        self.animation_frame = 0
        self.current_frame = 0
        self.animation_timer = 0.0
        self.animation_elapsed = 0.0
        self.animation_time = 0.0
        # Distance-based walk cycle (like the player): total screen pixels the
        # NPC has moved, wrapped into one walk cycle to pick the walk frame.
        self.animation_distance = 0.0
        self.is_walking = False
        self.walking = False
        # Idle holds the first frame of the current facing row, with a gentle
        # breathing bob so the NPC does not look frozen while standing.
        self.idle_frame = 0
        self.idle_timer = 0.0
        self._last_direction_index = self.direction_index

        self.image = self.idle_frames[self.direction_row][0]
        self.x = float(start_x)
        self.y = float(start_y)
        self.home_tile = (round(start_x), round(start_y))
        self.move_start = None
        self.move_target = None
        self.move_elapsed = 0.0
        self.move_duration = 0.0
        self.move_path = []
        self.state = "idle"
        self.hidden = False
        self.alpha = 255.0
        self.going_home = False
        self.idle_timer = random.uniform(2.0, 8.0)
        # Guards can fight.
        self.keeps_watch = villager.stays_up
        self.watch = Watch(self) if self.keeps_watch else None

    def can_be_hunted(self):
        return self.keeps_watch and not self.hidden and self.watch.winded <= 0

    def take_damage(self, game, amount, foe):
        if self.watch is not None:
            self.watch.take_damage(game, amount, foe)

    @staticmethod
    def _load_frames(look):
        sheet = pygame.image.load(str(NPC_IMAGE_FOLDER / f"villager_{look}.png"))
        if pygame.display.get_surface() is not None:
            sheet = sheet.convert_alpha()
        width = sheet.get_width() // (NPC_FRAME_COUNT + NPC_IDLE_FRAME_COUNT)
        height = sheet.get_height() // NPC_DIRECTION_COUNT
        rows = [
            [
                sheet.subsurface((frame * width, row * height, width, height))
                for frame in range(NPC_FRAME_COUNT + NPC_IDLE_FRAME_COUNT)
            ]
            for row in range(NPC_DIRECTION_COUNT)
        ]
        return (
            [row[:NPC_FRAME_COUNT] for row in rows],
            [row[NPC_FRAME_COUNT:] for row in rows],
        )

    # ------------------------------------------------------------------
    # Talking
    # ------------------------------------------------------------------
    def say(self, text, seconds=NPC_SPEECH_SECONDS):
        self.speech = text
        self.speech_remaining = seconds

    def wait(self, seconds):
        """Stop at the next tile and stay there for a while."""
        self.waiting = max(self.waiting, seconds)
        self.move_path = []

    def talk(self, game):
        """Say the next line to the player."""
        lines = self.villager.lines
        if _is_night(game) and self.villager.night_lines:
            lines = self.villager.night_lines
        self.greeted_day = int(getattr(game, "total_days", 0))
        self.say(lines[self.next_line % len(lines)])
        self.next_line += 1
        self.wait(NPC_SPEECH_SECONDS + 1.0)

    def _notice_player(self, game, delta_seconds):
        """Look at a player who is near, or now and then somewhere else."""
        player = getattr(game, "player", None)
        if player is None:
            return
        distance = max(abs(player.x - self.x), abs(player.y - self.y))
        if distance <= NPC_NOTICE_DIST:
            self.look_at(player.x, player.y)
            day = int(getattr(game, "total_days", 0))
            # One voice at a time.
            if self.greeted_day != day and not any(
                npc.speech for npc in getattr(game, "npcs", ())
            ):
                self.greeted_day = day
                self.say(
                    greeting(float(getattr(game, "time_of_day", 12.0))),
                    NPC_GREETING_SECONDS,
                )
            return
        self.glance_timer -= delta_seconds
        if self.glance_timer <= 0.0:
            self.glance_timer = random.uniform(2.0, 7.0)
            self._set_direction(
                (self.direction_index + random.choice((-1, 1))) % NPC_DIRECTION_COUNT
            )

    # ------------------------------------------------------------------
    # Direction helpers
    # ------------------------------------------------------------------
    def _frame_rows(self):
        for candidate in (
            getattr(self, "direction_frames", None),
            getattr(self, "frames", None),
            getattr(self, "walk_frames", None),
            getattr(self, "animation_frames", None),
            getattr(self, "images", None),
        ):
            if isinstance(candidate, (list, tuple)) and candidate:
                if isinstance(candidate[0], (list, tuple)):
                    return candidate
        # Fall back to a single row when given flat frames (old callers/tests).
        for candidate in (
            getattr(self, "direction_frames", None),
            getattr(self, "frames", None),
            getattr(self, "walk_frames", None),
            getattr(self, "animation_frames", None),
            getattr(self, "images", None),
        ):
            if isinstance(candidate, (list, tuple)) and candidate:
                return [list(candidate)]
        return []

    def _set_direction(self, direction):
        rows = self._frame_rows()
        if not rows:
            return
        index = None
        if isinstance(direction, (tuple, list)):
            if len(direction) == 2 and not isinstance(direction[0], str):
                dx, dy = direction
                if not (dx == 0 and dy == 0):
                    index = self._direction_index_for_delta(dx, dy)
            else:
                if direction:
                    direction = direction[0]
        if index is None:
            if isinstance(direction, str):
                mapping = {
                    "east": 0,
                    "e": 0,
                    "right": 0,
                    "northeast": 1,
                    "ne": 1,
                    "north": 2,
                    "n": 2,
                    "up": 2,
                    "northwest": 3,
                    "nw": 3,
                    "west": 4,
                    "w": 4,
                    "left": 4,
                    "southwest": 5,
                    "sw": 5,
                    "south": 6,
                    "s": 6,
                    "down": 6,
                    "southeast": 7,
                    "se": 7,
                }
                index = mapping.get(direction.lower())
            elif isinstance(direction, (int, float)):
                index = int(direction)
        if index is None:
            index = getattr(self, "direction_index", 0)
        # direction_index identifies a screen-facing direction; direction_row
        # is the corresponding visual row in the eight-row sprite sheet.
        index = max(0, min(NPC_DIRECTION_COUNT - 1, int(index)))
        # Restart the walk cycle whenever the facing direction changes so the
        # NPC never appears frozen mid-stride in its new pose.  Reset both the
        # frame index and the accumulated walk distance (distance-based cycle)
        # so the new direction starts cleanly from frame 0.
        if index != getattr(self, "direction_index", None):
            self.frame_index = 0
            self.animation_timer = 0.0
            self.animation_distance = 0.0
        self.direction_index = index
        self.direction_row = NPC_ROW_FOR_DIRECTION[index]
        self.row = self.direction_row
        if index < len(NPC_DIRECTIONS):
            self.direction = NPC_DIRECTIONS[index]
        else:
            self.direction = str(index)
        self.facing = self.direction

    @staticmethod
    def _direction_index_for_delta(dx, dy):
        """Return the closest of eight directions after isometric projection.

        NPC path coordinates are grid coordinates. Convert their delta to
        screen-space first, then select the nearest 45-degree facing. This
        makes diagonal sprite rows match the direction the NPC visibly travels.
        """
        try:
            dx = float(dx)
            dy = float(dy)
        except (TypeError, ValueError):
            return None

        if dx == 0 and dy == 0:
            return None

        screen_dx = (dx - dy) * NPC_SCREEN_TILE_WIDTH
        screen_dy = (dx + dy) * NPC_SCREEN_TILE_HEIGHT

        # atan2 uses positive Y downward on screen; negate Y so the index order
        # remains E, NE, N, NW, W, SW, S, SE.
        angle = math.atan2(-screen_dy, screen_dx)
        return int(round(angle / (math.pi / 4.0))) % NPC_DIRECTION_COUNT

    def direction_row_for_delta(self, dx, dy):
        index = self._direction_index_for_delta(dx, dy)
        if index is None:
            return getattr(self, "direction_index", 0)
        return index

    def direction_for_delta(self, dx, dy):
        index = self.direction_row_for_delta(dx, dy)
        rows = self._frame_rows()
        if 0 <= index < len(NPC_DIRECTIONS):
            return NPC_DIRECTIONS[index]
        return str(index)

    def look_at(self, target_x, target_y):
        """Turn the NPC so it faces (looks at) a world position."""
        delta_x = target_x - self.x
        delta_y = target_y - self.y
        index = self._direction_index_for_delta(delta_x, delta_y)
        if index is not None:
            self._set_direction(index)

    def _start_next_step(self, game=None):
        if not self.move_path:
            self.move_target = None
            return
        destination = self.move_path.pop(0)
        # Don't walk into the player: if the player is on (or right next to)
        # the next tile, stop here and pick a new destination later instead of
        # getting stuck.
        if game is not None and self._is_too_close_to_player(game, *destination):
            self.move_target = None
            self.move_path = []
            self.state = "idle"
            self.idle_timer = random.uniform(2.0, 6.0)
            return
        delta_x = destination[0] - self.x
        delta_y = destination[1] - self.y
        index = self._direction_index_for_delta(delta_x, delta_y)
        if index is not None:
            self._set_direction(index)
        screen_dx = (delta_x - delta_y) * 25
        screen_dy = (delta_x + delta_y) * 12
        distance = math.hypot(screen_dx, screen_dy)
        if distance < 1.0:
            self.x = float(destination[0])
            self.y = float(destination[1])
            self._start_next_step()
            return
        self.move_start = (self.x, self.y)
        self.move_target = (float(destination[0]), float(destination[1]))
        self.move_elapsed = 0.0
        self.move_duration = distance / NPC_WALK_SPEED

    def move_to(self, game, destination):
        if not game.is_inside_grid(*destination):
            return False
        # Never walk onto the player's tile or right next to the player.
        if self._is_too_close_to_player(game, *destination):
            return False
        start = (round(self.x), round(self.y))
        if start == destination:
            self.move_target = None
            self.move_path = []
            return True
        # The NPC is allowed to leave its own tile even though it counts as
        # solid for everyone else.
        previous = getattr(game, "_npc_pathfinding", False)
        game._npc_pathfinding = True
        try:
            path = game.find_path(start, destination)
        finally:
            game._npc_pathfinding = previous
        if path is None:
            return False
        self.move_path = path
        self._start_next_step(game)
        self.idle_frame = 0
        self.idle_timer = 0.0
        self.state = "walking"
        return True

    def _random_destination(self, game):
        posts = [
            post
            for post in self.villager.posts
            if post != (round(self.x), round(self.y))
        ]
        roam = 1 if posts else self.villager.roam
        center = random.choice(posts) if posts else self.home_tile
        for _ in range(100):
            x = center[0] + random.randint(-roam, roam)
            y = center[1] + random.randint(-roam, roam)
            if (
                game.is_inside_grid(x, y)
                and not game.is_blocked(x, y)
                and not game.water_depth_at((x, y))
                and not self._is_on_a_doorstep(game, x, y)
                and not self._is_too_close_to_player(game, x, y)
            ):
                return (x, y)
        return None

    @staticmethod
    def _is_on_a_doorstep(game, x, y):
        """Nobody stops in a doorway or right in front of one."""
        return any(
            abs(x - door[0]) <= 1 and abs(y - door[1]) <= 1
            for door in game.outdoor_house_doors()
        )

    def _is_too_close_to_player(self, game, x, y):
        """True if grid tile (x, y) is the player's tile or within
        NPC_PLAYER_MIN_DIST of the player."""
        player = getattr(game, "player", None)
        if player is None:
            return False
        px, py = round(player.x), round(player.y)
        if (x, y) == (px, py):
            return True
        return abs(x - px) + abs(y - py) <= NPC_PLAYER_MIN_DIST

    def _advance_walk(self, distance):
        """Advance the walk cycle by screen distance moved.

        This mirrors the player's ``PlayerAnimation.advance``: instead of a
        timer, the walk frame is a function of how far the NPC has physically
        travelled, so the feet stay planted on the ground.
        """
        if not hasattr(self, "animation_distance"):
            self.animation_distance = 0.0
        self.animation_distance = (
            self.animation_distance + distance
        ) % NPC_WALK_CYCLE_DISTANCE
        self.frame_index = (
            int(self.animation_distance / NPC_FRAME_DISTANCE) % NPC_FRAME_COUNT
        )
        self.animation_frame = self.frame_index
        self.current_frame = self.frame_index

    def _update_animation(self, delta_seconds, walking, direction=None):
        self.is_walking = bool(walking)
        self.walking = self.is_walking
        if direction is not None:
            self._set_direction(direction)

        if not hasattr(self, "animation_timer"):
            self.animation_timer = 0.0
        if not hasattr(self, "animation_elapsed"):
            self.animation_elapsed = 0.0
        if not hasattr(self, "animation_time"):
            self.animation_time = 0.0
        if not hasattr(self, "frame_index"):
            self.frame_index = 0
        if not hasattr(self, "animation_frame"):
            self.animation_frame = 0
        if not hasattr(self, "current_frame"):
            self.current_frame = 0
        if not hasattr(self, "direction_index"):
            self.direction_index = 0

        rows = self._frame_rows()
        if not rows:
            return
        index = getattr(self, "direction_index", 0)
        if not isinstance(index, int):
            try:
                index = int(index)
            except (TypeError, ValueError):
                index = 0
        # Clamp the facing index, then resolve its visual sprite row.
        index = max(0, min(NPC_DIRECTION_COUNT - 1, index))
        self.direction_index = index
        row = NPC_ROW_FOR_DIRECTION[index]
        frames = rows[row]
        if not frames:
            return

        if walking:
            # The walk frame is driven by distance traveled (set by
            # _advance_walk in the movement update), exactly like the player's
            # animation, so the feet stay in sync with the ground. Here we just
            # display the current frame for the current facing.
            self.image = frames[self.frame_index % len(frames)]
        else:
            # Standing still: breathe quietly. Reset the walk
            # distance so the next walk starts fresh from frame 0 (the player
            # does the same in its stop()).
            self.animation_timer = 0.0
            self.animation_elapsed = 0.0
            self.animation_time = 0.0
            self.animation_distance = 0.0
            self.frame_index = 0
            self.animation_frame = 0
            self.current_frame = 0
            self.idle_time += delta_seconds
            self.idle_frame = (
                int(self.idle_time / NPC_IDLE_FRAME_SECONDS) % NPC_IDLE_FRAME_COUNT
            )
            self.image = self.idle_frames[row][self.idle_frame]

    def update(self, game, delta_seconds):
        if getattr(game, "scene", "outdoor") != "outdoor":
            return

        if self.speech is not None:
            self.speech_remaining -= delta_seconds
            if self.speech_remaining <= 0.0:
                self.speech = None
        if (
            getattr(self, "watch", None) is not None
            and getattr(game, "foes", None) is not None
            and self.watch.update(game, delta_seconds)
        ):
            return
        # Those who keep watch carry on as if it were day.
        night = _is_night(game) and not self.villager.stays_up

        if (not night) and self.hidden:
            self.hidden = False
            self.alpha = 255.0
            self.x = float(self.home_tile[0])
            self.y = float(self.home_tile[1])
            self.move_path = []
            self.move_target = None
            self.state = "idle"
            self.idle_timer = random.uniform(2.0, 8.0)
            self.going_home = False
            self._update_animation(delta_seconds, False)
            return

        if night:
            if (
                not self.hidden
                and not self.going_home
                and self.state != "fading_out"
            ):
                self.going_home = True
                if (round(self.x), round(self.y)) == self.home_tile:
                    self.state = "fading_out"
                else:
                    if not self.move_to(game, self.home_tile):
                        self.state = "fading_out"
        else:
            self.going_home = False

        if self.state == "fading_out" and not self.hidden:
            self.alpha = max(0.0, self.alpha - NPC_FADE_SPEED * delta_seconds)
            if self.alpha <= 0.0:
                self.hidden = True
                self.alpha = 0.0
                self.state = "hidden"
            self._update_animation(delta_seconds, False)
            return

        if self.hidden:
            self._update_animation(delta_seconds, False)
            return

        walking = self.move_target is not None
        if self.move_target is not None:
            if self.move_start is None:
                self.move_start = (self.x, self.y)
            if not self.move_duration:
                self.move_duration = 1.0
            next_elapsed = self.move_elapsed + delta_seconds
            unused = max(0.0, next_elapsed - self.move_duration)
            self.move_elapsed = min(next_elapsed, self.move_duration)
            progress = (
                self.move_elapsed / self.move_duration
                if self.move_duration
                else 1.0
            )
            # Measure how far the NPC moves on screen this frame (the same
            # isometric projection the player uses) and feed it to the
            # distance-based walk cycle so the animation tracks the movement.
            prev_screen_x = (self.x - self.y) * NPC_SCREEN_TILE_WIDTH
            prev_screen_y = (self.x + self.y) * NPC_SCREEN_TILE_HEIGHT
            self.x = self.move_start[0] + (
                self.move_target[0] - self.move_start[0]
            ) * progress
            self.y = self.move_start[1] + (
                self.move_target[1] - self.move_start[1]
            ) * progress
            curr_screen_x = (self.x - self.y) * NPC_SCREEN_TILE_WIDTH
            curr_screen_y = (self.x + self.y) * NPC_SCREEN_TILE_HEIGHT
            self._advance_walk(
                math.hypot(
                    curr_screen_x - prev_screen_x,
                    curr_screen_y - prev_screen_y,
                )
            )
            if progress >= 1.0:
                self.x, self.y = self.move_target
                self.move_target = None
                if self.move_path:
                    self._start_next_step(game)
                else:
                    if self.going_home:
                        self.state = "fading_out"
                    else:
                        self.state = "idle"
                        self.idle_timer = random.uniform(3.0, 10.0)
            self._update_animation(delta_seconds, True)
            return

        if self.waiting > 0.0:
            self.waiting -= delta_seconds
        elif self.state == "idle" and not night:
            self.idle_timer -= delta_seconds
            if self.idle_timer <= 0.0:
                destination = self._random_destination(game)
                if destination is not None and destination != (
                    round(self.x),
                    round(self.y),
                ):
                    if self.move_to(game, destination):
                        self._update_animation(delta_seconds, True)
                        return
                self.idle_timer = random.uniform(2.0, 6.0)

        if not walking:
            self._notice_player(game, delta_seconds)

        self._update_animation(delta_seconds, walking)

    def draw(self, surface, ground_position):
        if self.hidden:
            return
        watch = getattr(self, "watch", None)
        blow = watch.picture() if watch is not None else None
        image = self.image if blow is None else blow[0]
        if watch is not None and watch.flash > 0:
            image = image.copy()
            image.fill((90, 60, 54, 0), special_flags=pygame.BLEND_RGBA_ADD)
        if blow is not None:
            foot = blow[1]
            surface.blit(image, (round(ground_position[0]) - foot[0], round(ground_position[1]) - foot[1]))
            return
        if self.alpha < 255.0:
            image = image.copy()
            image.set_alpha(int(round(self.alpha)))
        surface.blit(image, self.get_rect(ground_position))

    def get_rect(self, ground_position):
        """Where the picture goes, with the soles on the ground position."""
        return self.image.get_rect(
            midbottom=(
                round(ground_position[0]),
                round(ground_position[1]) + NPC_FEET_MARGIN,
            )
        )

    def body_rect(self, ground_position):
        """The person alone, without a spear or the empty edge of the picture."""
        rect = pygame.Rect(0, 0, 36, self.tall)
        rect.midbottom = round(ground_position[0]), round(ground_position[1]) + 2
        return rect

    # Convenience helpers for callers and tests that expect sprite-style access.
    def current_sprite(self):
        return self.image

    def get_image(self):
        return self.image
