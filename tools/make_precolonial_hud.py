"""Paint the pre-colonial Philippine HUD art in assets/HUD/precolonial.

Everything is original artwork drawn by this script: carved hardwood, hammered
gold, woven cloth bands, bulul-style guardians and Baybayin lettering. The
positions match obj/hud/hud.py and obj/hud/chest_panel.py, so change a number
here only together with the matching number there.

    python -m pip install numpy opencv-python-headless cairocffi fonttools
    python tools/make_precolonial_hud.py
"""

import math
from pathlib import Path

import cairocffi as cairo
import cv2
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "HUD" / "precolonial"
S = 4  # Paint four times larger, then shrink for smooth edges.
rng = np.random.default_rng(1521)

GOLD = (214, 160, 62)
DARK_GOLD = (150, 102, 36)
WOOD = (92, 54, 30)
DARK_WOOD = (50, 29, 18)
BLACK_WOOD = (24, 16, 12)
RED = (134, 30, 22)
CREAM = (216, 194, 148)
OCHRE = (188, 124, 44)
CLAY = (150, 76, 44)

FONTS = {
    name: TTFont(ROOT / "font" / f"{name}.ttf")
    for name in ("caesar-dressing", "noto-sans-tagalog")
}


def noise(width, height, cell_x, cell_y):
    small = rng.random((max(2, int(height / cell_y) + 2), max(2, int(width / cell_x) + 2)))
    return cv2.resize(small.astype(np.float32), (width, height), interpolation=cv2.INTER_CUBIC)


class Art:
    """A painting with a height map, lit from the top left at the end."""

    def __init__(self, width, height, top=0):
        self.size = (width, height + top)
        self.top = top  # Extra room above y = 0.
        self.w, self.h = width * S, (height + top) * S
        self.color = np.zeros((self.h, self.w, 3), np.float32)
        self.height = np.zeros((self.h, self.w), np.float32)
        self.shine = np.zeros((self.h, self.w), np.float32)
        self.alpha = np.zeros((self.h, self.w), np.float32)
        self.flat = []  # Tiny details painted after the lighting.

    def mask(self, draw):
        surface = cairo.ImageSurface(cairo.FORMAT_A8, self.w, self.h)
        context = cairo.Context(surface)
        context.scale(S, S)
        context.translate(0, self.top)
        context.set_line_cap(cairo.LINE_CAP_ROUND)
        context.set_line_join(cairo.LINE_JOIN_ROUND)
        draw(context)
        surface.flush()
        data = np.frombuffer(surface.get_data(), np.uint8)
        return data.reshape(self.h, surface.get_stride())[:, : self.w].astype(np.float32) / 255

    def add(self, draw, color, rise=1.0, bevel=2.0, shine=0.15, grain=None, solid=True):
        """Raise (or sink, if rise < 0) a shape with a rounded edge."""
        mask = draw if isinstance(draw, np.ndarray) else self.mask(draw)
        inside = cv2.distanceTransform((mask > 0.5).astype(np.uint8), cv2.DIST_L2, 3)
        edge = np.clip(inside / max(1, bevel * S), 0, 1)
        self.height += np.sqrt(1 - (1 - edge) ** 2) * rise * S
        paint = np.empty_like(self.color)
        paint[:] = color
        if grain == "wood":
            fibres = noise(self.w, self.h, 60, 2.2) * 0.6 + noise(self.w, self.h, 150, 9) * 0.6
            paint *= (0.52 + 0.78 * fibres)[..., None]
            self.height += (fibres - 0.6) * mask * 0.9
        elif grain == "gold":
            dents = noise(self.w, self.h, 9, 9) * 0.5 + noise(self.w, self.h, 26, 26) * 0.5
            paint *= (0.76 + 0.44 * dents)[..., None]
            self.height += (dents - 0.5) * mask * 2.2
        elif grain == "clay":
            paint *= (0.8 + 0.4 * noise(self.w, self.h, 14, 5))[..., None]
        m = mask[..., None]
        self.color = self.color * (1 - m) + paint * m
        self.shine = self.shine * (1 - mask) + shine * mask
        if solid:
            self.alpha = np.maximum(self.alpha, mask)
        return mask

    def pattern(self, x, y, width, height, pixels):
        """Weave a small colour pattern; pixels(col, row) gives each thread."""
        for row in range(height):
            for column in range(width):
                color = pixels(column, row)
                if color is None:
                    continue
                y0, x0 = (y + row + self.top) * S, (x + column) * S
                self.color[y0:y0 + S, x0:x0 + S] = color
                self.shine[y0:y0 + S, x0:x0 + S] = 0.03
                self.height[y0:y0 + S, x0:x0 + S] += 0.5 * ((column + row) % 2)

    def finish(self, path=None, depth=1.0):
        dx = cv2.Sobel(self.height, cv2.CV_32F, 1, 0, ksize=3) / 8 * depth
        dy = cv2.Sobel(self.height, cv2.CV_32F, 0, 1, ksize=3) / 8 * depth
        length = np.sqrt(dx * dx + dy * dy + 1)
        nx, ny, nz = -dx / length, -dy / length, 1 / length
        light = np.array((-0.46, -0.66, 0.6))
        light /= np.linalg.norm(light)
        diffuse = np.clip(nx * light[0] + ny * light[1] + nz * light[2], 0, 1)
        half = light + (0, 0, 1)
        half /= np.linalg.norm(half)
        gleam = np.clip(nx * half[0] + ny * half[1] + nz * half[2], 0, 1) ** 26
        # Crevices are darker than ridges.
        wide = cv2.GaussianBlur(self.height, (0, 0), 3.2 * S)
        cavity = np.clip(1 + (self.height - wide) * 0.035, 0.45, 1.25)
        out = self.color * ((0.32 + 1.12 * diffuse) * cavity)[..., None]
        out += (gleam * self.shine * 300)[..., None] * (1.0, 0.86, 0.58)
        for mask, color in self.flat:
            out = out * (1 - mask[..., None]) + np.array(color) * mask[..., None]
        rgba = np.dstack((np.clip(out, 0, 255) * self.alpha[..., None], self.alpha * 255))
        rgba = cv2.resize(rgba.astype(np.float32), self.size, interpolation=cv2.INTER_AREA)
        alpha = np.maximum(rgba[..., 3:], 1e-3) / 255
        rgb = rgba[..., :3] / alpha
        # A touch of sharpening keeps carving crisp at game size.
        rgb += (rgb - cv2.GaussianBlur(rgb, (0, 0), 1.0)) * 0.55
        rgba = np.dstack((np.clip(rgb, 0, 255), rgba[..., 3])).astype(np.uint8)
        if path:
            save(path, rgba)
        return rgba


def save(name, rgba):
    OUT.mkdir(parents=True, exist_ok=True)
    bgra = cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGRA)
    cv2.imwrite(str(OUT / name), bgra)
    print("Painted", OUT / name)


# --------------------------------------------------------------------------
# Shapes
# --------------------------------------------------------------------------


def box(x, y, width, height, radius=0):
    def draw(c):
        if not radius:
            c.rectangle(x, y, width, height)
        else:
            for cx, cy, start in (
                (x + width - radius, y + radius, -90),
                (x + width - radius, y + height - radius, 0),
                (x + radius, y + height - radius, 90),
                (x + radius, y + radius, 180),
            ):
                c.arc(cx, cy, radius, math.radians(start), math.radians(start + 90))
            c.close_path()
        c.fill()
    return draw


def frame(x, y, width, height, thickness, radius=0):
    def draw(c):
        box(x, y, width, height, radius)(c)
        c.set_operator(cairo.OPERATOR_CLEAR)
        t = thickness
        box(x + t, y + t, width - 2 * t, height - 2 * t, max(0, radius - t))(c)
    return draw


def disc(cx, cy, radius):
    def draw(c):
        c.arc(cx, cy, radius, 0, math.tau)
        c.fill()
    return draw


def ring(cx, cy, radius, thickness):
    def draw(c):
        c.set_line_width(thickness)
        c.arc(cx, cy, radius, 0, math.tau)
        c.stroke()
    return draw


def polygon(*points):
    def draw(c):
        for point in points:
            c.line_to(*point)
        c.close_path()
        c.fill()
    return draw


def together(*draws):
    def draw(c):
        for item in draws:
            item(c)
    return draw


def beads(points, radius):
    return together(*(disc(x, y, radius) for x, y in points))


def bead_box(x, y, width, height, step):
    across, down = max(1, round(width / step)), max(1, round(height / step))
    points = [(x + width * i / across, yy) for i in range(across + 1) for yy in (y, y + height)]
    points += [(xx, y + height * i / down) for i in range(1, down) for xx in (x, x + width)]
    return points


def curl(x, y, size, angle=0, flip=1, width=2.4):
    """An okir-style fern: a tapering spiral with leaf lobes on its back."""
    def draw(c):
        c.save()
        c.translate(x, y)
        c.rotate(math.radians(angle))
        c.scale(1, flip)
        steps = 54
        previous = None
        for i in range(steps + 1):
            t = i / steps
            turn = -math.pi / 2 + t * math.tau * 1.25
            reach = size * 0.5 * (1 - t) ** 0.85 + size * 0.04
            px = size * 0.5 + math.cos(turn) * reach - (1 - t) ** 6 * size * 0.5
            py = -size * 0.42 + math.sin(turn) * -reach
            if previous:
                c.set_line_width(max(0.7, width * (1 - 0.6 * t)))
                c.move_to(*previous)
                c.line_to(px, py)
                c.stroke()
            previous = (px, py)
        c.arc(*previous, width * 0.62, 0, math.tau)
        c.fill()
        for along, lean in ((0.16, 0.2), (0.4, 0.45)):
            c.save()
            c.translate(size * (0.35 + along), -size * (0.02 + lean * 0.55))
            c.rotate(-lean * 1.6 + 0.5)
            c.scale(size * 0.24, size * 0.085)
            c.arc(1, 0, 1, 0, math.tau)
            c.restore()
            c.fill()
        c.restore()
    return draw


def rosette(cx, cy, radius, petals=8):
    def draw(c):
        for i in range(petals):
            c.save()
            c.translate(cx, cy)
            c.rotate(math.tau * i / petals)
            c.move_to(radius * 0.26, 0)
            c.curve_to(radius * 0.5, -radius * 0.34, radius * 0.8, -radius * 0.2, radius, 0)
            c.curve_to(radius * 0.8, radius * 0.2, radius * 0.5, radius * 0.34, radius * 0.26, 0)
            c.fill()
            c.restore()
    return draw


def lettering(text, font, size, center, squeeze=1.0):
    """Letter shapes centered on a point (outlines are always crisp)."""
    face = FONTS[font]
    glyphs, names = face.getGlyphSet(), face.getBestCmap()
    scale = size / face["head"].unitsPerEm
    metrics = [(names[ord(char)], face["hmtx"][names[ord(char)]][0]) for char in text]
    total = sum(advance for _, advance in metrics) * scale * squeeze
    capital = getattr(face["OS/2"], "sCapHeight", 0) or face["OS/2"].sTypoAscender * 0.7

    def draw(c):
        c.save()
        c.translate(center[0] - total / 2, center[1] + capital * scale / 2)
        c.scale(scale * squeeze, -scale)
        for name, advance in metrics:
            pen = DecomposingRecordingPen(glyphs)
            glyphs[name].draw(pen)
            for command, points in pen.value:
                if command == "moveTo":
                    c.move_to(*points[0])
                elif command == "lineTo":
                    c.line_to(*points[0])
                elif command == "curveTo":
                    c.curve_to(*(v for point in points for v in point))
                elif command == "qCurveTo":
                    points = list(points)
                    for i, control in enumerate(points[:-1]):
                        last = i == len(points) - 2
                        end = points[-1] if last else tuple(
                            (a + b) / 2 for a, b in zip(control, points[i + 1])
                        )
                        x0, y0 = c.get_current_point()
                        c.curve_to(
                            x0 + (control[0] - x0) * 2 / 3, y0 + (control[1] - y0) * 2 / 3,
                            end[0] + (control[0] - end[0]) * 2 / 3,
                            end[1] + (control[1] - end[1]) * 2 / 3, *end,
                        )
                else:
                    c.close_path()
            c.fill()
            c.translate(advance, 0)
        c.restore()
    return draw


# --------------------------------------------------------------------------
# Weaving
# --------------------------------------------------------------------------


def diamonds(column, row, tall=9, wide=16):
    """A woven diamond band with a small cross in every diamond."""
    middle = tall // 2
    across = abs((column % wide) - wide // 2)
    down = abs(row - middle)
    reach = across * middle / (wide / 2) + down
    if row in (0, tall - 1):
        return OCHRE if column % 4 < 2 else BLACK_WOOD
    if reach < 0.8:
        return CREAM
    if reach < 1.9:
        return RED
    if reach < 3.0:
        return CREAM
    return RED if reach > 4.4 else (40, 22, 18)


def zigzag(column, row):
    peak = abs(column % 8 - 4)
    return (CREAM if peak == row else RED if peak > row else (34, 20, 16))


# --------------------------------------------------------------------------
# Pieces shared by several pictures
# --------------------------------------------------------------------------


def gold_edge(art, x, y, width, height, radius=2, bead_step=0):
    art.add(frame(x, y, width, height, 2.2, radius), GOLD, 1.5, 1.1, 0.6, "gold")
    if bead_step:
        points = bead_box(x + 1.1, y + 1.1, width - 2.2, height - 2.2, bead_step)
        art.add(beads(points, 0.95), GOLD, 1.2, 0.9, 0.9)


def recess(art, x, y, width, height, radius=1, color=BLACK_WOOD):
    art.add(box(x, y, width, height, radius), color, -2.6, 1.6, 0.02, "wood")


def gold_plate(art, x, y, width, height, text, size, font="caesar-dressing"):
    """A hammered gold button with granulated edges and an engraved label."""
    art.add(box(x, y, width, height, 3), BLACK_WOOD, -1.2, 1, 0)
    art.add(box(x + 2, y + 2, width - 4, height - 4, 3), DARK_GOLD, 2.0, 1.6, 0.4, "gold")
    art.add(
        beads(bead_box(x + 4.6, y + 4.6, width - 9.2, height - 9.2, 3.3), 0.85),
        GOLD, 1.3, 0.8, 0.8,
    )
    art.add(box(x + 7, y + 6.6, width - 14, height - 13.2, 2), (62, 34, 18), -1.8, 1.2, 0.05, "wood")
    label = lettering(text, font, size, (x + width / 2, y + height / 2))
    art.add(label, (250, 214, 128), 1.1, 0.7, 0.35)


def guardian(art, cx, base, woman=False, scale=1.0, clip_only=False):
    """A carved wooden guardian in the manner of a seated Cordilleran bulul."""
    def s(value):
        return value * scale

    def limb(points, width):
        def draw(c):
            c.set_line_width(s(width))
            for px, py in points:
                c.line_to(cx + s(px), base + s(py))
            c.stroke()
        return draw

    def oval(px, py, rx, ry):
        def draw(c):
            c.save()
            c.translate(cx + s(px), base + s(py))
            c.scale(s(rx), s(ry))
            c.arc(0, 0, 1, 0, math.tau)
            c.restore()
            c.fill()
        return draw

    plinth = polygon(*((cx + s(px), base + s(py)) for px, py in (
        (-17, 0), (17, 0), (13, -6), (17, -11), (-17, -11), (-13, -6),
    )))
    legs = together(
        limb(((-7, -15), (-12, -29), (-10, -12)), 5.4),
        limb(((7, -15), (12, -29), (10, -12)), 5.4),
    )
    torso = polygon(*((cx + s(px), base + s(py)) for px, py in (
        (-7, -12), (7, -12), (9, -42), (5, -46), (-5, -46), (-9, -42),
    )))
    arms = together(
        limb(((-9, -42), (-14, -33), (-6, -28), (7, -29)), 4.2),
        limb(((9, -42), (14, -33), (6, -27), (-7, -26)), 4.2),
    )
    head = together(oval(0, -54, 8.4, 9.4), limb(((0, -48), (0, -44)), 6))
    ears = together(oval(-8.6, -53, 2.0, 3.2), oval(8.6, -53, 2.0, 3.2))
    everything = together(plinth, legs, torso, arms, head, ears)
    if woman:
        hair = together(oval(0, -63, 7.4, 3.4), oval(0, -68, 3.4, 3.0))
    else:
        hair = together(
            oval(0, -63.2, 7.4, 2.8),
            polygon((cx - s(3), base - s(64)), (cx, base - s(72)), (cx + s(3), base - s(64))),
        )
    everything = together(everything, hair)
    if clip_only:
        return everything

    art.add(plinth, WOOD, 2.6, 2.0, 0.12, "clay")
    art.add(torso, (158, 94, 50), 3.0, 4.0, 0.2, "clay")
    art.add(legs, (166, 100, 54), 2.8, 2.4, 0.22, "clay")
    art.add(arms, (184, 114, 62), 2.6, 2.0, 0.24, "clay")
    art.add(together(head, ears), (206, 134, 78), 2.0, 2.4, 0.26, "clay")
    art.add(hair, (34, 20, 14) if woman else RED, 1.6, 2.0, 0.2)
    # Deep-set cowrie eyes, a long nose and a straight mouth.
    art.add(limb(((0, -56), (0, -51.4)), 1.7), (214, 142, 82), 1.0, 0.8, 0.2)
    for shape, color in (
        (together(oval(-3.9, -55, 1.9, 1.2), oval(3.9, -55, 1.9, 1.2)), (250, 238, 204)),
        (together(oval(-3.8, -55, 0.8, 1.1), oval(3.8, -55, 0.8, 1.1)), (20, 10, 8)),
        (limb(((-2.6, -48.6), (2.6, -48.6)), 1.2), (96, 34, 22)),
    ):
        art.flat.append((art.mask(shape), color))
    # Gold earrings, collar and armbands.
    art.add(together(oval(-8.8, -48.6, 1.8, 2.0), oval(8.8, -48.6, 1.8, 2.0)), GOLD, 1.4, 1, 0.9)
    collar = [(cx + s(8 * math.sin(a)), base - s(45) + s(4.4 * math.cos(a)))
              for a in np.linspace(-1.3, 1.3, 9)]
    art.add(beads(collar, s(1.25)), GOLD, 1.4, 1, 0.9)
    if woman:
        lower = [(cx + s(6.6 * math.sin(a)), base - s(43) + s(8 * math.cos(a)))
                 for a in np.linspace(-1.2, 1.2, 8)]
        art.add(beads(lower, s(1.0)), RED, 1.2, 0.9, 0.6)
    art.add(
        together(limb(((-13.6, -36), (-11, -34.6)), 1.4), limb(((13.6, -36), (11, -34.6)), 1.4)),
        GOLD, 0.8, 0.7, 0.8,
    )
    # A woven loincloth or skirt.
    art.add(oval(0, -16, 6.4, 4.2), RED, 1.0, 1.4, 0.05)
    art.add(limb(((-5, -16), (5, -16)), 1.0), CREAM, 0.3, 0.6, 0)
    return everything


# --------------------------------------------------------------------------
# Pictures
# --------------------------------------------------------------------------

HEALTH = (139, 29)
MANA = (506, 28)
RADIUS = 41
ENERGY = (597, 97)  # a smaller globe under the right buttons
ENERGY_RADIUS = 25
OVERHANG = 18
BUTTONS = (
    ("CHAR", 8, 6, 26), ("QUESTS", 8, 31, 27), ("MAP", 8, 72, 26), ("MENU", 8, 97, 27),
    ("INV", 559, 6, 26), ("SPELLS", 559, 31, 27),
)


def orb_holder(art, center, radius=RADIUS):
    cx, cy = center
    art.add(disc(cx, cy, radius + 5), DARK_WOOD, 3.0, 3.0, 0.15, "wood")
    art.add(ring(cx, cy, radius + 2.6, 3.6), GOLD, 1.8, 1.7, 0.6, "gold")
    count = round(46 * radius / RADIUS)
    points = [
        (cx + math.cos(math.tau * i / count) * (radius + 2.6),
         cy + math.sin(math.tau * i / count) * (radius + 2.6))
        for i in range(count)
    ]
    art.add(beads(points, 1.05), GOLD, 1.3, 1, 0.9)


def paint_panel():
    art = Art(642, 130, OVERHANG)
    art.add(box(0, 0, 642, 134, 3), WOOD, 3, 3, 0.12, "wood")
    # Woven cloth along the bottom and between the side buttons.
    for center in (HEALTH, MANA):
        orb_holder(art, center)
    for x in (88, 188 + 268):
        width = 98 if x == 88 else 98
        recess(art, x, 74, width, 52, 2, (44, 25, 16))
    # Okir scrollwork spreading from each guardian.
    for center in (139, 505):
        for side in (-1, 1):
            art.add(
                together(
                    curl(center + side * 16, 121, 27, -4 if side > 0 else 184, 1 if side > 0 else -1, 3.4),
                    curl(center + side * 19, 98, 17, -18 if side > 0 else 198, 1 if side > 0 else -1, 2.6),
                ),
                (186, 122, 52), 2.0, 1.6, 0.4, "gold",
            )
        art.add(frame(center - 51 if center == 139 else 456, 74, 98, 52, 1.2, 2), DARK_GOLD, 0.8, 0.8, 0.4)
    # Message box: a dark recess framed with a woven band.
    recess(art, 186, 40, 272, 86, 2, (30, 18, 13))
    art.pattern(188, 113, 268, 9, diamonds)
    art.add(box(188, 41, 268, 71, 1), (10, 7, 6), -1.5, 1.2, 0)
    gold_edge(art, 186, 39, 272, 75, 2)
    art.add(box(186, 122.4, 272, 1.8), GOLD, 1, 0.8, 0.6, "gold")
    # Belt.
    recess(art, 203, 4, 240, 36, 2)
    gold_edge(art, 203.5, 4.5, 239, 34, 3, 4.6)
    for index in range(8):
        x = 207 + index * 29
        art.add(box(x, 8, 27, 28, 2), (17, 12, 10), -2.2, 1.6, 0)
        art.add(rosette(x + 13.5, 22, 7, 4), (26, 18, 14), 0.3, 1.4, 0)
        art.add(frame(x - 0.6, 7.4, 28.2, 29.2, 1.0, 2), DARK_GOLD, 0.9, 0.7, 0.5)
    # Buttons. The panel's side posts carry a zigzag weave behind them.
    for left in (5, 556):
        recess(art, left, 3, 82, 57, 2, DARK_WOOD)
    recess(art, 5, 69, 82, 57, 2, DARK_WOOD)
    art.pattern(8, 62, 76, 5, zigzag)
    art.pattern(559, 60, 76, 5, zigzag)
    for text, x, y, height in BUTTONS:
        gold_plate(art, x, y, 76, height, text, 15.5)
    # A gold plaque that holds the globe of energy, with a bud in each corner.
    recess(art, 564, 67, 66, 60, 3, DARK_WOOD)
    art.add(box(567, 69.5, 60, 55, 3), DARK_GOLD, 2.2, 2, 0.4, "gold")
    art.add(beads(bead_box(570.4, 72.9, 53.2, 48.2, 3.8), 1.0), GOLD, 1.4, 1, 0.9)
    for x, y in ((573, 76), (621, 76), (573, 118.5), (621, 118.5)):
        art.add(rosette(x, y, 5.2, 6), (232, 184, 84), 1.6, 1.4, 0.8, "gold")
        art.add(disc(x, y, 1.5), RED, 1.4, 2, 0.7)
    # Thin gold line round the whole board.
    gold_edge(art, 0.5, 0.5, 641, 133, 3)
    for center in (HEALTH, MANA):
        orb_holder(art, center)
        art.add(disc(*center, RADIUS), (16, 11, 10), -5, 9, 0)
    orb_holder(art, ENERGY, ENERGY_RADIUS)
    art.add(disc(*ENERGY, ENERGY_RADIUS), (11, 15, 9), -4, 6, 0)
    guardian(art, HEALTH[0], 128)
    guardian(art, MANA[0], 128, woman=True)
    full = art.finish("panel.png")

    # The liquids are separate so the game can drain them. They stop where a
    # guardian stands in front of the globe.
    for name, center, woman, deep, bright, word in (
        ("health.png", HEALTH, False, (74, 6, 6), (214, 34, 20), "\u170a\u1713\u1711"),
        ("mana.png", MANA, True, (6, 30, 62), (20, 140, 176), "\u1707\u1712\u170f"),
    ):
        paint_liquid(name, center, woman, deep, bright, word)
    # lakas: strength
    paint_liquid("energy.png", ENERGY, None, (8, 44, 10), (70, 176, 44), "\u170e\u1703", ENERGY_RADIUS)
    return full


def paint_liquid(name, center, woman, deep, bright, word, radius=RADIUS):
    """The liquid of one globe. With None for woman, no guardian stands before it."""
    size = radius * 2
    n = size * S
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    # Counted as if every globe were as large as the two big ones.
    dx, dy = (((v + 0.5) / S - radius) * RADIUS / radius for v in (xx, yy))
    distance = np.sqrt(dx * dx + dy * dy)
    light = np.clip(1.08 - np.sqrt((dx + 11) ** 2 + (dy + 12) ** 2) / 56, 0, 1) ** 1.5
    swirl = noise(n, n, 46, 20) * 0.5 + noise(n, n, 100, 60) * 0.5
    level = np.clip(light * (0.72 + 0.6 * swirl), 0, 1)[..., None]
    color = np.array(deep) * (1 - level) + np.array(bright) * level
    # A faint Baybayin word glows inside: buhay (life) and diwa (spirit),
    # spelled the old way, without marking the final consonant.
    layer = Art(size, size)
    glow = layer.mask(lettering(word, "noto-sans-tagalog", 25 * (radius / RADIUS) ** 0.7, (radius, radius - (5 if woman is not None else 0))))
    glow = np.clip(cv2.GaussianBlur(glow, (0, 0), 1.2 * S) * 0.5 + glow * 0.4, 0, 1)[..., None]
    color = color * (1 - glow * 0.55) + np.array((255, 226, 150)) * glow * 0.55
    # Glass highlights.
    spot = np.exp(-(((dx + 15) / 7) ** 2 + ((dy + 19) / 4.5) ** 2))[..., None]
    rim = np.clip(1 - np.abs(distance - 36) / 3, 0, 1) * np.clip((dx + dy) / 50, 0, 1)
    color = color + spot * 150 + rim[..., None] * 60
    alpha = np.clip((RADIUS - distance) * radius / RADIUS * S + 0.5, 0, 1)
    shift = lambda c: c.translate(RADIUS - center[0], RADIUS - center[1])
    figure = None if woman is None else guardian(None, center[0], 128, woman, clip_only=True)

    def cut(c):
        shift(c)
        figure(c)
    if figure is not None:
        alpha *= 1 - layer.mask(cut)
    rgba = np.dstack((np.clip(color, 0, 255) * alpha[..., None], alpha * 255)).astype(np.float32)
    rgba = cv2.resize(rgba, (size, size), interpolation=cv2.INTER_AREA)
    rgba[..., :3] /= np.maximum(rgba[..., 3:], 1) / 255
    save(name, np.clip(rgba, 0, 255).astype(np.uint8))


def paint_slot():
    art = Art(27, 28)
    art.add(box(0, 0, 27, 28, 2), (112, 32, 18), -0.8, 3, 0)
    art.add(frame(0, 0, 27, 28, 2.4, 2), (246, 196, 88), 1.4, 1.1, 0.8, "gold")
    art.finish("slot_selected.png")


def paint_date():
    art = Art(400, 139)
    art.add(box(4, 6, 392, 127, 9), WOOD, 4, 4, 0.14, "wood")
    gold_edge(art, 4, 6, 392, 127, 9)
    art.add(frame(9, 11, 382, 117, 1.4, 6), DARK_GOLD, 0.8, 0.8, 0.5)
    # Sun disc around the day wheel.
    art.add(disc(68, 69, 54), DARK_WOOD, -1.5, 2, 0.05, "wood")
    rays = together(*(
        polygon(*(
            (68 + math.cos(a + d) * r, 69 + math.sin(a + d) * r)
            for d, r in ((-0.13, 40), (0, 53), (0.13, 40))
        ))
        for a in (math.tau * i / 16 for i in range(16))
    ))
    art.add(rays, GOLD, 2, 1.8, 0.6, "gold")
    art.add(ring(68, 69, 38, 5), GOLD, 2, 2.2, 0.6, "gold")
    art.add(disc(68, 69, 35), BLACK_WOOD, -3, 2, 0)
    for x, width in ((124, 118), (255, 117)):
        recess(art, x, 27, width, 39, 3, (14, 9, 7))
        gold_edge(art, x - 1, 26, width + 2, 41, 3, 5)
    for cx in (158, 217, 277, 336):
        art.add(disc(cx, 94, 21), DARK_WOOD, 1.6, 2, 0.1, "wood")
        art.add(ring(cx, 94, 19, 3.2), GOLD, 1.5, 1.4, 0.6, "gold")
        art.add(disc(cx, 94, 17), BLACK_WOOD, -2.6, 2, 0)
    for left, right in ((180, 195), (239, 255), (299, 314)):
        art.add(rosette((left + right) / 2, 94, 6, 4), GOLD, 1.2, 1.2, 0.5, "gold")
    art.pattern(128, 118, 240, 8, lambda c, r: diamonds(c, r, 8, 16))
    art.pattern(128, 14, 240, 5, zigzag)
    art.finish("date.png")


def corners(art, x, y, width, height, size):
    for cx, cy, sx, sy in (
        (x, y, 1, 1), (x + width, y, -1, 1), (x, y + height, 1, -1), (x + width, y + height, -1, -1),
    ):
        art.add(
            polygon((cx, cy), (cx + sx * size, cy), (cx + sx * size * 0.72, cy + sy * size * 0.36),
                    (cx + sx * size * 0.36, cy + sy * size * 0.72), (cx, cy + sy * size)),
            GOLD, 2.2, 2, 0.6, "gold",
        )
        art.add(disc(cx + sx * size * 0.32, cy + sy * size * 0.32, size * 0.15), RED, 1.8, 2, 0.8)


def paint_window(name, width, height):
    """The dark carved board behind the character, pack, map... windows."""
    art = Art(width, height)
    art.add(box(0, 0, width, height, 5), WOOD, 4, 3, 0.14, "wood")
    for y in (6, height - 15):
        art.pattern(16, y, width - 32, 9, diamonds)
    # The same weave turned on its side runs down both edges.
    for x in (6, width - 15):
        art.pattern(x, 16, 9, height - 32, lambda c, r: diamonds(r, c))
    recess(art, 16, 16, width - 32, height - 32, 2, (30, 19, 14))
    gold_edge(art, 15, 15, width - 30, height - 30, 2, 0)
    gold_edge(art, 0.5, 0.5, width - 1, height - 1, 5)
    corners(art, 1, 1, width - 2, height - 2, 24)
    art.finish(name)


def jar(art, cx, base, size):
    """A lidded clay jar with a wave pattern and a red slip."""
    def body(c):
        c.move_to(cx - size * 0.24, base)
        c.curve_to(cx - size * 0.72, base - size * 0.35, cx - size * 0.62, base - size * 0.9,
                   cx - size * 0.3, base - size * 1.02)
        c.line_to(cx + size * 0.3, base - size * 1.02)
        c.curve_to(cx + size * 0.62, base - size * 0.9, cx + size * 0.72, base - size * 0.35,
                   cx + size * 0.24, base)
        c.close_path()
        c.fill()

    art.add(body, CLAY, 7, size * 0.3, 0.12, "clay")
    art.add(box(cx - size * 0.34, base - size * 1.08, size * 0.68, size * 0.1, 2), CLAY, 3, 2, 0.15, "clay")
    art.add(box(cx - size * 0.22, base - size * 1.2, size * 0.44, size * 0.13, 4), (120, 58, 34), 3, 3, 0.15, "clay")
    art.add(disc(cx, base - size * 1.24, size * 0.07), (120, 58, 34), 3, 3, 0.2, "clay")

    def waves(c):
        c.set_line_width(size * 0.028)
        for line in range(3):
            y = base - size * (0.74 - line * 0.075)
            for i in range(41):
                t = i / 40 * 2 - 1
                c.line_to(cx + t * size * 0.52, y + math.sin(t * 15 + line) * size * 0.022)
            c.stroke()
    art.add(waves, (72, 24, 16), -0.8, 1, 0)
    art.add(
        beads([(cx + t * size * 0.5, base - size * (0.5 - 0.05 * (1 - t * t))) for t in np.linspace(-1, 1, 13)],
              size * 0.02),
        CREAM, 0.8, 1, 0.1,
    )


def paint_chest():
    art = Art(491, 742)
    art.add(box(0, 0, 491, 742, 8), WOOD, 5, 5, 0.14, "wood")
    for x in (8, 474):
        art.pattern(x, 60, 9, 628, lambda c, r: diamonds(r, c))
    # Title board.
    art.add(box(56, 14, 372, 48, 6), DARK_GOLD, 3, 3, 0.4, "gold")
    art.add(beads(bead_box(62, 20, 360, 36, 6), 1.5), GOLD, 1.8, 1.4, 0.9)
    recess(art, 68, 25, 348, 26, 3, (52, 28, 17))
    art.add(lettering("CHEST", "caesar-dressing", 28, (242, 38)), (250, 214, 128), 1.6, 1, 0.4)
    for side in (-1, 1):
        art.add(curl(242 + side * 62, 46, 24, 0 if side > 0 else 180, 1 if side > 0 else -1, 3),
                (200, 136, 58), 1.6, 1.4, 0.5, "gold")
        art.add(rosette(242 + side * 128, 38, 10, 8), GOLD, 1.6, 1.4, 0.6, "gold")
    # A corner of the house: split-bamboo wall, woven cloth and mat floor.
    recess(art, 24, 76, 443, 368, 4, (40, 26, 18))
    for i in range(37):
        shade = 0.72 + 0.2 * rng.random()
        art.add(box(28 + i * 11.8, 80, 10.8, 250), tuple(v * shade for v in (112, 82, 46)), 2, 4.6, 0.08)
    for y in (108, 300):
        art.add(box(28, y, 435, 7), DARK_WOOD, 2, 3, 0.1, "wood")
    for row in range(0, 108, 6):
        for column in range(0, 435, 12):
            light = ((column // 12) + (row // 6)) % 2
            art.color[(332 + row) * S:(338 + row) * S, (28 + column) * S:min(463, 40 + column) * S] = (
                (118, 82, 46) if light else (84, 52, 30)
            )
            art.height[(332 + row) * S:(338 + row) * S, (28 + column) * S:min(463, 40 + column) * S] += light * 2
    for column in range(0, 270):
        for row in range(0, 63):
            band = row % 21
            color = diamonds(column, min(8, band), 9, 18) if band < 9 else (
                (96, 22, 18) if band in (9, 20) else zigzag(column, band - 12) if 12 <= band < 17 else (34, 20, 16)
            )
            y0, x0 = (122 + row * 2) * S, (110 + column) * S
            art.color[y0:y0 + 2 * S, x0:x0 + S] = color
            art.shine[y0:y0 + 2 * S, x0:x0 + S] = 0
    art.add(box(100, 116, 291, 6, 3), DARK_WOOD, 3, 3, 0.2, "wood")
    # Lamplight falls on the middle of the room.
    yy, xx = np.mgrid[0:art.h, 0:art.w].astype(np.float32) / S
    glow = np.exp(-(((xx - 245) / 190) ** 2 + ((yy - 270) / 150) ** 2))
    room = (xx > 28) & (xx < 463) & (yy > 80) & (yy < 440)
    art.color[room] *= (0.34 + 0.72 * glow)[room][:, None]
    jar(art, 72, 418, 84)
    jar(art, 420, 418, 84)
    # The open wooden chest.
    lid = polygon((128, 296), (363, 296), (345, 186), (146, 186))
    art.add(lid, (104, 58, 32), 4, 5, 0.15, "wood")
    art.add(polygon((142, 286), (349, 286), (335, 198), (156, 198)), (44, 24, 16), -4, 4, 0.05, "wood")
    for side in (-1, 1):
        art.add(
            together(
                curl(245.5 + side * 12, 270, 46, 0 if side > 0 else 180, 1 if side > 0 else -1, 5),
                curl(245.5 + side * 56, 262, 30, -14 if side > 0 else 194, 1 if side > 0 else -1, 4),
            ),
            (176, 112, 48), 2.6, 2.2, 0.4, "gold",
        )
    art.add(rosette(245.5, 234, 15, 8), GOLD, 2.4, 2, 0.7, "gold")
    art.add(polygon((128, 296), (363, 296), (354, 322), (137, 322)), (22, 13, 10), -5, 5, 0)
    # Gold, beads and shells inside.
    for _ in range(150):
        x, y = rng.uniform(144, 347), rng.uniform(301, 320)
        y -= 9 * math.exp(-((x - 245) / 60) ** 2)
        color = (GOLD, GOLD, GOLD, RED, CREAM, (52, 118, 104))[rng.integers(6)]
        art.add(disc(x, y, rng.uniform(2.6, 5.2)), color, 2, 3, 0.8)
    art.add(box(120, 318, 251, 98, 4), (116, 66, 36), 6, 6, 0.18, "wood")
    art.add(box(114, 312, 263, 13, 4), (132, 78, 44), 4, 4, 0.2, "wood")
    art.add(box(114, 407, 263, 13, 4), (98, 54, 30), 4, 4, 0.2, "wood")
    for index in range(9):
        cx = 141.5 + index * 26
        art.add(polygon((cx - 11, 366), (cx, 344), (cx + 11, 366), (cx, 388)), CREAM, 1, 1.4, 0.35)
        art.add(polygon((cx - 7, 366), (cx, 352), (cx + 7, 366), (cx, 380)), (92, 24, 18), 0.5, 1, 0.1)
        art.add(disc(cx, 366, 2.4), GOLD, 1.4, 1.6, 0.8)
    for y in (333, 393):
        art.add(box(126, y, 239, 3), GOLD, 1.2, 1.2, 0.6, "gold")
    for x in (120, 355):
        art.add(box(x, 314, 16, 104, 2), DARK_GOLD, 2.2, 2, 0.5, "gold")
        art.add(beads([(x + 8, y) for y in range(322, 416, 12)], 2.2), GOLD, 1.6, 1.6, 0.9)
    art.add(disc(245.5, 340, 13), DARK_GOLD, 2.4, 2.4, 0.6, "gold")
    art.add(rosette(245.5, 340, 11, 8), GOLD, 1.6, 1.6, 0.8)
    gold_edge(art, 24, 76, 443, 368, 4, 0)
    # Item grid, matching GRID_RECT in chest_panel.py.
    gold_edge(art, 28, 458, 434, 184, 4, 7)
    art.add(box(34, 464, 422, 172, 2), DARK_GOLD, -1, 2, 0.3)
    for row in range(4):
        for column in range(10):
            x, y = 36 + column * 41.8, 466 + row * 42
            art.add(box(x + 1, y + 1, 39.8, 40, 3), (24, 16, 13), -2.4, 2, 0)
            art.add(rosette(x + 20.9, y + 21, 10, 4), (34, 23, 18), 0.4, 1.6, 0)
    gold_plate(art, 80, 656, 148, 40, "TAKE ALL", 21)
    gold_plate(art, 260, 656, 150, 40, "CLOSE", 21)
    gold_edge(art, 1, 1, 489, 740, 8)
    corners(art, 2, 2, 487, 738, 42)
    art.pattern(60, 710, 371, 9, diamonds)
    # The corner button.
    art.add(box(450, 5, 36, 36, 4), DARK_GOLD, 3, 2.4, 0.5, "gold")
    recess(art, 455, 10, 26, 26, 3, RED)

    def cross(c):
        c.set_line_width(3.6)
        for a, b in (((462, 17), (474, 29)), ((474, 17), (462, 29))):
            c.move_to(*a)
            c.line_to(*b)
            c.stroke()
    art.add(cross, CREAM, 1.4, 1.2, 0.2)
    art.finish("chest.png")


def main():
    paint_panel()
    paint_slot()
    paint_date()
    paint_window("window.png", 440, 320)
    paint_window("window_small.png", 370, 205)
    paint_chest()


if __name__ == "__main__":
    main()
