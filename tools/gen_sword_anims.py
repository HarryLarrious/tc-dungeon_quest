#!/usr/bin/env python3
"""Write the two-handed sword clips (animations/sword_*.json) and preview
them (--preview: a strip of stick figures per clip, front and side view).

The sword hangs off the rig's right arm (src/rig/rig.tc) with its blade
leaning WRIST_TILT up out of the fist, so a clip only has to pose the arms
(and the torso, for a swing). Poses are written as where the fists go and
which way the blade points, in the torso's frame (+x the rig's right, +y
up, -z forward, origin at the torso's centre), and solved here every tick:

  right arm   turned so its fist is near the target, the blade along the
              wanted direction, and the left fist can still reach the grip
  wrist       the sword's own turn about the right fist (part "sword"), kept
              small: it bends the blade where the stiff arms can't
  left arm    pointed from its shoulder at the grip, below the right fist

The clips get a key every tick (Linear), so the hands stay on the grip
between keys; run tools/gen_animations.py afterwards.
"""
import json
import math
import pathlib
import sys

import numpy as np
from scipy.optimize import minimize

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import gen_animations as ga
import gen_sword as gs

ROOT = pathlib.Path(__file__).resolve().parent.parent
ANIMS = ROOT / "animations"

SHOULDER_R = np.array([0.375, 0.375, 0.0])     # torso frame (editor REST)
SHOULDER_L = np.array([-0.375, 0.375, 0.0])
HAND_DROP = -gs.HAND_Y / 16                     # shoulder to fist, blocks
GRIP_GAP = (gs.HAND - gs.LEFT_HAND) / 16        # right fist to left fist
TILT = math.radians(gs.WRIST_TILT)
BLADE_LOCAL = np.array([0.0, math.sin(TILT), -math.cos(TILT)])   # in the arm's frame
BLADE_LEN = (gs.LENGTH - gs.HAND) / 16
POMMEL_LEN = gs.HAND / 16


def rot(e):
    """Matrix of editor Euler XYZ degrees (three.js order: Rx Ry Rz)."""
    x, y, z = np.radians(e)
    rx = np.array([[1, 0, 0], [0, math.cos(x), -math.sin(x)], [0, math.sin(x), math.cos(x)]])
    ry = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
    rz = np.array([[math.cos(z), -math.sin(z), 0], [math.sin(z), math.cos(z), 0], [0, 0, 1]])
    return rx @ ry @ rz


def right_arm(e, w=(0, 0)):
    """Right fist and blade direction for arm Euler e and wrist (x, z)."""
    m = rot(e)
    fist = SHOULDER_R + m @ np.array([0, -HAND_DROP, 0])
    return fist, m @ rot([w[0], 0, w[1]]) @ BLADE_LOCAL


def left_arm_for(fist, blade):
    """Left arm Euler (y = 0) pointing at the grip; and how far its fist
    ends up from it (blocks)."""
    target = fist - GRIP_GAP * blade
    d = target - SHOULDER_L
    n = np.linalg.norm(d)
    dx, dy, dz = d / n
    # Rx * Rz * (0, -1, 0) = (sin z, -cos z cos x, -cos z sin x)
    z = math.degrees(math.asin(max(-1, min(1, dx))))
    x = math.degrees(math.atan2(-dz, -dy))
    return [x, 0.0, z], n - HAND_DROP


WRIST_LIMIT = 45     # degrees the wrist bends before it costs much


def solve(fist_goal, blade_goal, prev):
    """Right arm Euler and wrist (x, z) for a fist target and blade
    direction; prev is the last tick's answer (5 numbers)."""
    b = np.asarray(blade_goal, float)
    b /= np.linalg.norm(b)
    f = np.asarray(fist_goal, float)

    def cost(v):
        e, w = v[:3], v[3:]
        fist, blade = right_arm(e, w)
        _, miss = left_arm_for(fist, blade)
        bend = np.sum((w / WRIST_LIMIT) ** 2)
        return (3000 * miss * miss + 4 * np.sum((fist - f) ** 2) + 10 * (1 - blade @ b)
                + 0.15 * bend + 0.4 * max(0, bend - 1) ** 2 + 1e-5 * np.sum((v - prev) ** 2))
    best = None
    for start in (prev, prev + [0, 40, 0, 0, 0], prev - [0, 40, 0, 0, 0], prev * [1, 1, 1, 0, 0]):
        r = minimize(cost, start, method="Nelder-Mead",
                     options={"xatol": 1e-3, "fatol": 1e-9, "maxiter": 8000, "maxfev": 8000})
        if best is None or r.fun < best.fun:
            best = r
    return best.x


def lerp_keys(keys, t):
    """keys: [(t, value(array), ease, dir)] -> eased value at t."""
    if t <= keys[0][0]:
        return np.array(keys[0][1], float)
    if t >= keys[-1][0]:
        return np.array(keys[-1][1], float)
    i = 0
    while keys[i + 1][0] <= t:
        i += 1
    (t0, a, e, d), (t1, b, _, _) = keys[i], keys[i + 1]
    w = ga.ease(e, d, (t - t0) / (t1 - t0))
    return np.array(a, float) + (np.array(b, float) - np.array(a, float)) * w


def clip(name, length, loop, step, poses, torso=None):
    """poses: [(t, fist, blade, ease, dir)], torso: [(t, rot, ease, dir)]."""
    fk = [(t, f, e, d) for t, f, b, e, d in poses]
    bk = [(p[0], np.array(p[2], float) / np.linalg.norm(p[2]), p[3], p[4]) for p in poses]
    key_ts = {p[0] for p in poses}
    report = []
    tracks = {p: [] for p in ga.PART_IDS}
    prev = np.array([20.0, 0.0, -30.0, 0.0, 0.0])
    worst = 0.0
    solved = []
    for t in range(length + 1):
        fist = lerp_keys(fk, t)
        blade = lerp_keys(bk, t)
        v = solve(fist, blade, prev)
        prev = v
        e, w = v[:3], v[3:]
        rf, rb = right_arm(e, w)
        left, miss = left_arm_for(rf, rb)
        worst = max(worst, abs(miss))
        if t in key_ts:
            ang = math.degrees(math.acos(max(-1, min(1, rb @ (blade / np.linalg.norm(blade))))))
            report.append(f"t{t}: fist {np.linalg.norm(rf - fist):.2f} off, blade {ang:.0f} deg off")
        key = lambda r: {"t": t, "rot": [round(float(v), 3) for v in r], "pos": [0, 0, 0], "ease": "Linear", "dir": "InOut"}
        tracks["rightArm"].append(key(e))
        tracks["leftArm"].append(key(left))
        tracks.setdefault("sword", []).append(key([w[0], 0, w[1]]))
        tr = lerp_keys(torso, t) if torso else np.zeros(3)
        if torso:
            tracks["torso"].append(key(tr))
        solved.append((tr, e, w, left))
    parts = (["torso"] if torso else []) + ["rightArm", "leftArm", "sword"]
    anim = {"name": name, "length": length, "loop": loop, "step": step, "parts": parts, "tracks": tracks}
    (ANIMS / f"{name}.json").write_text(json.dumps(anim, indent=1) + "\n")
    print(f"{name}: {length} ticks, left fist off the grip by at most {worst:.3f} blocks")
    if "-v" in sys.argv:
        print("   " + "; ".join(report))
    return name, solved


# ------------------------------------------------------------- preview ----
def preview(clips, path):
    from PIL import Image, ImageDraw
    cell, rows = 90, []
    torso_c = np.array([0, 1.125, 0])

    def world(tr, p):
        return torso_c + rot(tr) @ p

    def to_px(p, view, ox, oy):
        s = 36
        if view == "front":      # looking at the rig's face: its right is on our left
            u, v = -p[0], p[1]
        else:                    # from its right side: forward (-z) to our right
            u, v = -p[2], p[1]
        return ox + cell / 2 + u * s, oy + cell - 8 - v * s

    longest = max(len(s) for _, s in clips)
    img = Image.new("RGB", (cell * longest + 120, cell * 2 * len(clips)), (28, 30, 36))
    dr = ImageDraw.Draw(img)
    for ci, (name, frames) in enumerate(clips):
        for view_i, view in enumerate(("front", "side")):
            oy = (ci * 2 + view_i) * cell
            dr.text((4, oy + 4), f"{name}\n{view}", fill=(200, 200, 200))
            for fi, (tr, er, ew, el) in enumerate(frames):
                ox = 120 + fi * cell
                P = lambda p: to_px(p, view, ox, oy)
                feet = [np.array([0.125, 0, 0]), np.array([-0.125, 0, 0])]
                hips = [world(tr, np.array([0.125, -0.375, 0])), world(tr, np.array([-0.125, -0.375, 0]))]
                for a, b in zip(feet, hips):
                    dr.line([P(a), P(b)], fill=(90, 90, 110), width=5)
                neck = world(tr, np.array([0, 0.375, 0]))
                waist = world(tr, np.array([0, -0.375, 0]))
                dr.line([P(neck), P(waist)], fill=(200, 200, 200), width=9)
                head = world(tr, np.array([0, 0.625, 0]))
                hx, hy = P(head)
                dr.rectangle([hx - 8, hy - 8, hx + 8, hy + 8], outline=(200, 200, 200))
                fr, bl = right_arm(er, ew)
                lf = SHOULDER_L + rot(el) @ np.array([0, -HAND_DROP, 0])
                dr.line([P(world(tr, SHOULDER_L)), P(world(tr, lf))], fill=(120, 160, 255), width=5)
                dr.line([P(world(tr, SHOULDER_R)), P(world(tr, fr))], fill=(255, 140, 120), width=5)
                tip = world(tr, fr + bl * BLADE_LEN)
                pommel = world(tr, fr - bl * POMMEL_LEN)
                dr.line([P(pommel), P(world(tr, fr))], fill=(140, 90, 50), width=3)
                dr.line([P(world(tr, fr)), P(tip)], fill=(230, 235, 240), width=2)
                dr.text((ox + 2, oy + 2), str(fi), fill=(110, 110, 120))
    img.save(path)
    print("preview:", path)


# --------------------------------------------------------------- clips ----
def K(t, fist, blade, ease="Sine", d="InOut"):
    return (t, fist, blade, ease, d)


def T(t, r, ease="Sine", d="InOut"):
    return (t, r, ease, d)


# guard: fists in front of the belly, a little to the right; blade forward
# and up, leaning in towards the middle
GUARD_F = [0.06, -0.12, -0.36]
GUARD_B = [-0.08, 0.75, -1.0]


def guard(dx=0.0, dy=0.0, dz=0.0, db=(0, 0, 0)):
    return [GUARD_F[0] + dx, GUARD_F[1] + dy, GUARD_F[2] + dz], [GUARD_B[i] + db[i] for i in range(3)]


def main():
    out = []
    g = guard()
    out.append(clip("sword_idle", 40, True, 4, [
        K(0, *g), K(20, *guard(dy=0.025, db=(0, 0.05, 0))), K(40, *g)]))
    out.append(clip("sword_walk", 20, True, 2, [
        K(0, *guard(dx=0.02, dy=-0.02)), K(10, *guard(dx=-0.02, dy=0.03, db=(0, 0.06, 0))), K(20, *guard(dx=0.02, dy=-0.02))]))
    # running: carried lower and out to the side, blade back over the shoulder
    run_a = ([0.22, -0.22, -0.22], [0.25, 0.9, 0.35])
    run_b = ([0.24, -0.17, -0.26], [0.25, 0.95, 0.25])
    out.append(clip("sword_run", 12, True, 2, [K(0, *run_a), K(6, *run_b), K(12, *run_a)]))

    # swings: a slower wind-up that eases into the top, a fast strike, a
    # follow-through past the target, then an eased recovery to the guard
    out.append(clip("sword_chop", 16, False, 1, [
        K(0, *g, "Quad", "Out"),
        K(5, [0.08, 0.55, 0.02], [0.02, 0.35, 1.0], "Quart", "In"),     # over the head, blade down the back
        K(8, [0.0, -0.02, -0.52], [0.0, -0.35, -1.0], "Sine", "Out"),   # strike: in front, blade level-down
        K(10, [-0.02, -0.25, -0.42], [0.0, -0.9, -0.5]),                # follow-through low
        K(16, *g),
    ], torso=[T(0, [0, 0, 0], "Quad", "Out"), T(5, [10, -10, 0], "Quart", "In"),
              T(8, [-12, 6, 0], "Sine", "Out"), T(10, [-16, 4, 0]), T(16, [0, 0, 0])]))
    out.append(clip("sword_slash", 15, False, 1, [
        K(0, *g, "Quad", "Out"),
        K(4, [0.34, 0.42, 0.02], [0.55, 0.6, 0.6], "Quart", "In"),       # high on the right, blade back
        K(7, [0.04, 0.02, -0.52], [-0.35, -0.1, -1.0], "Sine", "Out"),   # across the front
        K(9, [-0.28, -0.3, -0.32], [-0.85, -0.5, -0.25]),               # low on the left
        K(15, *g),
    ], torso=[T(0, [0, 0, 0], "Quad", "Out"), T(4, [4, -28, 0], "Quart", "In"),
              T(7, [-8, 10, 0], "Sine", "Out"), T(9, [-12, 26, 0]), T(15, [0, 0, 0])]))
    out.append(clip("sword_rise", 15, False, 1, [
        K(0, *g, "Quad", "Out"),
        K(4, [-0.26, -0.32, -0.12], [-0.7, -0.55, 0.45], "Quart", "In"),  # low on the left, blade back
        K(7, [0.04, 0.05, -0.52], [0.3, 0.25, -1.0], "Sine", "Out"),     # up across the front
        K(9, [0.3, 0.38, -0.3], [0.6, 0.8, -0.2]),                       # high on the right
        K(15, *g),
    ], torso=[T(0, [0, 0, 0], "Quad", "Out"), T(4, [-6, 24, 0], "Quart", "In"),
              T(7, [-4, -6, 0], "Sine", "Out"), T(9, [4, -24, 0]), T(15, [0, 0, 0])]))
    out.append(clip("sword_sweep", 16, False, 1, [
        K(0, *g, "Quad", "Out"),
        K(5, [0.38, 0.08, 0.06], [0.85, 0.15, 0.5], "Quart", "In"),      # wound up to the right, blade back
        K(8, [0.02, 0.04, -0.55], [-0.1, 0.05, -1.0], "Sine", "Out"),    # level across the front
        K(10, [-0.36, 0.0, -0.28], [-0.95, 0.0, -0.1]),                  # out to the left
        K(16, *g),
    ], torso=[T(0, [0, 0, 0], "Quad", "Out"), T(5, [0, -35, 0], "Quart", "In"),
              T(8, [-6, 8, 0], "Sine", "Out"), T(10, [-8, 34, 0]), T(16, [0, 0, 0])]))
    for old in ("sword_swing",):
        p = ANIMS / f"{old}.json"
        if p.exists():
            p.unlink()
    if "--preview" in sys.argv:
        preview(out, sys.argv[sys.argv.index("--preview") + 1])


if __name__ == "__main__":
    main()
