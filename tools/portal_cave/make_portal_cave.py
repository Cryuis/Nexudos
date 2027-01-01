"""Paint the portal hall and the worlds seen through its gateways.

    python tools/portal_cave/make_portal_cave.py            everything, about 12 minutes
    python tools/portal_cave/make_portal_cave.py way-out    only the view of the island

Needs numpy, Pillow and gcc; the game itself does not. cave_render.c draws the
hall in the game's own slant and looks through every gateway from several places; the
game shows the view from straight ahead. The pictures go to assets/cave, and
assets/cave/cave.json says where each belongs, counted in pixels from the middle of the
great hall's first tile.
"""

import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "assets/cave"
WIDTH, HEIGHT, LEFT, TOP = 2060, 1400, -960, -490
VIEW = 116, 272
GLASS, GATEWAY, THING, RAIL, CHAIN, LOCK = 10, 30, 40, 60, 80, 90
ACTS, WAY_OUT, BRAZIERS, RAILS = 5, 5, 20, 17
EYES = np.linspace(-1.9, 1.9, 15)  # where one looks from, left to right
ISLAND = 6  # the number of the view out of the cave
# The middle of each gateway's doorstep, in tiles as they are walked on.
DOORS = ((-0.5, 6.6), (6.6, -0.5), (-14.5, 14.0), (12.5, -22.5), (26.5, 7.5))
EXIT = (1.5, 33.0)
# The world shown in each of the small portals in the dark.
FAR_VIEWS = ((4, 0.9), (2, -0.9), (5, 1.0), (2, 1.3), (1, 1.0), (3, 0.9), (4, -1.3), (5, -1.0))


def soften(rgb, saturation):
    rgb = rgb.astype(np.float32)
    gray = (rgb @ np.array((0.3, 0.59, 0.11), np.float32))[..., None]
    return np.clip(gray + (rgb - gray) * saturation, 0, 255)


class Renderer:
    def __init__(self, folder, samples):
        self.folder, self.samples = Path(folder), samples
        self.program = self.folder / "cave_render"
        subprocess.run(
            ["gcc", "-O3", "-march=native", "-ffast-math", "-fopenmp",
             str(HERE / "cave_render.c"), "-o", str(self.program), "-lm"], check=True)

    def hall(self, chains):
        name = self.folder / "hall"
        subprocess.run([str(self.program), "cave", str(self.samples), str(chains), str(name)], check=True)
        n = self.samples
        rgb = np.fromfile(f"{name}.rgb", np.uint8).reshape(HEIGHT, WIDTH, 3)
        ids = np.fromfile(f"{name}.id", np.uint8).reshape(HEIGHT, WIDTH, n * n)
        return soften(rgb, 0.95), ids

    def view(self, act, eye):
        name = self.folder / "view"
        subprocess.run([str(self.program), "view", str(act), "3", f"{eye:.4f}", str(name)], check=True)
        return soften(np.fromfile(f"{name}.rgb", np.uint8).reshape(VIEW[1], VIEW[0], 3), 0.95)


def box_of(share):
    rows, columns = np.where(share.max(1) > 0)[0], np.where(share.max(0) > 0)[0]
    return columns[0], rows[0], columns[-1] + 1, rows[-1] + 1


def cut_out(rgb, share, name):
    """Save one thing of the hall with everything round it see-through."""
    x0, y0, x1, y1 = box_of(share)
    picture = np.dstack((rgb, share * 255))[y0:y1, x0:x1]
    Image.fromarray(picture.round().astype(np.uint8)).save(OUT / name, optimize=True)
    return [int(x0 + LEFT), int(y0 + TOP)]


def share_of(ids, *numbers):
    return np.isin(ids, numbers).mean(2)


def save_strip(pictures, share, name):
    """Put pictures of one opening side by side, cut to its shape."""
    x0, y0, x1, y1 = box_of(share)
    strip = np.zeros((y1 - y0, (x1 - x0) * len(pictures), 4), np.uint8)
    for i, picture in enumerate(pictures):
        part = strip[:, i * (x1 - x0):(i + 1) * (x1 - x0)]
        part[..., :3] = picture.round()
        part[..., 3] = (share[y0:y1, x0:x1] * 255).round()
    Image.fromarray(strip).save(OUT / name, optimize=True)
    return [int(x0 + LEFT), int(y0 + TOP)]


def fit(seen, door, sideways, box):
    """Cut the part of a view that fills a gateway, standing on its doorstep."""
    (x, y), (x0, y0, x1, y1) = door, box
    left = round((x - y) * 25 + sideways - LEFT - VIEW[0] / 2)
    top = round((x + y) * 12 - 4 + 25 - TOP - (VIEW[1] - 2))
    down = np.clip(np.arange(y0, y1) - top, 0, VIEW[1] - 1)
    over = np.clip(np.arange(x0, x1) - left, 0, VIEW[0] - 1)
    return seen[down][:, over]


def repaint_way_out():
    """Paint the view of the island anew, in the opening it already has."""
    places = json.loads((OUT / "cave.json").read_text(encoding="utf-8"))
    picture = np.asarray(Image.open(OUT / "way_out.png")).copy()
    x0, y0 = places["way_out"][0] - LEFT, places["way_out"][1] - TOP
    box = x0, y0, x0 + picture.shape[1], y0 + picture.shape[0]
    with tempfile.TemporaryDirectory() as folder:
        picture[..., :3] = fit(Renderer(folder, 3).view(ISLAND, 0), EXIT, -8, box).round()
    Image.fromarray(picture).save(OUT / "way_out.png", optimize=True)


def main():
    if "way-out" in sys.argv:
        return repaint_way_out()
    samples = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.png"):
        old.unlink()
    with tempfile.TemporaryDirectory() as folder:
        renderer = Renderer(folder, samples)
        rgb, ids = renderer.hall(0)
        places = {"cave": [LEFT, TOP], "eyes": len(EYES), "views": [], "chains": [], "things": {}}

        for i, seen in enumerate(FAR_VIEWS):
            seen = renderer.view(*seen)
            share = share_of(ids, GLASS + ACTS + 1 + i)
            x0, y0, x1, y1 = box_of(share)
            wide, high = VIEW
            use = high * 0.92 * (x1 - x0) / (y1 - y0)
            left = (wide - min(wide, use)) / 2
            far = Image.fromarray(seen.astype(np.uint8)).crop(
                [round(v) for v in (left, high * 0.02, wide - left, high * 0.94)])
            far = np.asarray(far.resize((x1 - x0, y1 - y0), Image.LANCZOS), np.float32) * 0.85
            part = share[y0:y1, x0:x1, None]
            rgb[y0:y1, x0:x1] = rgb[y0:y1, x0:x1] * (1 - part) + far * part

        first = None
        for act, (x, y) in enumerate(DOORS, 1):
            share = share_of(ids, GLASS + act - 1)
            x0, y0, x1, y1 = box_of(share)
            # Set back a little into the gateway.
            sideways = -8 if act in (1, 3) else 8
            seen = [fit(renderer.view(act, eye), (x, y), sideways, (x0, y0, x1, y1)) for eye in EYES]
            places["views"].append(save_strip(seen, share, f"view_{act}.png"))
            first = first or (share, x0, y0, x1, y1)

        share = share_of(ids, GLASS + WAY_OUT)
        x0, y0, x1, y1 = box_of(share)
        seen = renderer.view(ISLAND, 0)
        places["way_out"] = save_strip([fit(seen, EXIT, -8, (x0, y0, x1, y1))], share, "way_out.png")

        for name, number in [(f"brazier_{i}", THING + i) for i in range(BRAZIERS)] + \
                [(f"rail_{i}", RAIL + i) for i in range(RAILS)] + [("gateway_5", GATEWAY + 4)]:
            share = share_of(ids, number)
            if share.max() > 0:
                places["things"][name] = cut_out(rgb, share, f"{name}.png")

        # The way back out of Act 1 is the same gateway, standing in the open.
        share, x0, y0, x1, y1 = first
        gateway = np.clip(share_of(ids, GATEWAY) + share, 0, 1)
        hall = Image.fromarray(rgb.astype(np.uint8))
        high = y1 - y0
        seen = hall.crop((760, 480, 1210, 860)).resize((round(high * 450 / 380), high), Image.LANCZOS)
        seen = np.asarray(seen, np.float32)
        shift = (seen.shape[1] - (x1 - x0)) // 2
        seen = seen[:, shift:shift + x1 - x0]
        part = share[y0:y1, x0:x1, None]
        open_air = rgb * 0.85
        open_air[y0:y1, x0:x1] = open_air[y0:y1, x0:x1] * (1 - part) + seen * part
        corner = cut_out(open_air, gateway, "way_back.png")
        x, y = DOORS[0]
        places["way_back"] = [round((x - y) * 25 - corner[0]), round((x + y) * 12 - corner[1])]

        # Places in the dark where sparks may drift.
        rows, columns = np.where((ids == 0).all(2))
        picks = np.random.default_rng(3).choice(len(rows), 90, replace=False)
        places["sparks"] = [[int(columns[i] + LEFT), int(rows[i] + TOP)] for i in picks]

        Image.fromarray(rgb.round().astype(np.uint8)).save(OUT / "cave.png", optimize=True)
        chained, ids = renderer.hall(1)
        for act in range(2, ACTS + 1):
            share = share_of(ids, CHAIN + act - 1, LOCK + act - 1)
            places["chains"].append(cut_out(chained, share, f"chains_{act}.png"))
    (OUT / "cave.json").write_text(json.dumps(places) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
