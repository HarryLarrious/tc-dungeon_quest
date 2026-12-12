#!/usr/bin/env python3
"""Write the greatsword's carry clips:

  greatsword_idle         the guard posed by hand in the animation editor: its
                          first keyframe is kept as it is, and the rest of the
                          loop (breathing, the sword swaying) is built from it
  greatsword_walk         the same guard carried on the move, also built from
                          the idle's first keyframe, with a bounce on each step
                          (arms only: the legs keep walking)
  greatsword_run          a tail guard, both hands at the right hip and the
                          blade trailing low: the arms as posed by hand in this
                          clip's first keyframe, on the sprint's legs and lean
                          with the shoulders held steadier

  greatsword_swing1       a heavy rising sweep, from low behind the right side
                          round the front to high left
  greatsword_swing1_run   the same on the run: out of the run's low guard and
                          back into it (the legs keep running)
  greatsword_swing2       its mirror: the first one's follow-through carried
                          on over to low behind the left side, then round the
                          front to high right and over the shoulder
  greatsword_swing2_run   the same on the run

Its swings are laid out by hand in the animation editor and finished here: the
key poses of the layout are marked in SWINGS (rows: see tools/gen_sword_swings.py).

    python3 tools/gen_greatsword_anims.py [name...] [--out folder]

Run tools/gen_animations.py afterwards. It overwrites edits made to these
clips in the animation editor (but the first keyframes of the idle and the
run): name the ones to write. After posing a new guard at tick 0 of the idle,
run it for greatsword_idle and greatsword_walk; after one in the run, for
greatsword_run.
"""
import json
import math
import pathlib
import sys

import numpy as np
from scipy.spatial.transform import Rotation as Rot

import gen_animations as ga
import gen_sword_swings as gsw

ARMS = ["rightArm", "leftArm", "sword"]
IDLE_LENGTH, WALK_LENGTH, RUN_LENGTH = 48, 16, 12    # the walk: one cycle of animations/walk.json
IDLE_PARTS = ["torso", "rightLeg", "leftLeg"] + ARMS


REST = {k: np.array(v, float) for k, v in ga.REST.items()}
CHEST = np.array([0, .25, 0])               # what the arms and the weapon sway about


class Keys:
    """Tracks with a key on every tick, starting from the pose `first`,
    {part: (rot, pos)} as keyed."""
    def __init__(self, first):
        self.tracks = {p: [] for p in ga.PART_IDS + ["sword"]}
        self.last = {p: np.array(first[p][0], float) for p in first}
        self.turn = {p: gsw.euler(first[p][0]) for p in first}
        self.at = {p: REST.get(p, np.zeros(3)) + first[p][1] for p in first}     # in the torso's frame

    def key(self, part, t, rot, pos):
        self.last[part] = gsw.near(rot.as_euler("XYZ", degrees=True), self.last[part])
        self.tracks[part].append({"t": t, "rot": [round(float(v), 3) for v in self.last[part]],
                                  "pos": [round(float(v), 4) for v in pos - REST.get(part, 0)], "ease": "Linear", "dir": "InOut"})

    def carry(self, t, sway, move):
        """Both arms and the weapon as one piece: turned by `sway` degrees
        and moved, so the hands keep their places on the grip."""
        sway = gsw.euler(sway)
        for arm in ("rightArm", "leftArm"):
            self.key(arm, t, sway * self.turn[arm], CHEST + sway.apply(self.at[arm] - CHEST) + move)
        self.key("sword", t, self.turn["sword"], np.zeros(3))


def breathe(first):
    """Tracks of the idle: the chest sinks and leans a little and comes back,
    over feet that stay where they are, and the weapon sways with it."""
    k = Keys(first)
    sole = np.array([0, -gsw.LEG, 0])
    feet = {leg: k.at["torso"] + k.turn["torso"].apply(k.at[leg] + k.turn[leg].apply(sole)) for leg in ("rightLeg", "leftLeg")}
    for t in range(IDLE_LENGTH + 1):
        a = 2 * math.pi * t / IDLE_LENGTH
        out, side = (1 - math.cos(a)) / 2, math.sin(a)         # breathed out; both 0 at tick 0
        body = k.turn["torso"] * gsw.euler([-1.6 * out, 0, 0])
        hips = k.at["torso"] + [0, -.014 * out, .004 * out]
        k.key("torso", t, body, hips)
        for leg, foot in feet.items():
            old = k.turn["torso"] * k.turn[leg]
            d = foot - (hips + body.apply(k.at[leg]))
            swing = np.cross(old.apply(gsw.DOWN), gsw.unit(d))
            turned = Rot.from_rotvec(swing) * old               # tiny angles: sin = angle
            k.key(leg, t, body.inv() * turned, body.inv().apply(foot - turned.apply(sole) - hips))
        k.carry(t, [4.2 * out, 1.2 * side, 1.8 * side], [0, -.03 * out, 0])
    return k.tracks


def march(first):
    """Tracks of the walk: the weapon dips on each of the two steps of a
    cycle and leans from side to side over both."""
    k = Keys({p: first[p] for p in ARMS})
    for t in range(WALK_LENGTH + 1):
        a = 2 * math.pi * t / WALK_LENGTH
        dip, side = (1 - math.cos(2 * a)) / 2, math.sin(a)
        k.carry(t, [3.0 * dip, 1.5 * side, 2.0 * side], [0, -.035 * dip, 0])
    return k.tracks


def charge(first):
    """Tracks of the run. Legs, lean and bounce are one cycle of
    animations/sprint.json; the shoulders turn much less than its 17 degrees
    (the blade's tip is two blocks out) and stay a little closed, towards the
    weapon, which dips as each foot lands."""
    sprint = json.loads((gsw.gsa.ANIMS / "sprint.json").read_text())
    k = Keys({p: first[p] for p in ARMS})
    for p in ("torso", "rightLeg", "leftLeg"):
        k.last[p] = np.array(sprint["tracks"][p][0]["rot"], float)
    for t in range(RUN_LENGTH + 1):
        u = t % RUN_LENGTH / RUN_LENGTH
        was = {p: ga.sample(sprint["tracks"][p], u * sprint["length"]) for p in ("torso", "rightLeg", "leftLeg")}
        (lean, turn, tilt), hips = was["torso"]
        old, body = gsw.euler([lean, turn, tilt]), gsw.euler([lean - 2, .3 * turn - 7, tilt])
        k.key("torso", t, body, REST["torso"] + hips)
        for leg in ("rightLeg", "leftLeg"):      # where the sprint has them
            k.key(leg, t, body.inv() * old * gsw.euler(was[leg][0]), body.inv().apply(old.apply(REST[leg] + was[leg][1])))
        a = 2 * math.pi * u
        dip, side = (1 - math.cos(2 * a)) / 2, math.sin(a)
        k.carry(t, [4.0 * dip, 2.0 * side, 1.5 * side], [0, -.03 * dip, 0])
    return k.tracks


# name: (tracks from the guard, length, parts, the clip whose first keyframe is the guard)
FROM_GUARD = {"greatsword_idle": (breathe, IDLE_LENGTH, IDLE_PARTS, "greatsword_idle"),
              "greatsword_walk": (march, WALK_LENGTH, ARMS, "greatsword_idle"),
              "greatsword_run": (charge, RUN_LENGTH, IDLE_PARTS, "greatsword_run")}


def write_from_guard(name, folder, clips=FROM_GUARD, weapon="greatsword"):
    make, length, parts, guard = clips[name]
    posed = json.loads((gsw.gsa.ANIMS / f"{guard}.json").read_text())
    first = {p: ga.sample(posed["tracks"].get(p, []), 0) for p in IDLE_PARTS}
    tracks = make(first)
    for p in parts if make is breathe else ARMS:      # exactly as posed, where the loop starts and ends
        for t in (0, length):
            tracks[p][t].update(rot=list(first[p][0]), pos=list(first[p][1]))
    anim = {"name": name, "weapon": weapon, "length": length, "loop": True, "step": 2,
            "parts": parts, "tracks": tracks}
    anim["baked"] = ga.bake(anim)
    (folder / f"{name}.json").write_text(json.dumps(anim, indent=1) + "\n")
    print(f"{name} | built from the first keyframe of {guard}")


GUARD = gsw.Guard("greatsword_idle", 5.8 / 16)         # the gap as in WEAPONS in the editor
_f, _b, _e = GUARD.fist, GUARD.blade, GUARD.edge
RUN = gsw.Guard("greatsword_run", 5.8 / 16)
_rf, _rb, _re = RUN.fist, RUN.blade, RUN.edge
_r, _l = GUARD.feet["rightLeg"], GUARD.feet["leftLeg"]
SWINGS = {
    # posed by hand: 8 (hanging low behind), 11 (the hands pull, the blade
    # drags), 13.5 (front right), 14.6 (ahead), 15.6 (front left, rising)
    "greatsword_swing1": {
        "length": 30, "combo": (4, 17), "guard": GUARD, "ease": (6, 7),
        "hips": {0: GUARD.hips, 4: (.04, .09), 8: (.06, .13), 10: (.05, .10), 13: (0, -.10), 15.5: (-.04, -.15), 20: (-.04, -.15), 25: (-.01, -.05), 30: GUARD.hips},
        "torso": {0: GUARD.torso, 4: (-3, -24, -3), 8: (-8, -36, -6), 10: (-10, -33, -6), 12: (-12, -12, -3), 13.8: (-11, 10, 2), 15.8: (-5, 27, 6),
                  18.5: (-1, 33, 8), 21.5: (-2, 30, 7), 26: (-4, 4, 2), 30: GUARD.torso},
        "head": {0: (0, 0), 8: (-6, -8), 12: (-8, -3), 16: (-4, 5), 20: (-2, 8), 25: (0, 2), 30: (0, 0)},
        "fist": {0: _f, 3: (.54, 1.40, -.14), 5.5: (.54, 1.14, .08), 8: (.44, .92, .34), 9.8: (.43, .90, .35), 11: (.48, .98, .02), 12.2: (.60, 1.10, -.34),
                 13.5: (.52, 1.26, -.74), 14.6: (.20, 1.41, -.90), 15.6: (-.03, 1.52, -.84), 17.6: (-.22, 1.62, -.70), 21: (-.23, 1.63, -.64), 25: (.28, 1.60, -.55), 27.5: (.48, 1.50, -.22), 30: _f},
        "blade": {0: _b, 3: (-.12, .86, .50), 5.5: (.16, .22, .96), 8: (.10, -.36, .93), 9.8: (.10, -.39, .92), 11: (.22, -.40, .89), 12.2: (.74, -.42, .53),
                  13.5: (.66, -.29, -.69), 14.6: (.02, -.08, -1), 15.6: (-.51, .13, -.85), 17.6: (-.90, .38, -.22), 21: (-.90, .44, -.06), 25: (-.30, .95, -.02), 27.5: (-.30, .92, .24), 30: _b},
        "edge": {0: _e, 3: (-.6, -.5, .6), 5.5: (-.1, -.96, .24), 8: (0, -.9, -.44), 9.8: (.1, -.9, -.44), 11: (.7, -.6, -.4), 12.2: (.6, .2, -.75),
                 13.5: (-.73, .26, -.63), 14.6: (-.93, .36, -.03), 15.6: (-.79, .33, .52), 17.6: (-.3, .3, .9), 21: (-.3, -.1, .95), 25: (-.8, -.2, .5), 27.5: (-.85, -.4, .2), 30: _e},
        "right": {0: _r, 10: _r, 11.8: (.21, .14, .02, 2), 13.5: (.21, .10, 0, 14), 21: (.21, .10, 0, 14), 23.5: (.20, .15, .04, -6), 26: _r},
        "left": {0: _l, 8.5: _l, 10.5: (-.18, -.36, .10, 4), 12.5: (-.19, -.48, 0, 8), 21.5: (-.19, -.48, 0, 8), 24: (-.18, -.36, .06, 6), 26.5: _l},
    },
    "greatsword_swing1_run": {
        "length": 24, "combo": (1, 9), "guard": RUN, "ease": (3, 6), "height": RUN.height, "legs": False,
        "hips": {0: RUN.hips, 24: RUN.hips},
        "torso": {0: RUN.torso, 2: (-17, -20, -4), 4: (-18, -8, -2), 5.8: (-17, 10, 2), 7.8: (-13, 22, 5), 10.5: (-10, 26, 6), 13.5: (-11, 22, 5), 18: (-15, -2, 0), 24: RUN.torso},
        "head": {0: (-2, 0), 4: (-6, -3), 8: (-4, 4), 12: (-2, 6), 17: (-2, 1), 24: (-2, 0)},
        "fist": {0: _rf, 1.8: (.46, .90, .20), 3: (.50, .98, -.04), 4.2: (.60, 1.08, -.40), 5.5: (.52, 1.22, -.82), 6.6: (.20, 1.36, -.98), 7.6: (-.03, 1.47, -.94),
                 9.6: (-.22, 1.57, -.80), 13: (-.22, 1.59, -.74), 16.5: (.28, 1.56, -.66), 18.8: (.52, 1.36, -.36), 21: (.54, 1.08, -.06), 24: _rf},
        "blade": {0: _rb, 1.8: (.26, -.26, .93), 3: (.36, -.34, .87), 4.2: (.78, -.38, .50), 5.5: (.66, -.27, -.70), 6.6: (.02, -.06, -1), 7.6: (-.51, .14, -.85),
                  9.6: (-.90, .38, -.22), 13: (-.88, .47, -.08), 16.5: (-.24, .96, .12), 18.8: (.10, .72, .68), 21: (.28, .10, .95), 24: _rb},
        "edge": {0: _re, 1.8: (.1, -.95, -.3), 3: (.7, -.6, -.4), 4.2: (.6, .2, -.75), 5.5: (-.73, .26, -.63), 6.6: (-.93, .36, -.03), 7.6: (-.79, .33, .52),
                 9.6: (-.3, .3, .9), 13: (-.3, -.1, .95), 16.5: (-.6, -.3, .75), 18.8: (-.3, -.68, .68), 21: (-.15, -.98, .1), 24: _re},
        "right": {0: (.125, 0, 0, 0), 24: (.125, 0, 0, 0)}, "left": {0: (-.125, 0, 0, 0), 24: (-.125, 0, 0, 0)},
    },
    # swing1 carried on: the blade goes over to low behind the left side, and
    # sweeps back as its mirror. Posed by hand: 4 (high left), 15.6 (ahead),
    # 16.5 (front right), 17.6 (right, rising), 22 (high right), 26.5 (over
    # the shoulder), the guard
    "greatsword_swing2": {
        "length": 32, "combo": (6, 23), "guard": GUARD, "ease": (4, 7),
        "hips": {0: GUARD.hips, 4: (-.03, .0), 9: (-.06, .08), 11: (-.05, .06), 14: (0, -.10), 17: (.04, -.19), 22: (.04, -.18), 27: (.01, -.05), 32: GUARD.hips},
        "torso": {0: GUARD.torso, 4: (-3, 22, 4), 8.5: (-8, 37, 6), 11: (-10, 35, 6), 13: (-12, 16, 3), 15: (-11, -8, -2), 17.5: (-6, -27, -6),
                  20: (-2, -34, -7), 22.5: (-3, -31, -6), 27: (-4, -19, -3), 32: GUARD.torso},
        "head": {0: (0, 0), 8: (-5, 8), 13: (-8, 3), 17: (-4, -5), 21: (-2, -8), 27: (0, -2), 32: (0, 0)},
        "fist": {0: _f, 1: (.46, 1.60, -.12), 2.2: (.24, 1.74, -.40), 4: (-.12, 1.66, -.56), 6.5: (-.38, 1.42, -.40), 9: (-.46, 1.02, -.02), 11: (-.46, .97, .02), 12.3: (-.48, 1.0, -.24),
                 13.4: (-.48, 1.08, -.58), 14.6: (-.24, 1.14, -.90), 15.6: (.10, 1.22, -1.0), 16.5: (.40, 1.32, -.88), 17.6: (.60, 1.45, -.62), 19: (.70, 1.53, -.42),
                 22: (.70, 1.59, -.34), 26.5: (.52, 1.70, -.26), 32: _f},
        "blade": {0: _b, 1: (-.40, .86, .32), 2.2: (-.52, .83, .20), 4: (-.86, .48, .15), 6.5: (-.70, .24, .68), 9: (-.22, -.28, .93), 11: (-.14, -.37, .92), 12.3: (-.30, -.39, .87),
                  13.4: (-.80, -.38, .46), 14.6: (-.66, -.27, -.70), 15.6: (-.04, -.08, -1), 16.5: (.52, .11, -.85), 17.6: (.86, .31, -.40), 19: (.90, .42, .06),
                  22: (.74, .62, .25), 26.5: (-.18, .88, .44), 32: _b},
        "edge": {0: _e, 1: (-.8, -.5, .2), 2.2: (-.65, -.5, .5), 4: (-.35, -.25, .9), 6.5: (.4, -.75, .55), 9: (0, -.95, -.29), 11: (0, -.9, -.44), 12.3: (-.55, -.75, -.5),
                 13.4: (-.55, .2, -.8), 14.6: (.73, .26, -.63), 15.6: (.95, .3, -.05), 16.5: (.79, .33, .52), 17.6: (.42, .28, .86), 19: (-.1, .2, .95),
                 22: (-.5, .15, .85), 26.5: (-.85, -.35, .35), 32: _e},
        "right": {0: _r, 11.5: _r, 13.5: (.23, -.12, .11, -10), 15.5: (.24, -.40, 0, -10), 23.5: (.24, -.40, 0, -10), 26: (.23, -.10, .07, -18), 28.5: _r},
        "left": {0: _l, 3: _l, 5: (-.19, -.10, .03, 14), 7: (-.20, .0, 0, 22), 14: (-.20, .0, 0, 22), 16: (-.19, -.02, .02, 0), 17.5: (-.19, -.03, 0, -12),
                 24.5: (-.19, -.03, 0, -12), 27: (-.18, -.12, .04, -2), 29.5: _l},
    },
    "greatsword_swing2_run": {
        "length": 25, "combo": (7, 21), "guard": RUN, "ease": (3, 5), "height": RUN.height, "legs": False,
        "hips": {0: RUN.hips, 25: RUN.hips},
        "torso": {0: RUN.torso, 3: (-13, 6, 1), 5.2: (-11, 20, 4), 8: (-14, 32, 5), 9.5: (-16, 30, 5), 11: (-17, 14, 2), 13: (-17, -8, -2), 15: (-15, -24, -4),
                  17.5: (-14, -27, -4), 25: RUN.torso},
        "head": {0: (-2, 0), 7: (-4, 5), 12: (-7, 1), 16: (-4, -5), 25: (-2, 0)},
        "fist": {0: _rf, 1.7: (.52, 1.10, -.16), 3.4: (.36, 1.50, -.48), 5.2: (-.14, 1.58, -.68), 7: (-.38, 1.34, -.50), 8.8: (-.48, 1.02, -.22), 10: (-.50, 1.0, -.42),
                 11: (-.48, 1.06, -.72), 12.1: (-.24, 1.12, -1.0), 13: (.10, 1.18, -1.08), 13.9: (.40, 1.25, -.96), 14.9: (.60, 1.31, -.72), 16.6: (.68, 1.29, -.42),
                 19.5: (.60, 1.08, -.10), 25: _rf},
        "blade": {0: _rb, 1.7: (.34, .16, .93), 3.4: (-.12, .76, .64), 5.2: (-.83, .52, .20), 7: (-.66, .16, .73), 8.8: (-.26, -.24, .93), 10: (-.38, -.33, .86),
                  11: (-.82, -.33, .46), 12.1: (-.66, -.23, -.71), 13: (-.04, -.06, -1), 13.9: (.54, .10, -.84), 14.9: (.88, .24, -.42), 16.6: (.93, .28, .22),
                  19.5: (.74, .0, .67), 25: _rb},
        "edge": {0: _re, 1.7: (-.1, -.99, .15), 3.4: (-.4, -.6, .66), 5.2: (-.35, -.25, .9), 7: (.4, -.75, .5), 8.8: (0, -.96, -.25), 10: (-.55, -.75, -.5),
                 11: (-.55, .2, -.8), 12.1: (.73, .26, -.63), 13: (.95, .3, -.05), 13.9: (.79, .33, .52), 14.9: (.42, .26, .87), 16.6: (-.25, .05, .95),
                 19.5: (-.5, -.7, .5), 25: _re},
        "right": {0: (.125, 0, 0, 0), 25: (.125, 0, 0, 0)}, "left": {0: (-.125, 0, 0, 0), 25: (-.125, 0, 0, 0)},
    },
}


def write_swing(name, folder, swings=SWINGS, weapon="greatsword"):
    swing = swings[name]
    tracks, worst = gsw.solve(swing)
    anim = {"name": name, "weapon": weapon, "length": swing["length"], "loop": False, "step": 1,
            "comboIn": swing["combo"][0], "comboOut": swing["combo"][1],
            "parts": ["torso", "head"] + (["rightLeg", "leftLeg"] if swing.get("legs", True) else []) + ARMS, "tracks": tracks}
    if not swing.get("legs", True):
        tracks["rightLeg"], tracks["leftLeg"] = [], []
        for k in tracks["torso"]:         # on the running hips
            k["pos"] = [round(float(v), 4) for v in swing["guard"].torso_at]
    anim["baked"] = ga.bake(anim)
    (folder / f"{name}.json").write_text(json.dumps(anim, indent=1) + "\n")
    print(name, "| most an arm or leg slides (blocks), wrist bends (deg):", ", ".join(f"{k} {v:.2f}" for k, v in worst.items()))


def main():
    args, folder = sys.argv[1:], gsw.gsa.ANIMS
    if "--out" in args:
        i = args.index("--out")
        folder = pathlib.Path(args[i + 1])
        del args[i:i + 2]
    for name in args or [*FROM_GUARD, *SWINGS]:
        if name in SWINGS:
            write_swing(name, folder)
        else:
            write_from_guard(name, folder)


if __name__ == "__main__":
    main()
