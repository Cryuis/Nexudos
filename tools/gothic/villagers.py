"""Dress the townsman of npc_diagonal.png as each of the island's villagers.

Every sheet has 8 frames across and 8 facings down, in the order front,
front-right, right, back-right, back, back-left, left, front-left.
"""

import cv2
import numpy as np

from common import grade, to_palette

CELL = (60, 92)  # width and height of one picture
FEET = 86  # row the soles stand on
SCALE = 71 / 94.5
SS = 4
# Where a carried pole stands for each facing: across, and whether it is nearer
# than the body.
POLE = ((-12, True), (-13, True), (6, True), (13, False), (12, False), (13, False), (-6, True), (12, True))

LOOKS = {
    # name: main cloth, second cloth, and what is worn or carried
    "townsman": (None, None, ()),
    "elder": ((74, 70, 96), (150, 142, 122), ("white_hair", "staff")),
    "guard": ((74, 34, 26), (96, 70, 46), ("helmet", "spear")),
    "watchman": ((52, 58, 66), (92, 78, 58), ("helmet", "spear")),
    "merchant": ((166, 118, 40), (128, 88, 58), ("turban",)),
    "farmer": ((66, 84, 40), (134, 118, 82), ("hat",)),
    "planter": ((128, 108, 70), (112, 84, 54), ("hat",)),
    "fisher": ((44, 78, 86), (130, 116, 88), ("hat", "pole")),
    "woodcutter": ((92, 60, 34), (92, 82, 58), ("firewood",)),
    "porter": ((126, 58, 34), (120, 112, 86), ("basket",)),
    "hermit": ((84, 82, 74), (102, 98, 86), ("white_hair", "staff", "hat")),
}


def _cells(sheet):
    height, width = sheet.shape[:2]
    for row in range(8):
        top, bottom = round(row * height / 8), round((row + 1) * height / 8)
        for frame in range(8):
            left = round(frame * width / 8)
            yield row, frame, sheet[top:bottom, left : left + round(width / 8)]


def _dye(rgb, main, second):
    """Red cloth takes the main color and pale cloth the second."""
    value = rgb.max(2)
    spread = value - rgb.min(2)
    red = (rgb[..., 0] > rgb[..., 1] * 1.55) & (spread > 22)
    pale = ~red & (value > 62) & (rgb[..., 1] > rgb[..., 0] * 0.72)
    out = rgb.copy()
    for mask, color, middle in ((red, main, 95.0), (pale, second, 120.0)):
        if color is not None:
            out = np.where(mask[..., None], np.array(color) * (value / middle)[..., None], out)
    return out


class Painter:
    """Draws on a cell at a larger size, with (0, 0) at the figure's soles."""

    def __init__(self):
        self.a = np.zeros((CELL[1] * SS, CELL[0] * SS, 4), np.float32)

    def p(self, x, y):
        return round((CELL[0] / 2 + x) * SS), round((FEET + y) * SS)

    def line(self, x0, y0, x1, y1, width, color):
        cv2.line(self.a, self.p(x0, y0), self.p(x1, y1), (*color, 255), max(1, round(width * SS)), cv2.LINE_AA)

    def shape(self, points, color):
        cv2.fillPoly(self.a, [np.array([self.p(*q) for q in points], np.int32)], (*color, 255), cv2.LINE_AA)

    def oval(self, x, y, rx, ry, color):
        cv2.ellipse(self.a, self.p(x, y), (round(rx * SS), round(ry * SS)), 0, 0, 360, (*color, 255), -1, cv2.LINE_AA)

    def result(self):
        return cv2.resize(self.a, CELL, interpolation=cv2.INTER_AREA)


def _over(base, top):
    alpha = top[..., 3:] / 255
    base[..., :3] = base[..., :3] * (1 - alpha) + top[..., :3] * alpha
    base[..., 3] = np.maximum(base[..., 3], top[..., 3])


def _gear(items, row, head_x, head_y, sway):
    """What is worn, split into the part behind the figure and the part before."""
    back, front = Painter(), Painter()
    x, y = head_x, head_y  # the crown of the head
    if "helmet" in items:
        front.oval(x, y + 3.4, 5.4, 4.2, (70, 58, 40))
        front.oval(x - 1.4, y + 2.4, 2.8, 2.2, (118, 100, 70))
        front.line(x - 5.4, y + 6, x + 5.4, y + 6, 1.4, (52, 32, 22))
        front.line(x, y - 1, x, y - 5, 1.4, (120, 40, 28))
    if "turban" in items:
        for k, tone in enumerate((0.7, 1.0, 0.85)):
            front.oval(x + (k - 1) * 0.6, y + 4.4 - k * 1.7, 5.8 - k * 0.9, 2.2, tuple(v * tone for v in (170, 128, 52)))
    if "hat" in items:
        front.oval(x, y + 6, 12, 4.2, (54, 42, 24))
        front.shape([(x - 12, y + 5.4), (x, y - 3.4), (x + 12, y + 5.4), (x + 6, y + 8.4), (x - 6, y + 8.4)], (132, 108, 64))
        front.shape([(x + 1, y - 3.4), (x + 12, y + 5.4), (x + 6, y + 8.4), (x + 1, y + 8.8)], (88, 70, 42))
        for k in (-7, -3.5):
            front.line(x, y - 3, x + k, y + 7.4, 0.5, (96, 76, 44))
    if "basket" in items:
        front.oval(x, y - 1, 7.6, 2.6, (62, 44, 26))
        front.shape([(x - 9, y - 9), (x + 9, y - 9), (x + 7, y - 0.6), (x - 7, y - 0.6)], (116, 86, 50))
        for k in (-6.5, -3.8, -1.4):
            front.line(x - 8.4, y + k, x + 8.4, y + k, 0.5, (72, 50, 28))
        front.oval(x, y - 9, 9, 3, (70, 50, 30))
        for k in range(5):
            front.oval(x - 5.4 + k * 2.7, y - 9.8 - (k % 2), 2.1, 1.7, (92, 104, 48) if k % 2 else (140, 76, 38))
    if "firewood" in items:
        layer = front if row in (3, 4, 5) else back
        side = {2: -8, 6: 8}.get(row, 0)
        for k in range(6):
            yy = -47 + k * 3.0
            layer.line(side - 11 + (k % 2), yy, side + 11 - (k % 3), yy - 1.5, 2.8, (58, 40, 26))
            layer.line(side - 11 + (k % 2), yy - 0.6, side + 10 - (k % 3), yy - 2.1, 1.1, (110, 82, 54))
            layer.oval(side - 11 + (k % 2), yy, 1.3, 1.4, (142, 112, 74))
        layer.line(side - 5, -49, side - 5, -30, 0.9, (120, 104, 66))
        layer.line(side + 5, -50, side + 5, -31, 0.9, (120, 104, 66))
    px, near = POLE[row]
    px += sway
    layer = front if near else back
    if "spear" in items:
        layer.line(px, 0, px, -72, 1.7, (66, 46, 30))
        layer.line(px - 0.4, 0, px - 0.4, -72, 0.6, (124, 94, 62))
        layer.shape([(px - 2.4, -72), (px, -83), (px + 2.4, -72), (px, -69)], (136, 138, 132))
        layer.shape([(px, -83), (px + 2.4, -72), (px, -69)], (78, 82, 80))
        layer.line(px - 1.6, -68, px + 1.6, -68, 1.4, (130, 42, 28))
    if "staff" in items:
        layer.line(px, 0, px, -60, 2.2, (58, 42, 28))
        layer.line(px - 0.5, 0, px - 0.5, -60, 0.8, (122, 96, 66))
        layer.oval(px, -61, 2.4, 2.4, (96, 74, 48))
    if "pole" in items:
        lean = 6 if px > 0 else -6
        layer.line(px, -8, px + lean, -82, 1.3, (120, 102, 60))
        layer.line(px + lean, -82, px + lean * 1.6, -52, 0.5, (150, 146, 130))
        layer.line(px + lean * 1.6, -52, px + lean * 1.6, -49, 0.8, (112, 116, 112))
    return back.result(), front.result()


def make_sheet(sheet, look):
    main, second, items = LOOKS[look]
    out = np.zeros((CELL[1] * 8, CELL[0] * 8, 4), np.uint8)
    y, x = np.mgrid[0 : CELL[1], 0 : CELL[0]] + 0.5
    shadow = 120 * np.clip(1.15 - np.hypot((x - CELL[0] / 2 - 3) / 15, (y - FEET + 1) / 5), 0, 1)
    for row, frame, cell in _cells(sheet):
        cell = cell.astype(np.float32)
        # The sheet has a smudged, half-clear background: keep only the figure.
        count, labels, stats, _ = cv2.connectedComponentsWithStats((cell[..., 3] > 150).astype(np.uint8))
        body = labels == 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])
        rgb = grade(_dye(cell[..., :3], main, second), 0.98, 0.70, 1.0)
        ys, xs = np.nonzero(body)
        size = (round(cell.shape[1] * SCALE), round(cell.shape[0] * SCALE))
        weight = body[..., None].astype(np.float32)
        small = cv2.resize(rgb * weight, size, interpolation=cv2.INTER_AREA)
        solid = cv2.resize(weight[..., 0], size, interpolation=cv2.INTER_AREA)
        small = small / np.maximum(solid, 1e-3)[..., None]
        middle = (np.median(xs) + 0.5) * SCALE
        bottom = (ys.max() + 1) * SCALE
        figure = np.zeros((CELL[1], CELL[0], 4), np.float32)
        left, top = round(CELL[0] / 2 - middle), round(FEET - bottom)
        for sy in range(size[1]):
            if 0 <= sy + top < CELL[1]:
                a, b = max(0, -left), min(size[0], CELL[0] - left)
                figure[sy + top, a + left : b + left, :3] = small[sy, a:b]
                figure[sy + top, a + left : b + left, 3] = 255 * (solid[sy, a:b] > 0.5)
        rows = np.nonzero(figure[..., 3].max(1))[0]
        crown = rows[0]
        band = np.nonzero(figure[crown : crown + 7, :, 3].max(0))[0]
        head = band.mean() + 0.5 - CELL[0] / 2
        if "white_hair" in items:
            part = figure[crown : crown + (6 if row in (0, 1, 7) else 10)]
            tone = 0.75 + part[..., :3].max(2, keepdims=True) / 260
            part[..., :3] = np.where(part[..., 3:] > 0, np.array((136, 132, 120)) * tone, part[..., :3])
        sway = (0, 0.6, 1, 0.6, 0, -0.6, -1, -0.6)[frame]
        back, front = _gear(items, row, head, crown - FEET, sway)
        picture = np.zeros_like(figure)
        picture[..., 3] = shadow
        for layer in (back, figure, front):
            _over(picture, layer)
        solid = picture[..., 3] > 130
        rgb = np.where(solid[..., None], to_palette(picture[..., :3], 4), 0)
        alpha = np.where(solid, 255, np.minimum(picture[..., 3], shadow))
        out[row * CELL[1] : (row + 1) * CELL[1], frame * CELL[0] : (frame + 1) * CELL[0]] = np.dstack((rgb, alpha)).astype(np.uint8)
    return out
