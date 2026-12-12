#!/usr/bin/env python3
"""Write the sand wraith's clips into src/generated/wraith.tc
(tools/mob_clips.py has the format and what all enemies' clips share).

A pose: at is where its torso starts (x, height, z in px), lean, head and arms
are as the mummy's. spin turns the whirl under it (degrees; its three boxes
turn at their own pace and end a clip where they began it), tail bends the
whirl's tip away (x, z in px). sink moves all of it down, mound is how far the
heap of sand sticks out of the ground (0 to 1), shake rattles it.
"""
import copy
import math

import numpy as np

import gen_wraith_model as M
from mob_clips import C, CLIPS, PX, R, clip, keys, write

PARTS = ["torso", "head", "arm_r", "arm_l", "whirl_1", "whirl_2", "whirl_3", "mound"]
REST = dict(at=[0, 14, 0], lean=[8, 0, 0], head=[-4, 0, 0], arm_r=[16, 16, 0], arm_l=[16, 16, 0],
            spin=0, tail=[0, 2], sink=0, mound=0, shake=0)


def pose(**kw):
    p = copy.deepcopy(REST)
    for k, v in kw.items():
        p[k] = list(v) if isinstance(v, (list, tuple)) else v
    return p


def solve(p):
    """{part: (position in blocks, rotation)} with front = -z."""
    out = {}
    base = np.array(p["at"], float)
    T = R("y", p["lean"][1]) @ R("x", -p["lean"][0]) @ R("z", -p["lean"][2])
    out["torso"] = (base, T)
    h = p["head"]
    out["head"] = (base + T @ np.array(M.NECK), R("y", p["lean"][1] * .35 if abs(p["lean"][1]) < 90 else p["lean"][1]) @ R("y", h[1]) @ R("x", -(p["lean"][0] * .45 + h[0])) @ R("z", -h[2]))
    for s, n in ((1, "r"), (-1, "l")):
        pitch, spread, twist = p["arm_" + n]
        out["arm_" + n] = (base + T @ np.array([M.SHOULDER[0] * s, M.SHOULDER[1], 0]), T @ R("y", twist * s) @ R("x", pitch) @ R("z", spread * s))
    at = base + [0, .5, 0]
    for i, pace in ((1, 1), (2, -1), (3, 2)):
        # each box hangs from the one above, a little further out along the tail
        d = np.array([p["tail"][0] * i * .35, -M.WHIRL, p["tail"][1] * i * .35])
        d *= M.WHIRL / np.linalg.norm(d)
        lean = R("x", math.degrees(math.atan2(-d[2], -d[1]))) @ R("z", math.degrees(math.atan2(d[0], -d[1])))
        out[f"whirl_{i}"] = (at, lean @ R("y", p["spin"] * pace))
        at = at + d
    for k in out: out[k] = (out[k][0] + [0, p["sink"], 0], out[k][1])
    j = p["shake"]
    out["mound"] = (np.array([0, -5 + 4.4 * p["mound"], 0]), R("x", j) @ R("z", j * .6))
    return {k: (v[0] * PX, v[1]) for k, v in out.items()}


def cycle(ticks, step, spin, poser):
    frames = []
    for i in range(ticks // step):
        ph = i * step / ticks
        p = pose(spin=spin * ph)
        poser(p, ph)
        frames.append(p)
    return frames


def hover(p, ph):
    p["at"][1] += .9 * C(ph); p["at"][0] = .5 * C(ph, .25)
    p["lean"] = [8 + 2 * C(ph, .1), 0, 2 * C(ph, .3)]; p["head"] = [-4 - 2 * C(ph, .2), 4 * C(ph, .4), 2 * C(ph, .1)]
    p["arm_r"] = [16 + 5 * C(ph, .2), 17 + 3 * C(ph, .1), 0]; p["arm_l"] = [16 + 5 * C(ph, .45), 17 + 3 * C(ph, .35), 0]
    p["tail"] = [1.2 * C(ph, .5), 2 + C(ph, .3)]


def glide(p, ph):
    hover(p, ph)
    p["lean"] = [18 + 2 * C(ph), 0, 4 * C(ph, .25)]; p["tail"] = [1.5 * C(ph, .5), 5]
    p["arm_r"][0] = -4 + 5 * C(ph, .2); p["arm_l"][0] = -4 + 5 * C(ph, .5)


def rush(p, ph):                                                    # flat out, arms streaming behind
    hover(p, ph)
    p["lean"] = [38 + 2 * C(ph), 0, 4 * C(ph, .25)]; p["head"] = [-26, 0, 0]; p["tail"] = [1.5 * C(ph, .5), 10]
    p["arm_r"] = [-38 + 6 * C(ph, .2), 12, 0]; p["arm_l"] = [-38 + 6 * C(ph, .5), 12, 0]


def build():
    I = pose(); hover(I, 0)
    E = lambda s: dict(copy.deepcopy(I), spin=s)                    # at rest after turning s degrees
    clip("idle", 4, 1, cycle(40, 4, 360, hover))
    clip("walk", 2, 1, cycle(32, 2, 720, glide), {0: "wind"})
    clip("run", 2, 1, cycle(20, 2, 720, rush), {0: "wind"})

    gone = dict(sink=-44, at=[0, 14, 0], arm_r=[172, 6, 0], arm_l=[172, 6, 0])
    up = dict(at=[0, 19, 0], lean=[-10, 0, 0], head=[-22, 0, 0], arm_r=[158, 26, 0], arm_l=[158, 26, 0])
    wide = dict(at=[0, 15, 0], lean=[-6, 0, 0], head=[-14, 0, 0], arm_r=[70, 62, 0], arm_l=[70, 62, 0])
    clip("rise", 2, 0, keys(2, (0, pose(**gone), ""), (12, pose(**gone, mound=1), "out"), (16, pose(**gone, mound=1, shake=6), ""), (20, pose(**gone, mound=1, shake=-6), ""),
                                 (28, pose(**up, spin=360), "out"), (38, pose(**wide, spin=630), ""), (50, E(720), "")),
         {0: "rumble", 10: "rumble", 20: "burst", 22: "burst", 34: "howl"})
    clip("alert", 2, 0, keys(2, (0, I, ""), (8, pose(**wide, spin=180), "out"), (16, pose(**wide, spin=400), ""), (26, E(720), "")), {6: "howl"})

    # winds itself up, then whips round twice with its arms out
    def turn(yaw, spin): return pose(at=[0, 13, 0], lean=[4, yaw, 0], head=[-4, 0, 0], arm_r=[84, 74, 0], arm_l=[84, 74, 0], spin=spin)
    clip("spin", 2, 0, keys(2, (0, I, ""), (12, pose(at=[0, 11.5, .6], lean=[16, -70, 0], head=[-6, 44, 0], arm_r=[40, 24, 60], arm_l=[40, 24, 60], spin=180), "out"),
                                 (16, pose(at=[0, 11.5, .6], lean=[16, -76, 0], head=[-6, 50, 0], arm_r=[40, 24, 60], arm_l=[40, 24, 60], spin=230), "lin"),
                                 (18, turn(-10, 360), "in"), (28, turn(720, 1440), "lin"), (32, turn(740, 1520), "out"), (44, dict(E(1800), lean=[I["lean"][0], 720, I["lean"][2]]), "")),
         {2: "eyes_on", 16: "lock", 18: "whirl", 20: "hit", 26: "hit", 30: "eyes_off"}, {(16, 28): .9})

    # gathers sand over its head and hurls it
    hold = dict(at=[0, 15.5, 1], lean=[-16, 0, 0], head=[6, 0, 0], arm_r=[176, -6, 0], arm_l=[176, -6, 0])
    clip("blast", 2, 0, keys(2, (0, I, ""), (12, pose(**hold, spin=270), "out"), (20, pose(**{**hold, "lean": [-22, 0, 0]}, spin=540), ""),
                                  (24, pose(at=[0, 13, -2], lean=[34, 0, 0], head=[-24, 0, 0], arm_r=[70, 2, 0], arm_l=[70, 2, 0], tail=[0, 6], spin=620), "in"),
                                  (30, pose(at=[0, 13, -1.6], lean=[30, 0, 0], head=[-20, 0, 0], arm_r=[60, 6, 0], arm_l=[60, 6, 0], tail=[0, 5], spin=780), ""), (42, E(1080), "")),
         {2: "eyes_on", 4: "gather", 12: "gather", 24: "throw", 26: "eyes_off"})

    # arms up, spins itself into the ground
    clip("dive", 2, 0, keys(2, (0, I, ""), (8, pose(**up, spin=300), "out"), (18, pose(**gone, mound=1, spin=1080), "in")), {2: "eyes_on", 8: "burst", 12: "burst", 14: "gone"})
    clip("under", 4, 1, [pose(**gone, mound=m, shake=s) for m, s in ((1, 5), (.8, -4), (1, -6), (.85, 4))], {0: "trail", 8: "trail"})
    # the ground shakes where it will come up, then it does
    shakes = [(t, pose(**gone, mound=1.1, shake=(9 if t // 2 % 2 else -9)), "lin") for t in range(0, 17, 2)]
    clip("erupt", 2, 0, keys(2, *shakes, (20, pose(**{**up, "at": [0, 23, 0]}, spin=540), "out"), (28, pose(**up, spin=900), ""), (48, pose(at=[0, 12, 0], lean=[26, 0, 0], head=[14, 0, 0], arm_r=[22, 8, 0], arm_l=[22, 8, 0], spin=1200), ""),
                                  (58, E(1440), "")),
         {0: ["lock", "rumble"], 8: "rumble", 16: "back", 18: ["burst", "hit", "quake"], 24: "eyes_off"})

    clip("stagger", 2, 0, keys(2, (0, I, ""), (4, pose(at=[0, 13, 3], lean=[-30, 20, -10], head=[-24, 10, 14], arm_r=[60, 60, 0], arm_l=[30, 60, 0], tail=[0, -6], spin=90), "out"),
                                    (16, pose(at=[0, 10, 1], lean=[42, -10, 8], head=[26, 0, -8], arm_r=[42, 8, 0], arm_l=[46, 8, 0], spin=200), ""), (26, pose(at=[0, 10.5, 1], lean=[38, -6, 4], head=[22, 0, -4], arm_r=[38, 8, 0], arm_l=[42, 8, 0], spin=270), ""),
                                    (36, E(360), "")), {0: "eyes_off", 2: "puff", 10: "puff"}, {(0, 6): -.9})
    # it comes apart: the whirl gives way and it pours into the ground
    clip("death", 2, 0, keys(2, (0, I, ""), (8, pose(at=[0, 16, 1], lean=[-24, 0, 0], head=[-34, 0, 0], arm_r=[120, 50, 0], arm_l=[120, 50, 0], spin=200), "out"),
                                  (14, pose(at=[0, 15, 1], lean=[-20, 14, 0], head=[-30, 0, 10], arm_r=[110, 56, 0], arm_l=[130, 46, 0], spin=420), ""),
                                  (26, pose(at=[0, 3, -1], lean=[40, 20, 12], head=[30, 0, 16], arm_r=[60, 50, 0], arm_l=[40, 60, 0], spin=900, mound=.8), "in"),
                                  (40, pose(at=[0, 3, -1], lean=[60, 20, 12], head=[30, 0, 16], arm_r=[60, 50, 0], arm_l=[40, 60, 0], spin=900, sink=-20, mound=1), "in"),
                                  (52, pose(at=[0, 3, -1], lean=[60, 20, 12], head=[30, 0, 16], arm_r=[60, 50, 0], arm_l=[40, 60, 0], spin=900, sink=-24, mound=0), "")),
         {0: ["eyes_off", "dying"], 12: "puff", 24: "thud", 32: "dust", 40: "dust"})


if __name__ == "__main__":
    build()
    write("wraith", PARTS, solve)
