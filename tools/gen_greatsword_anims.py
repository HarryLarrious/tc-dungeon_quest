#!/usr/bin/env python3
"""Write the greatsword's carry clips:

  greatsword_idle         both hands on the grip in a wide, heavy guard
  greatsword_walk, _run   the blade over the right shoulder, the left arm
                          free (arms only: the legs keep walking)

Its swings are laid out by hand in the animation editor, starting from the
first frame of greatsword_idle. The poses and the solver are those of the
sword's swings: see SWINGS in tools/gen_sword_swings.py for the rows.

    python3 tools/gen_greatsword_anims.py [name...] [--out folder]

Run tools/gen_animations.py afterwards. It overwrites edits made to these
clips in the animation editor: name the ones to write.
"""
import json
import pathlib
import sys

import gen_animations as ga
import gen_sword_swings as gsw

GAP = 5 / 16          # right fist to left on the grip (WEAPONS in the editor has it too)
ARMS = ["rightArm", "leftArm", "sword"]
STILL = {"hips": {0: (0, 0), 1: (0, 0)}, "torso": {0: (0, 0, 0), 1: (0, 0, 0)}, "head": {0: (0, 0), 1: (0, 0)},
         "right": {0: (.125, 0, 0, 0), 1: (.125, 0, 0, 0)}, "left": {0: (-.125, 0, 0, 0), 1: (-.125, 0, 0, 0)}}

HIPS, TORSO = (0, .02), (-5, -12, 0)
FIST, BLADE, EDGE = (.04, 1.10, -.60), (-.10, .62, -.78), (0, .78, .62)
RIGHT, LEFT = (.20, .20, 0, -25), (-.17, -.20, 0, 4)

CLIPS = {
    "greatsword_idle": {
        "length": 48, "loop": True, "parts": ["torso", "rightLeg", "leftLeg"] + ARMS, "gap": GAP,
        "hips": {0: HIPS, 24: (0, .03), 48: HIPS},
        "torso": {0: TORSO, 24: (-7, -12, 0), 48: TORSO},
        "head": {0: (0, 0), 48: (0, 0)},
        "fist": {0: FIST, 24: (.04, 1.055, -.60), 48: FIST},
        "blade": {0: BLADE, 24: (-.10, .58, -.81), 48: BLADE},
        "edge": {0: EDGE, 48: EDGE},
        "right": {0: RIGHT, 48: RIGHT}, "left": {0: LEFT, 48: LEFT},
    },
    "greatsword_walk": {
        "length": 16, "loop": True, "parts": ARMS, **STILL,
        "fist": {0: (.40, 1.21, -.54), 4: (.40, 1.24, -.54), 8: (.40, 1.21, -.54), 12: (.40, 1.24, -.54), 16: (.40, 1.21, -.54)},
        "blade": {0: (.10, .66, .74), 4: (.10, .63, .77), 8: (.10, .66, .74), 12: (.10, .63, .77), 16: (.10, .66, .74)},
        "edge": {0: (0, -.74, .66), 16: (0, -.74, .66)},
        "off": {0: (-.43, .88, .14), 4: (-.42, .86, -.08), 8: (-.41, .91, -.29), 12: (-.42, .86, -.08), 16: (-.43, .88, .14)},
    },
    "greatsword_run": {
        "length": 12, "loop": True, "parts": ARMS, **STILL,
        "fist": {0: (.40, 1.21, -.54), 3: (.40, 1.26, -.56), 6: (.40, 1.21, -.54), 9: (.40, 1.26, -.56), 12: (.40, 1.21, -.54)},
        "blade": {0: (.10, .66, .74), 3: (.10, .58, .81), 6: (.10, .66, .74), 9: (.10, .58, .81), 12: (.10, .66, .74)},
        "edge": {0: (0, -.74, .66), 12: (0, -.74, .66)},
        "off": {0: (-.50, .97, .32), 3: (-.45, .88, -.10), 6: (-.38, 1.10, -.50), 9: (-.45, .88, -.10), 12: (-.50, .97, .32)},
    },
}


def main():
    args, folder = sys.argv[1:], gsw.gsa.ANIMS
    if "--out" in args:
        i = args.index("--out")
        folder = pathlib.Path(args[i + 1])
        del args[i:i + 2]
    for name in args or CLIPS:
        clip = CLIPS[name]
        tracks, worst = gsw.solve(clip)
        parts = clip["parts"]
        anim = {"name": name, "weapon": "greatsword", "length": clip["length"], "loop": True, "step": 2,
                "parts": parts, "tracks": {p: tracks[p] if p in parts else [] for p in tracks}}
        anim["baked"] = ga.bake(anim)
        (folder / f"{name}.json").write_text(json.dumps(anim, indent=1) + "\n")
        print(name, "| most an arm or leg slides (blocks), wrist bends (deg):",
              ", ".join(f"{k} {v:.2f}" for k, v in worst.items()))


if __name__ == "__main__":
    main()
