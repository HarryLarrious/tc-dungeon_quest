#!/usr/bin/env python3
"""Write the 3D weapons (sword, dagger, greatsword, scythe): for each its texture and
two models, from one description.

  dq:item/<name>        the item you carry. Laid out for the inventory (tip
                       up-right) and the ground; items/<name>.json shows nothing
                       in first- or third-person hands, since the rig holds it.
  dq:item/<name>_held   the rig's copy (items/<name>_held.json), on an item
                       display that copies the rig's right arm: posed in the
                       arm's frame, grip in the fist, blade pointing forward
                       (+z: the rig faces away from its display's yaw).

A weapon is described along its length p, in pixels from the pommel end
(16 px = 1 block): each piece has a span of p, a width (the edge-to-edge
direction) and a thickness. A piece can also be set off to the side and
turned (the scythe's blade): a seventh value (across, turn) moves its centre
that far along the width, then turns it that many degrees about itself, its
far end towards +width. In the rig's hand +width is the weapon's "edge" (its
local +y), the side its swings lead with.
"""
import json
import math
import pathlib
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSETS = ROOT / "resourcepack/assets/dq"

# the sword (the dagger is below; the clip tools use these names)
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
for _region, _uv in {"wood": [0, 5, 16, 8], "bright": [4, 12, 8, 14]}.items():      # (scythe)
    SIDE[_region] = EDGE[_region] = END[_region] = _uv
SIDE["pommel"] = SIDE["gold"]
EDGE["pommel"] = EDGE["gold"]


SWORD_COLORS = {
    "edge": (232, 238, 242), "light": (196, 206, 214), "fuller": (128, 140, 154),
    "mid": (170, 182, 192), "dark": (112, 124, 138),
    "gold": (230, 184, 62), "goldhi": (250, 220, 120), "golddk": (160, 108, 32),
    "brown": (118, 72, 40), "browndk": (70, 42, 22), "gem": (200, 46, 58),
}

# The dagger: one-handed, a short broad blade in dark steel with a silver guard.
DAGGER_PIECES = [
    ("pommel", 0.0,  1.3,  1.8, 1.8, "pommel"),
    ("grip",   1.3,  5.4,  1.1, 1.1, "grip"),
    ("guard",  5.4,  6.3,  4.6, 1.7, "gold"),
    ("blade",  6.3,  13.3, 2.2, 0.8, "blade"),
    ("taper",  13.3, 15.6, 1.5, 0.6, "blade"),
    ("point",  15.6, 17.2, 0.7, 0.4, "blade"),
]
DAGGER_COLORS = {
    "edge": (226, 234, 244), "light": (148, 162, 182), "fuller": (62, 72, 92),
    "mid": (122, 136, 158), "dark": (84, 96, 118),
    "gold": (176, 184, 196), "goldhi": (224, 230, 238), "golddk": (104, 112, 126),
    "brown": (58, 46, 70), "browndk": (34, 26, 44), "gem": (58, 200, 160),
}

# The greatsword: a long two-handed grip and a wide, heavy blade.
GREATSWORD_PIECES = [
    ("pommel", 0.0,  2.0,  2.8, 2.8, "pommel"),
    ("grip",   2.0,  12.5, 1.4, 1.4, "grip"),
    ("guard",  12.5, 14.2, 9.4, 2.4, "gold"),
    ("collar", 14.2, 16.6, 2.6, 1.4, "gold"),
    ("blade",  16.6, 36.0, 4.0, 1.0, "blade"),
    ("taper",  36.0, 39.6, 2.8, 0.8, "blade"),
    ("point",  39.6, 42.0, 1.4, 0.5, "blade"),
]
GREATSWORD_COLORS = {
    "edge": (214, 220, 226), "light": (158, 164, 172), "fuller": (84, 88, 98),
    "mid": (132, 138, 148), "dark": (86, 92, 102),
    "gold": (164, 112, 62), "goldhi": (212, 160, 98), "golddk": (104, 66, 36),
    "brown": (112, 34, 38), "browndk": (66, 18, 24), "gem": (74, 142, 232),
}

# The scythe: a long wooden shaft with a curved blade off its top, and a spur
# behind it. The blade is a chain of short sections, each with a bright strip
# along its inner side.
def scythe_pieces():
    pieces = [
        ("butt",   0.0,  2.0,  1.9, 1.9, "gold"),
        ("shaft",  2.0,  37.0, 1.3, 1.3, "wood"),
        ("wrap1",  8.0,  14.0, 1.6, 1.6, "grip"),
        ("wrap2",  15.5, 21.5, 1.6, 1.6, "grip"),
        ("collar", 36.0, 41.0, 2.4, 2.2, "gold"),
        ("cap",    41.0, 43.0, 1.4, 1.4, "gold"),
        ("spur",   37.0, 40.4, 1.5, 0.9, "blade", (-2.2, -82)),
    ]
    across, p = 0.6, 38.6
    for i, (length, width, thick, turn) in enumerate([(5.6, 4.4, 0.9, 82), (5.2, 4.0, 0.9, 95), (4.8, 3.3, 0.8, 109), (4.2, 2.4, 0.7, 125), (3.6, 1.3, 0.5, 143)]):
        a = math.radians(turn)
        along, inner = (math.sin(a), math.cos(a)), (math.cos(a), -math.sin(a))
        c = (across + along[0] * length / 2, p + along[1] * length / 2)
        span = length / 2 + 0.5                # the sections overlap at the bends
        pieces.append((f"blade{i}", c[1] - span, c[1] + span, width, thick, "blade", (c[0], turn)))
        e = (c[0] + inner[0] * width / 2, c[1] + inner[1] * width / 2)
        pieces.append((f"edge{i}", e[1] - span, e[1] + span, 1.0, thick * 0.5, "bright", (e[0], turn)))
        across, p = across + along[0] * length, p + along[1] * length
    return pieces


SCYTHE_COLORS = {
    "edge": (150, 160, 172), "light": (104, 112, 126), "fuller": (62, 66, 80),
    "mid": (88, 94, 108), "dark": (54, 58, 70),
    "gold": (98, 104, 116), "goldhi": (150, 158, 170), "golddk": (58, 62, 74),
    "brown": (46, 70, 62), "browndk": (26, 42, 38), "gem": (90, 220, 150),
    "wood": (84, 58, 42), "wooddk": (58, 38, 28), "bright": (222, 238, 234),
}

# hand: where the right fist holds it; gui, ground: display scales
WEAPONS = {
    "sword": {"pieces": PIECES, "length": LENGTH, "hand": HAND, "colors": SWORD_COLORS, "gui": 1.05, "ground": 0.5},
    "dagger": {"pieces": DAGGER_PIECES, "length": 17.2, "hand": 3.3, "colors": DAGGER_COLORS, "gui": 1.65, "ground": 0.7},
    "greatsword": {"pieces": GREATSWORD_PIECES, "length": 42.0, "hand": 10.2, "colors": GREATSWORD_COLORS, "gui": 0.8, "ground": 0.5},
    # (its blade makes it lopsided, so it is moved to the middle of the slot)
    "scythe": {"pieces": scythe_pieces(), "length": 43.0, "hand": 18.5, "colors": SCYTHE_COLORS, "gui": 0.72, "ground": 0.5, "centre": True},
}


def texture(path, C):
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
    if "wood" in C:
        for x in range(16):
            for y in range(5, 8):
                img.putpixel((x, y), C["wooddk" if (x * 5 + y * 3) % 7 < 2 else "wood"] + (255,))
        fill(4, 12, 8, 14, "bright")
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)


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


def turned(u, v, deg):
    a = math.radians(deg)
    return u * math.cos(a) - v * math.sin(a), u * math.sin(a) + v * math.cos(a)


def inventory_model(weapon, spec):
    # length along +y (tip up), width along x, thickness along z; centred;
    # then each piece turned 45 degrees about z so the tip points up-right
    els, corners = [], []
    for name, p0, p1, w, t, reg, *side in spec["pieces"]:
        across, turn = side[0] if side else (0, 0)
        mid, half = (p0 + p1) / 2 - spec["length"] / 2, (p1 - p0) / 2
        if side:      # where the 45 degrees take its centre, and its own turn on top (+width is to the left)
            x, y = turned(-across, mid, -45)
            angle, origin = turn - 45, [8 + x, 8 + y, 8]
        else:
            x, y, angle, origin = 0, mid, -45, [8, 8, 8]
        e = element([8 + x - w / 2, 8 + y - half, 8 - t / 2], [8 + x + w / 2, 8 + y + half, 8 + t / 2], "y", reg)
        e["rotation"] = {"angle": r(angle), "axis": "z", "origin": [r(v) for v in origin]}
        for u in (-w / 2, w / 2):
            for v in (-half, half):
                c = turned(x + u - origin[0] + 8, y + v - origin[1] + 8, angle)
                corners.append((c[0] + origin[0] - 8, c[1] + origin[1] - 8))
        els.append(shrink(e))
    gui = {"rotation": [0, -25, 0], "scale": [spec["gui"]] * 3}
    if spec.get("centre"):
        gui["translation"] = [r(-(min(c[i] for c in corners) + max(c[i] for c in corners)) / 2 * MODEL_SCALE * spec["gui"]) for i in (0, 1)] + [0]
    return {
        "textures": {"sword": f"dq:item/{weapon}", "particle": f"dq:item/{weapon}"},
        "elements": els,
        "display": {
            # the weapon fits the slot corner to corner
            "gui": gui,
            "ground": {"translation": [0, 2, 0], "scale": [spec["ground"]] * 3},
            "fixed": {"scale": [1, 1, 1]},
        },
    }


def held_model(weapon, spec):
    # in the arm's frame: length along +z from the fist (the way the rig
    # faces), width along y, thickness along x, the grip centred on the hand
    els = []
    for name, p0, p1, w, t, reg, *side in spec["pieces"]:
        z0 = 8 + (p0 - spec["hand"])
        z1 = 8 + (p1 - spec["hand"])
        y = 8 + HAND_Y
        e = element([8 - t / 2, y - w / 2, z0], [8 + t / 2, y + w / 2, z1], "z", reg)
        # tip up: a turn about x through the fist (the blade runs along +z)
        e["rotation"] = {"angle": -WRIST_TILT, "axis": "x", "origin": [8, r(y), 8]}
        if side:      # where the tilt takes its centre, and its own turn on top
            across, turn = side[0]
            cy, cz = turned(across, (z0 + z1) / 2 - 8, -WRIST_TILT)
            cy, cz, half = cy + y, cz + 8, (z1 - z0) / 2
            e = element([8 - t / 2, cy - w / 2, cz - half], [8 + t / 2, cy + w / 2, cz + half], "z", reg)
            e["rotation"] = {"angle": r(-WRIST_TILT - turn), "axis": "x", "origin": [8, r(cy), r(cz)]}
        els.append(shrink(e))
    return {"textures": {"sword": f"dq:item/{weapon}", "particle": f"dq:item/{weapon}"}, "elements": els}


def main():
    hands = ["firstperson_righthand", "firstperson_lefthand", "thirdperson_righthand", "thirdperson_lefthand", "head"]
    for name, spec in WEAPONS.items():
        texture(ASSETS / f"textures/item/{name}.png", spec["colors"])
        write = lambda path, obj: (ASSETS / path).write_text(json.dumps(obj, indent=2) + "\n")
        write(f"models/item/{name}.json", inventory_model(name, spec))
        write(f"models/item/{name}_held.json", held_model(name, spec))
        write(f"items/{name}.json", {"model": {
            "type": "minecraft:select", "property": "minecraft:display_context",
            "cases": [{"when": hands, "model": {"type": "minecraft:empty"}}],
            "fallback": {"type": "minecraft:model", "model": f"dq:item/{name}"}}})
        write(f"items/{name}_held.json", {"model": {"type": "minecraft:model", "model": f"dq:item/{name}_held"}})
        print(f"wrote {name}: texture, models {name} and {name}_held")


if __name__ == "__main__":
    main()
