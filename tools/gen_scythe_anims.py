#!/usr/bin/env python3
"""Write the scythe's clips:

  scythe_idle        held across the body, the blade up and forward over the
                     right shoulder
  scythe_walk        the same, with a bounce on each step (arms only)
  scythe_run         low at the right hip, the shaft trailing and the blade
                     rising behind
  scythe_swing1      a wide reap, level from right to left, carried on up and
                     over the head
  scythe_swing2      from there an overhead hook, down into the ground in
                     front, and a pull back towards the body
  <swing>_run        the same on the run: out of the run's hold and back

The carry clips are built from a first pose like the greatsword's
(tools/gen_greatsword_anims.py). That pose is the first keyframe of the clip
if it exists, so one posed in the animation editor is kept; POSES is only for
a clip that doesn't. The swings are poses as in tools/gen_sword_swings.py:
"blade" is where the shaft points and "edge" where the blade sticks out to.

    python3 tools/gen_scythe_anims.py [name...] [--out folder] [--repose]

--repose takes the poses from POSES again. Run tools/gen_animations.py
afterwards. It overwrites edits made to these clips in the animation editor
(but the first keyframes of the idle and the run): name the ones to write.
"""
import json
import pathlib
import sys

import numpy as np

import gen_greatsword_anims as gga
import gen_sword_swings as gsw

GAP = 7.5 / 16        # right fist to left on the shaft (WEAPONS in the editor has it too)
ANIMS = gsw.gsa.ANIMS

# fist, shaft, blade; the stance (torso, hips, feet) of the idle; the run only
# takes the arms
POSES = {
    "scythe_idle": {"torso": (-4, -14, 0), "hips": (0, .02), "right": (.19, .19, 0, -24), "left": (-.17, -.19, 0, 5),
                    "fist": (.24, 1.22, -.42), "blade": (.42, .87, .26), "edge": (-.40, -.10, -.90)},
    "scythe_run": {"torso": (0, 0, 0), "hips": (0, 0), "right": (.125, 0, 0, 0), "left": (-.125, 0, 0, 0),
                   "fist": (.42, .98, -.02), "blade": (.34, -.04, .94), "edge": (.35, .93, 0)},
}
CARRY = {"scythe_idle": (gga.breathe, gga.IDLE_LENGTH, gga.IDLE_PARTS, "scythe_idle"),
         "scythe_walk": (gga.march, gga.WALK_LENGTH, gga.ARMS, "scythe_idle"),
         "scythe_run": (gga.charge, gga.RUN_LENGTH, gga.IDLE_PARTS, "scythe_run")}


def pose(name):
    """A clip file holding only the pose, for write_from_guard to build on."""
    p = POSES[name]
    shaft = gsw.unit(p["blade"])
    row = {k: {0: v, 1: v} for k, v in p.items()}
    off = tuple(np.array(p["fist"]) - GAP * shaft)
    tracks, worst = gsw.solve({**row, "length": 1, "head": {0: (0, 0), 1: (0, 0)}, "off": {0: off, 1: off}})
    (ANIMS / f"{name}.json").write_text(json.dumps({"name": name, "tracks": {p: k[:1] for p, k in tracks.items()}}))
    print(name, "| pose, most slid:", ", ".join(f"{k} {v:.2f}" for k, v in worst.items()))


def swings():
    guard, run = gsw.Guard("scythe_idle", GAP), gsw.Guard("scythe_run", GAP)
    f, b, e, r, l = guard.fist, guard.blade, guard.edge, guard.feet["rightLeg"], guard.feet["leftLeg"]
    rf, rb, re = run.fist, run.blade, run.edge
    still = {"guard": run, "height": run.height, "legs": False}

    def legs(n):
        return {"hips": {0: run.hips, n: run.hips}, "right": {0: (.125, 0, 0, 0), n: (.125, 0, 0, 0)}, "left": {0: (-.125, 0, 0, 0), n: (-.125, 0, 0, 0)}}
    return {
        "scythe_swing1": {
            "length": 29, "combo": (4, 22), "guard": guard, "ease": (5, 7),
            "hips": {0: guard.hips, 5: (.04, .07), 9: (.05, .09), 11: (.02, -.03), 14: (-.04, -.15), 18: (-.04, -.15), 24: (-.01, -.05), 29: guard.hips},
            "torso": {0: guard.torso, 4: (-3, -26, -2), 7.5: (-6, -38, -4), 9.5: (-8, -37, -4), 11.2: (-11, -18, -2), 13: (-11, 8, 2), 15: (-8, 28, 5),
                      17.5: (-3, 34, 6), 20: (0, 28, 4), 24: (-1, 4, 1), 29: guard.torso},
            "head": {0: (0, 0), 8: (-4, -8), 12: (-7, -2), 16: (-4, 7), 20: (0, 5), 29: (0, 0)},
            "fist": {0: f, 4: (.46, 1.28, -.18), 7.5: (.50, 1.13, .10), 9.5: (.50, 1.11, .12), 11: (.58, 1.08, -.24), 12.2: (.56, 1.08, -.66),
                     13.3: (.37, 1.12, -.84), 14.4: (.02, 1.18, -.86), 15.6: (-.28, 1.28, -.66), 17.5: (-.28, 1.46, -.54), 20.5: (-.02, 1.66, -.46), 24: (.20, 1.46, -.46), 29: f},
            "blade": {0: b, 4: (.72, .55, .42), 7.5: (.72, .02, .69), 9.5: (.66, -.03, .75), 11: (.95, -.12, .28), 12.2: (.80, -.15, -.58),
                      13.3: (.15, -.12, -.98), 14.4: (-.55, -.03, -.83), 15.6: (-.93, .14, -.34), 17.5: (-.88, .46, .10), 20.5: (-.26, .86, .44), 24: (.24, .94, .24), 29: b},
            "edge": {0: e, 4: (-.2, -.45, -.87), 7.5: (.69, .05, -.72), 9.5: (.75, 0, -.66), 11: (.28, 0, -.96), 12.2: (-.58, 0, -.80),
                     13.3: (-.98, 0, -.15), 14.4: (-.83, .05, .55), 15.6: (-.34, .1, .93), 17.5: (.2, .2, .95), 20.5: (.93, .35, -.1), 24: (.35, .1, -.93), 29: e},
            "right": {0: r, 10: r, 11.8: (.21, .13, .02, 0), 13.5: (.21, .09, 0, 12), 20: (.21, .09, 0, 12), 22.5: (.20, .14, .04, -8), 25: r},
            "left": {0: l, 8: l, 10: (-.19, -.34, .09, 6), 12: (-.20, -.46, 0, 10), 20.5: (-.20, -.46, 0, 10), 23: (-.18, -.33, .06, 8), 25.5: l},
        },
        "scythe_swing2": {
            "length": 32, "combo": (5, 24), "guard": guard, "ease": (4, 6),
            "hips": {0: guard.hips, 5: (0, .05), 9.5: (0, .08), 11.5: (0, -.04), 14.5: (.01, -.24), 17.5: (.01, -.22), 21: (.01, -.06), 26: (0, 0), 32: guard.hips},
            "torso": {0: guard.torso, 5: (5, -8, 0), 9.5: (11, -4, 0), 11.5: (4, -9, 0), 13.2: (-12, -16, 0), 14.8: (-24, -18, 0), 17.5: (-24, -18, 0),
                      21: (-8, -20, -2), 25: (-3, -18, -2), 32: guard.torso},
            "head": {0: (0, 0), 9: (5, 0), 12: (-2, 0), 14.8: (-14, 0), 18: (-12, 0), 24: (-3, 0), 32: (0, 0)},
            "fist": {0: f, 2: (.20, 1.50, -.48), 4: (.14, 1.76, -.40), 7: (.12, 1.98, -.28), 9.5: (.12, 2.02, -.24), 11.5: (.17, 1.98, -.50), 12.7: (.28, 1.80, -.84),
                     13.8: (.37, 1.54, -.96), 14.8: (.39, 1.32, -.94), 17: (.39, 1.29, -.91), 20: (.42, 1.26, -.62), 24: (.42, 1.22, -.46), 28: (.32, 1.22, -.44), 32: f},
            "blade": {0: b, 2: (.22, .94, .26), 4: (.05, .78, .62), 7: (.0, .42, .91), 9.5: (.0, .34, .94), 11.5: (.01, .88, .48), 12.7: (.01, .82, -.57),
                      13.8: (-.06, .28, -.96), 14.8: (-.08, -.05, -1), 17: (-.08, -.08, -.99), 20: (-.02, .16, -.99), 24: (.20, .62, -.76), 28: (.40, .90, -.10), 32: b},
            "edge": {0: e, 2: (-.25, .2, -.95), 4: (-.08, .62, -.78), 7: (0, .91, -.42), 9.5: (0, .94, -.34), 11.5: (0, .48, -.88), 12.7: (0, -.57, -.82),
                     13.8: (0, -.97, -.26), 14.8: (0, -1, .05), 17: (0, -.99, .08), 20: (-.05, -.99, -.16), 24: (-.15, -.82, -.55), 28: (-.32, -.2, -.92), 32: e},
            "right": {0: r, 10: r, 12: (.20, .12, .02, -8), 14: (.20, .08, 0, -4), 21: (.20, .08, 0, -4), 24: (.19, .14, .03, -16), 26: r},
            "left": {0: l, 9.5: l, 12: (-.18, -.40, .12, 3), 14: (-.18, -.58, 0, 4), 18.5: (-.18, -.58, 0, 4), 21: (-.18, -.36, .07, 4), 23.5: l},
        },
        "scythe_swing1_run": {
            **still, **legs(24), "length": 24, "combo": (1, 14), "ease": (3, 6),
            "torso": {0: run.torso, 2: (-17, -20, -3), 4: (-18, -12, -2), 5.9: (-17, 8, 2), 8: (-14, 22, 4), 10.5: (-11, 25, 4), 15: (-10, 6, 1), 24: run.torso},
            "head": {0: (-2, 0), 4: (-6, -3), 8: (-4, 5), 12: (-2, 4), 24: (-2, 0)},
            "fist": {0: rf, 2: (.50, 1.0, -.02), 3.6: (.57, 1.04, -.30), 4.8: (.56, 1.06, -.74), 5.9: (.38, 1.08, -.94), 7: (.03, 1.14, -.98), 8.2: (-.28, 1.24, -.76),
                     10.2: (-.28, 1.42, -.64), 13: (-.06, 1.60, -.60), 16: (.22, 1.56, -.54), 19.5: (.44, 1.28, -.28), 24: rf},
            "blade": {0: rb, 2: (.52, -.02, .86), 3.6: (.93, -.08, .34), 4.8: (.80, -.10, -.58), 5.9: (.15, -.08, -.98), 7: (-.55, .0, -.83), 8.2: (-.93, .16, -.34),
                      10.2: (-.88, .46, .10), 13: (-.36, .82, .44), 16: (.06, .78, .62), 19.5: (.30, .46, .84), 24: rb},
            "edge": {0: re, 2: (.75, .45, -.45), 3.6: (.36, .05, -.93), 4.8: (-.58, 0, -.80), 5.9: (-.98, 0, -.15), 7: (-.83, .05, .55), 8.2: (-.34, .1, .93),
                     10.2: (.2, .2, .95), 13: (.85, .52, -.1), 16: (.62, .55, -.56), 19.5: (.45, .80, -.4), 24: re},
        },
        "scythe_swing2_run": {
            **still, **legs(26), "length": 26, "combo": (4, 20), "ease": (3, 5),
            "torso": {0: run.torso, 4: (-8, -4, 0), 7.5: (0, -2, 0), 9.3: (-6, -2, 0), 11: (-18, -13, 0), 12.5: (-24, -17, 0), 14.5: (-24, -17, 0), 18: (-17, -14, -1), 26: run.torso},
            "head": {0: (-2, 0), 7: (3, 0), 12.5: (-11, 0), 15: (-9, 0), 26: (-2, 0)},
            "fist": {0: rf, 2: (.40, 1.30, -.34), 4: (.22, 1.72, -.50), 6.2: (.12, 1.96, -.44), 7.8: (.12, 1.98, -.42), 9.3: (.17, 1.92, -.66), 10.4: (.28, 1.74, -.94),
                     11.4: (.38, 1.50, -1.04), 12.4: (.40, 1.32, -1.02), 14: (.40, 1.30, -.96), 16.5: (.44, 1.30, -.72), 19: (.44, 1.40, -.50), 22: (.48, 1.18, -.20), 26: rf},
            "blade": {0: rb, 2: (.28, .24, .93), 4: (.10, .50, .86), 6.2: (.0, .46, .89), 7.8: (.0, .38, .92), 9.3: (.01, .88, .48), 10.4: (.01, .82, -.57),
                      11.4: (.0, .28, -.96), 12.4: (.0, -.02, -1), 14: (.02, -.02, -1), 16.5: (.14, .50, -.86), 19: (.24, .97, -.02), 22: (.32, .46, .83), 26: rb},
            "edge": {0: re, 2: (.2, .95, -.3), 4: (.05, .86, -.5), 6.2: (0, .89, -.46), 7.8: (0, .92, -.38), 9.3: (0, .48, -.88), 10.4: (0, -.57, -.82),
                     11.4: (0, -.96, -.28), 12.4: (0, -1, .02), 14: (0, -1, .02), 16.5: (0, -.86, -.50), 19: (0, -.02, -1), 22: (.1, .87, -.5), 26: re},
        },
    }


def main():
    args, folder = sys.argv[1:], ANIMS
    repose = "--repose" in args
    args = [a for a in args if a != "--repose"]
    if "--out" in args:
        i = args.index("--out")
        folder = pathlib.Path(args[i + 1])
        del args[i:i + 2]
    for name in POSES:
        if repose or not (ANIMS / f"{name}.json").exists():
            pose(name)
            gga.write_from_guard(name, ANIMS, CARRY, "scythe")
    for name in args or CARRY:
        if name in CARRY:
            gga.write_from_guard(name, folder, CARRY, "scythe")
    table = swings()
    for name in args or table:
        if name in table:
            gga.write_swing(name, folder, table, "scythe")


if __name__ == "__main__":
    main()
