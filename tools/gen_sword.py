#!/usr/bin/env python3
"""Write the 3D sword: its texture and two models, from one description.

  dq:item/sword        the item you carry. Laid out for the inventory (tip
                       up-right) and the ground; items/sword.json shows nothing
                       in first- or third-person hands, since the rig holds it.
  dq:item/sword_held   the rig's copy (items/sword_held.json), on an item
                       display that copies the rig's right arm: posed in the
                       arm's frame, grip in the fist, blade pointing forward
                       (+z: the rig faces away from its display's yaw).

The sword is described along its length p, in pixels from the pommel end
(16 px = 1 block): each piece has a span of p, a width (the edge-to-edge
direction) and a thickness.
"""
import json
import pathlib
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
TEX = ROOT / "resourcepack/assets/dq/textures/item/sword.png"
MODELS = ROOT / "resourcepack/assets/dq/models/item"

LENGTH = 30.5
HAND = 7.5            # right fist on the grip (just below the guard)
LEFT_HAND = 3.5       # left fist, below it (two-handed grip)
# the rig's right hand in the arm display's frame (pivot at the shoulder,
# arm hanging to -y, facing -z), in pixels from the model centre
HAND_Y = -10.4
# the blade leans this far up out of the fist (towards the shoulder), like
# a real grip: with the arms low the sword still points forward and up.
WRIST_TILT = 25

# Model elements must stay within -16..32 px, which the long blade nearly
# overruns, so the models are built at half size about their centre and
# shown twice as big (the rig sword's display scale is 2, see rig.tc).
MODEL_SCALE = 0.5

#        name     p0    p1    width thick  texture region
PIECES = [
    ("pommel", 0.0,  1.5,  2.0, 2.0, "pommel"),
    ("grip",   1.5,  9.5,  1.2, 1.2, "grip"),
    ("guard",  9.5,  10.5, 6.0, 2.0, "gold"),
    ("blade",  10.5, 27.5, 2.0, 0.8, "blade"),
    ("tip",    27.5, 29.5, 1.2, 0.6, "blade"),
    ("point",  29.5, 30.5, 0.5, 0.4, "blade"),
]

# texture regions [u0, v0, u1, v1] (pixels of the 16x16 texture)
SIDE = {"blade": [0, 0, 16, 5], "gold": [0, 8, 4, 12], "grip": [8, 8, 16, 12]}
EDGE = {"blade": [0, 0, 16, 1], "gold": [4, 8, 8, 12], "grip": [8, 8, 16, 12]}
END = {"blade": [0, 0, 1, 5], "gold": [0, 8, 4, 12], "grip": [8, 8, 10, 12],
       "pommel": [0, 12, 2, 14]}   # the pommel's ends: gold ring and gem
SIDE["pommel"] = SIDE["gold"]
EDGE["pommel"] = EDGE["gold"]


def texture():
    C = {
        "edge": (232, 238, 242), "light": (196, 206, 214), "fuller": (128, 140, 154),
        "mid": (170, 182, 192), "dark": (112, 124, 138),
        "gold": (230, 184, 62), "goldhi": (250, 220, 120), "golddk": (160, 108, 32),
        "brown": (118, 72, 40), "browndk": (70, 42, 22), "gem": (200, 46, 58),
    }
    img = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    def fill(x0, y0, x1, y1, c):
        for x in range(x0, x1):
            for y in range(y0, y1):
                img.putpixel((x, y), C[c] + (255,))
    # blade across its width: bright edge, face, fuller groove, face, shadowed edge
    for y, c in enumerate(["edge", "light", "fuller", "mid", "dark"]):
        fill(0, y, 16, y + 1, c)
    fill(0, 8, 4, 12, "gold"); fill(0, 8, 4, 9, "goldhi"); fill(0, 11, 4, 12, "golddk")
    fill(4, 8, 8, 12, "goldhi")
    # leather wrap: diagonal bands
    for x in range(8, 16):
        for y in range(8, 12):
            img.putpixel((x, y), C["browndk" if (x + y) % 3 == 0 else "brown"] + (255,))
    # pommel end: gold ring around a gem
    fill(0, 12, 2, 14, "gold")
    img.putpixel((0, 12), C["gem"] + (255,)); img.putpixel((1, 13), C["gem"] + (255,))
    TEX.parent.mkdir(parents=True, exist_ok=True)
    img.save(TEX)


def r(x):
    return round(x, 4)


def shrink(e):
    """Element e at MODEL_SCALE about the model centre."""
    sc = lambda v: [r(8 + (c - 8) * MODEL_SCALE) for c in v]
    e["from"], e["to"] = sc(e["from"]), sc(e["to"])
    if "rotation" in e:
        e["rotation"]["origin"] = sc(e["rotation"]["origin"])
    return e


def element(lo, hi, length_axis, region):
    """A box from lo to hi; the faces along its length show the side region
    (width across the texture's rows), the narrow ones the edge region and
    the ends the end region."""
    faces = {}
    for face, axis in (("north", "z"), ("south", "z"), ("east", "x"), ("west", "x"), ("up", "y"), ("down", "y")):
        if axis == length_axis:
            uv = END[region]
        else:
            # which of the other two axes is the width (bigger)?
            others = [a for a in "xyz" if a not in (axis, length_axis)]
            i = "xyz".index(others[0])
            j = "xyz".index(axis)
            uv = SIDE[region] if hi[i] - lo[i] >= hi[j] - lo[j] else EDGE[region]
        faces[face] = {"uv": uv, "texture": "#sword"}
        # the texture's rows must run along the length: turn the face's
        # texture when its v direction (y on the sides, z on top and bottom)
        # is the length
        v_axis = "z" if axis == "y" else "y"
        if axis != length_axis and v_axis == length_axis:
            faces[face]["rotation"] = 90
    return {"from": [r(v) for v in lo], "to": [r(v) for v in hi], "faces": faces}


def inventory_model():
    # length along +y (tip up), width along x, thickness along z; centred;
    # then each piece turned 45 degrees about z so the tip points up-right
    els = []
    for name, p0, p1, w, t, reg in PIECES:
        y0 = 8 + p0 - LENGTH / 2
        y1 = 8 + p1 - LENGTH / 2
        e = element([8 - w / 2, y0, 8 - t / 2], [8 + w / 2, y1, 8 + t / 2], "y", reg)
        e["rotation"] = {"angle": -45, "axis": "z", "origin": [8, 8, 8]}
        els.append(shrink(e))
    return {
        "textures": {"sword": "dq:item/sword", "particle": "dq:item/sword"},
        "elements": els,
        "display": {
            # the long sword fits the slot corner to corner
            "gui": {"rotation": [0, -25, 0], "scale": [1.05, 1.05, 1.05]},
            "ground": {"translation": [0, 2, 0], "scale": [0.5, 0.5, 0.5]},
            "fixed": {"scale": [1, 1, 1]},
        },
    }


def held_model():
    # in the arm's frame: length along +z from the fist (the way the rig
    # faces), width along y, thickness along x, the grip centred on the hand
    els = []
    for name, p0, p1, w, t, reg in PIECES:
        z0 = 8 + (p0 - HAND)
        z1 = 8 + (p1 - HAND)
        y = 8 + HAND_Y
        e = element([8 - t / 2, y - w / 2, z0], [8 + t / 2, y + w / 2, z1], "z", reg)
        # tip up: a turn about x through the fist (the blade runs along +z)
        e["rotation"] = {"angle": -WRIST_TILT, "axis": "x", "origin": [8, r(y), 8]}
        els.append(shrink(e))
    return {"textures": {"sword": "dq:item/sword", "particle": "dq:item/sword"}, "elements": els}


def main():
    texture()
    (MODELS / "sword.json").write_text(json.dumps(inventory_model(), indent=2) + "\n")
    (MODELS / "sword_held.json").write_text(json.dumps(held_model(), indent=2) + "\n")
    print("wrote", TEX.relative_to(ROOT), "and models sword, sword_held")


if __name__ == "__main__":
    main()
