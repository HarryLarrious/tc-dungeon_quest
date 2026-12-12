#!/usr/bin/env python3
"""Write the blacksmith's animation into src/generated/blacksmith.tc.

He works in the smithy by the spawn, so his clips are made for that one room:
every pose is in world coordinates, with his feet planted on the floor and his
hands reaching for the real furnace, anvil, cauldron, grindstone and shelf.
All his displays stay in one place (ORIGIN) and only their transforms move, so
he needs no teleports and walks as smoothly as he works.

A clip is a list of frames, one every STEP ticks:

    "k,tx,ty,tz,ax,ay,az,angle;...;e,name,x,y,z"

k is a body part (0 head, 1 torso, 2 right arm, 3 left arm, 4 right leg, 5
left leg), 6 the hammer, 7 the workpiece or 8 his shadow (only tx,ty,tz).
Translations are from ORIGIN, with the body parts already pushed down for the
pack's shader (see src/rig/rig.tc). Only the parts that changed are listed. "e"
is something that happens there (src/npc/blacksmith.tc), one frame after the
pose it belongs to, since the displays take STEP ticks to reach a pose.

Poses are made from a few numbers (Pose), then solved: legs point from the
hips to the planted feet, arms from the shoulders to the hands' targets. The
clips follow each other: each starts in the pose the one before it ended in.
"""
import copy
import math
import pathlib

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "src/generated/blacksmith.tc"
STEP = 2
ORIGIN = np.array([140.5, 72.0, 174.5])
ARM, LEG = 0.65, 0.75           # shoulder to fist, hip to sole
MAX_BYTES = 30000

# where he stands at each station: x, z, and the way he faces (0 north, 90 east, 180 south)
SPOTS = {"fire": (140.5, 176.62, 180), "anvil": (141.3, 175.3, 90), "water": (138.48, 172.5, 270),
         "stone": (142.05, 172.5, 90), "shelf": (144.06, 174.5, 0)}


# ----------------------------------------------------------------- maths ---
def Rx(d): a = math.radians(d); c, s = math.cos(a), math.sin(a); return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
def Ry(d): a = math.radians(d); c, s = math.cos(a), math.sin(a); return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
def Rz(d): a = math.radians(d); c, s = math.cos(a), math.sin(a); return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
def unit(v): return np.asarray(v, float) / np.linalg.norm(v)


def to_q(M):
    w = math.sqrt(max(0, 1 + M[0, 0] + M[1, 1] + M[2, 2])) / 2
    x = math.copysign(math.sqrt(max(0, 1 + M[0, 0] - M[1, 1] - M[2, 2])) / 2, M[2, 1] - M[1, 2])
    y = math.copysign(math.sqrt(max(0, 1 - M[0, 0] + M[1, 1] - M[2, 2])) / 2, M[0, 2] - M[2, 0])
    z = math.copysign(math.sqrt(max(0, 1 - M[0, 0] - M[1, 1] + M[2, 2])) / 2, M[1, 0] - M[0, 1])
    return unit([w, x, y, z])


def to_m(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def slerp(A, B, t):
    a, b = to_q(A), to_q(B)
    d = a @ b
    if d < 0: b, d = -b, -d
    if d > 0.9999: return to_m(unit(a + (b - a) * t))
    o = math.acos(d)
    return to_m((a * math.sin((1 - t) * o) + b * math.sin(t * o)) / math.sin(o))


def swing(a, b):
    """The smallest turn that takes direction a to b."""
    a, b = unit(a), unit(b)
    v, c = np.cross(a, b), a @ b
    if c < -0.9999: return Rx(180)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K / (1 + c)


def aim(d, up):
    """Rotation of a tool: its length (-z) along d, its width (y) near up.
    d and up are (right, up, forward) in his own frame."""
    d, up = (np.array([v[0], v[1], -v[2]], float) for v in (d, up))
    z = -unit(d)
    y = unit(up - (up @ z) * z)
    return np.column_stack([np.cross(y, z), y, z])


def smooth(t): return t * t * (3 - 2 * t)
EASE = {"io": smooth, "in": lambda t: t * t, "out": lambda t: 1 - (1 - t) ** 2, "lin": lambda t: t,
        "hit": lambda t: t ** 2.4, "io5": lambda t: t ** 3 * (t * (6 * t - 15) + 10)}


# ----------------------------------------------------------------- poses ---
class Pose:
    """lean: bent forward, side: to his right, twist: right shoulder back
    (degrees). sink, shift, push: the hips down, to the right, forward
    (blocks). look: head turn to the right and down (degrees). rh, lh: the
    fists, (right, up, forward) from between his feet. ham, work: how the
    hammer and the workpiece point (aim). belt: 1 when the hammer hangs there."""
    KEYS = dict(lean=3, side=0, twist=0, sink=0.0, shift=0.0, push=0.0, look=(0, 8), rh=(.47, .88, .06), lh=(-.45, .98, .2),
                ham=aim((-.05, -1, .55), (0, .55, 1)), work=aim((.1, .6, 1), (0, 1, -.6)), belt=0)

    def __init__(self, **kw):
        for k, v in {**self.KEYS, **kw}.items():
            setattr(self, k, v if np.isscalar(v) else np.array(v, float))

    def __call__(self, **kw):
        p = copy.copy(self)
        for k, v in kw.items():
            assert k in self.KEYS, k
            setattr(p, k, v if np.isscalar(v) else np.array(v, float))
        return p


def mix(a, b, t):
    out = copy.copy(a)
    for k in Pose.KEYS:
        x, y = getattr(a, k), getattr(b, k)
        if k in ("ham", "work"): setattr(out, k, slerp(x, y, t))
        elif k == "belt": out.belt = x if t < 1 else y
        else: setattr(out, k, x + (y - x) * t)
    return out


# the hammer on his belt: head up at the right hip, handle hanging down behind the fist
BELT_AT, BELT = np.array([.36, -.12, .03]), aim((-.05, 1, .12), (0, .12, -1))
WORST = {}


def solve(pose, root, feet, clip="", head_world=None):
    """Transforms (position, rotation) of every part, in the world."""
    x, z, yaw = root
    key = clip.endswith("!"); clip = clip.rstrip("!")
    R = Ry(-yaw)
    at = lambda v: np.array([x, 0, z]) + R @ np.array([v[0], v[1], -v[2]])
    hip = at((pose.shift, 0, pose.push))
    planted = [f for f in feet if f[3] < .01] or feet
    hip[1] = min(math.sqrt(max(.2, LEG ** 2 - ((f[0] - hip[0] - s[0]) ** 2 + (f[2] - hip[2] - s[2]) ** 2)))
                 for f in planted for s in [R @ np.array([f[4] * .125, 0, 0])]) - pose.sink
    T = R @ Ry(-pose.twist) @ Rz(-pose.side) @ Rx(-pose.lean)
    neck = hip + T @ np.array([0, .75, 0])
    parts = {1: (neck, T), 0: (neck, R @ Ry(-pose.look[0]) @ Rx(-pose.look[1]))}
    for k, f in ((4, feet[0]), (5, feet[1])):
        joint = hip + R @ np.array([.125 * f[4], 0, 0])
        d = unit(np.array([f[0], f[3], f[2]]) - joint)
        y = -d
        fwd = Ry(-f[1]) @ np.array([0, 0, -1.])
        zz = -unit(fwd - (fwd @ y) * y)
        joint = np.array([f[0], f[3], f[2]]) - d * LEG          # the soles stay on the floor
        parts[k] = (joint, np.column_stack([np.cross(y, zz), y, zz]))
    fists = {}
    for k, s, target in ((2, 1, pose.rh), (3, -1, pose.lh)):
        shoulder = neck + T @ np.array([.375 * s, 0, 0])
        goal = at(target)
        down = T @ np.array([0, -1., 0])
        # the arm hangs from the top of its box: aim from just below that
        d = unit(goal - shoulder)
        A = swing(down, d) @ T
        gap = np.linalg.norm(goal - shoulder) - ARM
        move = max(-.14, min(.14, gap))
        if key and abs(gap - move) > WORST.get((clip, k), (0,))[0]: WORST[clip, k] = (abs(gap - move), gap)
        anchor = shoulder + d * move
        parts[k] = (anchor, A)
        fists[k] = anchor + d * ARM
    parts[6] = (fists[2], R @ pose.ham)
    if pose.belt: parts[6] = (hip + R @ np.array([BELT_AT[0], BELT_AT[1] + .12, -BELT_AT[2]]), R @ BELT)
    parts[7] = (fists[3], R @ pose.work)
    parts[8] = (np.array([x, 0, z]) * 1., np.eye(3))
    return parts


# ----------------------------------------------------------------- clips ---
CLIPS, STATE = {}, {}


def stance(spot, wide=.17, right=-.08, left=.1):
    """Feet at a spot: [x, yaw, z, lift, side] for right and left; `right` and
    `left` are how far forward each is."""
    x, z, yaw = SPOTS[spot]
    out = []
    for s, f, turn in ((1, right, 9), (-1, left, -9)):
        v = Ry(-yaw) @ np.array([s * wide, 0, -f])
        out.append([x + v[0], yaw + turn, z + v[2], 0.0, s])
    return out


STANCES = {"fire": dict(right=-.1, left=.14), "anvil": dict(wide=.2, right=-.12, left=.12), "water": dict(right=-.1, left=.1),
           "stone": dict(wide=.2, right=-.14, left=.1), "shelf": dict(right=-.04, left=.04)}


def work(name, spot, keys, events=(), loop=False):
    """A clip at a station: keys are (tick, pose, ease from the key before)."""
    feet, frames = stance(spot, **STANCES[spot]), []
    for t in range(0, keys[-1][0] + 1, STEP):
        i = max(0, sum(k[0] < t for k in keys) - 1)
        a, b = keys[i], keys[min(i + 1, len(keys) - 1)]
        u = 1 if b[0] == a[0] else (t - a[0]) / (b[0] - a[0])
        p = mix(a[1], b[1], EASE[b[2] if len(b) > 2 else "io"](u))
        frames.append(solve(p, SPOTS[spot], feet, name + "!" * any(k[0] == t for k in keys)))
    CLIPS[name] = (frames, list(events), loop)


def walk(name, a, b, pa, pb, via=(), step=7):
    """Walk from spot a to b through `via` points, from pose pa to pose pb."""
    ax, az, ayaw = SPOTS[a]; bx, bz, byaw = SPOTS[b]
    pts = [np.array(p, float) for p in [(ax, az), *via, (bx, bz)]]
    # the way: corners rounded off
    line = []
    for p, q in zip(pts, pts[1:]):
        line += [p + (q - p) * i / 40 for i in range(40)]
    line = np.array(line + [pts[-1]])
    for _ in range(160):
        line[1:-1] = (line[:-2] + line[2:]) / 2 * .5 + line[1:-1] * .5
    dist = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
    length = dist[-1]
    turn = (byaw - ayaw + 180) % 360 - 180
    steps = max(3, round(length / .46) + 1, math.ceil(abs(turn) / 45))
    total = steps * step
    total += total % STEP
    s_of = lambda t: length * smooth(min(1, max(0, t / total))) * .55 + length * min(1, max(0, t / total)) * .45
    spot = lambda t: np.array([np.interp(s_of(t), dist, line[:, i]) for i in (0, 1)])
    if length > 2.2:                          # turn into the way, walk, turn to the next job
        mid = line[len(line) * 3 // 5] - line[len(line) * 2 // 5]
        way = math.degrees(math.atan2(mid[0], -mid[1]))
        t1 = (way - ayaw + 180) % 360 - 180
        t2 = (byaw - way + 180) % 360 - 180
        yaw = lambda t: ayaw + t1 * smooth(min(1, max(0, t / total / .4))) + t2 * smooth(min(1, max(0, (t / total - .6) / .4)))
    else:
        yaw = lambda t: ayaw + turn * smooth(min(1, max(0, t / total)))
    end = [list(f) for f in stance(b, **STANCES[b])]
    final = yaw(total)
    for f in end: f[1] += final - byaw
    # footsteps: the foot on the outside of the turn goes first; each lands where the body will be in the middle of its step
    first = 1 if turn < 0 else 0
    feet, at = stance(a, **STANCES[a]), {0: [], 1: []}
    for i in range(steps):
        k = (first + i) % 2
        if i >= steps - 2: to = end[k]
        else:
            t = (i + 1.6) * step
            c, y = spot(t), yaw(t)
            v = Ry(-y) @ np.array([(.14 if k == 0 else -.14), 0, 0])
            to = [c[0] + v[0], y, c[1] + v[2], 0.0, feet[k][4]]
        at[k].append((i * step, to))
    frames, events = [], []
    for t in range(0, total + 1, STEP):
        now = []
        for k in (0, 1):
            f = list(feet[k])
            for t0, to in at[k]:
                u = min(1, max(0, (t - t0) / step))
                if u <= 0: break
                if u >= 1: f = list(to); continue
                w = smooth(u)
                f = [f[i] + (to[i] - f[i]) * w for i in range(3)] + [.09 * math.sin(math.pi * u), f[4]]
            now.append(f)
        u = t / total
        p = mix(pa, pb, smooth(u))
        env = min(1, u * 5, (1 - u) * 5)
        ph = math.pi * t / step + (math.pi if first == 0 else 0)     # right foot forward: right hand back
        sw = math.sin(ph - math.pi / 2) * env
        p = p(rh=p.rh + np.array([0, .02 * abs(sw), -.1 * sw]), lh=p.lh + np.array([0, .015 * abs(sw), .035 * sw]),
              twist=p.twist + 4 * sw, side=p.side + 1.5 * math.cos(ph - math.pi / 2) * env, lean=p.lean + 3 * env)
        # look where he is going
        c, y = spot(t), yaw(t)
        ahead = (yaw(min(total, t + 10)) - y) * .6 * env
        p = p(look=p.look + np.array([ahead, 0]))
        frames.append(solve(p, (c[0], c[1], y), now, name))
    for k in (0, 1):
        for t0, to in at[k]: events.append((t0 + step, "step", (to[0], 0, to[2])))
    CLIPS[name] = (frames, events, False)


# ------------------------------------------------------------- the routine ---
# (hands are (right, up, forward) in blocks from between his feet)
carry = Pose()                                                       # a blade in the left hand, the hammer in the right
free = carry(belt=1, rh=(.45, .84, .05), lh=(-.45, 1.0, .25), work=aim((-.3, 1, .32), (.2, -.3, 1)))      # the hammer on his belt, the blade upright


def build():
    # furnace: the cold end in his fist, the rest in the coals
    feed = carry(lean=14, look=(0, 16), lh=(-.12, 1.2, .72), work=aim((.12, -.06, 1), (0, 1, 0)), twist=8, rh=(.47, .86, .0), push=.03)
    ready = carry(lean=6, look=(-4, 12), lh=(-.28, 1.2, .5), work=aim((.2, .05, 1), (0, 1, 0)))
    work("fire_in", "fire", [(0, carry), (10, ready), (24, feed)], [(20, "flare", (140.5, 1.2, 178.2))])
    poke = feed(lean=16, lh=(-.11, 1.19, .75), work=aim((.1, -.1, 1), (.75, .65, 0)), look=(4, 20))
    lift = feed(lean=12, lh=(-.13, 1.23, .68), work=aim((.14, -.02, 1), (-.5, .85, 0)), look=(-3, 12), twist=6)
    work("fire", "fire", [(0, feed), (14, poke), (28, lift), (42, feed)], [(14, "embers", (140.6, 1.15, 178.2))], True)
    work("fire_out", "fire", [(0, feed), (12, ready(look=(-6, 20), lean=5)), (24, carry)])
    walk("fire_anvil", "fire", "anvil", carry, carry)

    # anvil: the blade lies along it, tip away from his left hand; the hammer comes down near the tip
    lay = dict(lean=13, push=.03, lh=(-.47, 1.04, .82), work=aim((.95, 0, .42), (-.42, 0, .95)), look=(8, 30))
    up = carry(**lay)(rh=(.48, 1.97, .5), ham=aim((-.1, 1, -.25), (0, -.25, -1)), twist=11, side=3, look=(8, 27))
    hit = carry(**lay)(lean=17, rh=(.22, 1.3, .77), ham=aim((-.12, -.04, 1), (0, 1, .04)), twist=-5, sink=.025, look=(9, 33))
    rest = hit(lean=14, rh=(.27, 1.47, .74), ham=aim((-.1, .25, 1), (0, 1, -.25)), twist=0, sink=0)
    AT = (142.47, 1.1, 175.48)
    pick = carry(lean=4, rh=(.5, 1.12, .12), ham=aim((-.05, .1, 1), (0, 1, -.1)), lh=(-.45, 1.1, .4), look=(4, 16))
    work("anvil_in", "anvil", [(0, carry), (6, pick), (14, rest(lh=(-.47, 1.22, .72), work=aim((.9, .12, .6), (-.4, .5, .6)))), (22, rest), (34, up)], [(22, "set", AT)])
    work("strike", "anvil", [(0, up), (4, hit, "hit"), (8, rest, "out"), (18, up)], [(4, "clang", AT)], True)
    # a light tap while he turns the blade over
    flip = dict(work=aim((.95, .1, .42), (.1, 1, 0)), lh=(-.47, 1.12, .8))
    back = dict(work=aim((.95, 0, .42), (-.42, 0, .95)))
    tap = hit(lean=14, sink=0, twist=0)
    work("turn", "anvil", [(0, up), (8, rest(**flip)), (14, rest(**back)), (18, tap, "hit"), (22, rest(rh=(.25, 1.42, .75)), "out"), (26, tap, "hit"), (30, rest, "out"), (40, up)],
         [(18, "tap", AT), (26, "tap", AT)])
    work("anvil_out", "anvil", [(0, up), (12, rest(lean=10)), (18, rest(lean=8, rh=(.46, 1.2, .55), ham=aim((-.05, .1, 1), (0, 1, -.1)), lh=(-.4, 1.2, .62), work=aim((.6, .4, 1), (-.3, .8, .2)), look=(0, 18))), (26, pick), (34, carry)])
    walk("anvil_fire", "anvil", "fire", carry, carry)
    walk("anvil_water", "anvil", "water", carry, carry)

    # cauldron: straight down into the water, a swirl, and out to look at it
    above = carry(lean=8, look=(-4, 22), lh=(-.2, 1.78, .62), work=aim((.05, -1, .22), (0, .2, 1)), twist=8)
    dip = above(lean=20, look=(-4, 38), lh=(-.12, 1.42, .78), work=aim((.02, -1, .06), (0, .06, 1)), sink=.02)
    swirl = [dip(lh=dip.lh + np.array([a, b, c]), work=aim((-a, -1, .06 - c), (0, .06, 1))) for a, b, c in ((.07, .03, 0), (0, 0, .05), (-.06, .03, .01))]
    see = carry(lean=2, look=(-10, 4), lh=(-.2, 1.46, .55), work=aim((.35, .85, .5), (.9, -.3, 0)), twist=4)
    see2 = see(work=aim((.35, .85, .5), (-.1, -.5, 1)), look=(-12, 2), lh=(-.2, 1.49, .55))
    across = carry(lean=5, look=(-4, 16), lh=(-.3, 1.55, .45), work=aim((.9, -.1, .45), (0, .3, 1)), twist=4)
    W = (137.5, .6, 172.5)
    work("water", "water", [(0, carry), (9, across), (18, above), (24, dip, "in"), (32, swirl[0]), (40, swirl[1]), (48, swirl[2]), (56, dip), (70, above),
                            (84, see), (98, see2), (108, carry)], [(22, "quench", W), (32, "steam", W), (42, "steam", W), (64, "drip", W)])
    # hang the hammer on the belt on the way out
    grip = carry(rh=(.49, .74, .03), ham=BELT)
    work("holster", "water", [(0, carry), (10, grip), (12, grip(belt=1)), (20, free)], [(10, "belt", (138.4, .8, 172.1))])
    walk("water_stone", "water", "stone", free, free)

    # grindstone: both hands on the blade, edge to the wheel, back and forth
    G = (143.0, 1.42, 172.5)
    def grind(x, tilt=0, lean=12, **kw):
        return free(lean=lean, look=(x * 30, 26), lh=(-.42 + x, 1.4, .86), work=aim((1, tilt, .02), (0, .35, 1)), rh=(.5 + x, 1.4, .86), twist=-x * 22, shift=x * .25, push=.02, **kw)
    off = lambda p: p(lh=p.lh + np.array([0, .05, -.13]), rh=p.rh + np.array([0, .05, -.13]), lean=8)
    work("stone_in", "stone", [(0, free), (14, off(grind(0))), (22, grind(0))])
    work("stone", "stone", [(0, grind(0)), (10, grind(.15)), (30, grind(-.15)), (40, grind(0))],
         [(t, "grind" if t == 4 else "sparks", G) for t in range(4, 41, 4)], True)
    edge = free(lean=0, look=(-8, 6), lh=(-.16, 1.46, .55), work=aim((.8, .5, .3), (-.3, .2, .9)), rh=(.36, 1.0, .3), twist=5)
    flat = edge(work=aim((.35, .95, .25), (-.5, 0, 1)), look=(-10, -2), lh=(-.2, 1.5, .52))
    work("stone_out", "stone", [(0, grind(0)), (8, off(grind(0))), (24, edge), (38, edge(look=(-6, 9), work=aim((.8, .44, .3), (-.3, .9, .3)))), (52, flat), (66, flat(look=(-4, 2))), (78, free)])
    walk("stone_shelf", "stone", "shelf", free, free, [(142.55, 173.9), (143.4, 174.45)])

    # shelf: the blade goes in, the next bar comes out, and the hammer off the belt
    reach = free(lean=34, look=(2, 34), lh=(.02, .72, .86), work=aim((.5, -.12, 1), (0, 1, 0)), sink=.12, twist=14, push=-.06, rh=(.46, .8, .16))
    near = reach(lean=22, lh=(-.16, .95, .66), work=aim((.35, -.1, 1), (0, 1, 0)), sink=.04)
    work("shelf", "shelf", [(0, free), (14, near), (24, reach), (30, reach(lh=(.04, .7, .88))), (44, near), (58, free(look=(-6, 16)))],
         [(26, "swap", (144.5, .6, 173.6))])
    take = free(rh=(.49, .74, .03), ham=BELT)
    work("unholster", "shelf", [(0, free(look=(-6, 16))), (10, take), (12, take(belt=0)), (22, carry)], [(12, "belt", (144.5, .8, 174.5))])
    walk("shelf_fire", "shelf", "fire", carry, carry, [(143.3, 174.05), (141.6, 174.0), (140.7, 175.2)])


# the order of it all, for checking (src/npc/blacksmith.tc plays it, with the repeats varied)
ROUTINE = ["fire_in", "fire", "fire_out", "fire_anvil", "anvil_in", "strike", "turn", "anvil_out", "anvil_fire",
           "fire_in", "fire", "fire_out", "fire_anvil", "anvil_in", "strike", "turn", "anvil_out", "anvil_water", "water", "holster",
           "water_stone", "stone_in", "stone", "stone_out", "stone_shelf", "shelf", "unholster", "shelf_fire"]


# ------------------------------------------------------------------ output ---
def fmt(x, places):
    s = f"{x:.{places}f}".rstrip("0").rstrip(".") if places else f"{x:.0f}"
    return "0" if s in ("-0", "") else s


def text(k, at, M):
    v = at - np.array([ORIGIN[0], 0, ORIGIN[2]])
    if k <= 5: v = v - np.array([0, 1024 * (k or 6), 0])
    if k == 8: return ",".join(["8"] + [fmt(c, 3) for c in v])
    q = to_q(M)
    if q[0] < 0: q = -q
    s = math.sqrt(max(0, 1 - q[0] ** 2))
    angle = math.degrees(2 * math.acos(min(1, q[0])))
    axis = (0, 1, 0) if s < 1e-4 else q[1:] / s
    return ",".join([str(k)] + [fmt(c, 3) for c in v] + [fmt(c, 4) for c in axis] + [fmt(angle, 1)])


def frames_of(name):
    """The clip's frames as text. A clip's first frame is where the one
    before it ended, so it is left out (a loop ends on it too)."""
    frames, events, _ = CLIPS[name]
    out, last = [], {k: text(k, *frames[0][k]) for k in range(9)}
    for i, f in enumerate(frames[1:], 1):
        parts = []
        for k in range(9):
            t = text(k, *f[k])
            if t != last[k]: parts.append(t); last[k] = t
        for t, what, at in events:
            if min(len(frames) - 1, math.ceil(t / STEP) + 1) == i:
                v = np.array(at, float) - np.array([ORIGIN[0], 0, ORIGIN[2]])
                parts.append(",".join(["e", what] + [fmt(c, 2) for c in v]))
        out.append(";".join(parts))
    return out


def main():
    build()
    for (clip, k), (miss, gap) in sorted(WORST.items()):
        if miss > .02: print(f"  {clip}: {'right' if k == 2 else 'left'} hand misses by {miss:.2f} (gap {gap:+.2f})")
    first = CLIPS[ROUTINE[0]][0][0]
    out = ["// Generated by tools/gen_blacksmith.py; don't edit.", "",
           "/** Where the blacksmith's displays stand. */", "function smithOrigin(): loc {",
           f"    return loc({ORIGIN[0]}, {fmt(ORIGIN[1], 1)}, {ORIGIN[2]}, 0, 0);", "}", "",
           "/** The pose his routine starts in, every part in it. */", "function smithStart(): str {",
           '    return "' + ";".join(text(k, *first[k]) for k in range(9)) + '";', "}"]
    total = 0
    for name in CLIPS:
        fr = frames_of(name)
        size = sum(len(f) + 8 for f in fr)
        total += size
        assert size < MAX_BYTES, (name, size)
        out += ["", f"/** {name}: {len(fr) * STEP} ticks. */", f"function smith_{name}(): list[str] {{", "    return ["] + [f'        "{f}",' for f in fr] + ["    ];", "}"]
    out += ["", "/** Frames of one of the blacksmith's clips (see tools/gen_blacksmith.py). */", "function smithFrames(name: str): list[str] {"]
    for name in CLIPS:
        out += [f'    if (name == "{name}") {{', f"        return smith_{name}();", "    }"]
    out += ["    line none: list[str] = [];", "    return none;", "}"]
    OUT.write_text("\n".join(out) + "\n")
    print(f"{OUT.name}: {len(CLIPS)} clips, {sum(len(c[0]) - 1 for c in CLIPS.values()) * STEP} ticks, {total} bytes")


if __name__ == "__main__":
    main()
