#!/usr/bin/env python3
"""Turn the rig animations in animations/*.json into src/generated/animations.tc.

The animation editor (tools/anim_editor.py) saves each animation with its
keyframes and a "baked" copy: the pose of every part sampled every `step`
ticks, already resolved through the R6 joint hierarchy, as

    [tx, ty, tz, ax, ay, az, angle]   per part (0 head, 1 torso, 2 right arm,
                                       3 left arm, 4 right leg, 5 left leg)

where t is the part's anchor (pivot) in blocks from the rig's feet in the rig's
own frame (face towards -z, right side +x) and (a, angle) is its rotation as
axis-angle in degrees. That is exactly what the rig's item displays take, so
the plot only has to set them (src/rig/anim.tc).

Each animation becomes a list of strings: the first is "step,loop,in,out",
then one per frame with only the parts that changed since the previous frame:

    "k,tx,ty,tz,ax,ay,az,angle;k,..."

An animation with a "parts" list (part ids as in the editor: "head",
"torso", "rightArm", "leftArm", "rightLeg", "leftLeg") only drives those
parts: the others are left out of its frames. That is what an override clip
uses (src/rig/overrides.tc): it plays on top of the walk / run / standing
base, which keeps driving every part the clip leaves out.

in and out are the frames (from 0) of the combo markers, "comboIn" and
"comboOut" in the file, in ticks: when a swing follows another in a combo it
starts from its in frame, and the next may take over from its out frame. That
in frame has every part, since it can be the first one shown.

An animation saved without "baked" frames (written by hand or by a script
rather than the editor) is baked here, the same way the editor does it.
"""
import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
ANIMS = ROOT / "animations"
OUT = ROOT / "src/generated/animations.tc"
SETS = ANIMS / "sets"      # one file per weapon: the clips the game uses with it
MAX_BYTES = 30000     # per clip: DiamondFire rejects code lines over ~40 KB


# ----------------------------------------------------------------- bake ----
# The editor's rig (tools/anim_editor/index.html): feet at the origin, face
# towards -z, right side +x. The torso joint sits at its centre and carries
# the others (R6). A key's rot is Euler XYZ in degrees, its pos an offset in
# blocks from the joint's rest position.
PART_IDS = ["head", "torso", "rightArm", "leftArm", "rightLeg", "leftLeg"]
# Part 6 is the held weapon (src/rig/rig.tc), for clips with a "sword" track:
# its key rot is a wrist turn (Euler XYZ) about the right fist, which sits
# SWORD_FIST below the arm's anchor. Without that track the sword just
# follows the right arm.
SWORD = 6
SWORD_FIST = (0, -10.4 / 16, 0)
REST = {
    "torso": (0, 1.125, 0), "head": (0, 0.375, 0),
    "rightArm": (0.375, 0.375, 0), "leftArm": (-0.375, 0.375, 0),
    "rightLeg": (0.125, -0.375, 0), "leftLeg": (-0.125, -0.375, 0),
}
EASE_IN = {
    "Linear": lambda t: t,
    "Constant": lambda t: 1.0 if t >= 1 else 0.0,
    "Sine": lambda t: 1 - math.cos(t * math.pi / 2),
    "Quad": lambda t: t * t,
    "Cubic": lambda t: t ** 3,
    "Quart": lambda t: t ** 4,
    "Quint": lambda t: t ** 5,
    "Expo": lambda t: 0.0 if t == 0 else 2 ** (10 * t - 10),
    "Circ": lambda t: 1 - math.sqrt(max(0.0, 1 - t * t)),
    "Back": lambda t: 2.70158 * t ** 3 - 1.70158 * t * t,
    "Elastic": lambda t: t if t in (0, 1) else -(2 ** (10 * t - 10)) * math.sin((t * 10 - 10.75) * (2 * math.pi / 3)),
    "Bounce": lambda t: 1 - _bounce_out(1 - t),
}


def _bounce_out(t):
    n, d = 7.5625, 2.75
    if t < 1 / d:
        return n * t * t
    if t < 2 / d:
        t -= 1.5 / d
        return n * t * t + 0.75
    if t < 2.5 / d:
        t -= 2.25 / d
        return n * t * t + 0.9375
    t -= 2.625 / d
    return n * t * t + 0.984375


def ease(style, direction, t):
    f = EASE_IN.get(style, EASE_IN["Linear"])
    if style in ("Linear", "Constant") or direction == "In":
        return f(t)
    if direction == "Out":
        return 1 - f(1 - t)
    return f(t * 2) / 2 if t < 0.5 else 1 - f((1 - t) * 2) / 2


def sample(keys, t):
    if not keys:
        return [0, 0, 0], [0, 0, 0]
    if t <= keys[0]["t"]:
        return list(keys[0]["rot"]), list(keys[0]["pos"])
    if t >= keys[-1]["t"]:
        return list(keys[-1]["rot"]), list(keys[-1]["pos"])
    i = 0
    while keys[i + 1]["t"] <= t:
        i += 1
    a, b = keys[i], keys[i + 1]
    e = ease(a.get("ease", "Linear"), a.get("dir", "InOut"), (t - a["t"]) / (b["t"] - a["t"]))
    mix = lambda x, y: [v + (y[n] - v) * e for n, v in enumerate(x)]
    return mix(a["rot"], b["rot"]), mix(a["pos"], b["pos"])


def q_euler_xyz(rx, ry, rz):
    """three.js Quaternion.setFromEuler, order XYZ (degrees in)."""
    c1, c2, c3 = (math.cos(math.radians(a) / 2) for a in (rx, ry, rz))
    s1, s2, s3 = (math.sin(math.radians(a) / 2) for a in (rx, ry, rz))
    return (s1 * c2 * c3 + c1 * s2 * s3, c1 * s2 * c3 - s1 * c2 * s3,
            c1 * c2 * s3 + s1 * s2 * c3, c1 * c2 * c3 - s1 * s2 * s3)


def q_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)


def q_rot(q, v):
    x, y, z, w = q
    vx, vy, vz = v
    tx, ty, tz = 2 * (y * vz - z * vy), 2 * (z * vx - x * vz), 2 * (x * vy - y * vx)
    return (vx + w * tx + y * tz - z * ty, vy + w * ty + z * tx - x * tz, vz + w * tz + x * ty - y * tx)


def bake(anim):
    """The editor's bake(): every part at every `step` ticks."""
    step, length = anim.get("step", 2), anim["length"]
    tracks = anim["tracks"]
    frames = []
    for f in range(math.ceil(length / step) + 1):
        t = min(f * step, length)
        local = {}
        for pid in PART_IDS:
            rot, pos = sample(tracks.get(pid, []), t)
            local[pid] = (q_euler_xyz(*rot), tuple(REST[pid][i] + pos[i] for i in range(3)))
        tq, tp = local["torso"]
        frame = [None] * 6
        for idx, pid in enumerate(PART_IDS):
            if pid == "torso":
                q = tq
                v = tuple(tp[i] + q_rot(tq, (0, 0.375, 0))[i] for i in range(3))   # anchor: the neck
            else:
                lq, lp = local[pid]
                q = q_mul(tq, lq)
                v = tuple(tp[i] + q_rot(tq, lp)[i] for i in range(3))
            n = math.sqrt(sum(c * c for c in q))
            q = tuple(c / n for c in q)
            if q[3] < 0:
                q = tuple(-c for c in q)
            s = math.sqrt(max(0.0, 1 - q[3] * q[3]))
            angle = math.degrees(2 * math.acos(min(1.0, q[3])))
            axis = [0, 1, 0] if s < 1e-5 else [q[0] / s, q[1] / s, q[2] / s]
            frame[idx] = [round(c, 5) for c in (*v, *axis, angle)]
        if "sword" in tracks:
            rot, _ = sample(tracks["sword"], t)
            ax, ay, az, angle = frame[2][3:7]
            half = math.radians(angle) / 2
            qa = (ax * math.sin(half), ay * math.sin(half), az * math.sin(half), math.cos(half))
            va = frame[2][0:3]
            q = q_mul(qa, q_euler_xyz(*rot))
            fa, fs = q_rot(qa, SWORD_FIST), q_rot(q, SWORD_FIST)
            v = tuple(va[i] + fa[i] - fs[i] for i in range(3))   # keep the fist where it is
            if q[3] < 0:
                q = tuple(-c for c in q)
            s = math.sqrt(max(0.0, 1 - q[3] * q[3]))
            angle = math.degrees(2 * math.acos(min(1.0, q[3])))
            axis = [0, 1, 0] if s < 1e-5 else [q[0] / s, q[1] / s, q[2] / s]
            frame.append([round(c, 5) for c in (*v, *axis, angle)])
        frames.append(frame)
    return {"step": step, "frames": frames}


def fmt(x, places):
    s = f"{x:.{places}f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def part_text(k, v):
    t = [fmt(c, 4) for c in v[0:3]]
    a = [fmt(c, 4) for c in v[3:6]]
    return ",".join([str(k)] + t + a + [fmt(v[6], 2)])


def combo_frames(anim, step, count):
    """Frame numbers of the combo markers of a clip of `count` frames.
    Without them: from the start, until 3 frames before the last one."""
    out = anim.get("comboOut")
    out = count - 4 if out is None else int(out / step + 0.5)
    out = max(1, min(count - 2, out))
    return max(0, min(out - 1, int((anim.get("comboIn") or 0) / step + 0.5))), out


def hit_frame(anim, frames, start, end):
    """The frame at which a swing lands: where the weapon (a point most of the
    way up the sword's blade) goes fastest while out in front and not over
    head height, between the combo markers."""
    if anim.get("loop") or len(frames[0]) <= SWORD:
        return end
    tilt = math.radians(25)
    at = (0, SWORD_FIST[1] + math.sin(tilt) * 1.1, -math.cos(tilt) * 1.1)
    points = [add(f[SWORD][:3], q_rot(q_of(f[SWORD]), at)) for f in frames]

    def score(f):
        x, y, z = points[f]
        return math.dist(points[f], points[f - 1]) * max(0, -z) if y < 1.9 else 0
    return max(range(start + 1, end + 1), key=score)


def frames_of(anim):
    baked = anim.get("baked") or bake(anim)
    ids = PART_IDS + ["sword"]
    only = {ids.index(p) for p in anim["parts"]} if anim.get("parts") else set(range(6))
    start, end = combo_frames(anim, baked["step"], len(baked["frames"]))
    out = [f'{baked["step"]},{1 if anim.get("loop") else 0},{start},{end},{hit_frame(anim, baked["frames"], start, end)}']
    last = [None] * 7
    for f, frame in enumerate(baked["frames"]):
        parts = []
        if f == start:
            last = [None] * 7
        for k, v in enumerate(frame):
            if k not in only:
                continue
            txt = part_text(k, v)
            # the right arm poses the sword too, so the sword's own pose
            # goes out again after it
            if txt != last[k] or (k == SWORD and any(p.startswith("2,") for p in parts)):
                parts.append(txt)
                last[k] = txt
        out.append(";".join(parts))
    return out


GLIDE = 3         # ticks from one swing's out frame to the next one's in frame
                  # (comboGlide in src/rig/overrides.tc, GLIDE in the editor)


def q_inv(q):
    return (-q[0], -q[1], -q[2], q[3])


def q_of(v):
    """Rotation of a baked part [x, y, z, axis, angle]."""
    half, n = math.radians(v[6]) / 2, math.sqrt(sum(c * c for c in v[3:6])) or 1
    return tuple(c / n * math.sin(half) for c in v[3:6]) + (math.cos(half),)


def slerp(a, b, w):
    d = sum(x * y for x, y in zip(a, b))
    if d < 0:
        b, d = tuple(-c for c in b), -d
    if d > 0.9999:
        q = tuple(x + (y - x) * w for x, y in zip(a, b))
    else:
        o = math.acos(d)
        q = tuple((x * math.sin((1 - w) * o) + y * math.sin(w * o)) / math.sin(o) for x, y in zip(a, b))
    n = math.sqrt(sum(c * c for c in q))
    return tuple(c / n for c in q)


def add(a, b, k=1):
    return tuple(x + k * y for x, y in zip(a, b))


def join(a, b, w, hands=2):
    """The pose `w` (0 to 1) of the way from baked frame `a` to `b`. Every
    part turns relative to the one it hangs on, so the limbs stay on the body
    and the weapon in the right hand; with `hands` 2 the left hand goes with
    the grip, else it swings free like the other limbs."""
    def local(f):
        tq = q_of(f[1])
        out = {1: (tq, tuple(f[1][:3]))}
        for k in (0, 2, 3, 4, 5):
            out[k] = q_mul(q_inv(tq), q_of(f[k])), q_rot(q_inv(tq), add(f[k][:3], f[1][:3], -1))
        if len(f) > SWORD:
            sq = q_of(f[SWORD])
            fist = add(f[SWORD][:3], q_rot(sq, SWORD_FIST))
            left = add(f[3][:3], q_rot(q_of(f[3]), SWORD_FIST))
            out[SWORD] = q_mul(q_inv(q_of(f[2])), sq), q_rot(q_inv(sq), add(left, fist, -1))
        return out
    la, lb = local(a), local(b)
    mix = {k: (slerp(la[k][0], lb[k][0], w), add(la[k][1], add(lb[k][1], la[k][1], -1), w)) for k in la if k in lb}
    tq, tp = mix[1]
    world = {1: (tq, tp)}
    for k in (0, 2, 3, 4, 5):
        world[k] = q_mul(tq, mix[k][0]), add(tp, q_rot(tq, mix[k][1]))
    if SWORD in mix:
        fist = add(world[2][1], q_rot(world[2][0], SWORD_FIST))
        sq = q_mul(world[2][0], mix[SWORD][0])
        world[SWORD] = sq, add(fist, q_rot(sq, SWORD_FIST), -1)
        if hands == 2:
            left = add(fist, q_rot(sq, mix[SWORD][1]))
            world[3] = world[3][0], add(left, q_rot(world[3][0], SWORD_FIST), -1)
    frame = []
    for k in range(len(world)):
        q, p = world[k]
        q = q if q[3] >= 0 else tuple(-c for c in q)
        s = math.sqrt(max(0.0, 1 - q[3] * q[3]))
        axis = (0, 1, 0) if s < 1e-5 else tuple(c / s for c in q[:3])
        frame.append([round(c, 5) for c in (*p, *axis, math.degrees(2 * math.acos(min(1.0, q[3]))))])
    return frame


def join_frames(a, b, hands):
    """Frames between swing `a`'s out marker and swing `b`'s in marker, one a
    tick, with the parts `b` drives."""
    fa, fb = a.get("baked") or bake(a), b.get("baked") or bake(b)
    start = fa["frames"][combo_frames(a, fa["step"], len(fa["frames"]))[1]]
    end = fb["frames"][combo_frames(b, fb["step"], len(fb["frames"]))[0]]
    ids = PART_IDS + ["sword"]
    only = {ids.index(p) for p in b.get("parts") or PART_IDS}
    return [";".join(part_text(k, v) for k, v in enumerate(join(start, end, t / GLIDE, hands)) if k in only)
            for t in range(1, GLIDE)]


def upper(anim):
    """Copy of a swing for swinging on the move: the legs are left to the
    walk, and the torso stays at its height (a crouch would pull it off the
    walking legs)."""
    baked = anim.get("baked") or bake(anim)
    step, length = baked["step"], anim["length"]
    frames = []
    for f, frame in enumerate(baked["frames"]):
        _, pos = sample(anim["tracks"].get("torso", []), min(f * step, length))
        frames.append([[round(v[i] - pos[i], 5) for i in range(3)] + list(v[3:]) for v in frame])
    parts = [p for p in anim.get("parts") or PART_IDS if p not in ("rightLeg", "leftLeg")]
    return {**anim, "parts": parts, "baked": {"step": step, "frames": frames}}


def on_the_move(name):
    """The walking version of a swing. (A swing with a clip <name>_run uses
    that while sprinting.)"""
    return name + "_upper"


def weapon_set(weapon, clips):
    """animations/sets/<weapon>.json: the clips the game uses with it (idle,
    walk, run and the swing combo), without any that don't exist. Its
    "hands" is how many hold the weapon (2 if left out)."""
    data = json.loads((SETS / f"{weapon}.json").read_text())

    def known(name):
        if name and name not in clips:
            print(f"{weapon} set: no animation {name}, left out")
        return name in clips
    out = {slot: data.get(slot) if known(data.get(slot)) else "" for slot in ("idle", "walk", "run")}
    out["combo"] = [n for n in data.get("combo", []) if known(n)]
    out["hands"] = data.get("hands", 2)
    return out


def main():
    anims = []
    clips = {}
    for path in sorted(ANIMS.glob("*.json")):
        anim = json.loads(path.read_text())
        if "baked" not in anim and "tracks" not in anim:
            print(f"skipping {path.name}: no keyframes", file=sys.stderr)
            continue
        clips[path.stem] = anim
        anims.append((path.stem, frames_of(anim)))
    sets = {p.stem: weapon_set(p.stem, clips) for p in sorted(SETS.glob("*.json"))}
    for name in dict.fromkeys(n for s in sets.values() for n in s["combo"]):
        if name + "_upper" not in clips:      # one made by hand wins
            anims.append((name + "_upper", frames_of(upper(clips[name]))))
    joins = {}
    for s in sets.values():
        for name, then in zip(s["combo"], s["combo"][1:] + s["combo"][:1]):
            for kind in (str, on_the_move, lambda n: n + "_run" if n + "_run" in clips else on_the_move(n)):
                a, b = (clips.get(kind(n)) or upper(clips[n]) for n in (name, then))
                joins[kind(name), kind(then)] = join_frames(a, b, s["hands"])
    anims.sort()
    for name, frames in anims:
        size = len(json.dumps(frames))
        if size > MAX_BYTES:
            sys.exit(f"{name} is too big for a code line ({size // 1000} KB, at most {MAX_BYTES // 1000}): "
                     "shorten it or raise its step")

    lines = [
        "// Generated by tools/gen_animations.py from animations/*.json; don't edit.",
        "// Make animations with the editor: python3 tools/anim_editor.py",
        "",
        "/** Names of the rig animations. */",
        "function animNames(): list[str] {",
        "    return [" + ", ".join(json.dumps(n) for n, _ in anims) + "];",
        "}",
        "",
        "/** Frames of rig animation `name` (see tools/gen_animations.py), or [] if",
        "    there is none. Each animation's frames sit in a function of their own,",
        "    so no code line goes over DiamondFire's template size limit. (Not",
        "    named animFrames: an old 98 KB line of that name is still on the plot",
        "    and too big to pick up, so it can't be replaced.) */",
        "function clipFrames(name: str): list[str] {",
    ]
    for name, _ in anims:
        lines.append(f"    if (name == {json.dumps(name)}) {{")
        lines.append(f"        return animFrames_{name}();")
        lines.append("    }")
    lines += ["    line none: list[str] = [];", "    return none;", "}", ""]
    lines += [
        "/** Clip name for `slot` of weapon `set`, \"\" for none; the swings are a",
        "    combo (\"a,b,c\"). From animations/sets/*.json, set in the editor. */",
        "function animSetSlot(set: str, slot: str): str {",
    ]
    for weapon, s in sets.items():
        slots = {slot: s[slot] for slot in ("idle", "walk", "run")}
        slots["swing_idle"] = ",".join(s["combo"])
        slots["swing_walk"] = ",".join(map(on_the_move, s["combo"]))
        if any(n + "_run" in clips for n in s["combo"]):      # else the walking ones
            slots["swing_run"] = ",".join(n + "_run" if n + "_run" in clips else on_the_move(n) for n in s["combo"])
        for slot, clip in slots.items():
            lines += [f"    if (set == {json.dumps(weapon)} && slot == {json.dumps(slot)}) {{", f"        return {json.dumps(clip)};", "    }"]
    lines += ['    return "";', "}", ""]
    lines += [
        "/** Frames, one a tick, from swing `a`'s out marker to swing `b`'s in marker",
        "    (the two in between a glide of comboGlide ticks), or [] for a pair that",
        "    isn't in a combo. */",
        "function comboJoin(a: str, b: str): list[str] {",
    ]
    for (a, b), frames in joins.items():
        lines += [f"    if (a == {json.dumps(a)} && b == {json.dumps(b)}) {{", f"        return {json.dumps(frames)};", "    }"]
    lines += ["    line none: list[str] = [];", "    return none;", "}", ""]
    if len("".join("".join(f) for f in joins.values())) > MAX_BYTES:
        sys.exit("the swing combos are too long for a code line: take a swing out")
    for name, frames in anims:
        lines.append(f"function animFrames_{name}(): list[str] {{")
        lines.append("    return [")
        for f in frames:
            lines.append(f"        {json.dumps(f)},")
        lines.append("    ];")
        lines.append("}")
        lines.append("")
    OUT.write_text("\n".join(lines))
    total = sum(len(f) - 1 for _, f in anims)
    print(f"{OUT.relative_to(ROOT)}: {len(anims)} animations, {total} frames")


if __name__ == "__main__":
    main()
