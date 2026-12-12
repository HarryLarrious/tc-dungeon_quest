#!/usr/bin/env python3
"""Write animations/sword_slash.json: a two-handed cut from high right to low
left, out of the idle guard and back into it.

It is posed as a few poses of the whole body in the rig's world frame (feet
at the origin, +x the rig's right, +y up, -z forward), joined by smooth
curves, and solved for the rig every tick:

  order    the feet and hips start each move, then the chest, the hands and
           last the blade, which trails the hands until it whips through
  feet     stay planted on the ground, or lift for a step
  hands    both fists stay on the grip; an arm that is too short slides a
           little out of its shoulder, since the arms don't bend
  blade    turned so its edge leads the cut

Run tools/gen_animations.py afterwards. It overwrites edits made to
sword_slash in the animation editor.
"""
import json
import pathlib
import sys

import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator
from scipy.optimize import minimize_scalar
from scipy.spatial.transform import Rotation as Rot

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import gen_animations as ga
import gen_sword_anims as gsa

NAME, LENGTH = "sword_slash", 20
ARM, GAP, LEG = gsa.HAND_DROP, gsa.GRIP_GAP, 0.75
TILT = Rot.from_euler("x", gsa.TILT)
UP, DOWN = np.array([0, 1.0, 0]), np.array([0, -1.0, 0])
REST = {k: np.array(v, float) for k, v in ga.REST.items()}


def unit(v):
    return np.asarray(v, float) / np.linalg.norm(v)


def euler(deg):
    return Rot.from_euler("XYZ", deg, degrees=True)      # intrinsic: the editor's order


def frame(down, side):
    """Rotation whose -y is `down` and whose +x is nearest `side`."""
    y = -unit(down)
    x = unit(side - (side @ y) * y)
    return Rot.from_matrix(np.column_stack([x, y, np.cross(x, y)]))


def curve(keys, smooth=True):
    """Through {tick: values}, at rest at both ends."""
    t, v = list(keys), np.array([keys[k] for k in keys], float)
    return CubicSpline(t, v, bc_type="clamped") if smooth else PchipInterpolator(t, v)


# ---- the guard it starts from and ends in: the first frame of sword_idle ----
idle = json.loads((gsa.ANIMS / "sword_idle.json").read_text())["tracks"]
g = {p: [np.array(v, float) for v in ga.sample(idle.get(p, []), 0)] for p in ("rightArm", "leftArm", "sword")}
g_sword = euler(g["rightArm"][0]) * euler(g["sword"][0]) * TILT
G_FIST = REST["torso"] + REST["rightArm"] + g["rightArm"][1] + euler(g["rightArm"][0]).apply(ARM * DOWN)
G_BLADE, G_EDGE = g_sword.apply([0, 0, -1]), g_sword.apply(UP)
G_LEFT = (REST["torso"] + REST["leftArm"] + g["leftArm"][1] + euler(g["leftArm"][0]).apply(ARM * DOWN)
          - (G_FIST - GAP * G_BLADE))         # how the left hand sits off the grip there

# ---------------------------------------------------------------- poses ----
# hips: x, z (the height follows from the planted feet)
HIPS = {0: (0, 0), 3: (.05, .07), 5: (.05, .08), 7: (0, -.05), 9: (-.03, -.12), 12: (-.03, -.12), 16: (-.01, -.06), 20: (0, 0)}
# torso: lean back (+) / forward (-), turn left (+) / right (-), tilt left (+) / right (-)
TORSO = {0: (0, 0, 0), 2.5: (2, -15, -3), 5: (4, -27, -6), 6.5: (-2, -12, -3), 8: (-12, 12, 4), 10: (-17, 26, 8),
         12.5: (-15, 25, 7), 16: (-6, 10, 3), 20: (0, 0, 0)}
# head in the world: pitch, turn; it stays on the target
HEAD = {0: (0, 0), 5: (0, -5), 8: (-8, 1), 10.5: (-10, 8), 13: (-7, 7), 20: (0, 0)}
# right fist
FIST = {0: G_FIST, 2.5: (.30, 1.36, -.36), 5: (.42, 1.62, -.20), 6.5: (.40, 1.60, -.42), 8: (.10, 1.27, -.78),
        9: (-.12, 1.03, -.76), 10.5: (-.32, .86, -.60), 12.5: (-.35, .86, -.55), 16: (-.10, 1.08, -.50), 20: G_FIST}
# where the blade points, and its upper edge (the cut leads with the lower one)
BLADE = {0: G_BLADE, 2.5: (.25, .97, -.05), 5: (.30, .62, .72), 6.5: (.62, .70, .35), 8: (.35, .10, -.93),
         9: (-.36, -.34, -.87), 10.5: (-.76, -.46, -.46), 12.5: (-.82, -.42, -.38), 16: (-.45, .45, -.77), 20: G_BLADE}
EDGE = {0: G_EDGE, 2.5: (0, .05, 1), 5: (.2, -.75, .6), 6.5: (.45, 0, .9), 8: (.65, .7, .3),
        9: (.45, .85, -.4), 10.5: (.1, .9, -.4), 12.5: (.1, .95, -.2), 16: (.2, .9, .4), 20: G_EDGE}
# feet: x, z, lift, turn
R_FOOT = {0: (.125, 0, 0, 0), 2: (.15, .12, .05, -10), 4: (.17, .24, 0, -20), 13: (.17, .24, 0, -20), 15.5: (.15, .12, .05, -8), 18: (.125, 0, 0, 0)}
L_FOOT = {0: (-.125, 0, 0, 0), 4: (-.125, 0, 0, 0), 5.8: (-.14, -.17, .08, 2), 7.5: (-.15, -.32, 0, 6), 15: (-.15, -.32, 0, 6), 17.2: (-.14, -.15, .05, 3), 19.5: (-.125, 0, 0, 0)}


def near(deg, ref):
    """The same Euler turn written closest to `ref`."""
    a, b = np.array(deg, float), np.array([deg[0] + 180, 180 - deg[1], deg[2] + 180], float)
    a, b = (v + 360 * np.round((ref - v) / 360) for v in (a, b))
    return a if np.abs(a - ref).sum() <= np.abs(b - ref).sum() else b


def solve():
    c = {n: curve(k) for n, k in dict(hips=HIPS, torso=TORSO, head=HEAD, fist=FIST, blade=BLADE, edge=EDGE).items()}
    feet = {"rightLeg": curve(R_FOOT, False), "leftLeg": curve(L_FOOT, False)}
    tracks = {p: [] for p in ga.PART_IDS + ["sword"]}
    last, roll, worst = {p: np.zeros(3) for p in tracks}, None, {}

    def key(part, t, turn, pos):
        with_ref = near(turn.as_euler("XYZ", degrees=True), last[part])
        last[part] = with_ref
        tracks[part].append({"t": t, "rot": [round(float(v), 3) for v in with_ref],
                             "pos": [round(float(v), 4) for v in pos], "ease": "Linear", "dir": "InOut"})

    for t in range(LENGTH + 1):
        guard = 1 - min(1, min(t, LENGTH - t) / 4)            # 1 in the guard, 0 in the swing
        guard = guard * guard * (3 - 2 * guard)
        body = euler(c["torso"](t))
        back = body.inv()
        # hips as high as the stretched-out legs allow
        hx, hz = c["hips"](t)
        at, height = {}, 9
        for leg, f in feet.items():
            x, z, lift, yaw = f(min(max(t, f.x[0]), f.x[-1]))
            at[leg] = np.array([x, lift, z]), yaw
            hip = np.array([hx, 0, hz]) + body.apply(REST[leg] * [1, 0, 1])
            flat = np.hypot(x - hip[0], z - hip[2])
            height = min(height, lift + np.sqrt(LEG ** 2 - flat ** 2) - body.apply(REST[leg] * [1, 0, 1])[1])
        hips = np.array([hx, height, hz])
        torso = hips + body.apply([0, 0.375, 0])
        key("torso", t, body, torso - REST["torso"])
        for leg, (foot, yaw) in at.items():
            hip = torso + body.apply(REST[leg])
            d = back.apply(foot - hip)
            side = back.apply(Rot.from_euler("y", yaw, degrees=True).apply([1, 0, 0]))
            key(leg, t, frame(d, side), d - LEG * unit(d))
            worst[leg] = max(worst.get(leg, 0), abs(np.linalg.norm(d) - LEG))
        pitch, yaw = c["head"](t)
        key("head", t, back * Rot.from_euler("YX", [yaw, pitch], degrees=True), np.zeros(3))

        # the sword, then the arms to it
        blade, edge = unit(c["blade"](t)), c["edge"](t)
        edge = unit(edge - (edge @ blade) * blade)
        sword = back * Rot.from_matrix(np.column_stack([np.cross(edge, -blade), edge, -blade]))
        fist = back.apply(c["fist"](t) - torso)
        grip = fist + back.apply(-GAP * blade + guard * G_LEFT)
        r_off, l_off = guard * g["rightArm"][1], guard * g["leftArm"][1]
        d = fist - REST["rightArm"] - r_off
        base = frame(d, np.array([1.0, 0, 0]))
        # roll the arm so the wrist bends least, without spinning it
        hand = sword * TILT.inv()

        def bend(a):
            arm = base * Rot.from_euler("y", a)
            return (arm.inv() * hand).magnitude() ** 2 + (0 if roll is None else 0.5 * (roll.inv() * arm).magnitude() ** 2)
        a = min((minimize_scalar(bend, bounds=(s - 1, s + 1), method="bounded") for s in (-2, -1, 0, 1, 2)), key=lambda r: r.fun).x
        roll = base * Rot.from_euler("y", a)
        key("rightArm", t, roll, r_off + d - ARM * unit(d))
        key("sword", t, roll.inv() * hand, np.zeros(3))
        e = grip - REST["leftArm"] - l_off
        left = euler([np.degrees(np.arctan2(-e[2], -e[1])), 0, np.degrees(np.arcsin(unit(e)[0]))])
        if guard:     # ease into how the guard has the arm rolled
            own = frame(e, euler(g["leftArm"][0]).apply([1, 0, 0]))
            left = left * Rot.from_rotvec((left.inv() * own).as_rotvec() * guard)
        key("leftArm", t, left, l_off + e - ARM * unit(e))
        worst["arm R"] = max(worst.get("arm R", 0), abs(np.linalg.norm(d) - ARM))
        worst["arm L"] = max(worst.get("arm L", 0), abs(np.linalg.norm(e) - ARM))
        worst["wrist"] = max(worst.get("wrist", 0), np.degrees((roll.inv() * hand).magnitude()))
    return tracks, worst


def main():
    tracks, worst = solve()
    anim = {"name": NAME, "length": LENGTH, "loop": False, "step": 1,
            "parts": ["torso", "head", "rightLeg", "leftLeg", "rightArm", "leftArm", "sword"], "tracks": tracks}
    anim["baked"] = ga.bake(anim)      # marks it as made here: tools/mixamo_to_rig.py keeps such clips
    out = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else gsa.ANIMS / f"{NAME}.json"
    out.write_text(json.dumps(anim, indent=1) + "\n")
    print(out.name, "| most an arm or leg slides (blocks), wrist bends (deg):",
          ", ".join(f"{k} {v:.2f}" for k, v in worst.items()))


if __name__ == "__main__":
    main()
