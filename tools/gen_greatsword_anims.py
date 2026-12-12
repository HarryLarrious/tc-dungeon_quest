#!/usr/bin/env python3
"""Write the greatsword's carry clips:

  greatsword_idle         the guard posed by hand in the animation editor: its
                          first keyframe is kept as it is, and the rest of the
                          loop (breathing, the sword swaying) is built from it
  greatsword_walk         the same guard carried on the move, also built from
                          the idle's first keyframe, with a bounce on each step
                          (arms only: the legs keep walking)
  greatsword_run          the blade over the right shoulder, the left arm free

Its swings are laid out by hand in the animation editor, starting from the
first frame of greatsword_idle. The run's poses and the solver are those of the
sword's swings: see SWINGS in tools/gen_sword_swings.py for the rows.

    python3 tools/gen_greatsword_anims.py [name...] [--out folder]

Run tools/gen_animations.py afterwards. It overwrites edits made to these
clips in the animation editor (but the idle's first keyframe): name the ones
to write. After posing a new guard at tick 0, run it for greatsword_idle
and greatsword_walk.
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
    "greatsword_run": {
        "length": 12, "loop": True, "parts": ARMS, **STILL,
        "fist": {0: (.40, 1.21, -.54), 3: (.40, 1.26, -.56), 6: (.40, 1.21, -.54), 9: (.40, 1.26, -.56), 12: (.40, 1.21, -.54)},
        "blade": {0: (.10, .66, .74), 3: (.10, .58, .81), 6: (.10, .66, .74), 9: (.10, .58, .81), 12: (.10, .66, .74)},
        "edge": {0: (0, -.74, .66), 12: (0, -.74, .66)},
        "off": {0: (-.50, .97, .32), 3: (-.45, .88, -.10), 6: (-.38, 1.10, -.50), 9: (-.45, .88, -.10), 12: (-.50, .97, .32)},
    },
}


IDLE_LENGTH, WALK_LENGTH = 48, 16          # the walk: one cycle of animations/walk.json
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


FROM_GUARD = {"greatsword_idle": (breathe, IDLE_LENGTH, IDLE_PARTS), "greatsword_walk": (march, WALK_LENGTH, ARMS)}


def write_from_guard(name, folder):
    make, length, parts = FROM_GUARD[name]
    posed = json.loads((gsw.gsa.ANIMS / "greatsword_idle.json").read_text())
    first = {p: ga.sample(posed["tracks"].get(p, []), 0) for p in IDLE_PARTS}
    tracks = make(first)
    for p in parts:          # exactly as posed, where the loop starts and ends
        for t in (0, length):
            tracks[p][t].update(rot=list(first[p][0]), pos=list(first[p][1]))
    anim = {"name": name, "weapon": "greatsword", "length": length, "loop": True, "step": 2,
            "parts": parts, "tracks": tracks}
    anim["baked"] = ga.bake(anim)
    (folder / f"{name}.json").write_text(json.dumps(anim, indent=1) + "\n")
    print(f"{name} | built from the idle's first keyframe")


def main():
    args, folder = sys.argv[1:], gsw.gsa.ANIMS
    if "--out" in args:
        i = args.index("--out")
        folder = pathlib.Path(args[i + 1])
        del args[i:i + 2]
    for name in args or [*FROM_GUARD, *CLIPS]:
        if name in FROM_GUARD:
            write_from_guard(name, folder)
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
