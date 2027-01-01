"""The player's side of a fight: whom he strikes, with which blow, and what it does.

GridGame takes this in. Creatures are in obj/foes/foes.py and guards in obj/npc/watch.py.
"""

import math
import random

import pygame

from animation.char.player import FALL_SECONDS
from obj.foes.foe import distance, facing
from obj.foes.foes import Foes

SWORD_ITEM_NAME = "Kampilan"
SWORD_DAMAGE = (19, 27)
FIST_DAMAGE = (8, 12)
LEVEL_DAMAGE = 1.5  # more for every level after the first
ROYAL = 1.5  # times as much with a sword from the anvil
REACH = 1.75  # tiles from which the player begins a blow
CHANCE_OF_MIGHTY = 0.12
# One blow leads to the next; the last of them is the heaviest.
COMBO = ("slash", "backhand", "thrust", "slash", "backhand", "overhead")
COMBO_SECONDS = 1.6  # after this long the next fight starts with the first blow
# How strong each blow is, how far it reaches, how wide (in degrees), whether it staggers.
BLOWS = {
    "slash": (1.0, 2.0, 75, False), "backhand": (1.0, 2.0, 75, False),
    "thrust": (1.3, 2.5, 32, True), "overhead": (1.9, 2.1, 40, True),
    "spin": (1.1, 2.2, 180, True),
}
PAUSE = 0.07  # seconds between two blows
FISTS_SECONDS = 0.62
CROWD = 3  # this many around him call for a spin
DOWN_SECONDS = 2.6
WEAK = 0.5  # how much of its strength a blow keeps without energy
LOST_GOLD = 0.10
TEXT_SECONDS = 0.9


class Fighting:
    foes = None
    foe_target = None
    hover_foe = None
    player_down = False
    down_for = 0.0
    combo = 0
    since_blow = 99.0
    blow_rest = 0.0
    fist_blow = None
    jolt = 0.0
    chase_again = 0.0
    weak_blow = False  # struck without the energy for it
    told_tired = -99.0
    fight_texts = ()

    def set_up_fighting(self):
        self.foes = Foes(self)
        self.fight_texts = []

    # ---- the sword -------------------------------------------------------------
    def sword_ready(self):
        hud = getattr(self, "hud", None)
        item = hud.selected_item() if hud is not None else None
        return item is not None and item.get("name") == SWORD_ITEM_NAME

    def blow_damage(self, strength=1.0):
        armed = self.sword_ready()
        low, high = SWORD_DAMAGE if armed else FIST_DAMAGE
        more = (self.player.level - 1) * LEVEL_DAMAGE
        if armed and self.hud.selected_item().get("power", 1) > 1:
            strength *= ROYAL
        return (random.uniform(low, high) + more) * strength

    def dummy_damage(self):
        """What the practice dummy takes: always the same with bare hands."""
        return round(self.blow_damage()) if self.sword_ready() else 10

    def pick_foe(self, position):
        """The creature under a point of the world, if there is light enough to see it."""
        if self.foes is None or self.scene != "outdoor":
            return None
        found = [
            foe for foe in self.foes.all
            if foe.alive and foe.seen > 0.35
            and foe.body_rect(self.tile_center(foe.x, foe.y)).collidepoint(position)
        ]
        return max(found, key=lambda foe: foe.x + foe.y, default=None)

    def start_fight(self, foe):
        """Go after a creature, and strike until one of the two falls."""
        self._stop_other_work()
        self.foe_target = foe
        self.chase_again = 0.0

    def strike_out(self):
        """A blow at whatever is nearest, or into the air: the space bar."""
        if self.player_down or self.scene != "outdoor" and not self.sword_ready():
            return
        near = self.foes.near(self.player.x, self.player.y, 3.2) if self.scene == "outdoor" else []
        if near:
            if self.foe_target not in near:
                self.start_fight(near[0])
            return
        if self.is_player_swinging() or self.blow_rest > 0 or not self.sword_ready():
            return
        self._halt()
        row = self.player.animation.direction_row
        angle = row * math.pi / 4
        right, down = -math.sin(angle), math.cos(angle)
        self._swing(right / 25 + down / 12, down / 12 - right / 25)

    def _halt(self):
        """Stand on the tile he is on or stepping to."""
        self.move_path = []
        self.mouse_move_held = False
        self.mouse_destination = None

    def _swing(self, dx, dy):
        if self.since_blow > COMBO_SECONDS:
            self.combo = 0
        if self.sword_ready():
            crowd = len(self.foes.near(self.player.x, self.player.y, 2.2)) if self.scene == "outdoor" else 0
            move = COMBO[self.combo % len(COMBO)]
            if crowd >= CROWD and self.combo % 3 == 1:
                move = "spin"
            if move == "overhead" and not self.player.has_energy_for(move):
                move = "slash"
            self.combo += 1
            self.player.strike(move, dx, dy)
            self.tire(move)
        else:
            self.player.attack(dx, dy)
            self.tire("punch")
            self.fist_blow = FISTS_SECONDS * 0.5
        self.since_blow = 0.0

    # ---- energy -------------------------------------------------------------------
    def tire(self, effort):
        """Pay for a blow. Without the energy for it, it still lands, but weakly."""
        self.weak_blow = not self.player.work(effort)
        if self.weak_blow:
            self.say_tired("You are tired: your blows are weak.")

    def can_work(self, tool):
        """Pay for one swing of a tool, or learn that he has to rest first."""
        if self.player.has_energy_for(tool):
            self.player.work(tool)
            return True
        self.say_tired("You are too tired. Rest a moment, or eat something.")
        return False

    def say_tired(self, words):
        now = self.water_animation_time
        if now - self.told_tired > 6:
            self.told_tired = now
            self.add_hud_message(words)

    def update_fight(self, delta):
        animation = self.player.animation
        animation.armed = self.sword_ready()
        self.since_blow += delta
        self.blow_rest = max(0.0, self.blow_rest - delta)
        self.jolt = max(0.0, self.jolt - delta)
        self.chase_again -= delta
        for text in self.fight_texts:
            text["age"] += delta
        self.fight_texts = [text for text in self.fight_texts if text["age"] < TEXT_SECONDS]
        if self.player_down:
            self._lie(delta)
            return
        if animation.take_strike():
            self.land_blow(animation.strike_move, animation.attack_direction_row)
        if self.fist_blow is not None:
            self.fist_blow -= delta
            if self.fist_blow <= 0:
                self.fist_blow = None
                if self.is_player_attacking() and animation.strike_move is None:
                    self.land_blow(None, animation.attack_direction_row)
        foe = self.foe_target
        if foe is None:
            return
        if self.scene != "outdoor" or foe not in self.foes.all:
            self.foe_target = None
            return
        if self.is_player_swinging():
            self.blow_rest = PAUSE
            return
        if not foe.alive:
            # On to the next one that stands close.
            near = self.foes.near(self.player.x, self.player.y, 2.6)
            self.foe_target = near[0] if near else None
            return
        if distance(self.player, foe) <= REACH:
            if self.player.move_target is not None:
                self.move_path = []
                return  # first finish the step
            if self.blow_rest <= 0:
                self._halt()
                self._swing(foe.x - self.player.x, foe.y - self.player.y)
            return
        if self.chase_again <= 0 or (self.player.move_target is None and not self.move_path):
            self.chase_again = 0.3
            if not self._follow(foe) and self.player.move_target is None:
                self.add_hud_message("You can't reach it.")
                self.foe_target = None

    def _follow(self, foe):
        start = self.current_step_tile()
        x, y = foe.tile
        spots = sorted(
            (
                (x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)
                if (i or j) and self.is_inside_grid(x + i, y + j)
            ),
            key=lambda t: math.hypot(t[0] - start[0], t[1] - start[1]),
        )
        for spot in spots[:4]:
            if spot == start:
                return True
            if self.is_blocked(*spot):
                continue
            path = self.find_path(start, spot)
            if path:
                self.move_path = path
                if self.player.move_target is None:
                    self.player.move_to(self.move_path.pop(0))
                return True
        return False

    def land_blow(self, move, row):
        """The blade bites everything that stands in its arc."""
        if self.scene != "outdoor":
            return
        strength, reach, wide, heavy = BLOWS.get(move, (1.0, 1.9, 50, False))
        player = self.player
        if self.weak_blow:
            strength, heavy = strength * WEAK, False
        hit = []
        for foe in self.foes.near(player.x, player.y, reach):
            dx, dy = foe.x - player.x, foe.y - player.y
            if wide < 180 and math.hypot(dx, dy) > 0.3:
                right, down = (dx - dy) * 25, (dx + dy) * 12
                off = math.degrees(math.atan2(-right, down)) - row * 45
                if abs((off + 180) % 360 - 180) > wide:
                    continue
            hit.append(foe)
        if move == "thrust":
            hit = hit[:2]
        elif move is None or move == "overhead":
            hit = hit[:1]
        for foe in hit:
            mighty = random.random() < CHANCE_OF_MIGHTY
            self.strike_foe(
                foe, round(self.blow_damage(strength) * (2 if mighty else 1)), player,
                heavy=heavy or mighty, mighty=mighty,
            )
        if hit and heavy:
            self.jolt = 0.14

    def strike_foe(self, foe, amount, source, heavy=False, mighty=False):
        """Anybody's blow at a creature: wounds, blood, and the reward for the last one."""
        dealt = foe.take_damage(amount, source, heavy)
        if not dealt:
            return
        x, y = self.tile_center(foe.x, foe.y)
        self.spill(foe, source, 16 if heavy else 9)
        if foe.opacity() > 60:
            color = (255, 206, 92) if mighty else (236, 226, 204)
            self.fight_texts.append(
                {"words": f"{dealt}!" if mighty else str(dealt), "at": (x + random.randint(-9, 9), y - 58), "age": 0.0, "color": color}
            )
        if foe.alive:
            return
        self.spill(foe, source, 14)
        if foe is self.foe_target:
            self.foe_target = None
            near = self.foes.near(self.player.x, self.player.y, 2.6)
            if near:
                self.foe_target = near[0]
        if source is not self.player:
            return
        self.record_enemy_kill()
        gold = random.randint(*foe.kind.gold)
        self.player.gold += gold
        self.fight_texts.append({"words": f"+{gold} gold", "at": (x, y - 30), "age": -0.15, "color": (232, 178, 74)})
        if self.player.learn(foe.kind.experience):
            self.add_hud_message(f"You are stronger now: level {self.player.level}.")

    # ---- blood and smoke ----------------------------------------------------------
    def spill(self, foe, source, count):
        from main import _LeafParticle

        x, y = self.tile_center(foe.x, foe.y)
        away = foe.x - source.x, foe.y - source.y
        right, down = (away[0] - away[1]), (away[0] + away[1]) * 0.5
        long = math.hypot(right, down) or 1.0
        particles = self._particle_list()
        for _ in range(count):
            speed = random.uniform(20, 95)
            tone = random.uniform(0.6, 1.25)
            particles.append(_LeafParticle(
                x + random.uniform(-7, 7), y - random.uniform(20, 46),
                right / long * speed + random.uniform(-32, 32), down / long * speed - random.uniform(8, 70),
                random.uniform(0.28, 0.62), tuple(min(255, round(c * tone)) for c in foe.kind.blood),
                random.choice((2, 2, 3)), 0.72,
            ))

    def puff(self, foe, color, count):
        """Smoke or dust round a creature that changes or crumbles."""
        from main import _LeafParticle

        x, y = self.tile_center(foe.x, foe.y)
        particles = self._particle_list()
        for _ in range(count):
            tone = random.uniform(0.7, 1.4)
            particles.append(_LeafParticle(
                x + random.uniform(-16, 16), y - random.uniform(2, 52), random.uniform(-26, 26),
                random.uniform(-58, -16), random.uniform(0.5, 1.1),
                tuple(min(255, round(c * tone)) for c in color), random.choice((3, 4, 5)), 0.72,
            ))

    # ---- being hurt ------------------------------------------------------------------
    def hurt_player(self, amount, foe):
        if self.player_down:
            return
        dealt = round(self.player.take_damage(amount))
        x, y = self.tile_center(self.player.x, self.player.y)
        self.fight_texts.append({"words": f"-{dealt}", "at": (x + random.randint(-8, 8), y - 64), "age": 0.0, "color": (226, 74, 54)})
        self.jolt = max(self.jolt, 0.10)
        if self.player.health <= 0:
            self.fall_down(foe)
            return
        # Somebody who only stands there hits back.
        if (
            self.foe_target is None and self.sword_ready() and not self.move_path
            and self.player.move_target is None and not self.is_player_swinging()
        ):
            self.start_fight(foe)

    def fall_down(self, foe):
        self._stop_other_work()
        self._halt()
        self.held_movement_keys.clear()
        self.foe_target = None
        self.player.move_target = None
        self.player.animation.stop()
        self.player.animation.attack_remaining = 0.0
        self.player.animation.attack_frame = None
        self.player.animation.fallen = 0.0
        self.player_down = True
        self.down_for = 0.0
        self.add_hud_message(f"{foe.kind.name.split(' (')[0]} has struck you down.")

    def _lie(self, delta):
        self.down_for += delta
        if self.down_for < DOWN_SECONDS:
            return
        self.wake_after_defeat()

    def wake_after_defeat(self):
        """Somebody carried the player home. It cost some gold."""
        self.player_down = False
        self.player.animation.fallen = None
        self.player.health = self.player.max_health * 0.6
        lost = round(self.player.gold * LOST_GOLD)
        self.player.gold -= lost
        home = next((item for item in self.get_large_objects() if item[2] == "player_house"), None)
        if home is not None:
            self.enter_house((home[0], home[1]), home[2])
            self.reset_scene(self.interior.wake_tile)
        else:
            self.reset_scene(self.find_open_spawn())
            self.begin_scene_fade()
        for foe in self.foes.all:
            foe.target = None
            if foe.kind.undead and foe.den is None and foe.goal is None:
                foe.gone = True
        self.add_hud_message(
            f"You wake at home. {lost} gold is gone." if lost else "You wake at home, sore but alive."
        )

    # ---- what is seen --------------------------------------------------------------------
    def update_sight(self):
        """How much of each creature the light shows. At night they come out of the dark."""
        darkness = self.get_night_darkness()
        if darkness <= 0.02:
            for foe in self.foes.all:
                foe.seen = 1.0
            return
        center = self.tile_center(self.player.x, self.player.y)
        hero = round((center[0] - self.camera_x) * self.zoom), round((center[1] - self.camera_y) * self.zoom)
        lights = self.night_lights(hero)
        for foe in self.foes.all:
            x, y = self.tile_center(foe.x, foe.y)
            x, y = (x - self.camera_x) * self.zoom, (y - self.camera_y) * self.zoom
            shown = 0.0
            for (light_x, light_y), reach in lights:
                far = math.hypot(x - light_x, y - light_y) / (reach * self.zoom)
                shown = max(shown, min(1.0, max(0.0, (1.0 - far) / 0.34)))
            foe.seen = 1.0 - darkness * (1.0 - shown)

    def draw_eyes(self):
        """Eyes that shine where the rest is still hidden by the night."""
        if self.scene != "outdoor" or self.get_night_darkness() < 0.4:
            return
        for foe in self.foes.all:
            if foe.seen > 0.75 or not foe.alive:
                continue
            ground = self.tile_center(foe.x, foe.y)
            x = (ground[0] - self.camera_x) * self.zoom
            y = (ground[1] - self.camera_y) * self.zoom
            if not self.screen.get_rect().inflate(60, 120).collidepoint(x, y):
                continue
            if math.sin(foe.clock * 1.7 + id(foe) % 7) > 0.985:
                continue  # it blinks
            level = (0.75 - foe.seen) / 0.75 * (0.75 + 0.25 * math.sin(foe.clock * 3))
            for spot in foe.eye_spots(ground):
                at = round((spot[0] - self.camera_x) * self.zoom), round((spot[1] - self.camera_y) * self.zoom)
                soft = tuple(round(c * 0.22 * level) for c in foe.kind.eyes)
                self.screen.fill(soft, (at[0] - 2, at[1] - 2, 5, 5), special_flags=pygame.BLEND_RGB_ADD)
                hard = tuple(round(c * 0.8 * level) for c in foe.kind.eyes)
                self.screen.fill(hard, (*at, 2, 1), special_flags=pygame.BLEND_RGB_ADD)

    def draw_fight(self):
        """Numbers over the fight, the red of a wound, and whom the player faces."""
        for text in self.fight_texts:
            age = text["age"]
            if age < 0:
                continue
            t = age / TEXT_SECONDS
            font = self.speech_font
            key = "fight", text["words"], text["color"]
            if key not in self._speech_pictures:
                words = font.render(text["words"], True, text["color"])
                picture = pygame.Surface((words.get_width() + 2, words.get_height() + 2), pygame.SRCALPHA)
                dark = font.render(text["words"], True, (14, 8, 6))
                for dx, dy in ((0, 1), (2, 1), (1, 0), (1, 2)):
                    picture.blit(dark, (dx, dy))
                picture.blit(words, (1, 1))
                self._speech_pictures[key] = picture
            picture = self._speech_pictures[key]
            picture.set_alpha(round(255 * min(1.0, 2.2 * (1 - t))))
            x = (text["at"][0] - self.camera_x) * self.zoom
            y = (text["at"][1] - self.camera_y) * self.zoom - 30 * (1 - (1 - t) ** 2)
            self.screen.blit(picture, picture.get_rect(center=(round(x), round(y))))
        wound = max(0.0, 1 - self.player.hurt_for / 0.45)
        if self.player_down:
            wound = 1.0
        if wound > 0:
            self.screen.blit(self._red_edge(round(wound * 6)), (0, 0))
        if self.player_down:
            veil = pygame.Surface(self.screen.get_size())
            veil.set_alpha(round(255 * max(0.0, min(1.0, (self.down_for - FALL_SECONDS) / (DOWN_SECONDS - FALL_SECONDS)))))
            self.screen.blit(veil, (0, 0))
        foe = self.foe_target or self.hover_foe
        if foe is not None and foe.alive and self.scene == "outdoor":
            self._draw_foe_plate(foe)

    def _red_edge(self, level):
        pictures = self.__dict__.setdefault("_red_edges", {})
        if level not in pictures:
            wide, high = self.screen.get_size()
            small = pygame.Surface((64, 36), pygame.SRCALPHA)
            for y in range(36):
                for x in range(64):
                    far = max(abs(x - 31.5) / 32, abs(y - 17.5) / 18)
                    small.set_at((x, y), (150, 14, 8, round(max(0, far - 0.62) / 0.38 * 15 * level)))
            pictures[level] = pygame.transform.smoothscale(small, (wide, high))
        return pictures[level]

    def _draw_foe_plate(self, foe):
        """The name and the life of a creature, at the top of the screen."""
        words = self.speech_font.render(foe.kind.name, True, (226, 200, 150))
        box = pygame.Rect(0, 0, max(230, words.get_width() + 30), 42)
        box.midtop = self.screen.get_width() // 2, 10
        plate = pygame.Surface(box.size, pygame.SRCALPHA)
        plate.fill((14, 10, 8, 215))
        self.screen.blit(plate, box)
        pygame.draw.rect(self.screen, (112, 82, 44), box, 1)
        self.screen.blit(words, words.get_rect(midtop=(box.centerx, box.top + 3)))
        bar = pygame.Rect(box.left + 12, box.bottom - 15, box.width - 24, 8)
        pygame.draw.rect(self.screen, (40, 14, 10), bar)
        full = bar.copy()
        full.width = round(bar.width * foe.health / foe.kind.health)
        pygame.draw.rect(self.screen, (164, 34, 24), full)
        pygame.draw.rect(self.screen, (222, 92, 66), (full.left, full.top, full.width, 2))
        pygame.draw.rect(self.screen, (74, 50, 30), bar, 1)
