#!/usr/bin/env python3
"""Write the blacksmith's looks: his skin, his hammer and the blade he works on.

  textures/entity/blacksmith.png   a normal 64x64 player skin, worn by the
        item models dq:smith_head and dq:smith_limb. They are the player rig's
        rig_head and rig_limb with the skin built in (a "head" special model
        takes its texture from the pack), so the pack's entity shader turns
        them into body parts the same way. The pixel at (0, 0), which a skin
        doesn't use, is painted MARK: that tells entity.fsh that this isn't
        a player's rig, so it is never clipped near the camera.
  dq:smith_hammer      the hammer.
  dq:smith_<stage>     the workpiece, from bar to blade (STAGES).

The hammer and the workpiece have their pivot in the fist and run along +z
(which the display draws along its -z, the way a rig faces); a head's or
blade's width is along y. Like the weapons they are built at half size and
shown twice as big.
"""
import json
import pathlib
import random

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSETS = ROOT / "resourcepack/assets/dq"
MARK = (255, 0, 255, 128)          # entity.fsh looks for this

# where each part's boxes start in a skin: inner layer, outer layer, size
PARTS = {"head": ((0, 0), (32, 0), (8, 8, 8)), "body": ((16, 16), (16, 32), (8, 12, 4)),
         "armR": ((40, 16), (40, 32), (4, 12, 4)), "armL": ((32, 48), (48, 48), (4, 12, 4)),
         "legR": ((0, 16), (0, 32), (4, 12, 4)), "legL": ((16, 48), (0, 48), (4, 12, 4))}
SKIN = [(196, 134, 100), (188, 126, 92), (180, 118, 86)]
HAIR = [(92, 48, 26), (78, 40, 22), (108, 58, 30)]
SHIRT = [(134, 52, 44), (124, 46, 40), (144, 60, 50)]
APRON = [(98, 66, 42), (90, 60, 38), (106, 72, 46)]
HEM = [(62, 40, 26), (56, 36, 24)]
GLOVE = [(70, 50, 38), (62, 44, 34), (78, 56, 42)]
PANTS = [(58, 54, 60), (52, 48, 54), (64, 60, 66)]
BOOT = [(44, 34, 30), (38, 30, 26), (50, 40, 34)]
SOLE = [(26, 22, 22)]
METAL = [(196, 170, 96), (168, 142, 76)]
SOOT = (70, 54, 48)


def skin():
    rng = random.Random(11)
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))

    def face(part, outer, name):
        """Origin and size of a face. Seen from outside; "right" is his right."""
        inner, out, (w, h, d) = PARTS[part]
        x, y = out if outer else inner
        return {"top": (x + d, y, w, d), "bottom": (x + d + w, y, w, d), "right": (x, y + d, d, h),
                "front": (x + d, y + d, w, h), "left": (x + d + w, y + d, d, h), "back": (x + 2 * d + w, y + d, w, h)}[name]

    def put(part, outer, name, x, y, colours, shade=0):
        ox, oy, w, h = face(part, outer, name)
        if 0 <= x < w and 0 <= y < h:
            c = colours if isinstance(colours, tuple) else rng.choice(colours)
            img.putpixel((ox + x, oy + y), tuple(max(0, min(255, v + shade)) for v in c) + (255,))

    def fill(part, outer, name, colours, box=None, shade=0):
        _, _, w, h = face(part, outer, name)
        x0, y0, x1, y1 = box or (0, 0, w, h)
        for x in range(x0, x1):
            for y in range(y0, y1):
                edge = -8 if name in ("front", "back") and w == 8 and x in (0, 7) else 0
                put(part, outer, name, x, y, colours, shade + edge)

    SIDES = ("right", "front", "left", "back")

    def wrap(part, outer, colours, y0, y1, names=SIDES, shade=0):
        for n in names:
            fill(part, outer, n, colours, (0, y0, face(part, outer, n)[2], y1), shade)

    # head: bald on top, hair round the back and sides, heavy brows, full beard
    wrap("head", 0, SKIN, 0, 8)
    fill("head", 0, "top", SKIN, shade=6)
    fill("head", 0, "bottom", HAIR, shade=-10)
    for n in ("right", "left"):
        back = (0, 3) if n == "right" else (5, 8)            # the columns at the back of the head
        fill("head", 0, n, HAIR, (back[0], 2, back[1], 7))
        col = (4, 8) if n == "right" else (0, 4)
        fill("head", 0, n, HAIR, (col[0], 5, col[1], 8))     # the beard along the jaw
        fill("head", 1, n, HAIR, (col[0] + (n == "right"), 6, col[1] - (n == "left"), 8))
        ear = 3 if n == "right" else 4
        put("head", 0, n, ear, 3, SKIN, 10); put("head", 0, n, ear, 4, SKIN, -14)
    fill("head", 0, "back", HAIR, (0, 2, 8, 7))
    f = lambda outer, spots, c, s=0: [put("head", outer, "front", x, y, c, s) for x, y in spots]
    f(0, [(1, 3), (2, 3), (5, 3), (6, 3)], (236, 232, 224))  # eyes, dark inside
    f(0, [(2, 3), (5, 3)], (64, 84, 96))
    f(0, [(1, 2), (2, 2), (5, 2), (6, 2)], HAIR, -14)
    f(1, [(1, 2), (2, 2), (5, 2), (6, 2)], HAIR, -6)
    f(0, [(3, 4), (4, 4)], SKIN, -20); f(0, [(3, 3), (4, 3)], SKIN, 8)
    fill("head", 0, "front", HAIR, (0, 5, 8, 8))
    f(0, [(0, 4), (7, 4)], HAIR)
    f(0, [(3, 6), (4, 6)], (118, 62, 54))                    # mouth
    fill("head", 1, "front", HAIR, (1, 5, 7, 6), 10)         # moustache
    fill("head", 1, "front", HAIR, (0, 6, 3, 8)); fill("head", 1, "front", HAIR, (5, 6, 8, 8))
    fill("head", 1, "front", HAIR, (3, 7, 5, 8), 6)
    fill("head", 1, "bottom", HAIR, (1, 4, 7, 8), -8)
    f(0, [(6, 4), (1, 0)], SKIN, -34)                        # soot
    for x, y in ((5, 3), (6, 3), (2, 6)):
        put("head", 0, "top", x, y, SKIN, -22)

    # body: red shirt, leather apron with a bib, straps, a belt
    wrap("body", 0, SHIRT, 0, 12)
    fill("body", 0, "top", SHIRT); fill("body", 0, "bottom", PANTS)
    fill("body", 0, "top", SKIN, (2, 1, 6, 3)); fill("body", 0, "front", SKIN, (3, 0, 5, 1))
    fill("body", 1, "front", APRON, (1, 2, 7, 12))
    for y in range(2, 12):
        put("body", 1, "front", 1, y, HEM); put("body", 1, "front", 6, y, HEM)
    fill("body", 1, "front", HEM, (1, 2, 7, 3))
    fill("body", 1, "front", APRON, (0, 7, 8, 12))
    fill("body", 1, "front", APRON, (2, 9, 6, 11), -14)      # pocket
    fill("body", 1, "front", HEM, (2, 9, 6, 10))
    for x in (1, 6):                                         # straps, crossed on the back
        fill("body", 1, "front", HEM, (x, 0, x + 1, 2)); fill("body", 1, "top", HEM, (x, 0, x + 1, 4))
        put("body", 1, "front", x, 2, METAL)
    for y in range(7):
        put("body", 1, "back", 1 + y * 5 // 6, y, HEM); put("body", 1, "back", 6 - y * 5 // 6, y, HEM)
    for n in ("right", "left"):
        fill("body", 1, n, APRON, (2, 7, 4, 12) if n == "right" else (0, 7, 2, 12))
    wrap("body", 1, HEM, 7, 8, ("right", "left", "back"))    # belt
    put("body", 1, "front", 3, 7, METAL); put("body", 1, "front", 4, 7, METAL)
    for x, y in ((4, 5), (5, 6), (3, 5), (2, 8)):
        put("body", 1, "front", x, y, APRON, -26)            # burn marks

    # arms: rolled sleeves, bare forearms, thick gloves
    for part in ("armR", "armL"):
        wrap(part, 0, SHIRT, 0, 5); wrap(part, 0, SKIN, 5, 12)
        fill(part, 0, "top", SHIRT); fill(part, 0, "bottom", GLOVE, shade=-8)
        wrap(part, 1, SHIRT, 3, 5, shade=12)                 # the roll
        wrap(part, 0, SKIN, 5, 6, shade=-22)
        for n in SIDES:
            put(part, 0, n, rng.randrange(4), 7, SKIN, -30)
        wrap(part, 0, GLOVE, 8, 12); wrap(part, 1, GLOVE, 8, 9, shade=16)
        wrap(part, 1, GLOVE, 9, 12); fill(part, 1, "bottom", GLOVE, shade=-8)

    # legs: the apron hangs over the thighs; heavy boots
    for part in ("legR", "legL"):
        wrap(part, 0, PANTS, 0, 12); fill(part, 0, "top", PANTS); fill(part, 0, "bottom", SOLE)
        inner = "left" if part == "legR" else "right"
        outside = "right" if part == "legR" else "left"
        fill(part, 1, "front", APRON, (0, 0, 4, 5)); fill(part, 1, "front", HEM, (0, 5, 4, 6))
        fill(part, 1, outside, APRON, (2, 0, 4, 5) if outside == "right" else (0, 0, 2, 5))
        fill(part, 1, outside, HEM, (2, 5, 4, 6) if outside == "right" else (0, 5, 2, 6))
        wrap(part, 0, BOOT, 8, 12); wrap(part, 1, BOOT, 8, 9, shade=14); wrap(part, 0, SOLE, 11, 12)
        for x in (1, 2):
            put(part, 0, "front", x, 9, METAL, -50)
    img.putpixel((0, 0), MARK)
    return img


# ---------------------------------------------------------------- tools ----
# texture regions of smith_tools.png (32x32): x0, y0, x1, y1. z runs along x.
TOOLS = {
    "wood": (0, 0, 16, 3, [(134, 92, 54), (118, 80, 46), (146, 102, 62)]),
    "wrap": (16, 0, 24, 3, [(64, 44, 34), (50, 34, 28)]),
    "steel": (0, 4, 8, 10, [(104, 108, 118), (94, 98, 108), (114, 118, 128)]),
    "face": (8, 4, 14, 10, [(176, 182, 192), (162, 168, 178)]),
    "raw": (0, 11, 16, 15, [(86, 84, 88), (76, 74, 78), (98, 94, 96), (84, 72, 66)]),
    "dark": (0, 16, 16, 20, [(62, 64, 74), (54, 56, 66), (72, 72, 84), (66, 60, 82)]),
    "half": (16, 11, 32, 15, [(118, 124, 136), (84, 88, 100), (150, 156, 168)]),
    "blade": (16, 16, 32, 20, [(202, 210, 218), (190, 198, 208), (214, 222, 230)]),
    "edge": (0, 21, 16, 22, [(238, 244, 248)]),
    "warm": (0, 23, 16, 27, None),
    "hot": (16, 23, 32, 27, None),
}


def tools_texture():
    rng = random.Random(5)
    img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    for name, (x0, y0, x1, y1, colours) in TOOLS.items():
        for x in range(x0, x1):
            for y in range(y0, y1):
                if colours:
                    c = rng.choice(colours)
                else:                       # cold at the hand (u = 0), glowing towards the tip
                    t = (x - x0) / 15
                    stops = [(92, 52, 44), (150, 44, 26), (192, 60, 26), (176, 52, 26)] if name == "warm" else \
                            [(190, 58, 26), (248, 126, 34), (255, 206, 96), (255, 172, 62)]
                    i = min(2, int(t * 3)); w = t * 3 - i
                    c = tuple(int(a + (b - a) * w) + rng.randint(-9, 9) for a, b in zip(stops[i], stops[i + 1]))
                img.putpixel((x, y), tuple(max(0, min(255, v)) for v in c) + (255,))
    return img


def box(x, y, z, region, glow=0, sides=None):
    """Box from (x0, y0, z0) to (x1, y1, z1), in pixels from the fist."""
    lo, hi = [a[0] for a in (x, y, z)], [a[1] for a in (x, y, z)]
    faces = {}
    for face, axis in (("north", 2), ("south", 2), ("east", 0), ("west", 0), ("up", 1), ("down", 1)):
        x0, y0, x1, y1, _ = TOOLS[(sides or {}).get(face, region)]
        uv = [x0 / 2, y0 / 2, x1 / 2, y1 / 2]
        if axis == 2 and face == "north":
            uv = [x0 / 2, y0 / 2, x0 / 2 + 1, y1 / 2]        # the near end shows the near colours
        elif axis == 2:
            uv = [x1 / 2 - 1, y0 / 2, x1 / 2, y1 / 2]
        faces[face] = {"uv": uv, "texture": "#t"}
        # the region's x runs along +z: east faces have it backwards, top and bottom sideways
        if axis == 0 and face == "east":
            faces[face]["uv"] = [uv[2], uv[1], uv[0], uv[3]]
        elif axis == 1:
            faces[face]["rotation"] = 90 if face == "up" else 270
    e = {"from": [round(8 + v / 2, 4) for v in lo], "to": [round(8 + v / 2, 4) for v in hi], "faces": faces}
    if glow:
        e["light_emission"] = glow
    return e


HAMMER = [
    box((-.6, .6), (-.7, .7), (-3, 8), "wood"), box((-.75, .75), (-.85, .85), (-2.2, 2.2), "wrap"),
    box((-1.3, 1.3), (-2.4, 2.4), (6, 9), "steel"),
    box((-1.6, 1.6), (-3.2, -2.2), (5.7, 9.3), "face"), box((-1.1, 1.1), (2.4, 3.2), (6.4, 8.6), "steel"),
]


def piece(shape, metal, glow=0, edge=None, tang="raw"):
    """The workpiece: the cold end in the fist, then a bar or a blade."""
    out = [box((-.5, .5), (-.65, .65), (-2.5, 4.5), tang)]
    if tang == "wrap":
        out[0] = box((-.6, .6), (-.75, .75), (-2.5, 4), tang)
    if shape == "bar":
        return out + [box((-.65, .65), (-1, 1), (4, 16), metal, glow)]
    out += [box((-.45, .45), (-1.15, 1.15), (4, 14), metal, glow), box((-.38, .38), (-.8, .8), (14, 16), metal, glow),
            box((-.3, .3), (-.4, .4), (16, 17.4), metal, glow)]
    if edge:
        out += [box((-.2, .2), (-1.4, -1.1), (4.3, 14), edge), box((-.2, .2), (1.1, 1.4), (4.3, 14), edge)]
    return out


STAGES = {
    "bar": piece("bar", "raw"), "bar_warm": piece("bar", "warm", 9), "bar_hot": piece("bar", "hot", 15),
    "blade_warm": piece("blade", "warm", 9), "blade_hot": piece("blade", "hot", 15),
    "blade_dark": piece("blade", "dark"), "blade_half": piece("blade", "half", edge="edge"),
    "blade": piece("blade", "blade", edge="edge", tang="wrap"),
}


def main():
    (ASSETS / "textures/entity").mkdir(parents=True, exist_ok=True)
    skin().save(ASSETS / "textures/entity/blacksmith.png")
    tools_texture().save(ASSETS / "textures/item/smith_tools.png")
    write = lambda path, obj: (ASSETS / path).write_text(json.dumps(obj, indent=1) + "\n")
    for part in ("head", "limb"):
        rig = json.loads((ASSETS / f"items/rig_{part}.json").read_text())
        rig["model"]["model"] = {"type": "minecraft:head", "kind": "player", "texture": "dq:blacksmith"}
        write(f"items/smith_{part}.json", rig)
    for name, elements in {"hammer": HAMMER, **STAGES}.items():
        write(f"models/item/smith_{name}.json", {"textures": {"t": "dq:item/smith_tools", "particle": "dq:item/smith_tools"}, "elements": elements})
        write(f"items/smith_{name}.json", {"model": {"type": "minecraft:model", "model": f"dq:item/smith_{name}"}})
    print(f"wrote the blacksmith's skin, hammer and {len(STAGES)} workpieces")


if __name__ == "__main__":
    main()
