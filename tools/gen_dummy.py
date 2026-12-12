#!/usr/bin/env python3
"""Write the training dummy (dq:dummy): a straw-stuffed sack man on a post.

One item display draws it (src/enemies/dummy.tc). Boxes are in pixels (16 px
= 1 block) with the pivot on the ground between the feet, so the display can
rock it about its base. Model boxes must stay within -16..32, so it is built
at half size and shown twice as big. Its front is -z.
"""
import json
import pathlib
import random

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSETS = ROOT / "resourcepack/assets/dq"
SIZE = 32

# texture regions (pixels of the 32x32 texture): x0, y0, x1, y1
REGIONS = {"sack": (0, 0, 12, 14), "face": (12, 0, 22, 10), "target": (0, 14, 12, 28), "wood": (24, 0, 28, 32),
           "end": (28, 0, 32, 4), "rope": (12, 12, 24, 14), "straw": (12, 16, 24, 20), "patch": (12, 22, 18, 28), "cloth": (18, 22, 24, 28)}

# name, from, to, texture, {face: other texture}, tilt (axis, degrees, origin)
BOXES = [
    ("foot1",  (-9, 0, -1.5), (9, 2, 1.5), "wood", {"east": "end", "west": "end"}, None),
    ("foot2",  (-1.5, 0, -9), (1.5, 2.02, 9), "wood", {"north": "end", "south": "end"}, None),
    ("post",   (-1.5, 2, -1.5), (1.5, 13, 1.5), "wood", {}, None),
    ("skirt",  (-4.5, 10.5, -3), (4.5, 12.5, 3), "straw", {}, None),
    ("body",   (-5, 12, -3.5), (5, 23, 3.5), "sack", {"north": "target"}, None),
    ("belt",   (-5.3, 15, -3.8), (5.3, 16.2, 3.8), "rope", {}, None),
    ("armbar", (-12, 19.5, -1), (12, 21.5, 1), "wood", {"east": "end", "west": "end"}, None),
    ("sleeve1", (5, 18.5, -2), (10, 22.5, 2), "sack", {}, None),
    ("sleeve2", (-10, 18.5, -2), (-5, 22.5, 2), "sack", {}, None),
    ("cuff1",  (9.5, 18.2, -2.3), (10.5, 22.8, 2.3), "rope", {}, None),
    ("cuff2",  (-10.5, 18.2, -2.3), (-9.5, 22.8, 2.3), "rope", {}, None),
    ("tuft1",  (10.5, 19, -1.5), (12.6, 22, 1.5), "straw", {}, None),
    ("tuft2",  (-12.6, 19, -1.5), (-10.5, 22, 1.5), "straw", {}, None),
    ("neck",   (-2.5, 23, -2.5), (2.5, 24.5, 2.5), "rope", {}, None),
    ("head",   (-4, 24, -4), (4, 32, 4), "cloth", {"north": "face"}, ("z", 6, (0, 24, 0))),
    ("topknot", (-1.5, 31.8, -1.5), (1.5, 34, 1.5), "straw", {}, ("z", 6, (0, 24, 0))),
]


def texture():
    rng = random.Random(4)
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))

    def fill(region, colours, weave=None):
        x0, y0, x1, y1 = REGIONS[region]
        for x in range(x0, x1):
            for y in range(y0, y1):
                c = colours[weave(x - x0, y - y0) if weave else rng.randrange(len(colours))]
                img.putpixel((x, y), tuple(max(0, min(255, v + rng.randint(-5, 5))) for v in c) + (255,))

    def put(region, spots, c):
        x0, y0 = REGIONS[region][:2]
        for x, y in spots:
            img.putpixel((x0 + x, y0 + y), c + (255,))

    burlap = [(196, 160, 106), (182, 146, 94), (170, 133, 83)]
    weave = lambda x, y: (x + y) % 2 + (y % 5 == 4)
    fill("sack", burlap, weave)
    fill("cloth", [(208, 174, 122), (194, 160, 108), (182, 146, 96)], weave)
    fill("patch", [(120, 88, 120), (108, 78, 108)])
    fill("face", [(208, 174, 122), (194, 160, 108), (182, 146, 96)], weave)
    ink, dark = (62, 42, 34), (92, 62, 44)
    for cx in (2, 7):                                    # stitched X eyes
        put("face", [(cx - 1, 2), (cx + 1, 2), (cx, 3), (cx - 1, 4), (cx + 1, 4)], ink)
    put("face", [(x, 7) for x in range(2, 8)], ink)      # a stitched mouth
    put("face", [(2, 6), (4, 6), (5, 8), (7, 8)], dark)
    fill("target", burlap, weave)
    red, cream = (186, 52, 44), (236, 222, 196)          # a painted target on the chest
    for x in range(12):
        for y in range(14):
            d = ((x - 5.5) ** 2 + (y - 6) ** 2) ** .5
            if d < 4.9:
                put("target", [(x, y)], red if d < 1.6 or d > 3.2 else cream)
    fill("wood", [(112, 78, 48), (98, 66, 40), (124, 88, 56)], lambda x, y: (x * 2 + y // 5) % 3)
    fill("end", [(150, 112, 72), (134, 98, 62)], lambda x, y: int(max(abs(x - 1.5), abs(y - 1.5)) > 1))
    fill("rope", [(146, 112, 66), (116, 86, 50)], lambda x, y: (x + y) % 3 == 0)
    fill("straw", [(222, 186, 84), (200, 160, 62), (236, 206, 112)], lambda x, y: (x * 2 + y // 3) % 3)
    path = ASSETS / "textures/item/dummy.png"
    img.save(path)


def model():
    half = lambda p: [round(8 + p[0] / 2, 4), round(8 + p[1] / 2, 4), round(8 + p[2] / 2, 4)]
    uv = lambda name: [v * 16 / SIZE for v in REGIONS[name]]
    elements = []
    for name, lo, hi, tex, other, tilt in BOXES:
        size = [b - a for a, b in zip(lo, hi)]
        faces = {}
        for face, (w, h) in {"north": (0, 1), "south": (0, 1), "east": (2, 1), "west": (2, 1), "up": (0, 2), "down": (0, 2)}.items():
            t = other.get(face, tex)
            faces[face] = {"uv": uv(t), "texture": "#all"}
            if t in ("wood",) and size[w] > size[h]:     # the grain runs along the board
                faces[face]["rotation"] = 90
        e = {"name": name, "from": half(lo), "to": half(hi), "faces": faces}
        if tilt:
            e["rotation"] = {"axis": tilt[0], "angle": tilt[1], "origin": half(tilt[2])}
        elements.append(e)
    return {"textures": {"all": "dq:item/dummy", "particle": "dq:item/dummy"}, "elements": elements}


def main():
    texture()
    (ASSETS / "models/item/dummy.json").write_text(json.dumps(model(), indent=1) + "\n")
    (ASSETS / "items/dummy.json").write_text(json.dumps({"model": {"type": "minecraft:model", "model": "dq:item/dummy"}}, indent=2) + "\n")
    print("wrote dq:dummy")


if __name__ == "__main__":
    main()
