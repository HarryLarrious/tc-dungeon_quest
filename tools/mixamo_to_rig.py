#!/usr/bin/env python3
"""Turn Mixamo motion capture into rig clips (animations/*.json).

Mixamo's clips are licensed for use in games but not for redistribution, so
the FBX files stay out of the repo: download them yourself (mixamo.com,
FBX, 30 fps), then dump their bones with headless Blender and convert:

  blender -b --python tools/mixamo_dump.py -- <fbx dir> <json dir>
  python3 tools/mixamo_to_rig.py <json dir> [--preview out.png]
  python3 tools/gen_animations.py

The rig has no elbows, knees or hands, so a clip copies what reads from a
distance: where each fist is (as a direction from its shoulder), which way
the blade points (the right hand's turn, calibrated on the idle guard), the
torso's lean and twist, and (for standing swings) which way the legs reach.
tools/gen_sword_anims.py solves the arms and wrist from that, keeping the
left fist on the grip.
"""
import json
import math
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import gen_animations as ga
import gen_sword_anims as sa

ANIMS = sa.ANIMS
LEG = 0.75          # rig leg length, blocks

# rig clip <- (Mixamo clip, speed, loop, step, swing). A carry clip drives
# the arms (and sword); a swing also the torso, head and legs
# (gen_animations.py makes the copy without legs for swinging on the move).
# A swing always faces forward: the capture's turns (a slash
# twists the body round) are left out, so the rig stays facing the way the
# player faces, and spins are left out altogether.
CLIPS = {
    "sword_idle": ("great sword idle", 1.0, True, 2, False),
    "sword_walk": ("great sword walk", 1.0, True, 2, False),
    "sword_run": ("great sword run (2)", 1.0, True, 2, False),
    "sword_slash": ("great sword slash", 1.3, False, 1, True),
    "sword_chop": ("great sword slash (3)", 1.3, False, 1, True),
    "sword_lunge": ("great sword slash (4)", 1.3, False, 1, True),
}
GUARD_CLIP = "great sword idle"


def to_rig(v):
    """Blender (Mixamo faces -Y, Z up, its right is -X) to the rig frame
    (+x right, +y up, -z forward)."""
    v = np.asarray(v, float)
    return np.array([-v[0], v[2], v[1]])


def unit(v):
    return v / np.linalg.norm(v)


class Mocap:
    def __init__(self, path):
        d = json.loads(pathlib.Path(path).read_text())
        self.fps = d["fps"]
        self.frames = d["frames"]
        self.n = len(self.frames)

    def p(self, f, bone, key="head"):
        """Bone point (rig frame) at fractional frame f."""
        f = min(max(f, 0), self.n - 1)
        i = min(int(f), self.n - 2)
        a = to_rig(self.frames[i][bone][key])
        b = to_rig(self.frames[i + 1][bone][key])
        return a + (b - a) * (f - i)

    def axes(self, f, bone):
        """Bone rotation matrix (rig frame) at frame f (nearest)."""
        fr = self.frames[int(round(min(max(f, 0), self.n - 1)))][bone]
        return np.column_stack([unit(to_rig(fr[k])) for k in ("x", "y", "z")])

    def torso(self, f):
        up = unit(self.p(f, "Neck") - self.p(f, "Hips"))
        right = self.p(f, "RightArm") - self.p(f, "LeftArm")
        right = unit(right - up * (right @ up))
        return np.column_stack([right, up, np.cross(right, up)])


def euler_xyz(m):
    """three.js Euler XYZ (degrees) of a rotation matrix."""
    y = math.asin(max(-1.0, min(1.0, m[0, 2])))
    if abs(m[0, 2]) < 0.9999999:
        x, z = math.atan2(-m[1, 2], m[2, 2]), math.atan2(-m[0, 1], m[0, 0])
    else:
        x, z = math.atan2(m[2, 1], m[1, 1]), 0.0
    return [math.degrees(x), math.degrees(y), math.degrees(z)]


def point_euler(d):
    """Euler (x, 0, z) that turns a limb hanging along -y to direction d."""
    dx, dy, dz = unit(d)
    return [math.degrees(math.atan2(-dz, -dy)), 0.0, math.degrees(math.asin(max(-1, min(1, dx))))]


def calibrate(guard):
    """The blade in the right hand's own frame: on the idle guard both hands
    hold the grip, right above left, so the blade runs left hand -> right."""
    acc = np.zeros(3)
    for f in range(guard.n):
        blade = unit(guard.p(f, "RightHand") - guard.p(f, "LeftHand"))
        acc += guard.axes(f, "RightHand").T @ blade
    return unit(acc)


HIPS_REST = None     # the guard's hip height (set in main)
HEAD_REST = None     # the guard's head bone axes, mocap frame (set in main)
HEAD_REST_RIG = None # the guard's torso frame (set in main)


def facing_forward(m):
    """Rotation m without its turn about the vertical: lean and tilt stay,
    and the torso faces straight ahead (-z)."""
    fwd = m @ np.array([0.0, 0.0, -1.0])
    yaw = math.atan2(-fwd[0], -fwd[2])
    c, s = math.cos(-yaw), math.sin(-yaw)
    undo = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    return undo @ m


def head_on_torso(mo, f, rig_t):
    """The head's turn since the guard pose, facing forward like the torso
    (its nod and tilt stay), as a turn on the rig's torso `rig_t` (limited
    to a natural range)."""
    world = HEAD_REST_RIG.T @ mo.axes(f, "Head") @ HEAD_REST.T
    rel = rig_t.T @ facing_forward(world)
    e = euler_xyz(rel)
    lim = (40.0, 30.0, 30.0)
    e = [max(-l, min(l, a)) for a, l in zip(e, lim)]
    return np.array(ga_euler_matrix(e))


def ga_euler_matrix(e):
    """Rotation matrix of three.js Euler XYZ (degrees)."""
    x, y, z = (math.radians(a) for a in e)
    rx = np.array([[1, 0, 0], [0, math.cos(x), -math.sin(x)], [0, math.sin(x), math.cos(x)]])
    ry = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
    rz = np.array([[math.cos(z), -math.sin(z), 0], [math.sin(z), math.cos(z), 0], [0, 0, 1]])
    return rx @ ry @ rz


def convert(name, mo, speed, loop, step, torso, legs, blade_local, rest):
    seconds = (mo.n - 1) / mo.fps / speed
    length = max(2, int(round(seconds * 20)))
    if loop:
        length -= length % step
    tracks = {p: [] for p in ga.PART_IDS}
    tracks["sword"] = []
    prev = np.array([20.0, 0.0, -30.0, 0.0, 0.0])
    worst = 0.0
    solved = []
    arm_len = (np.linalg.norm(mo.p(0, "RightForeArm") - mo.p(0, "RightArm"))
               + np.linalg.norm(mo.p(0, "RightHand") - mo.p(0, "RightForeArm")))
    for t in range(length + 1):
        f = t / length * (mo.n - 1)
        rt = mo.torso(f)
        rig_t = facing_forward(rest.T @ rt)       # the idle stance stands upright
        local = rt.T                              # mocap world -> its torso frame
        fist = sa.SHOULDER_R + local @ (mo.p(f, "RightHand") - mo.p(f, "RightArm")) / arm_len * sa.HAND_DROP
        blade = local @ (mo.axes(f, "RightHand") @ blade_local)
        v = sa.solve(fist, blade, prev)
        prev = v
        e, w = v[:3], v[3:]
        rf, rb = sa.right_arm(e, w)
        left, miss = sa.left_arm_for(rf, rb)
        worst = max(worst, abs(miss))
        key = lambda r: {"t": t, "rot": [round(float(c), 3) for c in r], "pos": [0, 0, 0], "ease": "Linear", "dir": "InOut"}
        tracks["rightArm"].append(key(e))
        tracks["leftArm"].append(key(left))
        tracks["sword"].append(key([w[0], 0, w[1]]))
        tr = euler_xyz(rig_t) if torso else [0, 0, 0]
        leg_e = None
        if torso:
            k = key(tr)
            if legs:
                # crouch with the hips; the stiff legs splay to reach the feet
                k["pos"] = [0, round(float(np.clip(mo.p(f, "Hips")[1] - HIPS_REST, -0.35, 0.15)), 3), 0]
            tracks["torso"].append(k)
            # the head turns with the torso, and nods and turns on it as the
            # capture's head does
            tracks["head"].append(key(euler_xyz(head_on_torso(mo, f, rig_t))))
        if legs:
            leg_e = []
            for side, part in (("Right", "rightLeg"), ("Left", "leftLeg")):
                d = rig_t.T @ (mo.p(f, side + "Foot") - mo.p(f, side + "UpLeg"))
                le = point_euler(d)
                tracks[part].append(key(le))
                leg_e.append(le)
        solved.append((tr, e, w, left, leg_e))
    parts = (["torso", "head"] if torso else []) + (["rightLeg", "leftLeg"] if legs else []) + ["rightArm", "leftArm", "sword"]
    anim = {"name": name, "length": length, "loop": loop, "step": step, "parts": parts, "tracks": tracks}
    (ANIMS / f"{name}.json").write_text(json.dumps(anim, indent=1) + "\n")
    print(f"{name}: {length} ticks from {mo.n} frames, left fist off the grip by at most {worst:.3f}")
    return name, solved


def main():
    src = pathlib.Path(sys.argv[1])
    guard = Mocap(src / f"{GUARD_CLIP}.json")
    blade_local = calibrate(guard)
    rest = guard.torso(0)
    global HIPS_REST, HEAD_REST, HEAD_REST_RIG
    HIPS_REST = guard.p(0, "Hips")[1]
    HEAD_REST = guard.axes(0, "Head")
    HEAD_REST_RIG = rest
    out = []
    for name, (clip, speed, loop, step, swing) in CLIPS.items():
        f = ANIMS / f"{name}.json"
        if "--force" not in sys.argv and f.exists() and "baked" in json.loads(f.read_text()):
            print(f"{name}: edited in the animation editor, kept (--force replaces it)")
            continue
        mo = Mocap(src / f"{clip}.json")
        out.append(convert(name, mo, speed, loop, step, swing, swing, blade_local, rest))
    if "--preview" in sys.argv:
        sa.preview(out, sys.argv[sys.argv.index("--preview") + 1])


if __name__ == "__main__":
    main()
