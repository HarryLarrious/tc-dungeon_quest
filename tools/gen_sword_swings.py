#!/usr/bin/env python3
"""Write the sword's swing combo, each out of the idle guard and back into it:

  sword_slash      a two-handed cut from high right to low left
  sword_backhand   the return cut, flat from left to right
  sword_chop       the finisher: a heavy cut from overhead to the ground

Each is a few poses of the whole body in the rig's world frame (feet
at the origin, +x the rig's right, +y up, -z forward), joined by smooth
curves, and solved for the rig every tick:

  order    the feet and hips start each move, then the chest, the hands and
           last the blade, which trails the hands until it whips through
  feet     stay planted on the ground, or lift for a step
  hands    both fists stay on the grip; an arm that is too short slides a
           little out of its shoulder, since the arms don't bend
  blade    turned so its edge leads the cut

    python3 tools/gen_sword_swings.py [name...] [--out folder]

Run tools/gen_animations.py afterwards. It overwrites edits made to these
clips in the animation editor: name the ones to write.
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


def curve(keys, smooth=True, loop=False):
    """Through {tick: values}, at rest at both ends (or looping)."""
    t, v = list(keys), np.array([keys[k] for k in keys], float)
    return CubicSpline(t, v, bc_type="periodic" if loop else "clamped") if smooth else PchipInterpolator(t, v)


class Guard:
    """The guard a swing starts from and ends in: a two-handed idle clip's
    first frame, with where it has the fist, the blade, the hips and the feet
    in the world (the rows of a swing)."""
    def __init__(self, clip, gap):
        tracks = json.loads((gsa.ANIMS / f"{clip}.json").read_text())["tracks"]
        key = {p: [np.array(v, float) for v in ga.sample(tracks.get(p, []), 0)] for p in ga.PART_IDS + ["sword"]}
        self.gap = gap
        self.right, self.left = key["rightArm"][1], key["leftArm"][1]          # how far the arms are slid
        self.right_turn, self.left_turn = euler(key["rightArm"][0]), euler(key["leftArm"][0])
        self.torso, self.torso_at = key["torso"]
        body, at = euler(self.torso), REST["torso"] + key["torso"][1]

        def end(part, turn, length):
            return at + body.apply(REST[part] + key[part][1] + turn.apply(length * DOWN))
        sword = body * self.right_turn * euler(key["sword"][0]) * TILT
        self.fist = end("rightArm", self.right_turn, ARM)
        self.blade, self.edge = sword.apply([0, 0, -1]), sword.apply(UP)
        # how the left hand sits off the grip there, in the torso's frame
        self.off = body.inv().apply(end("leftArm", self.left_turn, ARM) - (self.fist - gap * self.blade))
        hips = at - body.apply([0, 0.375, 0])
        self.hips, self.height = tuple(hips[[0, 2]]), hips[1]
        self.feet = {}
        for leg in ("rightLeg", "leftLeg"):
            foot, x = end(leg, euler(key[leg][0]), LEG), (body * euler(key[leg][0])).apply([1, 0, 0])
            self.feet[leg] = (foot[0], foot[2], 0, float(np.degrees(np.arctan2(-x[2], x[0]))))


SWORD = Guard("sword_idle", GAP)
G_FIST, G_BLADE, G_EDGE = SWORD.fist, SWORD.blade, SWORD.edge

# ---------------------------------------------------------------- poses ----
# One table per swing, {tick: values}; the feet hold still between two equal keys.
#   hips    x, z (the height follows from the planted feet)
#   torso   lean back (+) / forward (-), turn left (+) / right (-), tilt left (+) / right (-)
#   head    pitch, turn in the world: it stays on the target
#   fist    where the right fist is
#   blade   where the blade points
#   edge    its upper edge (a cut leads with the lower one)
#   combo   ticks of the combo markers: where it starts when it follows another
#           swing, and where the next one may take over
#   right, left    the feet: x, z, lift, turn
#   off     only for a one-handed weapon (tools/gen_dagger_anims.py): where the
#           left fist is; without it both hands hold the grip
#   guard   for another two-handed weapon (tools/gen_greatsword_anims.py): its
#           Guard; "ease" then says over how many ticks the arms leave it and
#           come back to it (default 4 and 4)
#   height  of the hips, for a swing that leaves the legs to the run
SWINGS = {
    "sword_slash": {
        "length": 20, "combo": (2, 12),
        "hips": {0: (0, 0), 3: (.05, .07), 5: (.05, .08), 7: (0, -.05), 9: (-.03, -.12), 12: (-.03, -.12), 16: (-.01, -.06), 20: (0, 0)},
        "torso": {0: (0, 0, 0), 2.5: (2, -15, -3), 5: (4, -27, -6), 6.5: (-2, -12, -3), 8: (-12, 12, 4), 10: (-17, 26, 8),
                  12.5: (-15, 25, 7), 16: (-6, 10, 3), 20: (0, 0, 0)},
        "head": {0: (0, 0), 5: (0, -5), 8: (-8, 1), 10.5: (-10, 8), 13: (-7, 7), 20: (0, 0)},
        "fist": {0: G_FIST, 2.5: (.30, 1.36, -.36), 5: (.42, 1.62, -.20), 6.5: (.40, 1.60, -.42), 8: (.10, 1.27, -.78),
                 9: (-.12, 1.03, -.76), 10.5: (-.32, .86, -.60), 12.5: (-.35, .86, -.55), 16: (-.10, 1.08, -.50), 20: G_FIST},
        "blade": {0: G_BLADE, 2.5: (.25, .97, -.05), 5: (.30, .62, .72), 6.5: (.62, .70, .35), 8: (.35, .10, -.93),
                  9: (-.36, -.34, -.87), 10.5: (-.76, -.46, -.46), 12.5: (-.82, -.42, -.38), 16: (-.45, .45, -.77), 20: G_BLADE},
        "edge": {0: G_EDGE, 2.5: (0, .05, 1), 5: (.2, -.75, .6), 6.5: (.45, 0, .9), 8: (.65, .7, .3),
                 9: (.45, .85, -.4), 10.5: (.1, .9, -.4), 12.5: (.1, .95, -.2), 16: (.2, .9, .4), 20: G_EDGE},
        "right": {0: (.125, 0, 0, 0), 2: (.15, .12, .05, -10), 4: (.17, .24, 0, -20), 13: (.17, .24, 0, -20), 15.5: (.15, .12, .05, -8), 18: (.125, 0, 0, 0)},
        "left": {0: (-.125, 0, 0, 0), 4: (-.125, 0, 0, 0), 5.8: (-.14, -.17, .08, 2), 7.5: (-.15, -.32, 0, 6), 15: (-.15, -.32, 0, 6), 17.2: (-.14, -.15, .05, 3), 19.5: (-.125, 0, 0, 0)},
    },
    "sword_backhand": {
        "length": 20, "combo": (6, 12),
        "hips": {0: (0, 0), 3: (-.04, .05), 5: (-.05, .07), 7: (0, -.05), 9: (.03, -.13), 12: (.03, -.13), 16: (.01, -.06), 20: (0, 0)},
        "torso": {0: (0, 0, 0), 2.5: (1, 15, 3), 5: (2, 30, 6), 6.5: (-2, 14, 3), 8: (-9, -8, -2), 10: (-12, -26, -6),
                  12.5: (-11, -25, -5), 16: (-4, -10, -2), 20: (0, 0, 0)},
        "head": {0: (0, 0), 5: (0, 5), 8: (-5, 0), 10.5: (-6, -7), 13: (-4, -6), 20: (0, 0)},
        "fist": {0: G_FIST, 2.5: (-.02, 1.28, -.50), 5: (-.34, 1.26, -.36), 6.5: (-.28, 1.25, -.55), 8: (.06, 1.25, -.88),
                 9: (.34, 1.30, -.80), 10.5: (.56, 1.34, -.60), 12.5: (.59, 1.34, -.56), 16: (.38, 1.24, -.50), 20: G_FIST},
        "blade": {0: G_BLADE, 2.5: (-.15, .85, -.5), 5: (-.75, .2, .62), 6.5: (-.9, .08, .1), 8: (-.15, .03, -1),
                  9: (.6, .1, -.8), 10.5: (.95, .25, 0), 12.5: (.93, .3, .12), 16: (.55, .6, -.55), 20: G_BLADE},
        "edge": {0: G_EDGE, 2.5: (.2, .5, .8), 5: (.5, .75, .5), 6.5: (0, .8, .6), 8: (-.9, .45, .1),
                 9: (-.75, .45, -.5), 10.5: (-.1, .6, -.8), 12.5: (-.1, .7, -.7), 16: (-.2, .8, .4), 20: G_EDGE},
        "right": {0: (.125, 0, 0, 0), 4: (.125, 0, 0, 0), 5.8: (.14, -.19, .08, -2), 7.5: (.15, -.36, 0, -6), 14.5: (.15, -.36, 0, -6), 16.8: (.14, -.17, .05, -3), 19: (.125, 0, 0, 0)},
        "left": {0: (-.125, 0, 0, 0), 1.8: (-.15, .1, .05, 10), 3.6: (-.17, .2, 0, 18), 12.5: (-.17, .2, 0, 18), 14.5: (-.15, .1, .05, 8), 16.5: (-.125, 0, 0, 0)},
    },
    "sword_chop": {
        "length": 24, "combo": (4, 17),
        "hips": {0: (0, 0), 4: (0, .06), 7: (0, .09), 8.5: (0, -.01), 10.5: (0, -.18), 13.5: (0, -.18), 18.5: (0, -.08), 24: (0, 0)},
        "torso": {0: (0, 0, 0), 4: (5, -4, 0), 7: (10, -6, -1), 8.5: (0, -2, 0), 10.5: (-24, 4, 0), 13.5: (-25, 5, 0),
                  18.5: (-9, 2, 0), 24: (0, 0, 0)},
        "head": {0: (0, 0), 7: (3, -2), 10.5: (-14, 1), 13.5: (-13, 1), 24: (0, 0)},
        "fist": {0: G_FIST, 3.5: (.14, 1.62, -.50), 7: (.04, 2.04, -.26), 8.5: (.04, 2.00, -.52), 9.5: (.02, 1.55, -.92),
                 10.5: (0, 1.0, -.93), 11.6: (0, .94, -.90), 14: (0, .96, -.88), 19: (.05, 1.09, -.62), 24: G_FIST},
        "blade": {0: G_BLADE, 3.5: (.1, .99, -.1), 7: (.03, .2, .98), 8.5: (.03, .75, .66), 9.5: (.01, .45, -.9), 10.5: (0, -.48, -.88),
                  11.6: (0, -.57, -.82), 14: (0, -.48, -.88), 19: (.14, .38, -.91), 24: G_BLADE},
        "edge": {0: G_EDGE, 3.5: (0, .1, .99), 7: (0, -.98, .2), 8.5: (0, -.66, .75), 9.5: (0, .9, .45), 10.5: (0, .88, -.48),
                 11.6: (0, .82, -.57), 14: (0, .88, -.48), 19: (0, .95, .4), 24: G_EDGE},
        "right": {0: (.125, 0, 0, 0), 2: (.14, .11, .05, -8), 4: (.15, .22, 0, -14), 15.5: (.15, .22, 0, -14), 18: (.14, .11, .05, -6), 20.5: (.125, 0, 0, 0)},
        "left": {0: (-.125, 0, 0, 0), 6: (-.125, 0, 0, 0), 8: (-.14, -.2, .11, 0), 9.8: (-.15, -.38, 0, 3), 18: (-.15, -.38, 0, 3), 20.5: (-.14, -.18, .06, 2), 23: (-.125, 0, 0, 0)},
    },
}


def near(deg, ref):
    """The same Euler turn written closest to `ref`."""
    a, b = np.array(deg, float), np.array([deg[0] + 180, 180 - deg[1], deg[2] + 180], float)
    a, b = (v + 360 * np.round((ref - v) / 360) for v in (a, b))
    return a if np.abs(a - ref).sum() <= np.abs(b - ref).sum() else b


def solve(swing):
    length, one_handed = swing["length"], "off" in swing
    own = swing.get("guard", SWORD)
    leave, back_in = swing.get("ease", (4, 4))
    c = {n: curve(swing[n], loop=swing.get("loop", False))
         for n in ("hips", "torso", "head", "fist", "blade", "edge", "off") if n in swing}
    feet = {"rightLeg": curve(swing["right"], False), "leftLeg": curve(swing["left"], False)}
    tracks = {p: [] for p in ga.PART_IDS + ["sword"]}
    last, roll, worst = {p: np.zeros(3) for p in tracks}, None, {}

    def key(part, t, turn, pos):
        with_ref = near(turn.as_euler("XYZ", degrees=True), last[part])
        last[part] = with_ref
        tracks[part].append({"t": t, "rot": [round(float(v), 3) for v in with_ref],
                             "pos": [round(float(v), 4) for v in pos], "ease": "Linear", "dir": "InOut"})

    for t in range(length + 1):
        guard = 1 - min(1, t / leave, (length - t) / back_in)      # 1 in the guard, 0 in the swing
        guard = 0 if one_handed else guard * guard * (3 - 2 * guard)      # (a one-handed one's table has it)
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
        hips = np.array([hx, swing.get("height", height), hz])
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
        grip = back.apply(c["off"](t) - torso) if one_handed else fist + back.apply(-own.gap * blade) + guard * own.off
        r_off, l_off = guard * own.right, guard * own.left
        d = fist - REST["rightArm"] - r_off
        base = frame(d, np.array([1.0, 0, 0]))
        # roll the arm so the wrist bends least, without spinning it
        hand = sword * TILT.inv()

        def bend(a):
            arm = base * Rot.from_euler("y", a)
            return (arm.inv() * hand).magnitude() ** 2 + (0 if roll is None else 0.5 * (roll.inv() * arm).magnitude() ** 2)
        a = min((minimize_scalar(bend, bounds=(s - 1, s + 1), method="bounded") for s in (-2, -1, 0, 1, 2)), key=lambda r: r.fun).x
        roll = base * Rot.from_euler("y", a)
        if guard and "guard" in swing:     # rolled as posed there
            posed = frame(d, own.right_turn.apply([1, 0, 0]))
            roll = roll * Rot.from_rotvec((roll.inv() * posed).as_rotvec() * guard)
        key("rightArm", t, roll, r_off + d - ARM * unit(d))
        key("sword", t, roll.inv() * hand, np.zeros(3))
        e = grip - REST["leftArm"] - l_off
        left = euler([np.degrees(np.arctan2(-e[2], -e[1])), 0, np.degrees(np.arcsin(unit(e)[0]))])
        if guard:     # ease into how the guard has the arm rolled
            posed = frame(e, own.left_turn.apply([1, 0, 0]))
            left = left * Rot.from_rotvec((left.inv() * posed).as_rotvec() * guard)
        key("leftArm", t, left, l_off + e - ARM * unit(e))
        worst["arm R"] = max(worst.get("arm R", 0), abs(np.linalg.norm(d) - ARM))
        worst["arm L"] = max(worst.get("arm L", 0), abs(np.linalg.norm(e) - ARM))
        worst["wrist"] = max(worst.get("wrist", 0), np.degrees((roll.inv() * hand).magnitude()))
    return tracks, worst


def main():
    args, folder = sys.argv[1:], gsa.ANIMS
    if "--out" in args:
        i = args.index("--out")
        folder = pathlib.Path(args[i + 1])
        del args[i:i + 2]
    for name in args or SWINGS:
        tracks, worst = solve(SWINGS[name])
        anim = {"name": name, "length": SWINGS[name]["length"], "loop": False, "step": 1,
                "comboIn": SWINGS[name]["combo"][0], "comboOut": SWINGS[name]["combo"][1],
                "parts": ["torso", "head", "rightLeg", "leftLeg", "rightArm", "leftArm", "sword"], "tracks": tracks}
        anim["baked"] = ga.bake(anim)      # marks it as made here: tools/mixamo_to_rig.py keeps such clips
        (folder / f"{name}.json").write_text(json.dumps(anim, indent=1) + "\n")
        print(name, "| most an arm or leg slides (blocks), wrist bends (deg):",
              ", ".join(f"{k} {v:.2f}" for k, v in worst.items()))


if __name__ == "__main__":
    main()
