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

Its swings are laid out by hand in the animation editor, starting from the
first frame of greatsword_idle.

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


def write_from_guard(name, folder):
    make, length, parts, guard = FROM_GUARD[name]
    posed = json.loads((gsw.gsa.ANIMS / f"{guard}.json").read_text())
    first = {p: ga.sample(posed["tracks"].get(p, []), 0) for p in IDLE_PARTS}
    tracks = make(first)
    for p in parts if make is breathe else ARMS:      # exactly as posed, where the loop starts and ends
        for t in (0, length):
            tracks[p][t].update(rot=list(first[p][0]), pos=list(first[p][1]))
    anim = {"name": name, "weapon": "greatsword", "length": length, "loop": True, "step": 2,
            "parts": parts, "tracks": tracks}
    anim["baked"] = ga.bake(anim)
    (folder / f"{name}.json").write_text(json.dumps(anim, indent=1) + "\n")
    print(f"{name} | built from the first keyframe of {guard}")


def main():
    args, folder = sys.argv[1:], gsw.gsa.ANIMS
    if "--out" in args:
        i = args.index("--out")
        folder = pathlib.Path(args[i + 1])
        del args[i:i + 2]
    for name in args or FROM_GUARD:
        write_from_guard(name, folder)


if __name__ == "__main__":
    main()
