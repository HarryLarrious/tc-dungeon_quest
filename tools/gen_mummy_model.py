#!/usr/bin/env python3
"""Write the mummy's looks: a plain player character, like the blacksmith.

  textures/item/mummy.png   its skin, laid out as a normal 64x64 player skin
  dq:mummy_<part>           head, torso, arms and legs: the boxes of a player
                            model, with the skin's outer layer a little bigger
  dq:mummy_head_glow        the head with its eyes flaring orange, shown while
                            it winds up an attack (its eyes are the skin's
                            unused corner at x 56, y 16)
  dq:mummy_strip            the wrap it lashes out with, one block long

Sizes are in pixels (16 px = 1 block). Every part has the joint it turns about
at the origin; front is -z, its right is +x. Models are built at half size and
shown twice as big.
"""
import json
import pathlib
import random

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSETS = ROOT / "resourcepack/assets/dq"
SIZE = 64
# where each part's boxes start in a skin (inner, outer layer), size, and the
# box's lowest corner from its joint
PARTS = {"head": ((0, 0), (32, 0), (8, 8, 8), (-4, 0, -4)), "torso": ((16, 16), (16, 32), (8, 12, 4), (-4, 0, -2)),
         "arm_r": ((40, 16), (40, 32), (4, 12, 4), (-2, -10, -2)), "arm_l": ((32, 48), (48, 48), (4, 12, 4), (-2, -10, -2)),
         "leg_r": ((0, 16), (0, 32), (4, 12, 4), (-2, -12, -2)), "leg_l": ((16, 48), (0, 48), (4, 12, 4), (-2, -12, -2))}
LEG, HAND = 12, 9.5                                      # hip to sole, shoulder to the middle of the fist
NECK, SHOULDER, HIP = (0, 12, 0), (6, 10, 0), (2, 0, 0)  # joints from the hips

LINEN = [(206, 190, 152), (198, 181, 142), (212, 198, 162)]
SEAM = [(164, 144, 106), (156, 136, 98)]
FLESH = [(84, 66, 52), (76, 58, 46), (92, 72, 56)]
DARK = [(34, 26, 24), (28, 22, 22)]
GOLD = [(212, 168, 70), (196, 150, 58)]
EYE, HOT = (92, 228, 212), (255, 176, 58)


def faces(origin, size):
    """{face: (x, y, w, h)} of a box in a skin, as the skin shows them."""
    (x, y), (w, h, d) = origin, size
    return {"up": (x + d, y, w, d), "down": (x + d + w, y, w, d), "right": (x, y + d, d, h),
            "front": (x + d, y + d, w, h), "left": (x + d + w, y + d, d, h), "back": (x + 2 * d + w, y + d, w, h)}


def skin():
    rng = random.Random(4)
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))

    def put(part, outer, face, x, y, colours):
        ox, oy, w, h = faces(PARTS[part][outer], PARTS[part][2])[face]
        if 0 <= x < w and 0 <= y < h:
            img.putpixel((ox + x, oy + y), (*(colours if isinstance(colours, tuple) else rng.choice(colours)), 255))

    ROUND = {"head": ("right", "front", "left", "back")}
    for part, (_, _, (w, h, d), _) in PARTS.items():
        for face, (_, _, fw, fh) in faces(PARTS[part][0], (w, h, d)).items():
            for x in range(fw):
                for y in range(fh):
                    # cloth, with a seam round it every few rows that now and then slips by one
                    seam = face not in ("up", "down") and (y + (x // 3 + len(part)) % 2) % 4 == 3
                    put(part, 0, face, x, y, SEAM if seam else LINEN)
    # face: a gap in the cloth with two lit eyes
    for x in range(8):
        for y in (3, 4): put("head", 0, "front", x, y, FLESH)
    for x in (1, 2, 5, 6): put("head", 0, "front", x, 4, DARK); put("head", 0, "front", x, 3, DARK)
    for x in (2, 5): put("head", 0, "front", x, 4, EYE)
    for x in (3, 4): put("head", 0, "front", x, 5, SEAM)
    # loose turns of cloth in the outer layer: round the brow, over the chest, a wrist, a knee
    for face, n in (("right", 8), ("front", 8), ("left", 8), ("back", 8)):
        for x in range(n): put("head", 1, face, x, 1, LINEN); put("head", 1, face, x, 6 if face != "front" else 7, SEAM)
    for x in range(8):
        for k in (0, 1): put("torso", 1, "front", x, 2 + x // 2 + k, LINEN if k == 0 else SEAM); put("torso", 1, "back", 7 - x, 2 + x // 2 + k, LINEN if k == 0 else SEAM)
    for face in ("right", "front", "left", "back"):
        w = 8 if face in ("front", "back") else 4
        for x in range(w): put("torso", 0, face, x, 10, GOLD)                   # a belt
        for x in range(4):
            put("arm_r", 1, face, x, 7, LINEN); put("arm_l", 1, face, x, 3, LINEN); put("leg_l", 1, face, x, 6, LINEN); put("leg_r", 1, face, x, 3, LINEN)
            for part in ("arm_r", "arm_l"):                                      # bare hands
                for y in (10, 11): put(part, 0, face, x, y, FLESH)
            for part in ("leg_r", "leg_l"): put(part, 0, face, x, 11, FLESH)
    for x in range(4):
        for y in range(4):
            for part in ("arm_r", "arm_l", "leg_r", "leg_l"): put(part, 0, "down", x, y, FLESH)
    for x, y in ((2, 5), (3, 5), (2, 6)): put("torso", 0, "front", x, y, FLESH)  # a few holes
    for x, y in ((5, 7), (5, 8)): put("torso", 0, "back", x, y, FLESH)
    for x, y in ((1, 4), (2, 4)): put("arm_l", 0, "front", x, y, FLESH)
    for x, y in ((1, 8), (1, 9)): put("leg_r", 0, "front", x, y, FLESH)
    img.putpixel((56, 16), (*EYE, 255)); img.putpixel((57, 16), (*HOT, 255))
    for x in range(8):                                                          # the wrap
        for y in range(4): img.putpixel((56 + x, 20 + y), (*rng.choice(SEAM if y == 3 else LINEN), 255))
    img.save(ASSETS / "textures/item/mummy.png")


def element(lo, hi, uvs, glow=0):
    half = lambda p: [round(8 + v / 2, 4) for v in p]
    e = {"from": half(lo), "to": half(hi), "faces": {f: {"uv": [v * 16 / SIZE for v in uv], "texture": "#all"} for f, uv in uvs.items()}}
    if glow: e["light_emission"] = glow
    return e


def body(part, eyes=None):
    inner, outer, size, at = PARTS[part]
    out = []
    for origin, grow in ((inner, 0), (outer, .5 if part == "head" else .25)):
        uvs = {}
        for face, (x, y, w, h) in faces(origin, size).items():
            # its right is +x: the skin's "right" is the east face; seen from
            # outside, every side reads left to right as the skin does
            name = {"right": "east", "left": "west", "front": "north", "back": "south"}.get(face, face)
            uvs[name] = (x, y, x + w, y + h)
        x, y, w, h = faces(origin, size)["up"]; uvs["up"] = (x + w, y + h, x, y)
        x, y, w, h = faces(origin, size)["down"]; uvs["down"] = (x + w, y, x, y + h)
        out.append(element([v - grow for v in at], [v + s + grow for v, s in zip(at, size)], uvs))
    if eyes:
        u = {"cold": 56, "hot": 57}[eyes]
        for x in (1, -2):                                                        # over the skin's eyes, lit
            out.append(element((x, 3, -4.06), (x + 1, 4, -4), {"north": (u, 16, u + 1, 17)}, 15))
    return out


def main():
    skin()
    models = {p: body(p, "cold" if p == "head" else None) for p in PARTS}
    models["head_glow"] = body("head", "hot")
    wrap = {f: (56, 20, 64, 24) for f in ("east", "west", "up", "down")}
    models["strip"] = [element((-.25, -1.5, -16), (.25, 1.5, 0), wrap)]
    for name, elements in models.items():
        (ASSETS / f"models/item/mummy_{name}.json").write_text(json.dumps({"textures": {"all": "dq:item/mummy", "particle": "dq:item/mummy"}, "elements": elements}, indent=1) + "\n")
        (ASSETS / f"items/mummy_{name}.json").write_text(json.dumps({"model": {"type": "minecraft:model", "model": f"dq:item/mummy_{name}"}}, indent=2) + "\n")
    print(f"wrote {len(models)} mummy models")


if __name__ == "__main__":
    main()
