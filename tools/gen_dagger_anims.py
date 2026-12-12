#!/usr/bin/env python3
"""Write the dagger's clips: one hand on the knife, the other free.

  dagger_idle        a low knife-fighter's stance, right foot and knife forward
  dagger_walk, _run  carrying it on the move (arms only: the legs keep walking)
  dagger_slash       a quick flat cut from right to left
  dagger_backslash   the return cut, rising from left to right
  dagger_stab        the finisher: drawn back to the hip, then a deep lunge

The poses and the solver are those of the sword's swings: see SWINGS in
tools/gen_sword_swings.py for what each row means.

    python3 tools/gen_dagger_anims.py [name...] [--out folder]

Run tools/gen_animations.py afterwards. It overwrites edits made to these
clips in the animation editor: name the ones to write.
"""
import json
import pathlib
import sys

import gen_animations as ga
import gen_sword_swings as gsw

# the stance every swing starts from and ends in: the first frame of dagger_idle
HIPS, TORSO, HEAD = (0, 0), (-6, 10, 0), (0, 0)
FIST, BLADE, EDGE, OFF = (.28, 1.12, -.55), (-.2, .45, -.87), (0, .9, .45), (-.26, 1.2, -.50)
RIGHT, LEFT = (.15, -.17, 0, -5), (-.15, .17, 0, 20)

ARMS = ["rightArm", "leftArm", "sword"]
STILL = {"hips": {0: (0, 0), 1: (0, 0)}, "torso": {0: (0, 0, 0), 1: (0, 0, 0)}, "head": {0: (0, 0), 1: (0, 0)},
         "right": {0: (.125, 0, 0, 0), 1: (.125, 0, 0, 0)}, "left": {0: (-.125, 0, 0, 0), 1: (-.125, 0, 0, 0)}}

CLIPS = {
    "dagger_idle": {
        "length": 40, "loop": True, "parts": ["torso", "rightLeg", "leftLeg"] + ARMS,
        "hips": {0: HIPS, 20: (.015, .015), 40: HIPS},
        "torso": {0: TORSO, 20: (-8, 11, 0), 40: TORSO},
        "head": {0: HEAD, 40: HEAD},
        "fist": {0: FIST, 10: (.30, 1.11, -.55), 20: (.29, 1.08, -.54), 30: (.27, 1.10, -.55), 40: FIST},
        "blade": {0: BLADE, 20: (-.26, .40, -.87), 40: BLADE},
        "edge": {0: EDGE, 40: EDGE},
        "off": {0: OFF, 20: (-.25, 1.16, -.50), 40: OFF},
        "right": {0: RIGHT, 40: RIGHT}, "left": {0: LEFT, 40: LEFT},
    },
    "dagger_walk": {
        "length": 16, "loop": True, "parts": ARMS, **STILL,
        "fist": {0: (.40, 1.04, -.46), 4: (.40, 1.01, -.42), 8: (.41, .99, -.36), 12: (.40, 1.01, -.42), 16: (.40, 1.04, -.46)},
        "blade": {0: (-.12, .36, -.93), 8: (-.08, .28, -.95), 16: (-.12, .36, -.93)},
        "edge": {0: (0, .93, .36), 16: (0, .93, .36)},
        "off": {0: (-.43, .88, .12), 4: (-.42, .86, -.10), 8: (-.40, .93, -.32), 12: (-.42, .86, -.10), 16: (-.43, .88, .12)},
    },
    "dagger_run": {
        "length": 12, "loop": True, "parts": ARMS, **STILL,
        "fist": {0: (.40, 1.12, -.52), 3: (.45, .90, -.22), 6: (.50, .95, .28), 9: (.45, .90, -.22), 12: (.40, 1.12, -.52)},
        "blade": {0: (-.10, .55, -.83), 3: (0, .15, -.98), 6: (.10, -.35, -.93), 9: (0, .15, -.98), 12: (-.10, .55, -.83)},
        "edge": {0: (0, .83, .55), 6: (0, .93, -.35), 12: (0, .83, .55)},
        "off": {0: (-.50, .97, .32), 3: (-.45, .88, -.10), 6: (-.36, 1.14, -.54), 9: (-.45, .88, -.10), 12: (-.50, .97, .32)},
    },
    "dagger_slash": {
        "length": 14, "combo": (2, 8),
        "hips": {0: HIPS, 2.5: (.03, .05), 4.5: (0, -.05), 6.5: (-.03, -.10), 8: (-.03, -.10), 14: HIPS},
        "torso": {0: TORSO, 2.5: (0, -20, -4), 4: (-5, -2, 0), 6: (-12, 28, 6), 8: (-12, 32, 6), 14: TORSO},
        "head": {0: HEAD, 2.5: (0, -4), 6.5: (-5, 4), 14: HEAD},
        "fist": {0: FIST, 2.5: (.78, 1.56, -.28), 4: (.55, 1.42, -.72), 5: (.16, 1.30, -.84), 6.5: (-.24, 1.17, -.66),
                 8: (-.28, 1.15, -.60), 11: (.05, 1.10, -.58), 14: FIST},
        "blade": {0: BLADE, 2.5: (.80, .45, .35), 4: (.75, .20, -.65), 5: (-.05, 0, -1), 6.5: (-.90, -.15, -.40),
                  8: (-.92, -.12, -.30), 11: (-.50, .30, -.80), 14: BLADE},
        "edge": {0: EDGE, 2.5: (-.2, .85, .3), 4: (.5, .5, .7), 5: (.85, .5, 0), 6.5: (.4, .6, -.7), 8: (.2, .85, -.4),
                 11: (.1, .95, .2), 14: EDGE},
        "off": {0: OFF, 2.5: (-.24, 1.28, -.68), 4.2: (-.38, 1.10, -.52), 6.5: (-.64, .95, .22), 8: (-.66, .95, .26),
                11: (-.46, 1.0, -.26), 14: OFF},
        "right": {0: RIGHT, 2.5: RIGHT, 4: (.16, -.28, .07, -5), 5.3: (.17, -.40, 0, -5), 9: (.17, -.40, 0, -5), 11: (.16, -.28, .04, -5), 13: RIGHT},
        "left": {0: LEFT, 14: LEFT},
    },
    "dagger_backslash": {
        "length": 14, "combo": (2, 8),
        "hips": {0: HIPS, 2.5: (-.03, .02), 4.5: (0, -.05), 6.5: (.03, -.09), 8: (.03, -.09), 14: HIPS},
        "torso": {0: TORSO, 2.5: (-5, 34, 5), 4: (-6, 18, 2), 6: (-5, -14, -4), 8: (-3, -20, -5), 14: TORSO},
        "head": {0: HEAD, 2.5: (-2, 4), 6.5: (-2, -4), 14: HEAD},
        "fist": {0: FIST, 2.5: (-.22, 1.18, -.62), 4: (.12, 1.24, -.84), 5: (.50, 1.38, -.80), 6.5: (.84, 1.58, -.36),
                 8: (.88, 1.62, -.26), 11: (.58, 1.36, -.52), 14: FIST},
        "blade": {0: BLADE, 2.5: (-.88, -.15, .30), 4: (-.75, 0, -.65), 5: (.20, .15, -.95), 6.5: (.90, .40, .05),
                  8: (.86, .48, .20), 11: (.30, .55, -.75), 14: BLADE},
        "edge": {0: EDGE, 2.5: (0, 1, .1), 4: (-.5, .7, .5), 5: (-.85, .5, -.1), 6.5: (-.3, .75, -.6), 8: (-.3, .85, -.4),
                 11: (-.1, .9, .5), 14: EDGE},
        "off": {0: OFF, 2.5: (-.62, 1.0, -.10), 4: (-.54, 1.02, -.28), 6.5: (-.30, 1.16, -.70), 8: (-.29, 1.18, -.70),
                11: (-.27, 1.2, -.60), 14: OFF},
        "right": {0: RIGHT, 2.5: RIGHT, 4: (.16, -.26, .07, -8), 5.3: (.17, -.36, 0, -12), 9: (.17, -.36, 0, -12), 11: (.16, -.26, .04, -8), 13: RIGHT},
        "left": {0: LEFT, 14: LEFT},
    },
    "dagger_stab": {
        "length": 18, "combo": (3, 10),
        "hips": {0: HIPS, 4: (.03, .12), 5.5: (.01, 0), 7: (0, -.22), 10: (0, -.21), 18: HIPS},
        "torso": {0: TORSO, 4: (3, -28, -2), 5.5: (-6, -4, 0), 7: (-15, 28, 1), 10: (-14, 28, 1), 18: TORSO},
        "head": {0: HEAD, 4: (0, -4), 7: (-6, 2), 10: (-6, 2), 18: HEAD},
        "fist": {0: FIST, 4: (.58, 1.05, .50), 5.5: (.46, 1.16, -.42), 7: (.10, 1.34, -1.08), 8: (.09, 1.35, -1.10),
                 10: (.09, 1.34, -1.07), 14: (.22, 1.20, -.78), 18: FIST},
        "blade": {0: BLADE, 4: (-.05, .12, -1), 5.5: (-.08, .06, -1), 7: (-.03, .04, -1), 10: (-.03, .06, -1), 14: (-.15, .30, -.94), 18: BLADE},
        "edge": {0: EDGE, 4: (-.1, 1, .1), 5.5: (.4, .9, .05), 7: (1, .1, 0), 10: (1, .15, 0), 14: (.5, .85, .3), 18: EDGE},
        "off": {0: OFF, 4: (-.20, 1.36, -.66), 5.5: (-.40, 1.10, -.50), 7: (-.60, 1.00, .12), 10: (-.60, .99, .12),
                14: (-.48, 1.02, -.20), 18: OFF},
        "right": {0: RIGHT, 2: (.15, -.10, .05, -5), 3.8: (.15, -.04, 0, -8), 5.4: (.15, -.28, .12, -3), 7: (.15, -.52, 0, 0),
                  11: (.15, -.52, 0, 0), 13.5: (.15, -.32, .05, -3), 16: RIGHT},
        "left": {0: LEFT, 18: LEFT},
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
        loop = clip.get("loop", False)
        tracks, worst = gsw.solve(clip)
        parts = clip.get("parts") or ["torso", "head", "rightLeg", "leftLeg", "rightArm", "leftArm", "sword"]
        anim = {"name": name, "weapon": "dagger", "length": clip["length"], "loop": loop, "step": 2 if loop else 1,
                "parts": parts, "tracks": {p: tracks[p] if p in parts else [] for p in tracks}}
        if not loop:
            anim["comboIn"], anim["comboOut"] = clip["combo"]
        anim["baked"] = ga.bake(anim)
        (folder / f"{name}.json").write_text(json.dumps(anim, indent=1) + "\n")
        print(name, "| most an arm or leg slides (blocks), wrist bends (deg):",
              ", ".join(f"{k} {v:.2f}" for k, v in worst.items()))


if __name__ == "__main__":
    main()
