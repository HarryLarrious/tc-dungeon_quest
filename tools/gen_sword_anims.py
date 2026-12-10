#!/usr/bin/env python3
"""Write the two-handed sword clips (animations/sword_*.json).

The sword hangs off the rig's right arm (src/rig/rig.tc), so a clip only
has to pose the right arm (and the torso, for a swing); the left arm is
solved here, every tick, so its fist lands on the grip below the right one:

  right fist   shoulder + R_right * (0, -HAND_DROP, 0)
  sword        R_right * (0, 0, -1)          (forward in the arm's frame)
  left target  right fist - GRIP_GAP * sword
  left arm     turned so it points from its shoulder at the target

All of it in the torso's frame, since both arms hang from the torso. The
clips are written with a key every tick (Linear), so the hands stay
together between keys; run tools/gen_animations.py afterwards.
"""
import json
import math
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import gen_animations as ga
import gen_sword as gs

ROOT = pathlib.Path(__file__).resolve().parent.parent
ANIMS = ROOT / "animations"

SHOULDER_R = (0.375, 0.375, 0.0)        # torso frame (editor REST)
SHOULDER_L = (-0.375, 0.375, 0.0)
HAND_DROP = -gs.HAND_Y / 16             # shoulder to fist, blocks
GRIP_GAP = (gs.HAND - gs.LEFT_HAND) / 16


def left_arm_for(right_rot):
    """Left arm Euler XYZ (degrees, y = 0) that puts its fist on the grip
    when the right arm is at `right_rot`; also how far off it ends up."""
    q = ga.q_euler_xyz(*right_rot)
    fist = [SHOULDER_R[i] + ga.q_rot(q, (0, -HAND_DROP, 0))[i] for i in range(3)]
    sword = ga.q_rot(q, (0, 0, -1))
    target = [fist[i] - GRIP_GAP * sword[i] for i in range(3)]
    d = [target[i] - SHOULDER_L[i] for i in range(3)]
    n = math.sqrt(sum(c * c for c in d))
    dx, dy, dz = (c / n for c in d)
    # Rx * Rz * (0, -1, 0) = (sin z, -cos z cos x, -cos z sin x)
    z = math.degrees(math.asin(max(-1, min(1, dx))))
    x = math.degrees(math.atan2(-dz, -dy))
    return [round(x, 3), 0, round(z, 3)], n - HAND_DROP


def clip(name, length, loop, step, curves, parts):
    """curves: part -> editor keys (rot only) for the right arm / torso.
    Sampled every tick; the left arm is solved from the right."""
    tracks = {p: [] for p in ga.PART_IDS}
    worst = 0.0
    for t in range(length + 1):
        for part, keys in curves.items():
            rot, _ = ga.sample(keys, t)
            tracks[part].append({"t": t, "rot": [round(r, 3) for r in rot], "pos": [0, 0, 0], "ease": "Linear", "dir": "InOut"})
        right, _ = ga.sample(curves["rightArm"], t)
        left, miss = left_arm_for(right)
        worst = max(worst, abs(miss))
        tracks["leftArm"].append({"t": t, "rot": left, "pos": [0, 0, 0], "ease": "Linear", "dir": "InOut"})
    anim = {"name": name, "length": length, "loop": loop, "step": step,
            "parts": parts, "tracks": tracks}
    (ANIMS / f"{name}.json").write_text(json.dumps(anim, indent=1) + "\n")
    print(f"{name}: left fist off the grip by at most {worst:.3f} blocks")


def k(t, rot, ease="Sine", d="InOut"):
    return {"t": t, "rot": rot, "pos": [0, 0, 0], "ease": ease, "dir": d}


# Both arms reach the grip whenever the right arm is turned in by -40
# degrees (z), at any lift (x): the lift turns both arms about the same
# shoulder line. So every pose keeps z = -40 and moves x.
IN = -40
# carry: both fists in front of the belly, blade forward and up
GUARD = [42, 0, IN]


def main():
    x, y, z = GUARD
    clip("sword_idle", 40, True, 4, {"rightArm": [k(0, [x, y, z]), k(20, [x + 4, y, z]), k(40, [x, y, z])]},
         ["rightArm", "leftArm"])
    clip("sword_walk", 20, True, 2, {"rightArm": [k(0, [x - 4, y, z]), k(10, [x + 6, y, z]), k(20, [x - 4, y, z])]},
         ["rightArm", "leftArm"])
    clip("sword_run", 12, True, 2, {"rightArm": [k(0, [x + 4, y, z]), k(6, [x + 14, y, z]), k(12, [x + 4, y, z])]},
         ["rightArm", "leftArm"])
    # swing: lift it over the right shoulder, chop down through the middle
    clip("sword_swing", 10, False, 1, {
        "rightArm": [k(0, GUARD, "Quad", "Out"), k(3, [165, 0, IN], "Quad", "In"), k(6, [15, 0, IN]), k(10, GUARD)],
        "torso": [k(0, [0, 0, 0], "Quad", "Out"), k(3, [-6, -15, 0], "Quad", "In"), k(6, [8, 10, 0]), k(10, [0, 0, 0])],
    }, ["torso", "rightArm", "leftArm"])


if __name__ == "__main__":
    main()
