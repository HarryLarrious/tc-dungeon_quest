#!/usr/bin/env python3
"""Write the greatsword's carry clips:

  greatsword_idle         the guard posed by hand in the animation editor: its
                          first keyframe is kept as it is, and the rest of the
                          loop (breathing, the sword swaying) is built from it
  greatsword_walk, _run   the blade over the right shoulder, the left arm
                          free (arms only: the legs keep walking)

Its swings are laid out by hand in the animation editor, starting from the
first frame of greatsword_idle. The walk's and run's poses and the solver are those of the
sword's swings: see SWINGS in tools/gen_sword_swings.py for the rows.

    python3 tools/gen_greatsword_anims.py [name...] [--out folder]

Run tools/gen_animations.py afterwards. It overwrites edits made to these
clips in the animation editor (but the idle's first keyframe): name the ones
to write. After posing a new guard at tick 0, run it for greatsword_idle.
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
STILL = {"hips": {0: (0, 0), 1: (0, 0)}, "torso": {0: (0, 0, 0), 1: (0, 0, 0)}, "head": {0: (0, 0), 1: (0, 0)},
         "right": {0: (.125, 0, 0, 0), 1: (.125, 0, 0, 0)}, "left": {0: (-.125, 0, 0, 0), 1: (-.125, 0, 0, 0)}}

CLIPS = {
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


IDLE_LENGTH = 48
IDLE_PARTS = ["torso", "rightLeg", "leftLeg"] + ARMS


def breathe(first):
    """Tracks of the idle from its first pose, {part: (rot, pos)} as keyed.

    The chest sinks and leans a little and comes back, over feet that stay
    where they are. The arms and the weapon sway as one piece about the
    chest, so the hands keep their places on the grip."""
    rest = {k: np.array(v, float) for k, v in ga.REST.items()}
    turn = {p: gsw.euler(first[p][0]) for p in IDLE_PARTS}
    at = {p: rest.get(p, np.zeros(3)) + first[p][1] for p in IDLE_PARTS}     # in the torso's frame
    sole = np.array([0, -gsw.LEG, 0])
    feet = {leg: at["torso"] + turn["torso"].apply(at[leg] + turn[leg].apply(sole)) for leg in ("rightLeg", "leftLeg")}
    chest = np.array([0, .25, 0])
    tracks = {p: [] for p in ga.PART_IDS + ["sword"]}
    last = {p: np.array(first[p][0], float) for p in IDLE_PARTS}

    def key(part, t, rot, pos):
        last[part] = gsw.near(rot.as_euler("XYZ", degrees=True), last[part])
        tracks[part].append({"t": t, "rot": [round(float(v), 3) for v in last[part]],
                             "pos": [round(float(v), 4) for v in pos - rest.get(part, 0)], "ease": "Linear", "dir": "InOut"})

    for t in range(IDLE_LENGTH + 1):
        a = 2 * math.pi * t / IDLE_LENGTH
        out, side = (1 - math.cos(a)) / 2, math.sin(a)         # breathed out; both 0 at tick 0
        body = turn["torso"] * gsw.euler([-1.6 * out, 0, 0])
        hips = at["torso"] + [0, -.014 * out, .004 * out]
        key("torso", t, body, hips)
        for leg, foot in feet.items():
            old = turn["torso"] * turn[leg]
            d = foot - (hips + body.apply(at[leg]))
            was = old.apply(gsw.DOWN)
            swing = np.cross(was, gsw.unit(d))
            leg_turn = Rot.from_rotvec(swing) * old             # tiny angles: sin = angle
            key(leg, t, body.inv() * leg_turn, body.inv().apply(foot - leg_turn.apply(sole) - hips))
        sway = gsw.euler([4.2 * out, 1.2 * side, 1.8 * side])
        for arm in ("rightArm", "leftArm"):
            key(arm, t, sway * turn[arm], chest + sway.apply(at[arm] - chest) + [0, -.03 * out, 0])
        key("sword", t, turn["sword"], np.zeros(3))
    return tracks


def write_idle(folder):
    path = folder / "greatsword_idle.json"
    posed = json.loads((path if path.exists() else gsw.gsa.ANIMS / path.name).read_text())
    first = {p: ga.sample(posed["tracks"].get(p, []), 0) for p in IDLE_PARTS}
    tracks = breathe(first)
    anim = {"name": "greatsword_idle", "weapon": "greatsword", "length": IDLE_LENGTH, "loop": True, "step": 2,
            "parts": IDLE_PARTS, "tracks": tracks}
    for p in IDLE_PARTS:          # exactly as posed, where the loop starts and ends
        for t in (0, IDLE_LENGTH):
            tracks[p][t].update(rot=list(first[p][0]), pos=list(first[p][1]))
    anim["baked"] = ga.bake(anim)
    path.write_text(json.dumps(anim, indent=1) + "\n")
    print("greatsword_idle | built from its first keyframe")


def main():
    args, folder = sys.argv[1:], gsw.gsa.ANIMS
    if "--out" in args:
        i = args.index("--out")
        folder = pathlib.Path(args[i + 1])
        del args[i:i + 2]
    for name in args or ["greatsword_idle", *CLIPS]:
        if name == "greatsword_idle":
            write_idle(folder)
            continue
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
