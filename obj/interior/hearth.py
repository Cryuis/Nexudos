"""The stone hearth with its extended chimney and open fire."""

from pathlib import Path

import pygame

from obj.interior.prop import InteriorProp, SPRITE_RECTS, _load_sheet


# Vertical stone shaft rows inside the source hearth crop (y0..y1) and how many
# source pixels to add so the chimney rises cleanly past the 132 px wall top.
_SHAFT_SLICE = (24, 40)
_CROWN_END = 24
_CHIMNEY_EXTENSION_SRC = 84
_BODY_HEIGHT = 104
FIRE_PATH = Path(__file__).resolve().parents[2] / "assets/interior/hearth_fire.png"
FIRE_FRAMES = 16
FIRE_SPEED = 14  # frames a second
# Where the middle of the logs lies, in the finished picture.
FIRE_SPOT = (43, 118)
_fire = []


def fire_frames():
    if not _fire:
        strip = pygame.image.load(str(FIRE_PATH))
        if pygame.display.get_surface() is not None:
            strip = strip.convert_alpha()
        wide = strip.get_width() // FIRE_FRAMES
        _fire.extend(
            strip.subsurface((i * wide, 0, wide, strip.get_height())) for i in range(FIRE_FRAMES)
        )
    return _fire


def draw_fire(surface, corner, time):
    """Burn the logs of a hearth whose picture has its top left at corner."""
    frame = fire_frames()[int(time * FIRE_SPEED) % FIRE_FRAMES]
    surface.blit(
        frame, frame.get_rect(midbottom=(corner[0] + FIRE_SPOT[0], corner[1] + FIRE_SPOT[1] + 4))
    )


def _build_hearth_image():
    source = _load_sheet().subsurface(pygame.Rect(SPRITE_RECTS["hearth"])).copy()
    src_w, src_h = source.get_size()
    extended_h = src_h + _CHIMNEY_EXTENSION_SRC
    extended = pygame.Surface((src_w, extended_h), pygame.SRCALPHA)

    # Top chimney crown.
    crown = source.subsurface((0, 0, src_w, _CROWN_END))
    extended.blit(crown, (0, 0))

    # Repeat the stone shaft band to raise the chimney above the wall rail.
    band_y0, band_y1 = _SHAFT_SLICE
    band_h = band_y1 - band_y0
    band = source.subsurface((0, band_y0, src_w, band_h))
    y = _CROWN_END
    step = 0
    while y < _CROWN_END + _CHIMNEY_EXTENSION_SRC:
        remaining = _CROWN_END + _CHIMNEY_EXTENSION_SRC - y
        chunk_h = min(band_h, remaining)
        chunk = band.subsurface((0, 0, src_w, chunk_h))
        # Subtle alternation avoids flat vertical stripes on the stone masonry.
        if step % 2 == 1:
            chunk = chunk.copy()
            chunk.fill((242, 238, 234, 255), special_flags=pygame.BLEND_RGBA_MULT)
        extended.blit(chunk, (0, y))
        y += chunk_h
        step += 1

    # Lower chimney breast, mantle, firebox, and stone apron.
    body = source.subsurface((0, _CROWN_END, src_w, src_h - _CROWN_END)).copy()

    # The bricks inside the arch are lit by the fire that is drawn over them.
    glow = pygame.Surface(body.get_size())
    for step in range(12):
        reach = 1 - step / 12
        pygame.draw.ellipse(
            glow,
            (9 * step, 4 * step, step),
            pygame.Rect(0, 0, round(84 * reach), round(100 * reach)).move(
                93 - round(42 * reach), 116 - round(50 * reach)
            ),
        )
    lit = body.copy()
    lit.fill((0, 0, 0, 0))
    lit.blit(glow, (0, 0))
    lit.blit(body, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
    for _ in range(2):
        body.blit(lit, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
    extended.blit(body, (0, _CROWN_END + _CHIMNEY_EXTENSION_SRC))

    scale = _BODY_HEIGHT / src_h
    target_size = (
        max(1, round(src_w * scale)),
        max(1, round(extended_h * scale)),
    )
    return pygame.transform.smoothscale(extended, target_size)


class Hearth(InteriorProp):
    """A stone fireplace with a tall chimney rising up the back-left wall."""

    sprite = "hearth"
    height = round((216 + _CHIMNEY_EXTENSION_SRC) * _BODY_HEIGHT / 216)
    footprint = (1, 2)
    blocks = True

    def __init__(self):
        self.image = _build_hearth_image()
