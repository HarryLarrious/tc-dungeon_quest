#!/usr/bin/env python3
"""Write the sand wraith's looks: a plain player character made of sand, whose
legs are a whirl of it.

  textures/item/wraith.png   its skin, a 64x64 player skin; the whirl's boxes
                             use the legs' places and the unused corner
  dq:wraith_<part>           head, torso, arms, and the whirl: whirl_1 (under
                             the torso) to whirl_3 (its tip), each turning by
                             itself
  dq:wraith_head_glow        the head with its eyes flaring orange (attacking)
  dq:wraith_mound            the heap of sand over it while it is in the ground
  dq:wraith_ball             the sand it throws

As for the mummy (gen_mummy_model.py): joints at the origin, front is -z, half
size.
"""
import json
import random

from PIL import Image

from gen_mummy_model import ASSETS, EYE, HOT, SIZE, element, faces

PARTS = {"head": ((0, 0), (32, 0), (8, 8, 8), (-4, 0, -4)), "torso": ((16, 16), (16, 32), (8, 12, 4), (-4, 0, -2)),
         "arm_r": ((40, 16), None, (4, 12, 4), (-2, -10, -2)), "arm_l": ((32, 48), None, (4, 12, 4), (-2, -10, -2)),
         "whirl_1": ((32, 32), None, (7, 5, 7), (-3.5, -5, -3.5)), "whirl_2": ((0, 32), None, (5, 5, 5), (-2.5, -5, -2.5)),
         "whirl_3": ((0, 48), None, (3, 5, 3), (-1.5, -5, -1.5))}
NECK, SHOULDER, WHIRL = (0, 12, 0), (6, 10, 0), 4.5      # a whirl's box overlaps the next a little

SAND = [(222, 204, 152), (214, 194, 140), (228, 212, 164)]
DARKER = [(196, 172, 118), (188, 162, 108)]
CRACK = [(140, 110, 70), (128, 100, 62)]
DARK = [(40, 28, 22), (32, 22, 20)]


def skin():
    rng = random.Random(9)
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))

    def put(part, layer, face, x, y, colours):
        ox, oy, w, h = faces(PARTS[part][layer], PARTS[part][2])[face]
        if 0 <= x < w and 0 <= y < h:
            img.putpixel((ox + x, oy + y), (*(colours if isinstance(colours, tuple) else rng.choice(colours)), 255))

    for part, (inner, _, size, _) in PARTS.items():
        for face, (_, _, w, h) in faces(inner, size).items():
            for x in range(w):
                for y in range(h):
                    if part.startswith("whirl"):                                 # slanting streaks
                        band = (y * 2 + x) % 6 < 2
                    else:                                                        # drifts, like ripples on a dune
                        band = (y * 3 + (x + (y // 4)) // 2 * 2) % 13 < 2
                    put(part, 0, face, x, y, DARKER if band else SAND)
    # a hollow face: two sunken, lit eyes and a dark mouth
    for x in (1, 2, 5, 6):
        for y in (3, 4): put("head", 0, "front", x, y, DARK)
    for x in (2, 5): put("head", 0, "front", x, 4, EYE)
    for x in (2, 3, 4, 5): put("head", 0, "front", x, 6, DARK)
    for x in (3, 4): put("head", 0, "front", x, 7, CRACK)
    # cracks: down its chest, its back and a forearm
    for x, y in ((4, 1), (4, 2), (3, 3), (4, 4), (4, 5), (5, 6), (4, 7)): put("torso", 0, "front", x, y, CRACK)
    for x, y in ((2, 3), (3, 4), (3, 5), (2, 6)): put("torso", 0, "back", x, y, CRACK)
    for part in ("arm_r", "arm_l"):
        for x, y in ((1, 6), (2, 7), (1, 8)): put(part, 0, "front", x, y, CRACK)
        for face in ("right", "front", "left", "back"):
            for x in range(4):
                for y in (10, 11): put(part, 0, face, x, y, CRACK if y == 11 else DARKER)
    # a hood of blown sand in the outer layer
    for face in ("right", "left", "back", "up"):
        for x in range(8):
            for y in range(8):
                if face == "up" or y < 3 + (x * 5 + len(face)) % 4: put("head", 1, face, x, y, DARKER)
    for x in range(8): put("head", 1, "front", x, 0, DARKER)
    for x in (0, 7):
        for y in range(1, 6): put("head", 1, "front", x, y, DARKER)
    img.putpixel((56, 16), (*EYE, 255)); img.putpixel((57, 16), (*HOT, 255))
    for x in range(16):                                                          # mound and ball
        for y in range(8): img.putpixel((48 + x, 0 + y), img.getpixel((48 + x, y)) if img.getpixel((48 + x, y))[3] else (*rng.choice(SAND), 255))
    for x in range(8):
        for y in range(8): img.putpixel((56 + x, 48 + y), (*rng.choice(DARKER if (x + 2 * y) % 5 == 0 else SAND), 255))
    img.save(ASSETS / "textures/item/wraith.png")


def body(part, eyes=None):
    inner, outer, size, at = PARTS[part]
    out = []
    for origin, grow in ((inner, 0), (outer, .5)):
        if origin is None or (origin is outer and part != "head"): continue
        uvs = {}
        for face, (x, y, w, h) in faces(origin, size).items():
            name = {"right": "east", "left": "west", "front": "north", "back": "south"}.get(face, face)
            uvs[name] = (x + w, y + h, x, y) if face == "up" else (x + w, y, x, y + h) if face == "down" else (x, y, x + w, y + h)
        out.append(element([v - grow for v in at], [v + s + grow for v, s in zip(at, size)], uvs))
    if eyes:
        u = {"cold": 56, "hot": 57}[eyes]
        for x in (1, -2):
            out.append(element((x, 3, -4.06), (x + 1, 4, -4), {"north": (u, 16, u + 1, 17)}, 15))
    return out


def lump(lo, hi):
    return element(lo, hi, {f: (56, 48, 64, 56) for f in ("north", "south", "east", "west", "up", "down")})


def main():
    skin()
    models = {p: body(p, "cold" if p == "head" else None) for p in PARTS}
    models["head_glow"] = body("head", "hot")
    models["mound"] = [lump((-7, 0, -7), (7, 2, 7)), lump((-4.5, 2, -4.5), (4.5, 4, 4.5))]
    models["ball"] = [lump((-3, -3, -3), (3, 3, 3))]
    for name, elements in models.items():
        (ASSETS / f"models/item/wraith_{name}.json").write_text(json.dumps({"textures": {"all": "dq:item/wraith", "particle": "dq:item/wraith"}, "elements": elements}, indent=1) + "\n")
        (ASSETS / f"items/wraith_{name}.json").write_text(json.dumps({"model": {"type": "minecraft:model", "model": f"dq:item/wraith_{name}"}}, indent=2) + "\n")
    print(f"wrote {len(models)} wraith models")


if __name__ == "__main__":
    main()
