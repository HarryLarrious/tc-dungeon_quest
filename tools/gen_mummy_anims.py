#!/usr/bin/env python3
"""Write the mummy's clips into src/generated/mummy.tc.

The mummy's displays all stand at its feet and turn with it (their entity
yaw), so a clip is made once, in its own space, and works facing any way. A
clip is a list of strings: first "ticks per frame,loops (0/1)", then frames:

    "k,tx,ty,tz,ax,ay,az,angle;...;m,dist;e,name;s,len"

k      a part: 1 torso 2 head 3 right arm 4 left arm 5 right leg 6 left leg
       7 the strip of cloth
m      how far it moves forward during the frame (blocks)
e      something that happens now: step, hit, lock (stops turning), eyes_on,
       eyes_off, ... (src/enemies/mummy.tc)
s      the strip's length in blocks

Only parts that changed are listed, except in a clip's first frame. Poses are
written with front = -z, right = +x (as the models) and turned round at the
end: a display's yaw 0 looks along +z.

A pose: where the hips are, how the torso leans, the head, each arm and where
each foot stands. Limbs are straight, like a player's: legs point from the
hips to the feet, and the hips are as high as that lets them be.
"""
import copy
import math
import pathlib

import numpy as np

import gen_mummy_model as M

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "src/generated/mummy.tc"
PX = 1 / 16
LIFT = 0.2               # the displays are this far above its feet, or the floor's edges would darken it (mummy.tc)
PARTS = ["torso", "head", "arm_r", "arm_l", "leg_r", "leg_l", "strip"]


def R(axis, d):
    a = math.radians(d); c, s = math.cos(a), math.sin(a)
    return np.array({"x": [[1, 0, 0], [0, c, -s], [0, s, c]], "y": [[c, 0, s], [0, 1, 0], [-s, 0, c]], "z": [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[axis])


# Angles in degrees. Torso: pitch + leans forward, yaw + turns to its left,
# roll + leans to its right. Arms: pitch + raises it forward, out + spreads
# it, twist + swings it across the body. Feet: x, y, z in px
# from the point under the hips (z - is forward).
# drop: the hips lower than the feet would have them.
REST = dict(hip=[0, 0], lean=[14, 0, 0], head=[-4, 0, 5],
            arm_r=[29, 7, 0], arm_l=[13, 6, 0],
            foot_r=[2.6, 0, 1.5], foot_l=[-2.8, 0, -2.0], sink=0, drop=0, strip=0)


def pose(**kw):
    p = copy.deepcopy(REST)
    for k, v in kw.items():
        p[k] = list(v) if isinstance(v, (list, tuple)) else v
    return p


def solve(p):
    """{part: (position in blocks, rotation)} with front = -z."""
    out = {}
    legs = R("y", p["lean"][1] * .4)
    side = {n: legs @ np.array([M.HIP[0] * s, 0, 0]) for s, n in ((1, "r"), (-1, "l"))}
    feet = {n: np.array(p["foot_" + n], float) for n in "rl"}
    hip = np.array([p["hip"][0], 0, p["hip"][1]], float)
    stand = [f[1] + math.sqrt(max(4, M.LEG ** 2 - (f[0] - hip[0] - side[n][0]) ** 2 - (f[2] - hip[2] - side[n][2]) ** 2))
             for n, f in feet.items() if f[1] <= min(q[1] for q in feet.values()) + .3]
    hip[1] = max(stand) - p["drop"]
    T = R("y", p["lean"][1]) @ R("x", -p["lean"][0]) @ R("z", -p["lean"][2])
    out["torso"] = (hip, T)
    h = p["head"]
    H = R("y", p["lean"][1] * .35) @ R("y", h[1]) @ R("x", -(p["lean"][0] * .45 + h[0])) @ R("z", -h[2])
    out["head"] = (hip + T @ np.array(M.NECK), H)
    for s, n in ((1, "r"), (-1, "l")):
        pitch, spread, twist = p["arm_" + n]
        A = T @ R("y", twist * s) @ R("x", pitch) @ R("z", spread * s)
        out["arm_" + n] = (hip + T @ np.array([M.SHOULDER[0] * s, M.SHOULDER[1], 0]), A)
        top = hip + side[n]
        y = top - feet[n]; y /= np.linalg.norm(y)
        z = -(legs @ np.array([0, 0, -1.0])); z -= (z @ y) * y; z /= np.linalg.norm(z)
        out["leg_" + n] = (top, np.column_stack([np.cross(y, z), y, z]))
    at, A = out["arm_r"]
    out["strip"] = (at + A @ np.array([0, -M.HAND, 0]), np.eye(3))
    up = np.array([0, p["sink"], 0])
    return {k: ((v[0] + up) * PX, v[1]) for k, v in out.items()}


# ------------------------------------------------------------- key poses ---
def ease(t, kind):
    if kind == "in": return t * t * t
    if kind == "out": return 1 - (1 - t) ** 3
    if kind == "lin": return t
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    out = {}
    for k in a:
        out[k] = [x + (y - x) * t for x, y in zip(a[k], b[k])] if isinstance(a[k], list) else a[k] + (b[k] - a[k]) * t
    return out


def keys(step, *ks):
    """ks: (tick, pose, ease into it). Frames at 0, step, 2 step, ..."""
    out = []
    for t in range(0, ks[-1][0] + 1, step):
        for (t0, a, _), (t1, b, e) in zip(ks, ks[1:]):
            if t0 <= t <= t1:
                out.append(mix(a, b, ease((t - t0) / (t1 - t0), e)))
                break
    return out


def gait(ticks, step, stride, crouch, lift, stance, poser):
    """A walk in place: each foot is on the ground for `stance` of the cycle,
    going back as fast as the body moves forward. Returns frames and the
    distance per frame."""
    frames = []
    reach = stride * stance                                         # px a foot covers on the ground
    for i in range(ticks // step):
        ph = i * step / ticks
        p = pose()
        for n, off in (("r", 0), ("l", .5)):
            q = (ph + off) % 1
            x = 2.4 if n == "r" else -2.4
            if q < stance:
                z, y = -reach / 2 + reach * q / stance, 0
            else:
                u = (q - stance) / (1 - stance)
                z, y = reach / 2 - reach * ease(u, ""), math.sin(math.pi * u) * lift[n]
            p["foot_" + n] = [x, y, z]
        p["hip"] = [0, 0]; p["drop"] = crouch
        poser(p, ph)
        frames.append(p)
    return frames, stride * PX * step / ticks


C = lambda ph, off=0: math.cos(2 * math.pi * (ph - off))


def walker(p, ph):                                                  # a limp: it falls onto its left leg and drags the right
    p["hip"][0] = -.9 * C(ph, .78)
    p["lean"] = [15 + 3 * C(ph, .55), 7 * C(ph, .0), 7 * C(ph, .28)]
    p["head"] = [-5 + 3 * C(ph, .7), -5 * C(ph, .1), 7 - 6 * C(ph, .4)]
    p["arm_r"] = [58 + 7 * C(ph, .6), 8, 6]
    p["arm_l"] = [12 - 15 * C(ph, .55), 7 + 3 * C(ph, .3), 0]


def runner(p, ph):                                                  # arms out, throwing itself forward
    p["hip"][0] = -.8 * C(ph, .8)
    p["lean"] = [29 + 3 * C(2 * ph, .2), 11 * C(ph, .0), 6 * C(ph, .28)]
    p["head"] = [-24, -8 * C(ph, .05), 5 - 7 * C(ph, .35)]
    p["arm_r"] = [92 + 13 * C(ph, .5), 8, 8]
    p["arm_l"] = [84 + 13 * C(ph, .0), 8, 8]


CLIPS = {}                                                          # name: (step, loops, frames, {frame: [events]}, {frame: move})


def clip(name, step, loop, frames, events=None, moves=None):
    """events: {tick: name or names}; moves: {(from tick, to tick): blocks}."""
    ev, mv = {}, {}
    for t, e in (events or {}).items():
        ev.setdefault(min(t // step, len(frames) - 1), []).extend([e] if isinstance(e, str) else e)
    for (a, b), d in (moves or {}).items():
        n = (b - a) // step
        for i in range(a // step, a // step + n): mv[i] = mv.get(i, 0) + d / n
    CLIPS[name] = (step, loop, frames, ev, mv)


def build():
    I = pose()
    breathe = pose(hip=[.4, .2], lean=[17, -3, 2], head=[0, 5, -4], arm_r=[36.5, 8, 0], arm_l=[11, 7, 0])
    sway = pose(hip=[-.5, 0], lean=[13, 4, -2], head=[-7, -9, 9], arm_r=[26, 6, 0], arm_l=[16, 7, 0])
    clip("idle", 4, 1, keys(4, (0, I, ""), (20, breathe, ""), (40, sway, ""), (60, I, ""))[:-1])

    f, m = gait(28, 2, 24, 0, {"r": .7, "l": 2.6}, .62, walker)
    clip("walk", 2, 1, f, {2: "drag", 14: "step"}, {(0, 28): m * 14})
    f, m = gait(16, 2, 38, 0, {"r": 2.6, "l": 3.6}, .44, runner)
    clip("run", 2, 1, f, {0: "step", 8: "step"}, {(0, 16): m * 8})

    # hauls itself up out of the sand
    under = pose(sink=-34, hip=[0, 0], lean=[38, 0, 0], head=[30, 0, 0], arm_r=[176, 4, 0], arm_l=[173, 4, 0], foot_r=[2.6, 0, 0], foot_l=[-2.8, 0, 0])
    hands = pose(sink=-25, hip=[0, 0], lean=[30, 5, 0], head=[26, 0, 0], arm_r=[176, 14, 0], arm_l=[170, 14, 0], foot_r=[2.6, 0, 0], foot_l=[-2.8, 0, 0])
    half = pose(sink=-14, hip=[0, 0], lean=[46, -9, 4], head=[-10, 0, 8], arm_r=[89, 28, 0], arm_l=[87, 30, 0], foot_r=[2.6, 0, 1], foot_l=[-2.8, 0, -1])
    knee = pose(sink=-3, hip=[0, 1], lean=[44, 8, -5], head=[-6, 0, -8], arm_r=[51, 14, 0], arm_l=[68, 18, 0], foot_r=[2.8, 0, 4], foot_l=[-2.8, 0, -4.5])
    roar = pose(hip=[0, .4], lean=[-9, 0, 0], head=[-26, 0, 0], arm_r=[42, 34, 0], arm_l=[42, 34, 0])
    clip("rise", 2, 0, keys(2, (0, under, ""), (10, hands, "out"), (18, hands, ""), (30, half, ""), (40, knee, ""), (50, roar, "out"), (58, roar, ""), (66, I, "")),
         {0: "burst", 10: "burst", 24: "burst", 36: "step", 46: "roar", 48: "eyes_on", 60: "eyes_off"})

    # it has seen someone: head up, then a rasp
    seen = pose(hip=[0, .5], lean=[-4, 0, 0], head=[-14, 0, -12], arm_r=[75, 20, 0], arm_l=[67, 20, 0])
    cry = pose(hip=[0, -.6], lean=[26, 0, 0], head=[-32, 0, 0], arm_r=[51, 30, 0], arm_l=[47, 30, 0])
    clip("alert", 2, 0, keys(2, (0, I, ""), (8, seen, "out"), (12, seen, ""), (18, cry, "out"), (24, cry, ""), (30, I, "")), {14: "roar"})

    # two quick rakes, right then left, stepping in
    a0 = pose(hip=[.6, 1.2], lean=[6, -34, 4], head=[-8, 24, 0], arm_r=[152, 44, -30], arm_l=[62, 10, 10], foot_r=[3, 0, 4], foot_l=[-2.8, 0, -2.5])
    a1 = pose(hip=[-.4, -2], lean=[30, 34, -3], head=[-14, -24, 0], arm_r=[83, 2, 14], arm_l=[53, 40, -22], foot_r=[3, 0, 5], foot_l=[-2.8, 0, -6.5])
    a2 = pose(hip=[-.4, -1.4], lean=[14, 42, -4], head=[-10, -30, 0], arm_r=[66, 8, 12], arm_l=[145, 44, -30], foot_r=[3, 0, 4.5], foot_l=[-2.8, 0, -6])
    a3 = pose(hip=[.5, -2.6], lean=[32, -34, 3], head=[-14, 22, 0], arm_r=[39, 34, -16], arm_l=[83, 2, 14], foot_r=[3, 0, -6.5], foot_l=[-2.8, 0, 4.5])
    clip("claw", 2, 0, keys(2, (0, I, ""), (12, a0, "out"), (16, a0, "lin"), (20, a1, "in"), (28, a2, ""), (30, a2, "lin"), (34, a3, "in"), (38, a3, "lin"), (52, I, "")),
         {4: "eyes_on", 16: "lock", 18: "swoosh", 20: "hit", 22: "unlock", 30: "lock", 32: "swoosh", 34: "hit", 36: "eyes_off"}, {(16, 20): .55, (30, 34): .5})

    # both fists over its head, held, and down into the ground
    s0 = pose(hip=[0, 1.4], lean=[-20, 0, 0], head=[-8, 0, 0], arm_r=[203, 10, 6], arm_l=[203, 10, 6], foot_r=[3, 0, 3.5], foot_l=[-3, 0, -2])
    s1 = pose(hip=[0, 1.9], lean=[-25, 0, 0], head=[-4, 0, 0], arm_r=[217, 10, 6], arm_l=[217, 10, 6], foot_r=[3, 0, 3.5], foot_l=[-3, 0, -2])
    s2 = pose(hip=[0, -3], lean=[76, 0, 0], head=[-58, 0, 0], arm_r=[92, 4, 6], arm_l=[92, 4, 6], foot_r=[3.2, 0, 5.5], foot_l=[-3.2, 0, -9.5])
    s3 = pose(hip=[0, -2.8], lean=[72, 4, 0], head=[-46, 0, 6], arm_r=[90, 5, 6], arm_l=[91, 5, 6], foot_r=[3.2, 0, 5.5], foot_l=[-3.2, 0, -9.5])
    clip("slam", 2, 0, keys(2, (0, I, ""), (16, s0, "out"), (24, s1, ""), (30, s2, "in"), (46, s3, ""), (62, I, "")),
         {2: "roar", 6: "eyes_on", 24: "lock", 26: "swoosh", 32: ["hit", "quake", "eyes_off"]}, {(24, 30): .9})

    # throws a wrap of its own cloth and reels in whoever it catches
    l0 = pose(hip=[.7, 1.6], lean=[2, -44, 4], head=[-6, 38, 0], arm_r=[112, 70, -44], arm_l=[87, 6, 6], foot_r=[3, 0, 4.5], foot_l=[-2.8, 0, -3])
    out = dict(hip=[-.3, -2], lean=[24, 20, -2], head=[-12, -14, 0], arm_l=[41, 34, -10], foot_r=[3, 0, 4.5], foot_l=[-2.8, 0, -6])
    l1 = pose(arm_r=[106, -10, 18], strip=0, **out)
    l2 = pose(arm_r=[106, -10, 18], strip=6, **out)
    l3 = pose(hip=[.4, 1.4], lean=[-6, -30, 4], head=[-4, 26, 0], arm_r=[118, 30, -20], arm_l=[78, 6, 14], foot_r=[3, 0, 4.5], foot_l=[-2.8, 0, -6], strip=.3)
    l4 = dict(l3, strip=0)
    clip("lash", 2, 0, keys(2, (0, I, ""), (14, l0, "out"), (20, l0, ""), (24, l1, "in"), (28, l2, "out"), (32, l2, ""), (40, l3, "out"), (42, l4, ""), (54, I, "")),
         {2: "eyes_on", 20: "lock", 22: "whip", 28: "lash", 32: "reel", 34: "eyes_off"})

    # hops back out of a swing's way
    b1 = pose(hip=[0, 2], lean=[24, 8, 0], head=[-20, 0, 0], arm_r=[90, 26, 0], arm_l=[86, 26, 0], foot_r=[3, 1.5, 4], foot_l=[-3, 0, -5])
    b2 = pose(hip=[0, 1], lean=[28, -5, 0], head=[-24, 0, 0], arm_r=[73, 20, 0], arm_l=[71, 20, 0], foot_r=[3, 0, 5], foot_l=[-3, 1, -2])
    clip("back", 2, 0, keys(2, (0, I, ""), (4, b1, "out"), (10, b2, ""), (16, I, "")), {2: "drag", 10: "step"}, {(0, 10): -1.7})

    # a hit that counts: knocked open, then folded over it
    h1 = pose(hip=[.5, 2.4], lean=[-22, 24, -8], head=[-22, 18, 16], arm_r=[48, 56, 0], arm_l=[-9, 34, 0], foot_r=[3, 0, 5], foot_l=[-2.8, 0, -1.5])
    h2 = pose(hip=[-.6, 1.4], lean=[40, -14, 6], head=[26, 0, -10], arm_r=[42, 8, 0], arm_l=[81, 4, 30], foot_r=[3.2, 0, 5], foot_l=[-3, 0, -2.5])
    clip("stagger", 2, 0, keys(2, (0, I, ""), (4, h1, "out"), (14, h2, ""), (24, h2, ""), (36, I, "")), {0: "eyes_off", 2: "puff", 4: "drag"}, {(0, 6): -.7})

    # its knees go, then the rest, and it sinks into its own dust
    d1 = pose(hip=[0, 1.6], lean=[-16, 10, 6], head=[-34, 0, 10], arm_r=[44, 46, 0], arm_l=[40, 46, 0], foot_r=[3, 0, 3], foot_l=[-3, 0, -1])
    d2 = pose(hip=[0, -2], lean=[38, 6, 3], head=[20, 0, 14], arm_r=[34, 12, 0], arm_l=[30, 12, 0], foot_r=[3, 0, 5], foot_l=[-3, 0, 2])
    d3 = pose(hip=[0, -3], lean=[89, 4, 4], head=[34, 24, 0], arm_r=[150, 36, 0], arm_l=[172, 22, 0], foot_r=[3.6, .6, 8.8], foot_l=[-3.4, .6, 8.8])
    d4 = dict(d3, sink=-9)
    clip("death", 2, 0, keys(2, (0, I, ""), (8, d1, "out"), (18, d2, "in"), (24, d2, ""), (32, d3, "in"), (40, d3, ""), (58, d4, "in")),
         {0: ["eyes_off", "dying"], 16: "puff", 32: "thud", 40: "dust", 48: "dust"})


# ---------------------------------------------------------------- output ---
TURN = R("y", 180)


def axis_angle(R_):
    a = math.acos(max(-1, min(1, (np.trace(R_) - 1) / 2)))
    if a < 1e-6: return np.array([0, 1, 0.0]), 0
    if math.pi - a < 1e-3:
        w = (R_ + np.eye(3)) / 2; i = int(np.argmax(np.diag(w)))
        return w[i] / np.linalg.norm(w[i]), 180
    v = np.array([R_[2, 1] - R_[1, 2], R_[0, 2] - R_[2, 0], R_[1, 0] - R_[0, 1]])
    return v / np.linalg.norm(v), math.degrees(a)


def num(v, n):
    s = f"{v:.{n}f}".rstrip("0").rstrip(".") if n else f"{v:.0f}"
    return "0" if s in ("-0", "") else s


def lines(name):
    step, loop, frames, ev, mv = CLIPS[name]
    out, last = [f"{step},{loop}"], {}
    for i, p in enumerate(frames):
        bits = []
        for k, part in enumerate(PARTS, 1):
            if part == "strip" and name != "lash": continue
            pos, Q = solve(p)[part]
            ax, an = axis_angle(TURN @ Q @ TURN)
            pos = TURN @ pos - [0, LIFT, 0]
            s = ",".join([str(k)] + [num(v, 3) for v in pos] + [num(v, 3) for v in ax] + [num(an, 1)])
            if last.get(k) != s: bits.append(s); last[k] = s
        if name == "lash" and last.get("s") != num(p["strip"], 2):
            last["s"] = num(p["strip"], 2); bits.append("s," + last["s"])
        if mv.get(i): bits.append("m," + num(mv[i], 3))
        bits += ["e," + e for e in ev.get(i, [])]
        out.append(";".join(bits))
    return out


def main():
    build()
    src = ["// Generated by tools/gen_mummy_anims.py; don't edit.\n"]
    for name in CLIPS:
        ls = lines(name)
        src.append(f"/** {name}: {(len(ls) - 1) * CLIPS[name][0]} ticks. */\nfunction mummy_{name}(): list[str] {{\n    return [\n" + "".join(f'        "{l}",\n' for l in ls) + "    ];\n}\n")
        print(f"{name:8} {len(ls) - 1:3} frames, {sum(map(len, ls)):6} bytes")
    src.append("/** Clip `name` of the mummy. */\nfunction mummyClip(name: str): list[str] {")
    for name in CLIPS:
        src.append(f'    if (name == "{name}") {{\n        return mummy_{name}();\n    }}')
    src.append("    return [];\n}\n")
    OUT.write_text("\n".join(src))


if __name__ == "__main__":
    main()
