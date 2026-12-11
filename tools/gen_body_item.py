#!/usr/bin/env python3
"""Generate the inventory body: a stand-in for the inventory screen's player
preview, which shows nothing now that players are invisible (the rig stands
in for their body in the world, but the preview only ever draws the player).

The body is one item, dq:body, a player head with the player's skin, kept in
the top-left slot of the main inventory (see src/ui/body.tc). In the GUI its
model is six player heads, one per body part, drawn as one oversized item
over the empty space where the vanilla preview stood. entity.vsh/entity.fsh
then turn each head into its body part, the same way they do for the rig.

How the shader finds the parts: the game draws an oversized GUI item on its
own into a texture the size of its x/y bounds, with an orthographic camera
from -1000 to 1000 deep. Depth doesn't count towards the bounds, so each part
k (1 torso, 2 right arm, 3 left arm, 4 right leg, 5 left leg, 6 head) is
pushed DEPTH_STEP * k blocks away from the camera. The shader reads k back
from the depth and moves the part back. It knows the step in pixels from the
texture's width (the item is BOUNDS_W GUI pixels wide, 16 pixels a block, so
pixels per block = 16 * texture width / BOUNDS_W), and it only looks at
textures of this item's exact aspect, BOUNDS_W x BOUNDS_H.

Writes resourcepack/assets/dq/items/body.json and models/item/body_base.json
and prints the BODY_W / BODY_H constants entity.vsh needs (it fails if they
changed and the shader wasn't updated).

Run:  python3 tools/gen_body_item.py   (then python3 tools/build_pack.py)
"""
import json
import math
import pathlib
import re

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
PACK = ROOT / "resourcepack/assets"
VSH = PACK / "minecraft/shaders/core/entity.vsh"

# Where the body goes, in GUI pixels from the top-left of the inventory
# screen: the vanilla preview's spot, between the stat icons and panels.
SLOT = (8, 84)            # top-left main inventory slot (holds the item)
FEET = (51, 76)           # where the body's feet stand
HEIGHT = 56               # body height in GUI pixels (2 blocks of model)
YAW = 20                  # degrees off facing the viewer, for depth
DEPTH_STEP = 1.5          # blocks between parts' depths (see the shader)

# rig layout, as src/rig/rig.tc: pivot (blocks, feet at 0) and scale of the
# 8x8x8 head cube for each part, numbered as the shader numbers them
PARTS = {
    1: ((0.0, 1.5, 0.0), (1.0, 1.5, 0.5)),       # torso, from the neck
    2: ((0.375, 1.5, 0.0), (0.5, 1.5, 0.5)),     # right arm, shoulder
    3: ((-0.375, 1.5, 0.0), (0.5, 1.5, 0.5)),    # left arm
    4: ((0.125, 0.75, 0.0), (0.5, 1.5, 0.5)),    # right leg, hip
    5: ((-0.125, 0.75, 0.0), (0.5, 1.5, 0.5)),   # left leg
    6: ((0.0, 1.5, 0.0), (1.0, 1.0, 1.0)),       # head, on the neck
}


def T(x, y, z):
    m = np.eye(4)
    m[:3, 3] = (x, y, z)
    return m


def S(x, y, z):
    return np.diag([x, y, z, 1.0])


def RY(deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s, 0], [0, 1, 0, 0], [-s, 0, c, 0], [0, 0, 0, 1.0]])


RX180 = np.diag([1.0, -1.0, -1.0, 1.0])


def head_corners():
    """The player head's cube corners in blocks, as getExtentsForGui sees
    them: the head and its hat layer (0.25 px bigger)."""
    out = []
    for g in (0.0, 0.25):
        lo, hi = (-4 - g) / 16, (4 + g) / 16
        ylo, yhi = (-8 - g) / 16, (0 + g) / 16
        for x in (lo, hi):
            for y in (ylo, yhi):
                for z in (lo, hi):
                    out.append(np.array([x, y, z, 1.0]))
    return out


def part_matrix(k, depth=True):
    """Local transform of part k (applied after the item's GUI centring)."""
    pivot, scale = PARTS[k]
    g = HEIGHT / 32.0                  # model is 2 blocks = 32 px tall
    cx = (FEET[0] - (SLOT[0] + 8)) / 16.0
    cy = ((SLOT[1] + 8) - FEET[1]) / 16.0
    # the head cube as the rig places it: hanging below the pivot, or (head)
    # sitting on it
    # (rig_limb.json / rig_head.json, with the item's -0.5 centring)
    up = 0.0 if k == 6 else -0.5
    place = T(0, up, 0) @ RX180
    m = (T(0.5, 0.5, 0.5)                          # undo the GUI centring
         @ T(0, 0, -DEPTH_STEP * k if depth else 0)
         @ T(cx, cy, 0) @ S(g, g, g) @ RY(180 + YAW)
         # an item display turns its item half round inside its transform
         # (DisplayRenderer.ItemDisplayRenderer): so does each part here, or
         # the right arm's cube faces the wrong way on the left
         @ T(*pivot) @ S(*scale) @ RY(180) @ place)
    return m


def bounds():
    """The item's GUI bounds in pixels, as GuiItemRenderState works them out
    (display transform is identity, then the -0.5 centring, then each
    layer's local transform)."""
    pts = []
    for k in PARTS:
        m = T(-0.5, -0.5, -0.5) @ part_matrix(k)
        pts += [m @ p for p in head_corners()]
    pts = np.array(pts)
    xs = (pts[:, 0].max() - pts[:, 0].min()) * 16
    ys = (pts[:, 1].max() - pts[:, 1].min()) * 16
    return math.ceil(xs), math.ceil(ys), xs, ys


def depth_margin():
    """Largest depth any part reaches from its own centre, in steps."""
    worst = 0.0
    for k in PARTS:
        m = T(-0.5, -0.5, -0.5) @ part_matrix(k, depth=False)
        zs = [(m @ p)[2] for p in head_corners()]
        worst = max(worst, max(abs(z) for z in zs))
    return worst / DEPTH_STEP


def main():
    w, h, xs, ys = bounds()
    margin = depth_margin()
    # a part must stay within half a step of its slot, with room for the
    # rounding of the bounds to whole pixels
    assert margin < 0.45, f"parts too deep for DEPTH_STEP: {margin:.2f} steps"
    assert w - xs > 0.05 and h - ys > 0.05, f"bounds too close to a whole pixel: {xs}, {ys}"

    layers = []
    for k in sorted(PARTS):
        m = part_matrix(k)
        layers.append({
            "type": "minecraft:special",
            "base": "dq:item/body_base",
            "model": {"type": "minecraft:player_head"},
            "transformation": [round(float(v), 6) for v in m.flatten()],
        })
    item = {
        "model": {
            "type": "minecraft:select",
            "property": "minecraft:display_context",
            "cases": [{"when": "gui", "model": {"type": "minecraft:composite", "models": layers}}],
            "fallback": {"type": "minecraft:empty"},
        },
        "oversized_in_gui": True,
    }
    base = {
        "textures": {"particle": "dq:item/panel"},
        "display": {"gui": {"rotation": [0, 0, 0], "translation": [0, 0, 0], "scale": [1, 1, 1]}},
    }
    (PACK / "dq/items/body.json").write_text(json.dumps(item, indent=2) + "\n")
    (PACK / "dq/models/item/body_base.json").write_text(json.dumps(base, indent=2) + "\n")
    print(f"bounds {w} x {h} GUI px ({xs:.2f} x {ys:.2f}), depth margin {margin:.2f} steps")

    vsh = VSH.read_text()
    want = {"BODY_W": w, "BODY_H": h, "BODY_STEP": DEPTH_STEP}
    for name, value in want.items():
        found = re.search(rf"const float {name} = ([0-9.]+);", vsh)
        if not found or float(found.group(1)) != float(value):
            raise SystemExit(f"entity.vsh: set const float {name} = {float(value)};")
    print("entity.vsh constants match")


if __name__ == "__main__":
    main()
