#!/usr/bin/env python3
"""Import R6 KeyframeSequences from a Roblox model (.rbxm) as rig animations.

    python3 tools/import_rbxm_anims.py file.rbxm [--only Walk,Sprint]

Writes animations/<name>.json (lowercase name) with editor keyframes, one per
tick, for the animation editor (tools/anim_editor.py). Open each one in the
editor and save it there to bake it for the plot (or run with --bake to have
the editor bake them all through its page; see below).

How poses are mapped: each part's Roblox CFrame is worked out through the
model's own Motor6Ds (part1 = part0 * C0 * Pose * C1^-1, from the
HumanoidRootPart), relative to the root, which sits at the torso's centre.
Roblox and the rig share axes (face -z, right +x, y up), so rotations carry
over as they are. The point each rig part turns about (neck, shoulder, hip:
the top centre of a limb, the bottom of the head) is taken from the Roblox
part and scaled from R6 studs to the rig (x and z 0.25, y 0.375 blocks per
stud, so the 2x2x1 torso becomes 8x12x4 pixels); then it's turned into the
editor's joint rotation and offset.
"""
import json
import math
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from rbxm import read_rbxm  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "animations"
SCALE = np.array([0.25, 0.375, 0.25])
TORSO_C = np.array([0, 1.125, 0])
# editor part id -> (Roblox part, its anchor in that part's own space)
PARTS = {
    "torso":    ("Torso", (0, 0, 0)),
    "head":     ("Head", (0, -0.5, 0)),
    "rightArm": ("Right Arm", (0, 1, 0)),
    "leftArm":  ("Left Arm", (0, 1, 0)),
    "rightLeg": ("Right Leg", (0, 1, 0)),
    "leftLeg":  ("Left Leg", (0, 1, 0)),
}
# editor joint rest positions (torso: in the rig; the rest: in the torso joint)
REST = {
    "torso": (0, 1.125, 0), "head": (0, 0.375, 0),
    "rightArm": (0.375, 0.375, 0), "leftArm": (-0.375, 0.375, 0),
    "rightLeg": (0.125, -0.375, 0), "leftLeg": (-0.125, -0.375, 0),
}
# Roblox pose easing -> editor easing (legacy styles have In and Out swapped)
STYLES = {0: "Linear", 1: "Constant", 2: "Elastic", 3: "Cubic", 4: "Bounce", 5: "Cubic"}
DIRS = {0: "In", 1: "Out", 2: "InOut"}


def cframe(cf):
    m = np.eye(4)
    m[:3, :3] = np.array(cf["r"], dtype=float).reshape(3, 3)
    m[:3, 3] = cf["p"]
    return m


def euler_xyz(r):
    """Degrees x, y, z with r = Rx * Ry * Rz (three.js 'XYZ')."""
    y = math.asin(max(-1.0, min(1.0, r[0, 2])))
    if abs(r[0, 2]) < 0.9999999:
        x = math.atan2(-r[1, 2], r[2, 2])
        z = math.atan2(-r[0, 1], r[0, 0])
    else:
        x = math.atan2(r[2, 1], r[1, 1])
        z = 0.0
    return [math.degrees(a) for a in (x, y, z)]


def unwrap(prev, cur):
    """Shift each angle by whole turns to stay closest to the previous key."""
    if prev is None:
        return cur
    return [c + 360 * round((p - c) / 360) for p, c in zip(prev, cur)]


def motors(model):
    """Part1 name -> (C0, C1) for every Motor6D in the rig."""
    out = {}
    for m in model.descendants():
        if m.cls == "Motor6D":
            part1 = next((d for d in model.descendants() if d.ref == m.props.get("Part1")), None)
            if part1 is not None:
                out[part1.name] = (cframe(m.props["C0"]), cframe(m.props["C1"]))
    return out


def keyframe_worlds(keyframe, joints):
    """Roblox world transform (relative to the root) of each posed part."""
    worlds = {}

    def walk(pose, parent_world):
        name = pose.name
        if name == "HumanoidRootPart":
            world = np.eye(4)
        else:
            c0, c1 = joints[name]
            t = cframe(pose.props["CFrame"]) if pose.props.get("Weight", 1) > 0 else np.eye(4)
            world = parent_world @ c0 @ t @ np.linalg.inv(c1)
            worlds[name] = world
        for child in pose.children:
            if child.cls == "Pose":
                walk(child, world)

    for pose in keyframe.children:
        if pose.cls == "Pose":
            walk(pose, np.eye(4))
    return worlds


def rig_pose(worlds):
    """Editor joint rotation (degrees) and offset of every part."""
    def anchor(part):
        name, local = PARTS[part]
        w = worlds.get(name)
        if w is None:
            return None, None
        p = (w @ np.array([*local, 1.0]))[:3]
        return TORSO_C + SCALE * p, w[:3, :3]

    out = {}
    torso_pos, torso_rot = anchor("torso")
    if torso_rot is None:
        torso_pos, torso_rot = TORSO_C.copy(), np.eye(3)
    out["torso"] = (euler_xyz(torso_rot), torso_pos - np.array(REST["torso"]))
    for part in ("head", "rightArm", "leftArm", "rightLeg", "leftLeg"):
        pos, rot = anchor(part)
        if rot is None:
            continue
        local_rot = torso_rot.T @ rot
        local_pos = torso_rot.T @ (pos - torso_pos) - np.array(REST[part])
        out[part] = (euler_xyz(local_rot), local_pos)
    return out


def convert(seq, joints):
    keyframes = sorted((k for k in seq.children if k.cls == "Keyframe"), key=lambda k: k.props["Time"])
    end = keyframes[-1].props["Time"]
    length = max(1, round(end * 20))
    times = [k.props["Time"] for k in keyframes]
    tracks = {p: [] for p in PARTS}
    prev = {p: None for p in PARTS}
    for tick in range(length + 1):
        # the keyframe nearest this tick (the animations are keyed densely)
        want = tick * end / length
        kf = keyframes[min(range(len(times)), key=lambda i: abs(times[i] - want))]
        for part, (rot, pos) in rig_pose(keyframe_worlds(kf, joints)).items():
            rot = unwrap(prev[part], rot)
            prev[part] = rot
            tracks[part].append({
                "t": tick, "rot": [round(v, 3) for v in rot], "pos": [round(float(v), 4) for v in pos],
                "ease": "Linear", "dir": "InOut",
            })
    return {
        "name": seq.name.lower().replace(" ", "_"),
        "length": length,
        "loop": bool(seq.props.get("Loop", False)),
        "step": 1,
        "tracks": tracks,
        "source": f"imported from {seq.name}",
    }


def main():
    args = sys.argv[1:]
    only = None
    if "--only" in args:
        i = args.index("--only")
        only = set(args[i + 1].split(","))
        del args[i: i + 2]
    path = pathlib.Path(args[0])
    OUT.mkdir(exist_ok=True)
    for model in read_rbxm(path):
        joints = motors(model)
        for seq in (d for d in model.descendants() if d.cls == "KeyframeSequence"):
            if only and seq.name not in only:
                continue
            anim = convert(seq, joints)
            (OUT / f"{anim['name']}.json").write_text(json.dumps(anim, indent=1) + "\n")
            print(f"animations/{anim['name']}.json: {anim['length']} ticks, loop {anim['loop']}")


if __name__ == "__main__":
    main()
