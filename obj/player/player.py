"""Player position and movement for the isometric grid."""

import math

from animation.char.player import PlayerAnimation


WALK_SPEED = 100.0
MAX_HEALTH = 100
MAX_MANA = 100
MAX_ENERGY = 100
HEALTH_REGEN_PER_SECOND = 1.5
MANA_REGEN_PER_SECOND = 8.0
# Energy comes back slowly while he works or fights, and fast once he rests.
ENERGY_REGEN_BUSY = 5.0
ENERGY_REGEN_RESTING = 15.0
REST_AFTER_SECONDS = 1.3
# What each effort takes.
ENERGY_COST = {
    "slash": 5, "backhand": 5, "thrust": 7, "overhead": 11, "spin": 12, "punch": 3,
    "hoe": 8, "axe": 9, "pickaxe": 11,
}
MAGIC_ENERGY_SHARE = 0.25  # magic takes mana, and this part of it from energy too
MELEE_DAMAGE = 10


class Player:
    pace = 1.0  # slower while wading

    def __init__(self, x, y, tile_width, tile_height):
        self.x = float(x)
        self.y = float(y)
        self.half_tile_width = tile_width // 2
        self.half_tile_height = tile_height // 2
        self.animation = PlayerAnimation(tile_width, tile_height)

        self.max_health = MAX_HEALTH
        self.health = float(MAX_HEALTH)
        self.max_mana = MAX_MANA
        self.mana = float(MAX_MANA)
        self.max_energy = MAX_ENERGY
        self.energy = float(MAX_ENERGY)
        self.worked_for = 99.0  # seconds since he last made an effort
        self.level = 1
        self.gold = 0
        self.experience = 0
        self.farm_xp = 0  # from harvests and quests; its level is apart from the fighting level
        self.farm_level = 1
        self.hurt_for = 99.0  # seconds since the last wound
        self.damage_text = f"{MELEE_DAMAGE} - {MELEE_DAMAGE}"

        self.move_start = None
        self.move_target = None
        self.move_elapsed = 0.0
        self.move_duration = 0.0

    def update_resources(self, delta_seconds):
        self.hurt_for += delta_seconds
        self.health = min(
            self.max_health,
            self.health + HEALTH_REGEN_PER_SECOND * delta_seconds,
        )
        self.mana = min(
            self.max_mana,
            self.mana + MANA_REGEN_PER_SECOND * delta_seconds,
        )
        self.worked_for += delta_seconds
        rested = self.worked_for > REST_AFTER_SECONDS
        self.energy = min(
            self.max_energy,
            self.energy + (ENERGY_REGEN_RESTING if rested else ENERGY_REGEN_BUSY) * delta_seconds,
        )

    def has_energy_for(self, effort):
        return self.energy >= ENERGY_COST[effort]

    def work(self, effort):
        """Spend the energy of a blow or a tool. False if he is too tired for it."""
        enough = self.has_energy_for(effort)
        self.worked_for = 0.0
        self.energy = max(0.0, self.energy - ENERGY_COST[effort])
        return enough

    def cast(self, mana):
        """Pay for magic: mostly mana, and a little energy. False if he cannot."""
        energy = mana * MAGIC_ENERGY_SHARE
        if self.mana < mana or self.energy < energy:
            return False
        self.mana -= mana
        self.energy -= energy
        self.worked_for = 0.0
        return True

    def spend_mana(self, amount):
        self.mana = max(0.0, self.mana - amount)

    def move_to(self, destination):
        # Moving cancels an in-progress attack or till swing so the warrior does
        # not keep showing the old facing while walking away.
        animation = getattr(self, "animation", None)
        if animation is not None:
            if hasattr(animation, "attack_remaining"):
                animation.attack_remaining = 0.0
            if hasattr(animation, "attack_frame"):
                animation.attack_frame = None
            if hasattr(animation, "till_remaining"):
                animation.till_remaining = 0.0
            if hasattr(animation, "till_frame"):
                animation.till_frame = None
            if hasattr(animation, "stop_work"):
                animation.stop_work()
        target_x, target_y = destination
        delta_x = target_x - self.x
        delta_y = target_y - self.y
        screen_dx = (delta_x - delta_y) * self.half_tile_width
        screen_dy = (delta_x + delta_y) * self.half_tile_height
        distance = math.hypot(screen_dx, screen_dy)
        if distance < 1:
            self.move_target = None
            self.animation.stop()
            return

        self.move_start = (self.x, self.y)
        self.move_target = (float(target_x), float(target_y))
        self.move_elapsed = 0.0
        self.move_duration = distance / WALK_SPEED
        self.animation.start_walking(delta_x, delta_y)

    def update(self, delta_seconds, continue_walking=False):
        self.animation.update(delta_seconds)
        return self.step_movement(delta_seconds, continue_walking=continue_walking)

    def step_movement(self, delta_seconds, continue_walking=False):
        if self.move_target is None:
            return 0.0
        if (
            getattr(self.animation, "attack_frame", None) is not None
            or getattr(self.animation, "till_frame", None) is not None
        ):
            return 0.0

        previous_screen_x = (self.x - self.y) * self.half_tile_width
        previous_screen_y = (self.x + self.y) * self.half_tile_height
        next_elapsed = self.move_elapsed + delta_seconds * self.pace
        unused_seconds = max(0.0, next_elapsed - self.move_duration) / self.pace
        self.move_elapsed = min(next_elapsed, self.move_duration)
        progress = self.move_elapsed / self.move_duration
        self.x = self.move_start[0] + (
            self.move_target[0] - self.move_start[0]
        ) * progress
        self.y = self.move_start[1] + (
            self.move_target[1] - self.move_start[1]
        ) * progress
        current_screen_x = (self.x - self.y) * self.half_tile_width
        current_screen_y = (self.x + self.y) * self.half_tile_height
        self.animation.advance(
            math.hypot(
                current_screen_x - previous_screen_x,
                current_screen_y - previous_screen_y,
            )
        )

        if progress >= 1:
            self.x, self.y = self.move_target
            self.move_target = None
            if not continue_walking:
                self.animation.stop()
            return unused_seconds
        return 0.0

    def take_damage(self, amount):
        dealt = min(self.health, amount)
        self.health -= dealt
        self.hurt_for = 0.0
        return dealt

    def next_level_at(self):
        """The experience at which the next level is reached."""
        return 60 * self.level * (self.level + 1) // 2

    def learn(self, amount):
        """Gain experience. True when that brings a new level."""
        self.experience += amount
        if self.experience < self.next_level_at():
            return False
        self.level += 1
        self.max_health += 8
        self.health = float(self.max_health)
        self.energy = float(self.max_energy)
        return True

    def strike(self, move, delta_x, delta_y):
        """A blow with the sword."""
        self.animation.start_strike(move, delta_x, delta_y)

    def attack(self, delta_x, delta_y):
        self.animation.start_attack(delta_x, delta_y)

    def till(self, delta_x, delta_y, tool=None):
        self.animation.start_till(delta_x, delta_y, tool)

    def get_rect(self, ground_position):
        return self.animation.get_rect(
            ground_position,
            walking=self.move_target is not None,
        )

    def draw(self, screen, ground_position):
        self.animation.draw(
            screen,
            ground_position,
            walking=self.move_target is not None,
        )
