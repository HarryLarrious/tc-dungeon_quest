#!/usr/bin/env python3
# Procedural terrain for the whole 300x300 Mega plot (dungeon-crawler spawn).
#
# Layout (x = west -> east, z = north -> south):
#   * open ocean on the west edge, sandy coast, a rolling grass valley
#   * a horseshoe of snow-capped peaks, ridges and gullies: it runs along the north edge,
#     curves around the east (back) end, and returns along the south edge.
#     Both arms taper down and sink into the ocean in the west.
#   * summits and saddles are hand-placed (RIDGE); spurs run down from each one
#   * three flat building pads (plaza, shop, blacksmith) levelled to y = L.
#     The buildings themselves are built in-game and captured with @send;
#     gen_spawnbuilds.py places those captures after this terrain.
#   * walkable 1-block rises get slab half-steps (jumping is being removed)
#
# It writes chunk files in the same layout tools/receiver.py stores, so
# tools/gen_spawnbuilds.py picks them up and rebuilds src/generated/spawnBuilds.tc.
#
# Usage: build_terrain.py [--token NAME] [--chunk N] [--seed N] [--y0 N] [--top N]
#                         [--sea N] [--preview]
#   --chunk N   sub-region edge (default 16 => 16x16x16 chunks, same as @send)
#   --y0 N      slab floor (default 44). Raise it to cut chunk count; the deep
#               ocean floor sits at sea-16, so keep y0 <= sea-20.
#   --top N     carve ceiling (default 192). Peaks are soft-capped just under it.
#   --sea N     sea surface height (default 64)
#   --preview   print an ASCII height map before writing
#   --no-pads   don't level the building pads
#
# Every column is written from the slab floor to the carve ceiling (solid ground,
# water up to sea level, air above), so the landform comes out the same
# regardless of the plot's existing terrain.

import os
import json
import gzip
import base64
import array
import math
import random
import argparse
from itertools import groupby

REPO = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))

W = 300                             # x extent (west -> east)
D = 300                             # z extent

ap = argparse.ArgumentParser()
ap.add_argument("--token", default="terrain-map")
ap.add_argument("--chunk", type=int, default=16)
ap.add_argument("--seed", type=int, default=1727)
ap.add_argument("--y0", type=int, default=44)
ap.add_argument("--top", type=int, default=192)
ap.add_argument("--sea", type=int, default=64)
ap.add_argument("--preview", action="store_true")
ap.add_argument("--no-pads", action="store_true")
args = ap.parse_args()

cs = max(2, args.chunk)
seed = args.seed
Y0 = args.y0                        # slab floor
TOP = args.top                      # carve ceiling
SEA = args.sea                      # sea surface height
if TOP < SEA + 100:
    raise SystemExit(f"--top {TOP} is too low for the mountains (need >= sea+100 = {SEA + 100})")
if Y0 > SEA - 20:
    raise SystemExit(f"--y0 {Y0} is too high: the ocean floor reaches sea-16 (need <= {SEA - 20})")
YB = TOP - Y0 + 1

# ------------------------------------------------------------------ palette
_ids = []
for _f in ("block_ids.json", "item_ids.json"):
    _p = os.path.expanduser(f"~/Projects/mcp_servers/terracotta/compiler/src/data/{_f}")
    if os.path.exists(_p):
        _ids += list(json.load(open(_p)))
VALID = set(_ids) or None
# The server is newer than the compiler's id list: wool slabs exist in-game
# (an in-game capture of the shop contains red_wool_slab).
if VALID is not None:
    VALID |= {f"{c}_wool_slab" for c in ("white", "red", "green", "lime")}
    # poplar wood set (in-game captures contain stripped_poplar_wood, poplar_trapdoor, ...)
    VALID |= {"poplar_log", "poplar_wood", "red_poplar_leaves", "orange_poplar_leaves", "yellow_poplar_leaves"}
if VALID is None:
    print("warning: terracotta block id lists not found, skipping name validation")

PALETTE = []
_IDX = {}


def block(name):
    if VALID is not None and name.split("|")[0] not in VALID:
        raise SystemExit(f"unknown block name in palette: {name}")
    if name not in _IDX:
        _IDX[name] = len(PALETTE)
        PALETTE.append(name)
    return _IDX[name]


AIR = block("air")                  # must be index 0 (empty-chunk test relies on it)
WATER = block("water")
# natural ground only: no cobblestone / polished blocks in the landscape
GRASS = block("grass_block")
DIRT = block("dirt")
COARSE = block("coarse_dirt")
MOSS = block("moss_block")
SAND = block("sand")
SANDSTONE = block("sandstone")
GRAVEL = block("gravel")
CLAY = block("clay")
SNOW = block("snow_block")
# rock strata (the canyon walls are banded from these)
STONE = block("stone")
ANDESITE = block("andesite")
TUFF = block("tuff")
GRANITE = block("granite")
DIORITE = block("diorite")
CALCITE = block("calcite")
DEEPSLATE = block("deepslate")
# plants (always placed on TOP of the ground, never instead of it)
SHORT_GRASS = block("short_grass")
FERN = block("fern")
BUSH = block("bush")
DANDELION = block("dandelion")
POPPY = block("poppy")
KELP = block("kelp")
SEAGRASS = block("seagrass")
# half-steps so players can walk up 1-block rises without jumping
GRASS_SLAB = block("green_wool_slab")
SAND_SLAB = block("smooth_sandstone_slab")
# trees: poplar logs + autumn poplar leaves. Leaves are persistent, since the
# builds are placed without block updates and would otherwise decay.
LOG_Y = block("poplar_log|axis=y")
LOG_X = block("poplar_log|axis=x")
LOG_Z = block("poplar_log|axis=z")
WOOD = block("poplar_wood|axis=y")                          # bark on every side: trunks and limbs
LEAVES = [block(f"{c}_poplar_leaves|persistent=true") for c in ("red", "orange", "yellow")]
# waterfall + river. Builds go in without block updates, so the falling water
# stays exactly as placed; level=8 is falling water (renders as a cascade).
FALLING = block("water|level=8")
MOSSY_COBBLE = block("mossy_cobblestone")
LILY = block("lily_pad")
CANE = block("sugar_cane")
VINE = block("vine|east=true")                              # hangs on the block to its east
# scatter: rocks, fallen logs, bushes, flowers, tall foliage, leaf litter
COBBLE = block("cobblestone")
MOSS_CARPET = block("moss_carpet")
MUSHROOMS = [block("brown_mushroom"), block("red_mushroom")]
AZALEA = block("azalea_leaves|persistent=true")
AZALEA_FLOWER = block("flowering_azalea_leaves|persistent=true")
BERRIES = block("sweet_berry_bush|age=3")
FLOWERS = [block(n) for n in ("allium", "cornflower", "oxeye_daisy", "azure_bluet", "dandelion", "poppy")]
DIRS = ("north", "east", "south", "west")
WILDFLOWERS = [block(f"wildflowers|flower_amount={a},facing={f}") for a in (2, 3, 4) for f in DIRS]
LITTER = [block(f"leaf_litter|segment_amount={a},facing={f}") for a in (1, 2, 3, 4) for f in DIRS]
TALL = [(block("tall_grass|half=lower"), block("tall_grass|half=upper")),
        (block("large_fern|half=lower"), block("large_fern|half=upper"))]


# -------------------------------------------------------------------- noise
def h2(x, z, s):
    """Hash-based lattice value in [0,1]."""
    h = (x * 374761393 + z * 668265263 + s * 144665) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h ^= h >> 16
    return (h & 0x7FFFFFFF) / 0x7FFFFFFF


def ss(t):
    """Clamped smoothstep."""
    t = 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
    return t * t * (3.0 - 2.0 * t)


def _vnoise(fx, fz, s):
    ix, iz = math.floor(fx), math.floor(fz)
    u, v = fx - ix, fz - iz
    u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    a = h2(ix, iz, s) * (1 - u) + h2(ix + 1, iz, s) * u
    b = h2(ix, iz + 1, s) * (1 - u) + h2(ix + 1, iz + 1, s) * u
    return a * (1 - v) + b * v


# each octave is rotated + offset so the lattice axes don't show as grid creases
_ROT = [(math.cos(a), math.sin(a)) for a in (0.0, 0.9, 1.9, 2.8, 3.7, 4.6)]


def fbm(x, z, s, scale, octaves, gain=0.5):
    total = norm = 0.0
    amp = 1.0
    freq = 1.0 / scale
    for o in range(octaves):
        c, sn = _ROT[o % len(_ROT)]
        total += amp * _vnoise((x * c - z * sn) * freq + o * 31.7,
                               (x * sn + z * c) * freq + o * 17.3, s + o * 131)
        norm += amp
        amp *= gain
        freq *= 2.0
    return total / norm


def ridged(x, z, s, scale, octaves):
    """Ridged multifractal: sharp spines and crests."""
    total = norm = 0.0
    amp = 1.0
    freq = 1.0 / scale
    for o in range(octaves):
        c, sn = _ROT[o % len(_ROT)]
        n = _vnoise((x * c - z * sn) * freq + o * 31.7,
                    (x * sn + z * c) * freq + o * 17.3, s + o * 131)
        total += amp * (1 - abs(2 * n - 1)) ** 2
        norm += amp
        amp *= 0.5
        freq *= 2.0
    return total / norm


def terrace(m, step=8.0, strength=0.7):
    """Flatten a height into ledges with steep risers between them."""
    f, r = divmod(m, step)
    t = ss((r / step - 0.30) / 0.40)
    return m * (1 - strength) + (f + t) * step * strength


# ------------------------------------------------------------ mountain spine
# Horseshoe: north arm (west -> east), around the east end, south arm back west.
# The arms start in the ocean; the mountain envelope fades to nothing there.
_north = [(20, 46), (90, 42), (160, 40), (215, 55), (250, 98), (258, 150)]
SPINE = _north + [(x, D - 1 - z) for x, z in reversed(_north[:-1])]
SEGS = []
for (ax, az), (bx, bz) in zip(SPINE, SPINE[1:]):
    dx, dz = bx - ax, bz - az
    SEGS.append((ax, az, dx, dz, dx * dx + dz * dz))


def spine_query(x, z):
    """Distance to the spine and the spine's x at the nearest point."""
    best = 1e18
    sx = 0.0
    for ax, az, dx, dz, l2 in SEGS:
        px, pz = x - ax, z - az
        t = (px * dx + pz * dz) / l2
        t = 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
        qx, qz = px - t * dx, pz - t * dz
        d2 = qx * qx + qz * qz
        if d2 < best:
            best = d2
            sx = ax + t * dx
    return math.sqrt(best), sx


WS = 9.0                            # cliff run: ~90 blocks of rise over ~9 blocks = canyon wall
CAP = TOP - 14                      # soft ceiling so peaks stay pointy instead of flat-topped

# --------------------------------------------------------- building pads (plot x,z)
# Flat sites on the valley floor for the in-game buildings: spawn plaza + statue
# in the middle, shop north of it, blacksmith south of it. Each pad is levelled
# to L and blended into the surrounding hills.
L = SEA + 7                         # ground level of every pad (top block is at y = L)
PX, PZ = 140, 150                   # plaza + statue centre
STALL = (140, 128)                  # market stall centre (front faces south, to the plaza)
SMITH = (140, 174)                  # blacksmith centre (open side faces north, to the plaza)
PADS = [("c", PX, PZ, 13), ("r", STALL[0], STALL[1], 6, 6), ("r", SMITH[0], SMITH[1], 8, 7)]
PAD_BLEND = 9.0


def pad_weight(x, z):
    """1 on a building pad, fading to 0 over PAD_BLEND blocks."""
    w = 0.0
    for p in PADS:
        if p[0] == "c":
            dd = max(0.0, math.hypot(x - p[1], z - p[2]) - p[3])
        else:
            dd = math.hypot(max(0, abs(x - p[1]) - p[3]), max(0, abs(z - p[2]) - p[4]))
        if dd < PAD_BLEND:
            w = max(w, 1 - ss(dd / PAD_BLEND))
    return w

# wizard tower site: flat ground at its own level, blended into the slope
TOWER = (216, 128)
TOWER_L = 81
TOWER_FLAT, TOWER_BLEND = 9.0, 8.0


def tower_weight(x, z):
    d = math.hypot(x - TOWER[0], z - TOWER[1]) - TOWER_FLAT
    return 1.0 if d <= 0 else (1 - ss(d / TOWER_BLEND)) if d < TOWER_BLEND else 0.0


# ---------------------------------------------------------------- heightmap
height = array.array("h", [0] * (W * D))
GROUND = [(0.0, 0.0)] * (W * D)                              # (ground without the wall, wall height) per column

for z in range(D):
    for x in range(W):
        # --- ocean -> coast -> valley floor
        xw = x + (fbm(x, z, seed + 2, 50, 3) - 0.5) * 34      # wobbly coastline
        shelf = ss((xw - 18) / 62.0)                          # deep sea ramps to dry land
        land = ss((xw - 52) / 40.0)                           # no hills out in the water
        base = (SEA - 16 + 22 * shelf
                + (fbm(x, z, seed, 46, 4) - 0.5) * 16 * land
                + (fbm(x, z, seed + 9, 13, 2) - 0.5) * 5 * land)

        # --- horseshoe mountains
        mtn = foot = 0.0
        d, sx = spine_query(x, z)
        if d < 130:
            env = ss((sx - 24) / 116.0)                       # 0 in the ocean -> 1 by x ~ 140
            dw = max(0.0, d + (fbm(x, z, seed + 5, 38, 3) - 0.5) * 30)   # ragged wall line
            wc = 15 + 11 * fbm(x, z, seed + 6, 90, 2)         # half-width of the massif
            foot = 12 * env * (1 - ss((dw - wc) / (WS + 45)))  # low foothills at the base
            prof = 1 - ss((dw - wc) / WS)                     # near-vertical face
            if env > 0 and prof > 0:
                n1 = fbm(x, z, seed + 7, 70, 3)
                rg = ridged(x, z, seed + 3, 30, 4)
                boost = 1 + 0.22 * math.exp(-((z - 150) ** 2) / 6050.0) * ss((x - 180) / 60.0)
                m = env * (58 + 34 * n1) * (0.6 + 0.7 * rg) * boost * prof
                if m > 4:
                    m = terrace(m)
                mtn = m

        h = base + foot + mtn
        GROUND[z * W + x] = (base + foot, mtn)
        if not args.no_pads:
            pw = pad_weight(x, z)
            if pw > 0:
                h = h * (1 - pw) + L * pw                   # level the building sites
        tw = tower_weight(x, z)
        if tw > 0:
            h = h * (1 - tw) + TOWER_L * tw
        if h > CAP:
            h = CAP + 14 * (1 - math.exp(-(h - CAP) / 14.0))
        height[z * W + x] = max(Y0 + 1, min(TOP - 1, int(round(h))))


# ------------------------------------------------------- training yard site
# A clearing in the grove south-east of the pond, marked in-game on a
# screenshot: levelled to the median ground there and blended out over a
# ragged rim.
TRAIN = (144, 214)
TRAIN_CLEAR_TREES = {(130, 196), (139, 204),                 # already gone in-game; the path runs through here
                     (139, 212), (152, 209)}                  # stood in the new clearing
TRAIN_FLAT, TRAIN_BLEND = 8.0, 6.0
_hs = sorted(height[(TRAIN[1] + dz) * W + TRAIN[0] + dx] for dz in range(-8, 9) for dx in range(-8, 9)
             if math.hypot(dx, dz) <= 8)
TRAIN_L = _hs[len(_hs) // 2]


def train_weight(x, z):
    d = math.hypot(x - TRAIN[0], z - TRAIN[1]) + (h2(x, z, seed + 450) - 0.5) * 2.0 - TRAIN_FLAT
    return 1.0 if d <= 0 else (1 - ss(d / TRAIN_BLEND)) if d < TRAIN_BLEND else 0.0


for z in range(TRAIN[1] - 16, TRAIN[1] + 17):
    for x in range(TRAIN[0] - 16, TRAIN[0] + 17):
        w = train_weight(x, z)
        if w > 0:
            i = z * W + x
            height[i] = int(round(height[i] * (1 - w) + TRAIN_L * w))


# ------------------------------------------------------------ waterfall + river
# A stream runs off the east wall's cliff top, drops as a waterfall into a pond
# in the valley, and a river winds west from the pond to the ocean, passing
# north of the town. Water surfaces only ever step down downstream and always
# sit below the banks, so nothing floats.
water_top = array.array("h", [0] * (W * D))                 # water surface y per column, 0 = dry
bed_of = {}                                                 # column -> bed material


def find_falls():
    """Steepest spot on the inner (west) face of the east wall, z 88..118:
    (score, last valley column, first cliff-top column, z)."""
    best = None
    for z in range(88, 119):
        foot = None
        for x in range(170, W - 20):
            hh = height[z * W + x]
            if hh <= SEA + 14:
                foot = x
            elif hh >= SEA + 40 and foot is not None:
                score = (hh - height[z * W + foot]) / (x - foot)
                if best is None or score > best[0]:
                    best = (score, foot, x, z)
                break
    return best


_falls = find_falls()
FALLS = None
if _falls is not None:
    _, foot_x, top_x, fz = _falls
    PCX, PCZ = foot_x - 5, fz                               # pond centre, out in the valley
    PR = 6.5
    rim = [height[(PCZ + dz) * W + PCX + dx] for dz in range(-9, 10) for dx in range(-9, 10)
           if math.hypot(dx, dz) <= PR + 2.5]
    WP = min(rim) - 1                                        # pond surface below the lowest rim

    # --- river centreline: march west from the pond, meandering, to the sea
    rng_r = random.Random(seed + 404)
    pts = []
    x, z = float(PCX - PR + 1), float(PCZ)
    amp, wl = 11.0, rng_r.uniform(48, 64)
    phase = rng_r.uniform(0, 2 * math.pi)
    z_end = 96.0
    x0 = x
    while x > 8:
        s_ = (x0 - x) / (x0 - 8)
        zc = PCZ + (z_end - PCZ) * s_ + amp * math.sin((x0 - x) / wl * 2 * math.pi + phase) * min(1, s_ * 4)
        zc += (fbm(x, 0, seed + 405, 18, 2) - 0.5) * 8
        zc = max(76.0, min(104.0, zc))                       # off the north wall, clear of the town
        pts.append((x, zc))
        x -= 0.5
    # smooth so bends are round
    for _ in range(6):
        pts = [pts[0]] + [(pts[k][0], (pts[k - 1][1] + 2 * pts[k][1] + pts[k + 1][1]) / 4)
                          for k in range(1, len(pts) - 1)] + [pts[-1]]

    # water level per sample: never rises downstream, stays a block under the
    # lowest ground near the channel, and is sea level once it reaches the coast
    levels = []
    lv = WP
    for k, (px, pz) in enumerate(pts):
        hw = 1.6 + 2.2 * (k / len(pts))                      # 3 wide at the pond, ~7 at the mouth
        low = min(height[int(round(pz + dz)) * W + int(round(px + dx))]
                  for dz in (-hw - 1, 0, hw + 1) for dx in (-1, 0, 1))
        lv = max(SEA, min(lv, low - 1))
        levels.append((lv, hw))

    # stamp channel + banks: nearest sample decides each column
    near = {}
    for (px, pz), (lv, hw) in zip(pts, levels):
        rr = int(hw + 13)
        for dz in range(-rr, rr + 1):
            for dx in range(-rr, rr + 1):
                cx_, cz_ = int(round(px)) + dx, int(round(pz)) + dz
                if not (0 <= cx_ < W and 0 <= cz_ < D):
                    continue
                d = math.hypot(cx_ - px, cz_ - pz)
                d += (h2(cx_, cz_, seed + 406) - 0.5) * 0.8   # ragged banks
                k = cz_ * W + cx_
                if k not in near or d < near[k][0]:
                    near[k] = (d, lv, hw)
    for k, (d, lv, hw) in near.items():
        if d <= hw:
            depth = 1 + int(2 * (1 - (d / hw) ** 2) + 0.5)
            if height[k] > lv - depth:
                height[k] = lv - depth
            if lv > SEA:                                    # at sea level the ocean fill covers it
                water_top[k] = lv
        elif d <= hw + 12:
            # river valley sides: ease from the waterline up to the old ground,
            # never steeper than ~1 block per block, so no bare cut banks
            cap = lv + int((d - hw) * 0.8 + 0.5)               # flush with the water at the edge
            if height[k] > cap:
                height[k] = cap

    # --- pond: ragged round basin, deepest in the middle, gentle banks
    for dz in range(-12, 13):
        for dx in range(-12, 13):
            cx_, cz_ = PCX + dx, PCZ + dz
            k = cz_ * W + cx_
            d = math.hypot(dx, dz) + (fbm(cx_, cz_, seed + 407, 4, 2) - 0.5) * 3
            if d <= PR:
                bed = WP - 1 - int(3 * (1 - (d / PR) ** 2) + 0.5)
                height[k] = min(height[k], bed)
                water_top[k] = WP
            elif d <= PR + 5:
                cap = WP + int((d - PR) * 0.8 + 0.5)            # flush with the water at the edge
                if height[k] > cap:
                    height[k] = cap

    # --- gorge cut into the cliff behind the pond, ending at the falls
    FZ0, FZ1 = fz - 1, fz + 1                                 # 3 wide
    fx = top_x - 1                                            # the falls hug the cliff-top column
    T = min(height[z_ * W + top_x] for z_ in range(FZ0, FZ1 + 1))   # lip of the falls
    for x_ in range(PCX, fx + 1):
        for z_ in range(FZ0, FZ1 + 1):
            k = z_ * W + x_
            if height[k] > WP - 1:
                height[k] = WP - 1
            water_top[k] = WP
        for z_ in (FZ0 - 1, FZ1 + 1):                         # ragged gorge mouth
            k = z_ * W + x_
            if h2(x_, z_, seed + 408) < 0.5 and height[k] > WP + 2 and x_ < fx - 2:
                height[k] = WP + 2

    # --- stream on the cliff top feeding the falls (stops where the ground dips)
    stream = []
    for x_ in range(top_x, min(W - 3, top_x + 14)):
        cz_ = fz + int(round(math.sin((x_ - top_x) / 4.0) * 1.2)) if x_ > top_x else fz
        zs = range(FZ0, FZ1 + 1) if x_ == top_x else (cz_, cz_ + 1)
        if min(height[z_ * W + x_] for z_ in zs) < T or min(height[z_ * W + x_] for z_ in (min(zs) - 1, max(zs) + 1)) < T:
            break
        for z_ in zs:
            k = z_ * W + x_
            height[k] = T - 1
            water_top[k] = T
            bed_of[k] = GRAVEL
        stream.append((x_, cz_))
    FALLS = (fx, FZ0, FZ1, WP, T)
    print(f"waterfall at x={fx}, z={FZ0}..{FZ1}: drops {T - WP} blocks into a pond "
          f"at x={PCX}, z={PCZ} (surface y={WP}); river {len(pts) // 2} blocks to the sea")

# ---------------------------------------------------------------- hollow ponds
# Low hollows inland (ground within a block of sea level, not connected to the
# ocean) would otherwise come out as odd patches of beach sand. Fill each one
# with a small pond instead: surface one below the surrounding ground, bed
# deepening towards the middle.
from collections import deque
low = bytearray(1 if (height[i] <= SEA + 1 and not water_top[i]) else 0 for i in range(W * D))
seen = bytearray(W * D)
q = deque(i for i in range(W * D) if height[i] < SEA and i % W < 5)   # the ocean, from the west edge
for i in q:
    seen[i] = 1
while q:
    i = q.popleft()
    x, z = i % W, i // W
    for j in ((i - 1) if x else -1, (i + 1) if x < W - 1 else -1, (i - W) if z else -1, (i + W) if z < D - 1 else -1):
        if j >= 0 and not seen[j] and (low[j] or height[j] < SEA):
            seen[j] = 1
            q.append(j)
coastal = bytes(seen)                                       # low ground that reaches the ocean: beaches
n_hollows = 0
for start in range(W * D):
    if not low[start] or seen[start]:
        continue
    comp = []
    q = deque([start])
    seen[start] = 1
    while q:
        i = q.popleft()
        comp.append(i)
        x, z = i % W, i // W
        for j in ((i - 1) if x else -1, (i + 1) if x < W - 1 else -1, (i - W) if z else -1, (i + W) if z < D - 1 else -1):
            if j >= 0 and not seen[j] and low[j]:
                seen[j] = 1
                q.append(j)
    comp_set = set(comp)
    surface = SEA + 1
    # distance to the hollow's edge, so the bed deepens towards the middle
    dist = {i: 0 for i in comp if any(n not in comp_set for n in (i - 1, i + 1, i - W, i + W))}
    q = deque(dist)
    while q:
        i = q.popleft()
        for n in (i - 1, i + 1, i - W, i + W):
            if n in comp_set and n not in dist:
                dist[n] = dist[i] + 1
                q.append(n)
    for i in comp:
        x, z = i % W, i // W
        depth = 1 + min(2, dist.get(i, 0) // 2) + (1 if h2(x, z, seed + 420) < 0.2 and dist.get(i, 0) > 1 else 0)
        height[i] = min(height[i], surface - depth)
        water_top[i] = surface
    # ease the banks: ground flush with the water at the edge, rising a block
    # per step outward, so there's no dirt lip round the pond
    ring = {}
    q = deque()
    for i in comp:
        for n in (i - 1, i + 1, i - W, i + W):
            if 0 <= n < W * D and n not in comp_set and n not in ring:
                ring[n] = 1
                q.append(n)
    while q:
        i = q.popleft()
        if ring[i] >= 3:
            continue
        for n in (i - 1, i + 1, i - W, i + W):
            if 0 <= n < W * D and n not in comp_set and n not in ring:
                ring[n] = ring[i] + 1
                q.append(n)
    for i, step in ring.items():
        if not water_top[i]:
            height[i] = min(height[i], surface + step - 1)
    n_hollows += 1
if n_hollows:
    print(f"{n_hollows} inland hollow(s) filled as ponds")

# --------------------------------------------------------------- mountains
# The horseshoe's real shape. The wall computed above only lays out the valley,
# the waterfall and the caves; here it is replaced by mountains built the way a
# person would: hand-placed summits and saddles (RIDGE), spurs running down from
# every summit to the valley and the outer side, gullies left between the spurs,
# then grassy foothills. Detail comes from the skeleton, not per-column noise.
# The waterfall cliff, the ledge cave, the tower site and the river banks keep
# the ground they already have (keep_weight).
RIDGE = [                                                   # (x, z, crest height), west -> round -> west
    # north arm: a low headland, then one long massif with its top set off-centre
    (20, 46, 56), (40, 41, 84), (56, 44, 92), (74, 38, 104), (96, 32, 133), (110, 35, 128),
    (128, 30, 143), (150, 33, 139), (166, 28, 161), (180, 31, 168), (196, 38, 150),
    # the gap above the waterfall side, then the big eastern massif: twin tops and a long shoulder
    (214, 46, 126), (232, 60, 138), (249, 80, 160), (257, 98, 157), (262, 120, 172), (267, 138, 187),
    (264, 154, 178), (258, 172, 158), (262, 190, 152),
    # south arm: a notch, a blunt block of a mountain, a long falling ridge to the sea
    (250, 212, 124), (238, 232, 147), (224, 248, 169), (206, 256, 166), (188, 263, 148), (166, 264, 142),
    (146, 268, 119), (124, 266, 126), (100, 261, 121), (80, 265, 99), (58, 258, 88), (38, 260, 72), (20, 253, 56)]
SLOPE_MAIN, SLOPE_SPUR = 2.6, 2.4                          # blocks down per block away from a crest


def spine_side(x, z):
    """+1 on the valley side of the horseshoe, -1 outside."""
    best, side = 1e18, 1
    for ax, az, dx, dz, l2 in SEGS:
        px, pz = x - ax, z - az
        t = max(0.0, min(1.0, (px * dx + pz * dz) / l2))
        d2 = (px - t * dx) ** 2 + (pz - t * dz) ** 2
        if d2 < best:
            best, side = d2, 1 if dx * pz - dz * px > 0 else -1
    return side


def crest_lines():
    """Every ridge segment: (x0, z0, y0, x1, z1, y1, slope)."""
    rng = random.Random(seed + 600)
    out = []
    for a, b in zip(RIDGE, RIDGE[1:]):
        # the crest is broken up, not a straight line: it holds its height, then
        # steps down past knobs and notches, swinging from side to side
        n = 5
        hold = rng.choice((0.6, 0.8, 1.3, 1.7))
        tl = math.hypot(b[0] - a[0], b[1] - a[1])
        nx, nz = -(b[1] - a[1]) / tl, (b[0] - a[0]) / tl
        prev = a
        for j in range(1, n + 1):
            t = j / n
            w = rng.uniform(-3.5, 3.5) if j < n else 0.0
            y = a[2] + (b[2] - a[2]) * t ** hold + (rng.choice((-6, -4, -2, 1, 2, 4)) if j < n else 0)
            c = (a[0] + (b[0] - a[0]) * t + nx * w, a[1] + (b[1] - a[1]) * t + nz * w, y)
            out.append((*prev, *c, SLOPE_MAIN))
            prev = c
        # the broad body the crest stands on, so ridges aren't thin fins
        out.append((a[0], a[1], 64 + (a[2] - 64) * 0.78, b[0], b[1], 64 + (b[2] - 64) * 0.78, 1.7))
    for k in range(1, len(RIDGE) - 1):
        (x, z, y), p, q = RIDGE[k], RIDGE[k - 1], RIDGE[k + 1]
        summit = y > p[2] and y > q[2]
        tl = math.hypot(q[0] - p[0], q[1] - p[1])
        nx, nz = -(q[1] - p[1]) / tl, (q[0] - p[0]) / tl     # towards the valley
        for side in (1, -1):
            base_a = math.atan2(nz * side, nx * side)
            angs = (-0.6, 0.45) if summit and y > 145 else (rng.uniform(-0.5, 0.5),) if summit or rng.random() < 0.55 else ()
            for da in angs:
                a = base_a + da + rng.uniform(-0.18, 0.18)
                run = (y - 66) / rng.uniform(1.7, 2.3) * (1.0 if side > 0 else 1.1)
                n = max(3, int(run / 8))
                px, pz, py = x, z, y
                for j in range(1, n + 1):
                    t = j / n
                    a += rng.uniform(-0.28, 0.28)
                    cx_, cz_ = px + math.cos(a) * run / n, pz + math.sin(a) * run / n
                    cy = 64 + (y - 64) * (1 - t) ** 1.12 + (rng.uniform(1, 8) if j < n else -2)   # shoulders
                    cy = min(cy, py - 1)
                    out.append((px, pz, py, cx_, cz_, cy, SLOPE_SPUR + rng.uniform(-0.25, 0.35)))
                    # a short side rib off the shoulder, left or right
                    if 1 <= j < n and rng.random() < 0.75:
                        ra = a + rng.choice((-1, 1)) * rng.uniform(0.7, 1.1)
                        rl = (cy - 66) / 3.8
                        if rl > 4:
                            out.append((cx_, cz_, cy, cx_ + math.cos(ra) * rl, cz_ + math.sin(ra) * rl,
                                        cy - rl * 2.0, SLOPE_SPUR + 0.5))
                    px, pz, py = cx_, cz_, cy
    if FALLS is not None:                                   # the buttress the waterfall comes out of
        fx_, fz_, t_ = FALLS[0], (FALLS[1] + FALLS[2]) / 2, FALLS[4]
        out += [(253, 85, 164, fx_ + 16, fz_ - 2, t_ + 25, 2.2),
                (fx_ + 16, fz_ - 2, t_ + 25, fx_ + 4, fz_, t_ + 11, 1.7),
                (fx_ + 6, fz_, t_ + 12, fx_ - 1, fz_ - 13, t_ - 14, 1.9),
                (fx_ + 6, fz_, t_ + 12, fx_ + 5, fz_ + 14, t_ - 10, 1.9)]
    return out


# gently bent sampling positions, so crests and gullies aren't ruler-straight
_sf = [0.0] * (W * D)                                       # how steep the faces are here: blunt to sheer
_wx = [0.0] * (W * D)
_wz = [0.0] * (W * D)
for z in range(D):
    for x in range(W):
        _wx[z * W + x] = x + (fbm(x, z, seed + 610, 24, 2) - 0.5) * 11
        _wz[z * W + x] = z + (fbm(x, z, seed + 611, 24, 2) - 0.5) * 11
        _sf[z * W + x] = 0.62 + 0.85 * ss((fbm(x, z, seed + 615, 34, 2) - 0.25) / 0.5)
crag = [0.0] * (W * D)                                      # height of the mountain skeleton per column
for ax, az, ay, bx, bz, by, sl_ in crest_lines():
    R = (max(ay, by) - 60) / (sl_ * 0.6) + 7
    dx, dz = bx - ax, bz - az
    l2 = dx * dx + dz * dz or 1e-9
    for z in range(max(0, int(min(az, bz) - R)), min(D, int(max(az, bz) + R) + 1)):
        for x in range(max(0, int(min(ax, bx) - R)), min(W, int(max(ax, bx) + R) + 1)):
            i = z * W + x
            px, pz = _wx[i] - ax, _wz[i] - az
            t = (px * dx + pz * dz) / l2
            t = 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
            v = ay + (by - ay) * t - sl_ * _sf[i] * math.hypot(px - t * dx, pz - t * dz)
            if v > crag[i]:
                crag[i] = v

# distance from the river, its banks and the ponds
wet_d = [99.0] * (W * D)
q = deque()
for i in range(W * D):
    if water_top[i] and water_top[i] < SEA + 25:
        wet_d[i] = 0.0
        q.append(i)
while q:
    i = q.popleft()
    if wet_d[i] >= 30:
        continue
    x, z = i % W, i // W
    for j in ((i - 1) if x else -1, (i + 1) if x < W - 1 else -1, (i - W) if z else -1, (i + W) if z < D - 1 else -1):
        if j >= 0 and wet_d[j] > wet_d[i] + 1:
            wet_d[j] = wet_d[i] + 1
            q.append(j)


def keep(x, z):
    """(weight, height needed) where the laid-out ground must stay as it is. Old
    cliff above the needed height is not kept, only what the feature sits in."""
    out = (tower_weight(x, z), 0.0)
    n_ = (fbm(x, z, seed + 614, 9, 2) - 0.5) * 8
    if FALLS is not None:
        fx_, fz_ = FALLS[0], (FALLS[1] + FALLS[2]) / 2
        w = 1 - ss((math.hypot(x - max(fx_ - 14, min(fx_ + 13, x)), z - fz_) - 5) / 9)
        if w > out[0]:
            out = (w, FALLS[4] + 8 + n_)
    w = 1 - ss((math.hypot(x - 141, (z - 66) * 1.1) - 11) / 10)   # the ledge cave's ledge and mouth
    return (w, 98 + n_) if w > out[0] else out


mtn_col = bytearray(W * D)                                  # columns that belong to the new mountains
newh = [float(v) for v in height]
for z in range(D):
    for x in range(W):
        i = z * W + x
        g0, m_old = GROUND[i]
        if water_top[i] or (m_old <= 0 and crag[i] <= g0 - 8):
            continue
        r = crag[i]
        up = max(0.0, r - g0)
        if up > 0:
            # cliff bands: sheer steps with sloping benches between, on most faces,
            # dipping and swelling along the mountain instead of running level
            ml = ss((fbm(x, z, seed + 612, 40, 2) - 0.36) / 0.16)
            tilt = 0.14 * x + 0.10 * z + fbm(x, z, seed + 616, 30, 2) * 18
            r = r * (1 - ml) + (terrace(r + tilt, 17.0, 0.62) - tilt) * ml
            r += (fbm(x, z, seed + 613, 17, 2) - 0.5) * min(8.0, up * 0.25)
        # valley side: never past the old foot by more than a few blocks, never on the river
        d, sx = spine_query(x, z)
        if spine_side(x, z) > 0:
            dw = max(0.0, d + (fbm(x, z, seed + 5, 38, 3) - 0.5) * 30)
            inside = 15 + 11 * fbm(x, z, seed + 6, 90, 2) + WS - dw
            r = min(r, g0 + 2.6 * max(0.0, inside + 8))
        r = min(r, g0 + 2.2 * max(0.0, wet_d[i] - 9))
        g = g0 if m_old > 0.5 else float(height[i])
        # soft join: the ground is left exactly as it is until the rock rises
        # above it, then curves up into the slope (an apron, never a bump)
        k = 13.0
        t = r - g
        h = g if t <= 0 else g + t * t / (2 * k) if t < k else r - k / 2
        if 150 < x < 180 and 36 < z < 66:                   # rock over the ledge cave's chamber
            h = max(h, 101 - 0.9 * max(0.0, math.hypot(x - 163, z - 51) - 10))
        h = min(h, max(g0, TOWER_L + 2.4 * max(0.0, math.hypot(x - TOWER[0], z - TOWER[1]) - 16)))   # room for the tower
        kw, need = keep(x, z)
        if kw > 0:
            old = height[i]
            h = h * (1 - kw) + (min(old, max(h, need)) if need else old) * kw
        if h > CAP:
            h = CAP + 14 * (1 - math.exp(-(h - CAP) / 14.0))
        if r > g - 2 or m_old > 2:
            mtn_col[i] = 1
        newh[i] = h


def erode(drops, seed_):
    """Rain on the mountains: each drop runs downhill, cutting where it speeds up
    and dropping its load where it slows, which carves branching gullies and
    builds fans at their feet. Only mountain columns change, never the keep zones."""
    rng = random.Random(seed_)
    src = [i for i in range(W * D) if mtn_col[i] and newh[i] > SEA + 12 and 3 < i % W < W - 4 and 3 < i // W < D - 4]
    soft = {}
    ring = [(dx, dz, 1.6 - math.hypot(dx, dz)) for dz in (-1, 0, 1) for dx in (-1, 0, 1)]
    tot = sum(w for _, _, w in ring)

    def grip(i):
        if i not in soft:
            soft[i] = 0.0 if not mtn_col[i] or water_top[i] else 1.0 - min(1.0, keep(i % W, i // W)[0] * 1.5)
        return soft[i]

    for _ in range(drops):
        i = rng.choice(src)
        fx_, fz_ = i % W + rng.random(), i // W + rng.random()
        vx = vz = 0.0
        speed, water, load = 1.0, 1.0, 0.0
        for _ in range(48):
            ix, iz = int(fx_), int(fz_)
            if not (2 < ix < W - 4 and 2 < iz < D - 4):
                break
            i = iz * W + ix
            u, v = fx_ - ix, fz_ - iz
            a, b, c, d = newh[i], newh[i + 1], newh[i + W], newh[i + W + 1]
            gx = (b - a) * (1 - v) + (d - c) * v
            gz = (c - a) * (1 - u) + (d - b) * u
            h0 = (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v
            vx, vz = vx * 0.25 - gx * 0.75, vz * 0.25 - gz * 0.75
            m = math.hypot(vx, vz)
            if m < 1e-6:
                break
            vx, vz = vx / m, vz / m
            fx_ += vx
            fz_ += vz
            jx, jz = int(fx_), int(fz_)
            j = jz * W + jx
            u2, v2 = fx_ - jx, fz_ - jz
            h1 = ((newh[j] * (1 - u2) + newh[j + 1] * u2) * (1 - v2)
                  + (newh[j + W] * (1 - u2) + newh[j + W + 1] * u2) * v2)
            dh = h1 - h0
            cap = max(-dh, 0.05) * speed * water * 1.6
            if dh > 0 or load > cap:
                amt = min(load, dh) if dh > 0 else (load - cap) * 0.25
                load -= amt
                for k, w in ((i, (1 - u) * (1 - v)), (i + 1, u * (1 - v)), (i + W, (1 - u) * v), (i + W + 1, u * v)):
                    newh[k] += amt * w * grip(k)
            else:
                amt = min((cap - load) * 0.22, -dh * 0.5)
                for dx, dz, w in ring:
                    k = i + dz * W + dx
                    newh[k] -= amt * w / tot * grip(k)
                load += amt
            speed = math.sqrt(max(0.05, min(9.0, speed * speed - dh * 0.35)))
            water *= 0.975


def settle(passes, limit):
    """Rock steeper than `limit` crumbles on to the column below it, so needles
    and slots fill in. Cliffs on the harder bands are allowed to stay sheer."""
    cols = [i for i in range(W * D) if mtn_col[i] and 0 < i % W < W - 1 and 0 < i // W < D - 1
            and not water_top[i] and keep(i % W, i // W)[0] < 0.2]
    lim = {i: limit + 3.5 * ss((fbm(i % W, i // W, seed + 631, 22, 2) - 0.5) / 0.2) for i in cols}
    for _ in range(passes):
        for i in cols:
            j = min((i - 1, i + 1, i - W, i + W), key=newh.__getitem__)
            over = newh[i] - newh[j] - lim[i]
            if over > 0 and j in lim:
                newh[i] -= over * 0.4
                newh[j] += over * 0.4


settle(6, 2.8)
erode(32000, seed + 630)
settle(8, 2.6)
# knock off single-column spikes and pits
for i in range(W * D):
    x, z = i % W, i // W
    if mtn_col[i] and not water_top[i]:
        v = newh[i]
        if 0 < x < W - 1 and 0 < z < D - 1 and keep(x, z)[0] < 0.5:
            nb = sorted((newh[i - 1], newh[i + 1], newh[i - W], newh[i + W]))
            v = max(nb[0], min(nb[3], v))
        height[i] = max(Y0 + 1, min(TOP - 1, int(round(v))))

# broad steepness (blocks per block over a 5x5 window) and how hollow/sharp the ground is
steep = [0.0] * (W * D)
hollow = [0.0] * (W * D)
for i in range(W * D):
    if not mtn_col[i]:
        continue
    x, z = i % W, i // W
    x0, x1, z0, z1 = max(0, x - 2), min(W - 1, x + 2), max(0, z - 2), min(D - 1, z + 2)
    steep[i] = math.hypot((height[z * W + x1] - height[z * W + x0]) / (x1 - x0),
                          (height[z1 * W + x] - height[z0 * W + x]) / (z1 - z0))
    x0, x1, z0, z1 = max(0, x - 5), min(W - 1, x + 5), max(0, z - 5), min(D - 1, z + 5)
    hollow[i] = (height[z * W + x0] + height[z * W + x1] + height[z0 * W + x] + height[z1 * W + x]) / 4 - height[i]


def rock_at(x, y, z):
    """Calm rock that follows the form: light andesite on ridges, stone on the
    faces, dark tuff down the gullies, a thin tilted seam now and then."""
    q_ = y + 0.22 * x + 0.13 * z + (_wx[z * W + x] - x) * 0.8
    if q_ % 31 < 2.4:
        return TUFF
    v = (fbm(x + y * 0.6, z - y * 0.6, seed + 620, 26, 2) - 0.5) * 14 - hollow[z * W + x]
    return ANDESITE if v > 2.2 else STONE if v > -2.0 else TUFF


def mountain_top(i, h, sl, x, z):
    """Surface of a mountain column: (block or None for bare rock, how deep it goes)."""
    s_, n_ = steep[i], fbm(x, z, seed + 621, 16, 2) - 0.5
    deep = max(1, min(sl, 7))                               # cover the riser too, so slopes aren't striped
    snowline = SEA + 70 + (fbm(x, z, seed + 71, 40, 2) - 0.5) * 22 - min(6.0, max(-6.0, hollow[i])) * 1.2
    if h >= snowline:
        if s_ < 2.4 + min(1.4, (h - snowline) / 24) + n_ * 2.4:
            return SNOW, deep + 1
        return None, 0
    grassline = SEA + 42 + (fbm(x, z, seed + 72, 30, 2) - 0.5) * 22 + min(8.0, max(-8.0, hollow[i])) * 1.5
    if h <= grassline and s_ < 1.95 + n_ * 1.4:
        return (MOSS if n_ > 0.17 else GRASS), deep
    if hollow[i] > 1.5 and s_ < 2.5 + n_:                   # scree fans in the gully bottoms
        return GRAVEL, deep
    if s_ < 1.0 + n_ * 0.6:
        return MOSS if h < snowline - 14 else GRAVEL, 1
    return None, 0


# steepness of every column (max drop to a 4-neighbour)
slope = bytearray(W * D)
for z in range(D):
    for x in range(W):
        i = z * W + x
        h = height[i]
        m = max(abs(h - height[i - 1 if x else i]),
                abs(h - height[i + 1 if x < W - 1 else i]),
                abs(h - height[i - W if z else i]),
                abs(h - height[i + W if z < D - 1 else i]))
        slope[i] = min(m, 127)

# ------------------------------------------------------------------ surface
def pick_top(h, sl, x, z):
    """Surface block for a column, or None to leave the strata rock exposed."""
    if h < SEA - 3:                                         # sea floor
        if sl >= 3:
            return None
        r = h2(x, z, seed + 21)
        return GRAVEL if r < 0.18 else CLAY if r < 0.28 else SAND
    if h <= SEA + 1 and coastal[z * W + x]:                 # beach (inland low ground stays grassy)
        return None if sl >= 3 else SAND
    rel = h - SEA
    if rel > 55:
        snowline = SEA + 78 + (fbm(x, z, seed + 71, 40, 2) - 0.5) * 20
        if h >= snowline and sl <= 4:
            return SNOW                                     # caps + ledges; sheer faces stay bare
    if sl >= 4:
        return None                                         # cliff face
    if sl == 3:
        return GRAVEL if h2(x, z, seed + 25) < 0.35 else None   # scree
    grassline = SEA + 26 + (fbm(x, z, seed + 72, 30, 2) - 0.5) * 16 if rel > 14 else SEA + 99
    if h <= grassline:
        if fbm(x, z, seed + 81, 10, 2) > 0.68:
            return MOSS
        return COARSE if h2(x, z, seed + 26) < 0.04 else GRASS
    r = h2(x, z, seed + 27)                                 # alpine: bare rock + gravel
    return GRAVEL if r < 0.22 else MOSS if r < 0.26 else None


def pick_plant(top, h, sl, x, z):
    """(block, height) of the plant on top of the ground, or (AIR, 0)."""
    if top in (SAND, GRAVEL) and SEA - 14 <= h < SEA - 3:   # sea floor plants
        r = h2(x, z, seed + 61)
        if r > 0.94:
            return KELP, min(SEA - 1 - h, 2 + int(h2(x, z, seed + 62) * 6))
        if r > 0.86:
            return SEAGRASS, 1
    elif top == GRASS and sl <= 1:
        r = h2(x + 7, z - 3, seed + 31)
        if r < 0.090:
            return SHORT_GRASS, 1
        if r < 0.105:
            return FERN, 1
        if r < 0.112:
            return BUSH, 1
        if r < 0.118:
            return DANDELION, 1
        if r < 0.124:
            return POPPY, 1
    return AIR, 0


vol = bytearray(W * YB * D)                                 # [z][y][x] -> palette index


def put(x, y, z, m):
    if 0 <= x < W and 0 <= z < D and Y0 <= y <= TOP:
        vol[(z * YB + (y - Y0)) * W + x] = m


tops = bytearray([255] * (W * D))                           # surface block per column (255 = bare rock)
for z in range(D):
    for x in range(W):
        i = z * W + x
        h = height[i]
        sl = slope[i]
        n = h - Y0 + 1                                      # blocks of ground in this column
        deep_n = min(n, 10 + int((fbm(x, z, seed + 11, 60, 2) - 0.5) * 8))
        col = bytearray([DEEPSLATE]) * deep_n + bytearray([STONE]) * (n - deep_n)
        if sl > 1 or mtn_col[i]:                            # only rock that can show gets its colour
            for k in range(max(deep_n, n - sl - 3), n):
                col[k] = rock_at(x, Y0 + k, z)

        cover = 1
        if mtn_col[i] and h > SEA + 2:
            top, cover = mountain_top(i, h, sl, x, z)
        else:
            top = pick_top(h, sl, x, z)
        wt = water_top[i]
        if wt > h:                                          # river / pond / stream bed
            r = h2(x, z, seed + 409)
            top = bed_of.get(i, GRAVEL if r < 0.35 else CLAY if r < 0.45 else SAND)
        if top is not None:
            tops[i] = top
            col[n - 1] = top
            if mtn_col[i] and h > SEA + 2:
                for k in range(1, cover):
                    col[n - 1 - k] = top
                if top in (GRASS, MOSS):
                    for k in range(cover, cover + 2):
                        col[n - 1 - k] = DIRT
            elif top in (GRASS, COARSE, MOSS):
                for k in range(1, 4):
                    col[n - 1 - k] = DIRT
            elif top in (SAND, GRAVEL, CLAY):
                for k in range(1, 7):
                    col[n - 1 - k] = SAND if k <= 3 else SANDSTONE
            elif top == SNOW:
                col[n - 2] = SNOW

        if wt > h:
            col += bytes([WATER]) * (wt - h)
        elif h < SEA:
            col += bytes([WATER]) * (SEA - h)
        col += bytes(YB - len(col))                         # air (index 0)

        plant, plen = ((AIR, 0) if (not args.no_pads and pad_weight(x, z) > 0.3) or wt > h
                       else pick_plant(top, h, sl, x, z))
        for k in range(plen):
            if n + k < YB:
                col[n + k] = plant

        s = z * YB * W + x
        vol[s:s + YB * W:W] = col

# ------------------------------------------------------------------- slabs
# Jumping will be removed, so every 1-block rise on walkable ground gets a
# bottom slab on the lower column: h -> h + 0.5 -> h + 1 is two steps a
# player can walk up. Only above the waterline; slabs replace small plants.
SLAB_FOR = {GRASS: GRASS_SLAB, COARSE: GRASS_SLAB, MOSS: GRASS_SLAB, SAND: SAND_SLAB}
n_slabs = 0
for z in range(D):
    for x in range(W):
        i = z * W + x
        slab = SLAB_FOR.get(tops[i])
        h = height[i]
        if slab is None or h < SEA or h + 1 > TOP or water_top[i]:
            continue
        up = ((x > 0 and height[i - 1] == h + 1) or
              (x < W - 1 and height[i + 1] == h + 1) or
              (z > 0 and height[i - W] == h + 1) or
              (z < D - 1 and height[i + W] == h + 1))
        if up:
            vol[(z * YB + (h + 1 - Y0)) * W + x] = slab
            n_slabs += 1




# --------------------------------------------------- waterfall column + details
if FALLS is not None:
    fx, fz0, fz1, WP, T = FALLS
    rng_d = random.Random(seed + 410)

    # cascade: from the cave lip the water drops in 3-4 falls of uneven height,
    # landing on mossy rock ledges that step out from the cliff and shift a
    # block sideways each time, so the falls curve down towards the pond.
    rng_c = random.Random(seed + 415)
    n_drops = rng_c.choice((3, 4, 4))
    total = T - WP
    drops = [total / n_drops + rng_c.uniform(-2.5, 2.5) for _ in range(n_drops)]
    drops = [max(4, int(round(d * total / sum(drops)))) for d in drops]
    drops[-1] = total - sum(drops[:-1])
    lv = [T]                                                # water surface of each run
    for d in drops:
        lv.append(lv[-1] - d)
    lv[-1] = WP
    # fall k (0..n-1) drops at x = F[k] from lv[k] to lv[k+1]; F[0] is the cave lip.
    # run k (1..n-1) is the ledge between fall k-1 and fall k: x from F[k-1]
    # (where fall k-1 lands) out to F[k] + 1, channel centred on zc[k].
    F = [fx]
    zc = [(fz0 + fz1) // 2]
    for k in range(1, n_drops):
        F.append(F[-1] - rng_c.choice((1, 2, 2, 3)))
        zc.append(zc[-1] + rng_c.choice((-1, 1, 1, 0)) * (1 if k % 2 else -1))

    def is_rock_spot(x_, y, z_):
        return vol[(z_ * YB + (y - Y0)) * W + x_] not in (WATER, FALLING)

    def rock(x_, y, z_, wet):
        r = rng_c.random()
        m = (MOSSY_COBBLE if r < 0.45 else MOSS if r < 0.6 else STONE) if wet else \
            (STONE if r < 0.5 else ANDESITE if r < 0.8 else MOSSY_COBBLE)
        put(x_, y, z_, m)

    # ledges: rock body, water on top, ragged walls either side
    for k in range(1, n_drops):
        for x_ in range(F[k] + 1, F[k - 1] + 1):
            zs = set(range(zc[k] - 1, zc[k] + 2))
            if x_ == F[k - 1]:                              # landing column catches the whole fall
                zs |= set(range(zc[k - 1] - 1, zc[k - 1] + 2))
            for z_ in range(min(zs) - 2, max(zs) + 3):
                if z_ in zs:
                    for y in range(WP - 1, lv[k]):
                        rock(x_, y, z_, y >= lv[k] - 2)
                    put(x_, lv[k], z_, WATER)
                    for y in range(lv[k] + 1, lv[k - 1] + 3):
                        put(x_, y, z_, AIR)
                else:                                       # side walls, a block or two proud
                    wall = lv[k] + 1 + int(h2(x_, z_, seed + 416) * 2)
                    for y in range(WP - 1, wall + 1):
                        if is_rock_spot(x_, y, z_):
                            rock(x_, y, z_, y >= lv[k] - 1)
    # the falls, each 3 wide, with mossy boulders splashed either side of the landing
    for k in range(n_drops):
        for z_ in range(zc[k] - 1, zc[k] + 2):
            for y in range(lv[k + 1] + 1, lv[k] + 1):
                put(F[k], y, z_, FALLING)
        for z_ in (zc[k] - 2, zc[k] + 2):
            for y in range(lv[k + 1], lv[k + 1] + 1 + rng_c.randint(0, 1)):
                if is_rock_spot(F[k], y, z_):
                    rock(F[k], y, z_, True)
    print(f"cascade: {n_drops} drops {drops}, falls at x={F}, channel z centres {zc}")

    # cave mouth at the top of the falls: the stream comes out of the mountain
    # through a ragged arch and runs along the tunnel floor to the lip
    fzc = (fz0 + fz1) / 2
    cave = set()
    for i in range(8):
        x_ = fx + 1 + i
        zc = fzc + math.sin(i / 2.5) * 0.8                      # slight bend going in
        w = 1.9 - i * 0.12 + (h2(x_, 7, seed + 413) - 0.5) * 0.5
        top = 3.8 - i * 0.22 + (h2(x_, 9, seed + 414) - 0.5) * 0.8
        for z_ in range(int(zc - w - 1), int(zc + w + 2)):
            dz = abs(z_ - zc)
            if dz > w:
                continue
            arch = top * math.sqrt(max(0.0, 1 - (dz / (w + 0.4)) ** 2))
            for y in range(T + 1, T + 1 + max(1, int(round(arch)))):
                put(x_, y, z_, AIR)
                cave.add((x_, y, z_))
            put(x_, T, z_, WATER)                               # stream on the cave floor
            put(x_, T - 1, z_, GRAVEL)
            cave.add((x_, T, z_))
    # mossy rim round the mouth and on the tunnel walls near the opening
    for (x_, y, z_) in list(cave):
        for dx, dy, dz in ((0, 1, 0), (0, 0, 1), (0, 0, -1), (1, 0, 0)):
            q = (x_ + dx, y + dy, z_ + dz)
            if q in cave or x_ > fx + 4:
                continue
            k = ((q[2]) * YB + (q[1] - Y0)) * W + q[0]
            if vol[k] not in (AIR, WATER, FALLING) and rng_d.random() < 0.55:
                vol[k] = MOSSY_COBBLE if rng_d.random() < 0.5 else MOSS
    # a few vines hanging over the mouth from the face above it
    for z_ in range(fz0 - 2, fz1 + 3):
        ytop = max((y for (x_, y, zz) in cave if x_ == fx + 1 and zz == z_), default=T)
        for y in range(ytop + 1, ytop + 4):
            if (vol[(z_ * YB + (y - Y0)) * W + fx] == AIR
                    and vol[(z_ * YB + (y - Y0)) * W + fx + 1] not in (AIR, WATER)
                    and rng_d.random() < 0.5):
                for k in range(rng_d.randint(1, 3)):
                    if vol[(z_ * YB + (y - k - Y0)) * W + fx] == AIR:
                        put(fx, y - k, z_, VINE)
                break
    # boulders on the pond shore, lily pads on calm water, cane on the banks
    for z in range(D):
        for x in range(W):
            i = z * W + x
            wt, h = water_top[i], height[i]
            r = h2(x, z, seed + 411)
            if wt > h:
                if wt > SEA and r < 0.06 and wt - h <= 3 and vol[(z * YB + (wt + 1 - Y0)) * W + x] == AIR:
                    put(x, wt + 1, z, LILY)
                continue
            wet = any(0 <= x + dx < W and 0 <= z + dz < D and water_top[(z + dz) * W + x + dx] > SEA
                      for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            if not wet or vol[(z * YB + (h + 1 - Y0)) * W + x] not in (AIR, SHORT_GRASS, FERN, GRASS_SLAB):
                continue
            if r < 0.07:
                put(x, h + 1, z, MOSSY_COBBLE)
                if r < 0.025:
                    put(x, h + 2, z, MOSSY_COBBLE)
            elif r < 0.17 and tops[i] in (GRASS, SAND, MOSS):
                for k in range(1 + int(h2(x, z, seed + 412) * 3)):
                    put(x, h + 1 + k, z, CANE)

# ------------------------------------------------- path: tower -> statue
# A worn footpath winding through the trees from the wizard tower's door to the
# east edge of the statue plaza. Follows the ground; ragged edges of dirt path,
# coarse dirt and gravel; a mud-brick half-step wherever it climbs a block, so
# it can be walked without jumping. Trees and scatter keep clear of it.
DIRT_PATH = block("dirt_path")
PATH_STEP = block("mud_brick_slab|type=bottom,waterlogged=false")
PATH_A = (TOWER[0] - 15, TOWER[1])                          # where the tower's own path ends
PATH_B = (153, 150)                                         # east edge of the statue plaza
PATH_T = (TOWER[0] - 8, TOWER[1])                           # edge of the tower's flat ground, at its door path
# straight down the tower's door path first, so the climb off the tower's
# ground is graded too and meets the door path level
path_pts = [(PATH_T[0] - k * 0.5, PATH_T[1]) for k in range(int((PATH_T[0] - PATH_A[0]) * 2))]
_n = int(math.hypot(PATH_B[0] - PATH_A[0], PATH_B[1] - PATH_A[1]) * 2)
_ux, _uz = (PATH_B[0] - PATH_A[0]) / _n, (PATH_B[1] - PATH_A[1]) / _n
_L = math.hypot(_ux, _uz)
_px, _pz = -_uz / _L, _ux / _L                              # unit perpendicular
for k in range(_n + 1):
    t = k / _n
    off = (6.5 * math.sin(t * 2 * math.pi * 1.4 + 0.7) + (fbm(k * 0.5, 0, seed + 440, 14, 2) - 0.5) * 6) * math.sin(math.pi * t)
    path_pts.append((PATH_A[0] + _ux * k + _px * off, PATH_A[1] + _uz * k + _pz * off))
# branch to the training yard, traced from the line drawn in-game: from the west
# edge of the statue plaza, south-west to the pond's east shore, then east
# between the two groups of trees and into the yard from the west.
TRAIN_WP = [(126, 152), (121, 160), (114, 168), (109, 175), (110, 182), (115, 188), (122, 191),
            (127, 197), (128, 205), (131, 210), (TRAIN[0] - 7, TRAIN[1])]


def catmull(pts, step=0.5):
    out = []
    P = [pts[0]] + pts + [pts[-1]]
    for k in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[k - 1], P[k], P[k + 1], P[k + 2]
        n = max(2, int(math.hypot(p2[0] - p1[0], p2[1] - p1[1]) / step))
        for j in range(n):
            t = j / n
            out.append(tuple(0.5 * (2 * p1[c] + (-p0[c] + p2[c]) * t + (2 * p0[c] - 5 * p1[c] + 4 * p2[c] - p3[c]) * t * t
                                    + (-p0[c] + 3 * p1[c] - 3 * p2[c] + p3[c]) * t ** 3) for c in (0, 1)))
    out.append(pts[-1])
    return out


train_pts = []
for k, (px, pz) in enumerate(catmull(TRAIN_WP)):
    w = (fbm(k * 0.5, 50, seed + 451, 10, 2) - 0.5) * 1.6
    train_pts.append((px + w, pz - w))
path_pts = path_pts + train_pts
path_dist = {}                                              # column -> distance to the centreline
for (px, pz) in path_pts:
    for dz in range(-8, 9):
        for dx in range(-8, 9):
            x, z = int(round(px)) + dx, int(round(pz)) + dz
            if 0 <= x < W and 0 <= z < D:
                d = math.hypot(x - px, z - pz)
                i = z * W + x
                if d < path_dist.get(i, 99):
                    path_dist[i] = d
n_path = 0
path_cells = [i for i, d in path_dist.items()
              if not water_top[i] and d <= 1.6 + (h2(i % W, i // W, seed + 441) - 0.5) * 0.9]
# grade the path: its walking height (in half blocks) may change by at most one
# half-step between neighbouring path blocks, so every climb is a slab then a
# block, never a full step. Bumps are cut through and dips filled, half from
# each side: the average of the lowest cut-only and highest fill-only grades.
# The ends stay at the ground they meet (plaza, tower path, training yard).
cell_set = set(path_cells)
NB4 = (-1, 1, -W, W)
ends = [PATH_T, PATH_B, TRAIN_WP[0], TRAIN_WP[-1]]
pins = {i for i in path_cells if min(math.hypot(i % W - ex, i // W - ez) for ex, ez in ends) <= 2.5}
T = {i: 2 * height[i] for i in path_cells}


def envelope(sign):
    """sign -1: the highest grade that never rises above the ground (cutting);
    sign +1: the lowest that never sinks below it (filling)."""
    e = dict(T)
    changed = True
    while changed:
        changed = False
        for i in path_cells:
            for j in NB4:
                k = i + j
                if k in e and (e[k] - e[i]) * sign > 1:
                    e[k] = e[i] + sign
                    changed = True
    return e


cut, fill = envelope(-1), envelope(1)
G = {i: (cut[i] + fill[i]) // 2 for i in path_cells}
for i in pins:
    G[i] = T[i]
changed = True
while changed:                                              # ease away from the pinned ends
    changed = False
    for i in path_cells:
        for j in NB4:
            k = i + j
            if k in G and abs(G[k] - G[i]) > 1:
                fixed = i in pins or (k not in pins and abs(G[i] - T[i]) <= abs(G[k] - T[k]))
                a_, b_ = (i, k) if fixed else (k, i)
                G[b_] = G[a_] + (1 if G[b_] > G[a_] else -1)
                changed = True
path_half = set()                                           # path blocks that carry a half-step slab
for i in path_cells:
    x, z = i % W, i // W
    h_new = G[i] // 2
    for y in range(height[i] + 1, h_new + 1):               # fill under a raised stretch
        put(x, y, z, DIRT)
    for y in range(h_new + 1, height[i] + 1):               # cut a lowered one
        put(x, y, z, AIR)
    height[i] = h_new
    if G[i] % 2:
        path_half.add(i)
for i in path_cells:
    x, z = i % W, i // W
    h = height[i]
    r = h2(x, z, seed + 442)
    put(x, h, z, DIRT_PATH if r < 0.7 else COARSE if r < 0.88 else GRAVEL)
    tops[i] = DIRT_PATH                                     # keeps slabs, plants and scatter off it
    for y in range(h + 1, h + 4):                           # clear plants / slabs above
        put(x, y, z, AIR)
    if i in path_half:
        put(x, h + 1, z, PATH_STEP)
    n_path += 1
# the ground beside a cutting slopes down to it instead of standing as a wall
for i in path_cells:
    for j in NB4:
        k = i + j
        if 0 <= k < W * D and k not in cell_set and not water_top[k] and height[k] > height[i] + 2:
            x, z = k % W, k // W
            for y in range(height[i] + 3, height[k] + 1):
                put(x, y, z, AIR)
            height[k] = height[i] + 2
print(f"footpaths (tower -> statue, plaza -> training yard): {n_path} columns")


# ------------------------------------------------------------------- trees
# Tall hand-built-looking pines in autumn poplar colours, each generated from
# its own seed. The style (not the layouts) follows builder-made spruces:
#   * a small root flare under a slim trunk that wanders and thins upwards
#   * separate drooping log branches, each with its own leaf clump, bunched
#     into uneven bursts with notches in the outline between them
#   * a loose sleeve of leaves hugging the trunk between the bursts
#   * a long ragged taper ending in a few single leaves
# Kinds:
#   spire     tallest and slim (mountain edges)
#   fir       fuller, longer lower branches (valley floor)
#   windswept leaning trunk, branches longer on one side
#   young     small and slender, fills gaps between the big ones
TREE_FREE = {AIR, SHORT_GRASS, FERN, BUSH, DANDELION, POPPY, GRASS_SLAB}
TREE_PARTS = TREE_FREE | set(LEAVES)


def saved_boxes():
    """Boxes covered by captured regions: they are placed over the terrain, so a
    branch growing into one would be cut off flat at its edge."""
    out = []
    root_ = os.path.join(REPO, "tools", "regions")
    for name in sorted(os.listdir(root_)) if os.path.isdir(root_) else []:
        lo, hi = [999] * 3, [-1] * 3
        for f in os.listdir(os.path.join(root_, name)):
            if not (f.startswith("chunk_") and f.endswith(".json")):
                continue
            with open(os.path.join(root_, name, f)) as fh:
                b = json.loads(gzip.decompress(base64.b64decode(json.load(fh)["data"])))
            for k in range(3):
                o = math.floor(b["Origin"][k])
                lo[k], hi[k] = min(lo[k], o), max(hi[k], o + b["Size"][k] - 1)
        if hi[0] >= 0:
            out.append((*lo, *hi))
    return out


SAVED = saved_boxes()


def free(x, y, z, ok=TREE_FREE):
    if not (0 <= x < W and 0 <= z < D and Y0 <= y <= TOP):
        return False
    i = z * W + x
    if path_dist.get(i, 99) < 2.2 and y <= height[i] + 5:   # footpath headroom: canopy only overhangs up high
        return False
    if any(a <= x <= d and b <= y <= e and c <= z <= f for a, b, c, d, e, f in SAVED):
        return False
    return vol[(z * YB + (y - Y0)) * W + x] in ok


def leaf(x, y, z, m):
    if free(x, y, z):
        put(x, y, z, m)


def wood(x, y, z):
    """Wood may replace the tree's own leaves, never the ground or a building."""
    if free(x, y, z, TREE_PARTS):
        put(x, y, z, WOOD)
        return True
    return False


SIDES = ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1), (0, 1, 0), (0, -1, 0))


def limb(x0, y0, z0, ang, length, droop, hue, rng):
    """One drooping branch: a thin crooked log with a leaf clump along its outer half."""
    x, y, z = x0, float(y0), z0
    logs = []
    n = max(2, round(length))
    for k in range(1, n + 1):
        ang += rng.uniform(-0.22, 0.22)
        x += math.cos(ang)
        z += math.sin(ang)
        y -= droop * (0.45 + 0.9 * k / n)                   # bends down more towards the tip
        logs.append((round(x), round(y), round(z)))
    bare = max(1, n - rng.choice((1, 1, 2)))                # the last step or two is foliage only
    placed = []
    for c in logs[:bare]:
        if not wood(*c):
            break
        placed.append(c)
    if not placed:
        return
    for k, (a, b, c) in enumerate(placed):
        p = 0.45 if k == 0 and n > 3 else 0.84
        for dx, dy, dz in SIDES:
            if rng.random() < (p * 0.6 if dy < 0 else p):
                leaf(a + dx, b + dy, c + dz, hue)
    if len(placed) == bare:
        px, py, pz = placed[-1]
        for a, b, c in logs[bare:]:
            leaf(px, b, pz, hue)                            # keeps the tip joined face to face
            leaf(a, b, pz, hue)
            leaf(a, b, c, hue)
            if rng.random() < 0.6:
                leaf(a, b - 1, c, hue)                      # hanging tip
            if rng.random() < 0.5:
                s = rng.choice((-1, 1))
                leaf(a + round(-math.sin(ang)) * s, b, c + round(math.cos(ang)) * s, hue)
            px, pz = a, c


def grow(kind, cx, cz, g, rng):
    main = rng.randrange(3)
    hue = LEAVES[main]                                      # one solid colour per tree

    #                       height    bare trunk  reach (low)  droop  trunk radius
    H, bare, reach, droop, girth = {
        "spire":     (rng.randint(30, 38), rng.randint(5, 8), rng.uniform(4.9, 5.7), 0.62, 0.95),
        "fir":       (rng.randint(25, 31), rng.randint(4, 6), rng.uniform(5.4, 6.3), 0.55, 0.95),
        "windswept": (rng.randint(22, 28), rng.randint(5, 7), rng.uniform(4.6, 5.4), 0.45, 0.85),
        "young":     (rng.randint(11, 17), rng.randint(2, 3), rng.uniform(2.6, 3.3), 0.55, 0.6),
    }[kind]
    H = min(H, TOP - g - 1)
    young = kind == "young"
    lean_a = rng.uniform(0, math.tau)
    lean = rng.uniform(2.0, 3.5) if kind == "windswept" else 0.0
    ph1, ph2 = rng.uniform(0, math.tau), rng.uniform(0, math.tau)
    wander = 0.25 if young else rng.uniform(0.4, 0.75)
    spike = 2 if young else rng.randint(3, 5)               # single leaves on the very top
    log_top = H - spike - (1 if young else 2)

    def axis(dy):
        t = dy / H
        w = wander * math.sin(math.pi * min(1.0, t * 1.5))
        off = lean * t ** 1.4
        return (cx + w * math.sin(dy * 0.42 + ph1) + off * math.cos(lean_a),
                cz + w * math.cos(dy * 0.37 + ph2) + off * math.sin(lean_a))

    # trunk: 1-2 thick and knobbly, a single log for the last third
    prev = (cx, cz)
    for dy in range(1, log_top + 1):
        t = dy / H
        ax, az = axis(dy)
        mx, mz = round(ax), round(az)
        if abs(mx - prev[0]) + abs(mz - prev[1]) > 0:       # keep the core joined across a sideways step
            wood(prev[0], g + dy, prev[1])
        wood(mx, g + dy, mz)
        prev = (mx, mz)
        if t < 0.66 and not young:
            r = girth * (1.0 - 0.45 * t / 0.66)
            for dz in range(-1, 2):
                for dx in range(-1, 2):
                    if (dx or dz) and math.hypot(mx + dx - ax, mz + dz - az) < r - rng.uniform(0.0, 0.45):
                        wood(mx + dx, g + dy, mz + dz)

    # root flare: ragged toes that reach down to the ground on a slope
    flare = (0.9,) if young else (1.45, 0.95)
    toes = [rng.uniform(-0.55, 0.3) for _ in range(8)]
    for k, R in enumerate(flare):
        for dz in range(-3, 4):
            for dx in range(-3, 4):
                d = math.hypot(dx, dz)
                if d == 0 or d > R + toes[int((math.atan2(dz, dx) + math.pi) / math.tau * 8) % 8]:
                    continue
                x, z = cx + dx, cz + dz
                if not (0 <= x < W and 0 <= z < D) or tops[z * W + x] == DIRT_PATH:
                    continue
                h = height[z * W + x]
                if not g - 3 <= h <= g + 1:
                    continue
                if k == 0:
                    for y in range(h + 1, g + 1):
                        wood(x, y, z)
                wood(x, g + 1 + k, z)

    # branches: bursts of 4-5 limbs, a couple of short strays between them
    turn = rng.uniform(0, math.tau)
    dy = bare + 2.0
    crown = H * (0.60 if young else 0.64)
    while dy < crown:
        t = (dy - bare) / (H - bare)
        burst = rng.uniform(0.85, 1.12)
        n = rng.randint(3, 4) if young else rng.randint(4, 6)
        for k in range(n):
            a = turn + math.tau * k / n + rng.uniform(-0.35, 0.35)
            ly = min(crown + 1, max(bare + 1, dy + rng.uniform(-1.0, 1.2)))
            L_ = reach * burst * (1.0 - 0.3 * t if t < 0.5 else 0.85 - 1.5 * (t - 0.5)) * rng.uniform(0.8, 1.15)
            if lean:
                L_ *= 1.0 + 0.35 * math.cos(a - lean_a)
            ax, az = axis(ly)
            limb(ax, g + ly, az, a, L_, droop * rng.uniform(0.7, 1.25), hue, rng)
        turn += 2.4                                         # golden angle: bursts never line up
        gap = rng.uniform(2.6, 3.4) if young else rng.uniform(4.8, 6.6)
        if not young:
            for _ in range(rng.randint(0, 2)):              # strays in the notch
                ly = dy + gap * rng.uniform(0.4, 0.7)
                if ly < crown:
                    ax, az = axis(ly)
                    limb(ax, g + ly, az, rng.uniform(0, math.tau), 2.6, droop, hue, rng)
        dy += gap

    # sleeve of leaves round the trunk, then the long taper
    for dy in range(bare, log_top + 2):
        t = (dy - bare) / max(1, log_top - bare)
        ax, az = axis(min(dy, log_top))
        mx, mz = round(ax), round(az)
        if young:
            R = 1.75 - 0.75 * t
        else:
            R = (1.4 + 0.65 * min(1.0, t * 4) if t < 0.62 else 2.15 - 1.1 * (t - 0.62) / 0.38)
        R += 0.35 * math.sin(dy * 1.9 + ph1)                # lumpy, not a clean cone
        R = max(1.0, R)
        for dz in range(-3, 4):
            for dx in range(-3, 4):
                d = math.hypot(mx + dx - ax, mz + dz - az) if R > 1.3 else math.hypot(dx, dz)
                if d > R + 0.05:
                    continue
                keep = 0.86 if d <= 1.45 else 0.62
                if dy <= bare + 1:
                    keep *= 0.45                            # frayed lower edge
                if rng.random() < keep:
                    leaf(mx + dx, g + dy, mz + dz, hue)
    ax, az = axis(log_top)
    mx, mz = round(ax), round(az)
    for dy in range(log_top + 1, H + 1):
        leaf(mx, g + dy, mz, hue)


TOWN = (122, 112, 160, 190)                                 # keep the buildings and paths clear
TREE_CELL = 9
KEEP_OPEN = [(141, 70), (147, 96)]                          # ledge cave mouth, river bridge: no filler trees
tree_list = []
n_trees = {"spire": 0, "fir": 0, "windswept": 0, "young": 0}


def plant_pass(cell, salt, base, chance, gap):
    """One jittered-grid planting. gap = least distance to any tree already there."""
    for gz in range(0, D, cell):
        for gx in range(0, W, cell):
            plant_cell(cell, salt, base, chance, gap, gx, gz)


def plant_cell(cell, salt, base, chance, gap, gx, gz):
    cell_rng = random.Random(seed * 1000003 + gz * 1009 + gx + salt * 7001)
    x = gx + cell_rng.randrange(cell)
    z = gz + cell_rng.randrange(cell)
    if not (2 <= x < W - 2 and 2 <= z < D - 2):
        return
    if TOWN[0] <= x <= TOWN[2] and TOWN[1] <= z <= TOWN[3]:
        return
    i = z * W + x
    g = height[i]
    if tops[i] not in (GRASS, MOSS, COARSE) or slope[i] > (2 if mtn_col[i] else 1) or not SEA + 2 <= g <= SEA + 48:
        return
    if any(water_top[min(D - 1, max(0, z + dz)) * W + min(W - 1, max(0, x + dx))]
           for dz in (-3, 0, 3) for dx in (-3, 0, 3)):
        return
    if (not args.no_pads and pad_weight(x, z) > 0) or tower_weight(x, z) > 0:
        return
    if path_dist.get(z * W + x, 99) < 4.0:
        return                                        # trunk keeps a couple of blocks off the path edge
    if math.hypot(x - TRAIN[0], z - TRAIN[1]) < 9 or (x, z) in TRAIN_CLEAR_TREES:
        return                                        # the training yard clearing
    if gap and (math.hypot(x - TRAIN[0], z - TRAIN[1]) < 13
                or any(math.hypot(x - a, z - c) < 6 for a, c in TRAIN_CLEAR_TREES)
                or any(math.hypot(x - a, z - c) < 13 for a, c in KEEP_OPEN)
                or any(math.hypot(x - a, z - c) < gap for _, a, _, c in tree_list)):
        return                                              # fillers leave the yard and existing trunks alone
    # forest patches: dense groves, open meadows between them
    forest = fbm(x, z, seed + 101, 55, 3)
    if cell_rng.random() > base + chance * ss((forest - 0.45) / 0.18):
        return
    rel = g - SEA
    r = cell_rng.random()
    if rel > 16:
        kind = "spire" if r < 0.6 else "windswept" if r < 0.85 else "young"
    else:
        kind = "fir" if r < 0.45 else "spire" if r < 0.7 else "young" if r < 0.88 else "windswept"
    if math.hypot(x - TRAIN[0], z - TRAIN[1]) < 12.5:
        kind = "young"                                  # thick roots would spill onto the yard floor
    if kind != "young" and any(k != "young" and math.hypot(a - x, c - z) < 6.5 for k, a, _, c in tree_list):
        kind = "young"                                  # big crowns need room; small ones fill in between
    grow(kind, x, z, g, cell_rng)
    n_trees[kind] += 1
    tree_list.append((kind, x, g, z))


plant_pass(TREE_CELL, 0, 0.05, 0.85, 0)

# hand-placed trees: spots picked by standing on them in-game
PLANTED_TREES = [((126, 184), "spire"), ((120, 203), "fir"), ((135, 204), "fir")]
for (x, z), kind in PLANTED_TREES:
    if any(tx == x and tz == z for _, tx, _, tz in tree_list):
        continue
    g = height[z * W + x]
    grow(kind, x, z, g, random.Random(seed * 7919 + x * 131 + z))
    n_trees[kind] += 1
    tree_list.append((kind, x, g, z))

# the pines are slim, so a second pass fills the gaps in the groves
plant_pass(8, 515, 0.0, 0.8, 5.0)


# ------------------------------------------------------------- rocks + foliage
# Small hand-made-looking details scattered over the land, each from its own
# seed: mossy boulders (alone or in little outcrops), fallen poplar logs with
# moss and mushrooms, azalea bushes and berry bushes, flower patches, tall
# grass and large ferns, and leaf litter under the trees.
SCATTER_FREE = TREE_FREE | {GRASS_SLAB, SAND_SLAB}
WALKABLE = (GRASS, MOSS, COARSE)


def vat(x, y, z):
    return vol[(z * YB + (y - Y0)) * W + x]


def site_ok(x, z, tops_ok=WALKABLE, max_slope=1, margin=1):
    if not (margin <= x < W - margin and margin <= z < D - margin):
        return False
    if TOWN[0] <= x <= TOWN[2] and TOWN[1] <= z <= TOWN[3]:
        return False
    i = z * W + x
    if tops[i] not in tops_ok or slope[i] > max_slope or water_top[i]:
        return False
    if (not args.no_pads and pad_weight(x, z) > 0) or tower_weight(x, z) > 0:
        return False
    if any(water_top[i + d] for d in (-1, 1, -W, W)):
        return False
    if path_dist.get(i, 99) < 3.0 or math.hypot(x - TRAIN[0], z - TRAIN[1]) < 12:
        return False
    return vat(x, height[i] + 1, z) in SCATTER_FREE


def boulder(cx, cz, g, rng, scale=1.0):
    rx, ry, rz = (rng.uniform(1.1, 2.4) * scale, rng.uniform(0.9, 1.7) * scale,
                  rng.uniform(1.1, 2.4) * scale)
    cy = g + ry * 0.25                                  # sunk into the ground a little
    for dz in range(-3, 4):
        for dx in range(-3, 4):
            for dy in range(-2, 4):
                e = (dx / rx) ** 2 + ((dy - (cy - g)) / ry) ** 2 + (dz / rz) ** 2
                e += (h2(cx * 7 + dx, cz * 7 + dz, dy + 31) - 0.5) * 0.6
                if e > 1:
                    continue
                x, y, z = cx + dx, g + dy, cz + dz
                if not (0 <= x < W and 0 <= z < D):
                    continue
                if y > height[z * W + x] and vat(x, y, z) not in SCATTER_FREE:
                    continue
                top = e > 0.45 and dy >= (cy - g)           # upper shell
                r = rng.random()
                if top:
                    m = MOSSY_COBBLE if r < 0.45 else MOSS if r < 0.6 else STONE if r < 0.8 else ANDESITE
                else:
                    m = STONE if r < 0.4 else ANDESITE if r < 0.65 else COBBLE if r < 0.8 else TUFF
                put(x, y, z, m)
    # moss carpet on some of the tops
    for dz in range(-3, 4):
        for dx in range(-3, 4):
            x, z = cx + dx, cz + dz
            if not (0 <= x < W and 0 <= z < D):
                continue
            for y in range(g + 4, g - 1, -1):
                if vat(x, y, z) in (STONE, ANDESITE, MOSSY_COBBLE, MOSS, COBBLE, TUFF):
                    if vat(x, y + 1, z) == AIR and rng.random() < 0.3:
                        put(x, y + 1, z, MOSS_CARPET)
                    break


def fallen_log(cx, cz, g, rng):
    ax = rng.random() < 0.5
    n = rng.randint(4, 7)
    cells = [(cx + k, cz) if ax else (cx, cz + k) for k in range(n)]
    if any(not (0 <= x < W and 0 <= z < D) or height[z * W + x] != g
           or path_dist.get(z * W + x, 99) < 3.0
           or vat(x, g + 1, z) not in SCATTER_FREE for x, z in cells):
        return False
    for k, (x, z) in enumerate(cells):
        put(x, g + 1, z, LOG_X if ax else LOG_Z)
        if rng.random() < 0.45:
            put(x, g + 2, z, MOSS_CARPET)
        # mushrooms and litter along the sides
        for sx, sz in (((0, 1), (0, -1)) if ax else ((1, 0), (-1, 0))):
            x2, z2 = x + sx, z + sz
            if 0 <= x2 < W and 0 <= z2 < D and height[z2 * W + x2] == g and vat(x2, g + 1, z2) in SCATTER_FREE:
                r = rng.random()
                if r < 0.18:
                    put(x2, g + 1, z2, rng.choice(MUSHROOMS))
                elif r < 0.45:
                    put(x2, g + 1, z2, rng.choice(LITTER))
    return True


def bush(cx, cz, g, rng):
    if rng.random() < 0.25:
        put(cx, g + 1, cz, BERRIES)
        return
    r0 = rng.uniform(0.9, 1.6)
    for dz in (-1, 0, 1):
        for dx in (-1, 0, 1):
            for dy in (1, 2):
                d = math.hypot(dx, dz) + (dy - 1) * 0.9
                if d > r0 + (h2(cx + dx, cz + dz, dy + 77) - 0.5) * 0.6:
                    continue
                x, z = cx + dx, cz + dz
                if not (0 <= x < W and 0 <= z < D) or path_dist.get(z * W + x, 99) < 2.2:
                    continue                                 # never spill onto the footpath
                gy = height[z * W + x]
                if gy + dy - 1 <= g + 1 and vat(x, gy + dy, z) in SCATTER_FREE:
                    put(x, gy + dy, z, AZALEA_FLOWER if rng.random() < 0.25 else AZALEA)


def flower_patch(cx, cz, rng):
    kind = rng.choice(FLOWERS)
    R = rng.uniform(1.8, 3.6)
    for dz in range(-4, 5):
        for dx in range(-4, 5):
            x, z = cx + dx, cz + dz
            if math.hypot(dx, dz) > R + (h2(x, z, seed + 430) - 0.5) * 1.5:
                continue
            if site_ok(x, z) and rng.random() < 0.55:
                g = height[z * W + x]
                put(x, g + 1, z, rng.choice(WILDFLOWERS) if rng.random() < 0.45 else kind)


n_scatter = {"boulders": 0, "logs": 0, "bushes": 0, "flower patches": 0, "tall plants": 0, "leaf litter": 0,
             "path-side bushes": 0}
# bushes and ferns lining both sides of the footpath
rng_p = random.Random(seed + 445)
for i, d in sorted(path_dist.items()):
    if not (2.4 < d < 3.6) or tops[i] not in WALKABLE or water_top[i]:
        continue
    x, z = i % W, i // W
    if tower_weight(x, z) > 0.5 or not (2 <= x < W - 2 and 2 <= z < D - 2):
        continue
    if math.hypot(x - TRAIN[0], z - TRAIN[1]) < 10:
        continue
    g = height[i]
    if vat(x, g + 1, z) not in SCATTER_FREE | {GRASS_SLAB}:
        continue
    r = h2(x, z, seed + 446)
    if r < 0.10:
        bush(x, z, g, rng_p)
        n_scatter["path-side bushes"] += 1
    elif r < 0.17 and vat(x, g + 2, z) == AIR:
        lo, hi = TALL[1]
        put(x, g + 1, z, lo)
        put(x, g + 2, z, hi)
rng_s = random.Random(seed + 431)
# boulders: single or a little outcrop, more on rough and higher ground
for gz in range(0, D, 11):
    for gx in range(0, W, 11):
        x, z = gx + rng_s.randrange(11), gz + rng_s.randrange(11)
        if not site_ok(x, z, tops_ok=WALKABLE + (GRAVEL, SAND), max_slope=3, margin=4):
            continue
        g = height[z * W + x]
        rough = fbm(x, z, seed + 432, 40, 2)
        if rng_s.random() > 0.15 + 0.5 * ss((rough - 0.45) / 0.2) + (0.15 if slope[z * W + x] >= 2 else 0):
            continue
        boulder(x, z, g, rng_s, scale=1.0 if rng_s.random() < 0.7 else 1.35)
        n_scatter["boulders"] += 1
        if rng_s.random() < 0.35:                               # outcrop: a couple of smaller ones
            for _ in range(rng_s.randint(1, 3)):
                x2, z2 = x + rng_s.randint(-4, 4), z + rng_s.randint(-4, 4)
                if site_ok(x2, z2, tops_ok=WALKABLE + (GRAVEL, SAND), max_slope=3, margin=4):
                    boulder(x2, z2, height[z2 * W + x2], rng_s, scale=0.6)
                    n_scatter["boulders"] += 1
# fallen logs, mostly inside the groves
for gz in range(0, D, 12):
    for gx in range(0, W, 12):
        x, z = gx + rng_s.randrange(12), gz + rng_s.randrange(12)
        if site_ok(x, z, margin=8) and fbm(x, z, seed + 101, 55, 3) > 0.42 and rng_s.random() < 0.75:
            if fallen_log(x, z, height[z * W + x], rng_s):
                n_scatter["logs"] += 1
# bushes
for gz in range(0, D, 7):
    for gx in range(0, W, 7):
        x, z = gx + rng_s.randrange(7), gz + rng_s.randrange(7)
        if site_ok(x, z, margin=2) and rng_s.random() < 0.28:
            bush(x, z, height[z * W + x], rng_s)
            n_scatter["bushes"] += 1
# flower patches in the open meadows
for gz in range(0, D, 15):
    for gx in range(0, W, 15):
        x, z = gx + rng_s.randrange(15), gz + rng_s.randrange(15)
        if site_ok(x, z, margin=5) and fbm(x, z, seed + 101, 55, 3) < 0.5 and rng_s.random() < 0.55:
            flower_patch(x, z, rng_s)
            n_scatter["flower patches"] += 1
# tall grass / large ferns (two blocks tall), and leaf litter under the trees
for z in range(1, D - 1):
    for x in range(1, W - 1):
        if not site_ok(x, z):
            continue
        g = height[z * W + x]
        if vat(x, g + 2, z) != AIR:
            continue
        r = h2(x, z, seed + 433)
        if r < 0.018:
            lo, hi = TALL[0] if r < 0.011 else TALL[1]
            put(x, g + 1, z, lo)
            put(x, g + 2, z, hi)
            n_scatter["tall plants"] += 1
for kind, x0, g0, z0 in tree_list:
    if kind == "young":
        continue
    for dz in range(-4, 5):
        for dx in range(-4, 5):
            x, z = x0 + dx, z0 + dz
            if (dx or dz) and site_ok(x, z) and h2(x, z, seed + 434) < 0.33 - math.hypot(dx, dz) * 0.04:
                put(x, height[z * W + x] + 1, z, rng_s.choice(LITTER))
                n_scatter["leaf litter"] += 1
print("scatter:", n_scatter)


# --------------------------------------------------------------- wizard tower
# A crooked old wizard's tower on the east valley floor, under the cliffs by the
# waterfall. Built block by block like a hand build: weathered mossy base on a
# stepped plinth, deepslate banding, four buttresses, a side turret, a wrap-
# around balcony on brackets, windows spiralling up, ivy, an arched door with
# lantern posts, four furnished floors on a ladder, and a bent wizard-hat roof
# with an amethyst tip.
TW = {}


def tb(name):
    if name not in TW:
        TW[name] = block(name)
    return TW[name]


def toward(dx, dz):
    """Cardinal direction from a cell towards (dx, dz) away from it."""
    if abs(dx) >= abs(dz):
        return "east" if dx > 0 else "west"
    return "south" if dz > 0 else "north"


def smooth_cone(layers, block_for, slab, slab_from=0, hollow=True):
    """Stacked rings (y, cx, cz, r), bottom to top. Full-block shell (no stair
    ridges); where a ring steps in, a bottom slab sits on the ledge so the
    slope reads smooth. block_for(i) picks the shell block for ring i."""
    for i, (y, ccx, ccz, r) in enumerate(layers):
        for dz in range(-8, 9):
            for dx in range(-8, 9):
                x, z = int(round(ccx)) + dx, int(round(ccz)) + dz
                d = math.hypot(x - ccx, z - ccz)
                if d > r:
                    continue
                if not hollow or d > r - 1.9 or r < 1.4:
                    put(x, y, z, block_for(i))
                else:
                    put(x, y, z, AIR)
        if r < 1.4:                                          # solid spine where it gets thin
            put(int(round(ccx)), y, int(round(ccz)), block_for(i))
    for i in range(slab_from, len(layers) - 1):
        y, ccx, ccz, r = layers[i]
        _, ncx, ncz, nr = layers[i + 1]
        for dz in range(-8, 9):
            for dx in range(-8, 9):
                x, z = int(round(ccx)) + dx, int(round(ccz)) + dz
                d = math.hypot(x - ccx, z - ccz)
                if r - 1.0 < d <= r and math.hypot(x - ncx, z - ncz) > nr and vat(x, y + 1, z) == AIR:
                    put(x, y + 1, z, slab)


def build_wizard_tower(cx, cz, g):
    rng = random.Random(seed + 500)
    R_OUT, R_IN = 4.45, 3.35                                 # wall ring
    TOP_WALL = g + 22                                        # top of the shaft
    FLOORS = [g + 1, g + 8, g + 15, g + 22]                  # floor levels (block y)

    def lean(y):                                             # crooked: drifts one block east-north
        return (1 if y >= g + 13 else 0), (-1 if y >= g + 19 else 0)

    # clear the site above the plinth
    for dz in range(-11, 12):
        for dx in range(-11, 12):
            if math.hypot(dx, dz) <= 10.5:
                for y in range(g + 1, g + 46):
                    put(cx + dx, y, cz + dz, AIR)

    def wall_block(x, y, z):
        r = rng.random()
        if y <= g + 4:                                       # weathered, mossy base
            return tb("mossy_stone_bricks") if r < 0.35 else tb("cracked_stone_bricks") if r < 0.5 else \
                tb("mossy_cobblestone") if r < 0.6 else tb("stone_bricks")
        if (y - g) % 7 == 0:                                 # deepslate band at each floor
            return tb("polished_deepslate")
        if y >= g + 17:                                      # darker upper storeys
            return tb("deepslate_bricks") if r < 0.75 else tb("cracked_deepslate_bricks")
        return tb("stone_bricks") if r < 0.7 else tb("cracked_stone_bricks") if r < 0.82 else \
            tb("mossy_stone_bricks") if r < 0.92 else tb("deepslate_bricks")

    # plinth: cobble apron, stone-brick ring, outward steps
    for dz in range(-8, 9):
        for dx in range(-8, 9):
            d = math.hypot(dx, dz)
            x, z = cx + dx, cz + dz
            if d <= 7.4:
                put(x, g, z, tb("mossy_cobblestone") if rng.random() < 0.4 else tb("cobblestone"))
            if d <= 5.4:
                put(x, g + 1, z, tb("stone_bricks") if rng.random() < 0.8 else tb("mossy_stone_bricks"))
            elif d <= 6.4:
                put(x, g + 1, z, tb(f"stone_brick_stairs|facing={toward(-dx, -dz)},half=bottom"))

    # shaft
    wall_cells = []
    for y in range(g + 2, TOP_WALL + 1):
        ox, oz = lean(y)
        for dz in range(-5, 6):
            for dx in range(-5, 6):
                d = math.hypot(dx, dz)
                x, z = cx + ox + dx, cz + oz + dz
                if R_IN < d <= R_OUT:
                    put(x, y, z, wall_block(x, y, z))
                    wall_cells.append((x, y, z, dx, dz))
                elif d <= R_IN:
                    put(x, y, z, AIR)
    # floors (spruce, with a ladder hole on the east side) and ceilings
    for fy in FLOORS[1:]:
        ox, oz = lean(fy)
        for dz in range(-4, 5):
            for dx in range(-4, 5):
                if math.hypot(dx, dz) <= R_IN:
                    put(cx + ox + dx, fy, cz + oz + dz, tb("spruce_planks"))
        put(cx + ox + 2, fy, cz + oz, AIR)                   # ladder hole
    put(cx, g + 1, cz, tb("chiseled_stone_bricks"))           # ground floor centre stone
    # ladder up the east inner wall, floor to floor (shifts with the lean)
    for y in range(g + 2, TOP_WALL + 1):
        ox, oz = lean(y)
        put(cx + ox + 2, y, cz + oz, tb("ladder|facing=west"))
        put(cx + ox + 3, y, cz + oz, wall_block(cx + ox + 3, y, cz + oz))

    # buttresses on the diagonals (one diagonal holds the turret instead)
    for ax, az in ((-1, -1), (-1, 1), (1, 1)):
        for step, (rr, hh) in enumerate(((4.6, 9), (5.6, 6), (6.5, 3))):
            x = cx + int(round(ax * rr / 1.414))
            z = cz + int(round(az * rr / 1.414))
            for y in range(g + 1, g + 2 + hh):              # from the apron up: nothing floats
                put(x, y, z, wall_block(x, y, z) if step == 0 else tb("stone_bricks"))
            put(x, g + 2 + hh, z, tb(f"stone_brick_stairs|facing={toward(-ax, -az)},half=bottom"))

    # side turret (north-east), with its own little hat
    tx, tz = cx + 4, cz - 4
    for y in range(g + 1, g + 18):
        for dz in range(-3, 4):
            for dx in range(-3, 4):
                d = math.hypot(dx, dz)
                if d <= 2.3:
                    m = AIR if d <= 1.2 and y > g + 1 else wall_block(tx + dx, y, tz + dz)
                    put(tx + dx, y, tz + dz, m)
    smooth_cone([(y, tx, tz, 3.0 * (1 - k / 7) + 0.3) for k, y in enumerate(range(g + 18, g + 25))],
                lambda i: tb("deepslate_tiles"), tb("deepslate_tile_slab|type=bottom,waterlogged=false"),
                hollow=False)
    put(tx, g + 25, tz, tb("end_rod|facing=up"))
    for y in (g + 7, g + 13):                                 # turret slit windows
        put(tx + 2, y, tz, tb("purple_stained_glass_pane|north=true,south=true"))
        put(tx, y, tz - 2, tb("purple_stained_glass_pane|east=true,west=true"))

    # windows: two per storey, rotating round the tower so they spiral up
    for n, fy in enumerate(FLOORS):
        for k in range(2):
            ang = n * 1.3 + k * math.pi + 0.6
            ddx, ddz = math.cos(ang), math.sin(ang)
            for yy in (fy + 3, fy + 4):
                ox, oz = lean(yy)
                x = cx + ox + int(round(ddx * 3.9))
                z = cz + oz + int(round(ddz * 3.9))
                if abs(ddx) >= abs(ddz):
                    put(x, yy, z, tb("purple_stained_glass_pane|north=true,south=true"))
                else:
                    put(x, yy, z, tb("purple_stained_glass_pane|east=true,west=true"))
            ox, oz = lean(fy + 5)
            x = cx + ox + int(round(ddx * 3.9))
            z = cz + oz + int(round(ddz * 3.9))
            put(x, fy + 5, z, tb("chiseled_stone_bricks") if fy < g + 17 else tb("polished_deepslate"))

    # door on the west face, arched, with lantern posts and a worn path
    dx0 = cx - 4
    for y in (g + 2, g + 3):
        put(dx0, y, cz, AIR)
    put(dx0, g + 2, cz, tb("dark_oak_door|facing=east,half=lower,hinge=left,open=false"))
    put(dx0, g + 3, cz, tb("dark_oak_door|facing=east,half=upper,hinge=left,open=false"))
    put(dx0, g + 4, cz, tb("chiseled_stone_bricks"))
    put(dx0, g + 4, cz - 1, tb("stone_brick_stairs|facing=south,half=top"))
    put(dx0, g + 4, cz + 1, tb("stone_brick_stairs|facing=north,half=top"))
    for sz in (-2, 2):
        put(cx - 7, g + 1, cz + sz, tb("stone_bricks"))
        put(cx - 7, g + 2, cz + sz, tb("stone_brick_wall|up=true"))
        put(cx - 7, g + 3, cz + sz, tb("soul_lantern|hanging=false"))
    for k in range(1, 9):                                    # path out into the valley
        for sz in (-1, 0, 1):
            if rng.random() < 0.8 - k * 0.07:
                x, z = cx - 7 - k, cz + sz
                gy = height[z * W + x]
                put(x, gy, z, tb("dirt_path") if rng.random() < 0.6 else tb("coarse_dirt"))
                put(x, gy + 1, z, AIR)
                tops[z * W + x] = DIRT_PATH

    # balcony round the third storey, on dark oak brackets
    by = FLOORS[2]
    ox, oz = lean(by)
    fence = set()
    for dz in range(-7, 8):
        for dx in range(-7, 8):
            d = math.hypot(dx, dz)
            x, z = cx + ox + dx, cz + oz + dz
            if R_OUT < d <= 6.2:
                put(x, by, z, tb("spruce_planks"))
            if 5.4 < d <= 6.2:
                fence.add((x, z))
    for (x, z) in fence:
        st = ",".join(f"{nm}={'true' if (x + ddx, z + ddz) in fence else 'false'}"
                      for nm, ddx, ddz in (("north", 0, -1), ("south", 0, 1), ("east", 1, 0), ("west", -1, 0)))
        put(x, by + 1, z, tb(f"dark_oak_fence|{st}"))
    def solid(x, y, z):
        return vat(x, y, z) not in (AIR, WATER, FALLING) and vat(x, y, z) not in SCATTER_FREE

    for k in range(8):                                       # brackets: corbels set against the wall
        ang = k * math.pi / 4 + 0.39
        for rr in (4.6, 4.9, 5.2, 5.5):                      # first open cell out from the wall
            x = cx + ox + int(round(math.cos(ang) * rr))
            z = cz + oz + int(round(math.sin(ang) * rr))
            if vat(x, by - 1, z) == AIR:
                break
        backs = [(nm, x + ddx, z + ddz) for nm, ddx, ddz in
                 (("east", 1, 0), ("west", -1, 0), ("south", 0, 1), ("north", 0, -1)) if solid(x + ddx, by - 1, z + ddz)]
        if not backs:
            continue
        nm, bx, bz = backs[0]
        put(x, by - 1, z, tb(f"dark_oak_stairs|facing={nm},half=top"))
        if solid(bx, by - 2, bz):                            # a second step only where the wall backs it
            put(x, by - 2, z, tb(f"dark_oak_stairs|facing={nm},half=top"))
    # balcony door: an opening on the south face
    for y in (by + 1, by + 2):
        put(cx + ox, y, cz + oz + 4, AIR)
    put(cx + ox, by + 3, cz + oz + 4, tb("chiseled_stone_bricks"))

    # roof: a wizard's hat. Flat slab brim, purple hat band, then a tall hollow
    # cone of deepslate tiles whose tip droops over to the south-west, amethyst on the end
    ry0 = TOP_WALL + 1
    hx, hz = lean(ry0)
    hcx, hcz = cx + hx, cz + hz
    for dz in range(-8, 9):                                  # brim
        for dx in range(-8, 9):
            d = math.hypot(dx, dz)
            x, z = hcx + dx, hcz + dz
            if d <= R_IN:
                put(x, ry0, z, AIR)                          # the attic opens up into the hat
            elif d <= 5.3:
                put(x, ry0, z, tb("deepslate_tiles"))
            elif d <= 6.9 + (h2(x, z, seed + 503) - 0.5) * 0.6:
                put(x, ry0, z, tb("deepslate_tile_slab|type=bottom,waterlogged=false"))
            if 5.3 < d <= 6.3:                               # eave trim under the brim
                put(x, ry0 - 1, z, tb(f"deepslate_tile_stairs|facing={toward(hcx - x, hcz - z)},half=top"))
    RH = 22
    layers = []
    for k in range(1, RH + 1):
        t = k / RH
        r = 4.7 * (1 - t) ** 1.05 + 0.4
        bend = 5.5 * t ** 2.6                                # droop
        layers.append((ry0 + k, hcx - bend * 0.8, hcz + bend * 0.6, r))
    smooth_cone(layers, lambda i: tb("purple_terracotta") if i < 2 else tb("deepslate_tiles"),
                tb("deepslate_tile_slab|type=bottom,waterlogged=false"), slab_from=2)
    y, ccx, ccz, r = layers[-1]
    tip = (int(round(ccx)), y, int(round(ccz)))
    put(tip[0], tip[1] + 1, tip[2], tb("amethyst_block"))
    put(tip[0], tip[1] + 2, tip[2], tb("amethyst_cluster|facing=up"))
    # soul lanterns hanging from the brim
    for ang in (0.4, 2.0, 3.6, 5.2):
        x = hcx + int(round(math.cos(ang) * 6.0))
        z = hcz + int(round(math.sin(ang) * 6.0))
        put(x, ry0 - 1, z, tb("iron_chain|axis=y"))
        put(x, ry0 - 2, z, tb("soul_lantern|hanging=true"))

    # ivy creeping up the north and west faces
    for (x, y, z, dx, dz) in wall_cells:
        if y > g + 16 or not (dz < -2 or dx < -2):
            continue
        ox, oz = lean(y)
        ddx, ddz = x - (cx + ox), z - (cz + oz)
        if abs(ddx) >= abs(ddz):                             # step straight out of the face, never diagonally
            nx, nz = x + (1 if ddx > 0 else -1), z
        else:
            nx, nz = x, z + (1 if ddz > 0 else -1)
        if vat(nx, y, nz) != AIR or not solid(x, y, z):
            continue
        if h2(x, z, seed + 501) < 0.35 and h2(x, y, seed + 502) < 0.75 - (y - g) * 0.03:
            put(nx, y, nz, tb(f"vine|{toward(x - nx, z - nz)}=true"))

    # --- furnishings -----------------------------------------------------
    def at(fy, dx, dz, name):
        ox, oz = lean(fy + 1)
        put(cx + ox + dx, fy + 1, cz + oz + dz, tb(name))

    # ground floor: workshop
    f = FLOORS[0]
    at(f, 0, 0, "enchanting_table")                         # walk in from the door (west) to the ladder (east)
    for dx, dz in ((-2, -2), (-2, 2), (2, -2), (2, 2), (-1, -3), (-1, 3)):
        at(f, dx, dz, "bookshelf")
    at(f, 0, 3, "brewing_stand")
    at(f, 0, -3, "water_cauldron|level=3")
    at(f, 1, 2, "barrel|facing=up,open=false")
    at(f, 1, -2, "candle|candles=3,lit=true")
    # library
    f = FLOORS[1]
    for dx, dz in ((-3, -1), (-3, 0), (-3, 1), (-2, -2), (-2, 2), (-1, -3), (-1, 3), (0, -3), (0, 3)):
        at(f, dx, dz, "bookshelf")
        ox, oz = lean(f + 2)
        put(cx + ox + dx, f + 2, cz + oz + dz, tb("chiseled_bookshelf|facing=east,slot_0_occupied=true,slot_1_occupied=true,slot_2_occupied=false,slot_3_occupied=true,slot_4_occupied=true,slot_5_occupied=false")
            if (dx + dz) % 2 else tb("bookshelf"))
    at(f, 0, 0, "lectern|facing=west,has_book=false,powered=false")
    at(f, 1, 1, "chest|facing=west,type=single,waterlogged=false")
    at(f, 1, -1, "purple_candle|candles=4,lit=true")
    # study
    f = FLOORS[2]
    for dz in range(-2, 3):
        for dx in range(-2, 2):
            if math.hypot(dx, dz) <= 2.3:
                at(f, dx, dz, "purple_carpet")
    at(f, -2, 0, "lectern|facing=east,has_book=false,powered=false")
    at(f, -2, -2, "flower_pot")
    at(f, 1, -2, "potted_allium")
    at(f, 0, 2, "candle|candles=2,lit=true")
    # attic under the hat: the arcane room
    f = FLOORS[3]
    at(f, 0, 0, "amethyst_block")
    ox, oz = lean(f + 2)
    put(cx + ox, f + 2, cz + oz, tb("amethyst_cluster|facing=up"))
    for dx, dz in ((-2, -1), (-2, 1), (1, -2), (1, 2), (-1, 2)):
        at(f, dx, dz, "purple_candle|candles=3,lit=true")
    at(f, -2, 0, "crying_obsidian")
    for fy in FLOORS[1:]:                                     # lanterns hanging from each ceiling
        ox, oz = lean(fy - 1)
        put(cx + ox - 1, fy - 1, cz + oz, tb("soul_lantern|hanging=true"))


build_wizard_tower(TOWER[0], TOWER[1], TOWER_L)

# ------------------------------------------------------------- river bridge
# A rustic timber footbridge across the river, between two spots stood on
# in-game. A 3-wide spruce deck runs diagonally bank to bank, arching about a
# block and a half over the water in half-slab steps (walkable without
# jumping), with fence railings on log curbs, log trestle legs into the river
# bed, mossy cobblestone footings on the banks and lantern posts at the corners.
BRIDGE_A = (144.5, 98.5, 69.5)                              # (x, z, walking height) on the south-west bank
BRIDGE_B = (149.5, 93.5, 70.0)                              # on the north-east bank


def build_bridge():
    ax, az, ha = BRIDGE_A
    bx, bz, hb = BRIDGE_B
    L = math.hypot(bx - ax, bz - az)
    ux, uz = (bx - ax) / L, (bz - az) / L
    ext = 1.2 / L                                            # deck runs a block onto each bank
    cells = {}                                               # (x, z) -> (t, perpendicular distance)
    for z in range(int(min(az, bz)) - 4, int(max(az, bz)) + 5):
        for x in range(int(min(ax, bx)) - 4, int(max(ax, bx)) + 5):
            px, pz = x + 0.5 - ax, z + 0.5 - az
            t = (px * ux + pz * uz) / L
            dp = abs(-px * uz + pz * ux)
            if -ext <= t <= 1 + ext and dp <= 2.2:
                cells[(x, z)] = (t, dp)

    def top(t):                                              # walking height, in half blocks
        tc = min(1.0, max(0.0, t))
        h = ha + (hb - ha) * tc + 1.6 * math.sin(math.pi * tc)
        return round(h * 2) / 2

    deck = {k: v for k, v in cells.items() if v[1] <= 1.45}
    rail = {k: v for k, v in cells.items() if v[1] > 1.45 and 0.04 <= v[0] <= 0.96}
    # clear the way: plants, leaves, boulders above the deck
    for (x, z), (t, dp) in list(deck.items()) + list(rail.items()):
        base = int(math.floor(top(t)))
        for y in range(base, base + 5):
            put(x, y, z, AIR)
    for (x, z), (t, dp) in deck.items():
        h = top(t)
        if h % 1:                                            # half step: slab
            y = int(math.floor(h))
            put(x, y, z, B_SLAB)
            under = y - 1
        else:
            y = int(h) - 1
            put(x, y, z, B_PLANK)
            under = y - 1
        g = height[z * W + x]
        if t < 0.05 or t > 0.95:                             # footings: stone down into the bank
            for yy in range(g, under + 1):
                put(x, yy, z, MOSSY_COBBLE if h2(x, yy, seed + 481) < 0.5 else COBBLE)
        elif dp > 0.9:                                       # thicker edge beam under the deck
            put(x, under, z, B_PLANK)
    for (x, z), (t, dp) in rail.items():                     # log curb under the railing
        y = int(math.ceil(top(t))) - 1
        put(x, y, z, B_LOG)
        g = height[z * W + x]
        if t < 0.08 or t > 0.92:
            for yy in range(g, y):
                put(x, yy, z, MOSSY_COBBLE)
    rail_y = {(x, z): int(math.ceil(top(t))) for (x, z), (t, dp) in rail.items()}
    for (x, z), y in rail_y.items():
        st = ",".join(f"{nm}={'true' if (x + ddx, z + ddz) in rail_y else 'false'}"
                      for nm, ddx, ddz in (("north", 0, -1), ("south", 0, 1), ("east", 1, 0), ("west", -1, 0)))
        put(x, y, z, tb(f"spruce_fence|{st},waterlogged=false"))
    # lantern posts at the four corners
    for side in (1, -1):
        for end in (0, 1):
            cand = [(k, v) for k, v in rail.items() if (v[0] < 0.5) == (end == 0)
                    and ((k[0] + 0.5 - ax) * -uz + (k[1] + 0.5 - az) * ux) * side > 0]
            if not cand:
                continue
            (x, z), (t, dp) = min(cand, key=lambda kv: abs(kv[1][0] - (0.04 if end == 0 else 0.96)))
            y = rail_y[(x, z)]
            put(x, y + 1, z, tb("spruce_fence|north=false,south=false,east=false,west=false,waterlogged=false"))
            put(x, y + 2, z, tb("lantern|hanging=false,waterlogged=false"))
    # trestle legs into the river bed, a pair at a third and two thirds across
    for tt in (0.33, 0.67):
        for side in (1, -1):
            cx_ = ax + ux * L * tt + (-uz) * 1.1 * side
            cz_ = az + uz * L * tt + ux * 1.1 * side
            x, z = int(math.floor(cx_)), int(math.floor(cz_))
            g = height[z * W + x]
            y_top = int(math.floor(top(tt))) - 2
            for yy in range(g + 1, y_top + 1):
                put(x, yy, z, B_LOG)
    print(f"river bridge from x={ax}, z={az} to x={bx}, z={bz}: {len(deck)} deck, {len(rail)} rail blocks")


B_PLANK = block("spruce_planks")
B_SLAB = block("spruce_slab|type=bottom,waterlogged=false")
B_LOG = block("stripped_spruce_log|axis=y")
build_bridge()


# -------------------------------------------------------------- training yard
# Worn ground, a fenced sparring ring open to the west (where the path comes
# in), a row of straw dummies, an archery line of targets backed by hay, a
# weapon rack with grindstone and anvil, a campfire with log seats, lantern
# posts at the entrance and a banner. Every piece sits on the levelled ground.
def build_training_yard(cx, cz, g):
    rng = random.Random(seed + 460)
    B = tb

    def ground(dx, dz):
        return height[(cz + dz) * W + cx + dx]

    # worn, trampled ground
    for dz in range(-9, 10):
        for dx in range(-9, 10):
            d = math.hypot(dx, dz)
            x, z = cx + dx, cz + dz
            if d > 8.5 + (h2(x, z, seed + 461) - 0.5) * 2:
                continue
            gy = height[z * W + x]
            r = h2(x, z, seed + 462) + (0.35 if d < 5 else 0)
            m = B("coarse_dirt") if r > 0.95 else B("dirt_path") if r > 0.8 else B("rooted_dirt") if r > 0.7 else None
            if m is not None:
                put(x, gy, z, m)
                tops[z * W + x] = DIRT_PATH
            for y in range(gy + 1, gy + 4):
                if vat(x, y, z) in SCATTER_FREE:
                    put(x, y, z, AIR)

    # sparring ring: fence circle, open to the west and east
    ring = set()
    for dz in range(-6, 7):
        for dx in range(-6, 7):
            d = math.hypot(dx, dz)
            if 4.0 < d <= 4.9 and not (abs(dz) <= 1 and abs(dx) >= 3):
                ring.add((cx + dx, cz + dz))
    for (x, z) in ring:
        st = ",".join(f"{nm}={'true' if (x + ddx, z + ddz) in ring else 'false'}"
                      for nm, ddx, ddz in (("north", 0, -1), ("south", 0, 1), ("east", 1, 0), ("west", -1, 0)))
        put(x, height[z * W + x] + 1, z, B(f"spruce_fence|{st},waterlogged=false"))
    for dz in range(-3, 4):                                  # packed sand-and-mud floor inside
        for dx in range(-3, 4):
            if math.hypot(dx, dz) <= 3.6:
                x, z = cx + dx, cz + dz
                put(x, height[z * W + x], z, B("packed_mud") if h2(x, z, seed + 463) < 0.4 else B("coarse_dirt"))
    # entrance posts with lanterns at both gaps
    for sx in (-5, 5):
        for sz in (-2, 2):
            x, z = cx + sx, cz + sz
            gy = height[z * W + x]
            put(x, gy + 1, z, B("stripped_spruce_log|axis=y"))
            put(x, gy + 2, z, B("spruce_fence|north=false,south=false,east=false,west=false,waterlogged=false"))
            put(x, gy + 3, z, B("lantern|hanging=false,waterlogged=false"))

    # straw dummies in a row on the north side, facing the ring
    for dx in (-3, 0, 3):
        x, z = cx + dx, cz - 7
        gy = height[z * W + x]
        put(x, gy + 1, z, B("oak_fence|north=false,south=false,east=false,west=false,waterlogged=false"))
        put(x, gy + 2, z, B("hay_block|axis=y"))
        put(x - 1, gy + 2, z, B("stripped_spruce_log|axis=x"))   # arms
        put(x + 1, gy + 2, z, B("stripped_spruce_log|axis=x"))
        put(x, gy + 3, z, B("carved_pumpkin|facing=south"))
        put(x, gy, z + 1, B("hay_block|axis=x") if dx == 0 else B("coarse_dirt"))   # straw knocked loose

    # archery line on the south side: targets on posts, hay stacked behind
    for dx in (-3, 0, 3):
        x, z = cx + dx, cz + 7
        gy = height[z * W + x]
        put(x, gy + 1, z, B("oak_fence|north=false,south=false,east=false,west=false,waterlogged=false"))
        put(x, gy + 2, z, B("target|power=0"))
        put(x, gy + 1, z + 1, B("hay_block|axis=x"))
        if rng.random() < 0.6:
            put(x, gy + 2, z + 1, B("hay_block|axis=z"))

    # weapon rack and smithing corner on the east side
    for dz in (-1, 1):
        x, z = cx + 7, cz + dz
        gy = height[z * W + x]
        put(x, gy + 1, z, B("stripped_spruce_log|axis=y"))
        put(x, gy + 2, z, B("stripped_spruce_log|axis=y"))
    for dz in (-1, 0, 1):
        x, z = cx + 7, cz + dz
        put(x, height[z * W + x] + 3, z, B("spruce_slab|type=bottom,waterlogged=false"))
    x, z = cx + 7, cz
    put(x, height[z * W + x] + 1, z, B("grindstone|face=floor,facing=north"))
    x, z = cx + 6, cz + 3
    put(x, height[z * W + x] + 1, z, B("anvil|facing=north"))
    for (ddx, ddz) in ((7, 3), (6, -3), (7, -3)):
        x, z = cx + ddx, cz + ddz
        put(x, height[z * W + x] + 1, z, B("barrel|facing=up,open=false"))
    x, z = cx + 6, cz - 4
    gy = height[z * W + x]
    put(x, gy + 1, z, B("spruce_fence|north=false,south=false,east=false,west=false,waterlogged=false"))
    put(x, gy + 2, z, B("red_banner|rotation=12"))

    # campfire with log seats, south-west, by the path
    fx, fz = cx - 6, cz + 4
    gy = height[fz * W + fx]
    put(fx, gy + 1, fz, B("campfire|lit=true,signal_fire=false,facing=north,waterlogged=false"))
    for (ddx, ddz, ax) in ((0, 2, "x"), (1, 2, "x"), (-2, 0, "z"), (-2, -1, "z"), (2, -1, "z")):
        x, z = fx + ddx, fz + ddz
        put(x, height[z * W + x] + 1, z, B(f"spruce_log|axis={ax}"))
    # loose hay bales about the place
    for (ddx, ddz) in ((-5, -6), (5, -6), (4, 6)):
        x, z = cx + ddx, cz + ddz
        put(x, height[z * W + x] + 1, z, B(f"hay_block|axis={'x' if rng.random() < 0.5 else 'z'}"))


build_training_yard(TRAIN[0], TRAIN[1], TRAIN_L)
print(f"training yard at x={TRAIN[0]}, z={TRAIN[1]}, ground y={TRAIN_L}")

# ------------------------------------------------------------- ledge cave
# A cave in the cliff behind the mossy ledge under the north wall (pointed at
# in-game). The mouth opens off the ledge, the tunnel runs north into the
# mountain and curves right (east) into a small chamber. The floor stays level
# so it walks without jumping: grass at the mouth, giving way to moss and
# rooted dirt, then gravel, then bare stone. Alive inside: moss and hanging
# roots by the light, glow lichen, cave vines with glow berries, dripstone,
# and a chamber with a spore blossom over a little spring pool.
CAVE_MOUTH = (141, 67)


def build_ledge_cave():
    rng = random.Random(seed + 470)
    mx, mz = CAVE_MOUTH
    F0 = height[mz * W + mx]                                 # ledge floor level at the mouth
    # floor drops a block at a time going in (each drop gets a half-slab), then
    # rises one into the chamber: (depth from, offset from the ledge)
    STEPS = [(0.0, 0), (5.0, -1), (9.0, -2), (13.5, -3), (18.0, -4), (24.0, -3)]

    def level(dep):
        off = 0
        for d0, o in STEPS:
            if dep >= d0:
                off = o
        return F0 + off

    # centreline: north out of the ledge with a gentle sway, a quarter turn right
    # (east), on to the chamber
    pts = [(mx + math.sin(k / 5.0) * 0.9 + (h2(k, 3, seed + 471) - 0.5) * 0.3, mz - k * 0.5) for k in range(15)]
    ax, az, R = pts[-1][0] + 9, mz - 7, 9.0
    for k in range(1, 29):
        th = (k / 28) * math.pi / 2
        pts.append((ax - R * math.cos(th), az - R * math.sin(th)))
    ex, ez = pts[-1]
    for k in range(1, 15):
        pts.append((ex + k * 0.5, ez + math.sin(k / 4) * 0.5))
    CX, CZ = pts[-1][0] + 4.5, pts[-1][1]                    # chamber centre
    cdepth = len(pts) * 0.5

    # Carve as a chain of overlapping rounded cross-sections (ellipses whose
    # bottom is cut flat by the floor), roughened voxel by voxel, so walls bow
    # in at the floor and the roof arches instead of standing straight up.
    # The mouth flares into a wide, tall, irregular opening that narrows in.
    vox = {}                                                 # (x, y, z) -> (depth, floor y)

    def carve(cx_, cz_, yc, rx, ry, rz, depth, fl, rough=0.35):
        for dz in range(-int(rz) - 2, int(rz) + 3):
            for dx in range(-int(rx) - 2, int(rx) + 3):
                for dy in range(-int(ry) - 2, int(ry) + 3):
                    x, y, z = int(round(cx_)) + dx, int(round(yc)) + dy, int(round(cz_)) + dz
                    if y <= fl:
                        continue
                    e = ((x - cx_) / rx) ** 2 + ((y - yc) / ry) ** 2 + ((z - cz_) / rz) ** 2
                    e += (h2(x * 7 + y, z * 3 - y, seed + 479) - 0.5) * rough
                    if e <= 1.0:
                        k = (x, y, z)
                        if k not in vox or vox[k][0] > depth:
                            vox[k] = (depth, fl)

    for n, (px, pz) in enumerate(pts):
        depth = n * 0.5
        flare = max(0.0, 1 - depth / 5.0)                    # 1 at the mouth, 0 from 5 blocks in
        w = 2.3 + min(0.6, depth * 0.03) + flare * 1.3 + (h2(n, 5, seed + 472) - 0.5) * 0.5
        H = 5.0 + min(0.8, depth * 0.04) + flare * 1.6 + (h2(n, 7, seed + 473) - 0.5) * 1.0
        fl = level(depth)
        hcol = min(height[int(round(pz + oz_)) * W + int(round(px + ox_))]
                   for ox_, oz_ in ((0, 0), (1, 0), (-1, 0), (0, -1)))
        if hcol > fl + 3:                                    # keep a rock lintel over the mouth
            H = min(H, hcol - fl - 1.5)
        ry = H * 0.55
        yc = fl + 0.5 + ry * 0.9
        carve(px, pz, yc, w, ry, w, depth, fl)
    cfl = level(cdepth)
    for k in range(3):                                       # chamber: three overlapping domes
        ox_, oz_ = ((0, 0), (-1.5, 1.2), (1.6, -1.0))[k]
        carve(CX + ox_, CZ + oz_, cfl + 1.2, 5.6 - k * 0.8, 6.2 - k * 0.9, 4.9 - k * 0.6, cdepth, cfl, rough=0.4)

    # each column keeps the floor of the cross-section nearest the mouth
    col_fl = {}
    for (x, y, z), (dep, fl) in vox.items():
        if (x, z) not in col_fl or col_fl[(x, z)][0] > dep:
            col_fl[(x, z)] = (dep, fl)
    # raised rocky rim round the chamber's edge
    for (x, z), (dep, fl) in list(col_fl.items()):
        if dep >= cdepth - 0.1 and math.hypot(x - CX, (z - CZ) * 1.15) > 4.8:
            col_fl[(x, z)] = (dep, cfl + 1)
    air = {}
    for (x, y, z), (dep, fl) in vox.items():
        cdep, cf = col_fl[(x, z)]
        if y > cf:
            air[(x, y, z)] = cdep
            put(x, y, z, AIR)
    floor = {xz: v for xz, v in col_fl.items() if (xz[0], v[1] + 1, xz[1]) in air}

    def floor_block(x, z, dep):
        r = h2(x, z, seed + 475)
        if dep < 3.5:
            return GRASS if r < 0.8 else MOSS
        if dep < 7:
            t = (dep - 3.5) / 3.5
            return GRASS if r < 0.6 - t * 0.5 else MOSS if r < 0.85 - t * 0.3 else tb("rooted_dirt")
        if dep < 11:
            return MOSS if r < 0.25 else tb("rooted_dirt") if r < 0.4 else COARSE if r < 0.6 else GRAVEL if r < 0.8 else STONE
        return STONE if r < 0.5 else ANDESITE if r < 0.72 else GRAVEL if r < 0.85 else TUFF

    for (x, z), (dep, fl) in floor.items():
        put(x, fl, z, floor_block(x, z, dep))
        for y in range(fl - 2, fl):
            if vat(x, y, z) in (AIR, WATER):
                put(x, y, z, STONE)
    # half-slab on the low side of every one-block step
    for (x, z), (dep, fl) in floor.items():
        if any(floor.get((x + ddx, z + ddz), (0, -99))[1] == fl + 1 for ddx, ddz in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            put(x, fl + 1, z, tb("mossy_cobblestone_slab|type=bottom,waterlogged=false") if dep < 12
                else tb("stone_slab|type=bottom,waterlogged=false"))

    def solid(x, y, z):
        return (x, y, z) not in air and vat(x, y, z) not in (AIR, WATER)

    # walls near the mouth go mossy; glow lichen further in
    for (x, y, z), dep in air.items():
        if vat(x, y, z) != AIR:
            continue
        for nm, ddx, ddz in (("east", 1, 0), ("west", -1, 0), ("south", 0, 1), ("north", 0, -1)):
            q = (x + ddx, y, z + ddz)
            if not solid(*q):
                continue
            r = h2(q[0] * 3 + q[1], q[2], seed + 476)
            if dep < 6 and r < 0.45 - dep * 0.06:
                put(*q, MOSS if r < 0.3 else MOSSY_COBBLE)
            elif dep >= 5 and r < 0.10:
                put(x, y, z, tb(f"glow_lichen|{nm}=true,waterlogged=false"))
                break

    ceil = [(x, y, z, dep) for (x, y, z), dep in air.items()
            if solid(x, y + 1, z) and y > col_fl[(x, z)][1] + 3]
    rng.shuffle(ceil)
    for (x, y, z, dep) in ceil:
        if vat(x, y, z) != AIR:
            continue
        fl = col_fl[(x, z)][1]
        r = rng.random()
        if dep < 6:
            if r < 0.35:
                put(x, y, z, tb("hanging_roots|waterlogged=false"))
        elif r < 0.12:                                       # cave vines, 1-3 long, some berried
            n = rng.randint(1, 3)
            for k in range(n):
                yy = y - k
                if yy <= fl + 2 or vat(x, yy, z) != AIR:
                    break
                berries = "true" if rng.random() < 0.55 else "false"
                last = k == n - 1 or yy - 1 <= fl + 2
                put(x, yy, z, tb(f"cave_vines|age=25,berries={berries}") if last
                    else tb(f"cave_vines_plant|berries={berries}"))
                if last:
                    break
        elif r < 0.2 and dep > 9:                            # stalactites
            if rng.random() < 0.5 and vat(x, y - 1, z) == AIR and y - 1 > fl + 3:
                put(x, y, z, tb("pointed_dripstone|thickness=frustum,vertical_direction=down,waterlogged=false"))
                put(x, y - 1, z, tb("pointed_dripstone|thickness=tip,vertical_direction=down,waterlogged=false"))
            else:
                put(x, y, z, tb("pointed_dripstone|thickness=tip,vertical_direction=down,waterlogged=false"))
            put(x, y + 1, z, tb("dripstone_block"))
    # stalagmites on the deeper floor, keeping a walkable line clear
    for (x, z), (dep, fl) in floor.items():
        if 11 < dep < cdepth - 2 and h2(x, z, seed + 477) < 0.07:
            line_d = min(math.hypot(x - px, z - pz) for px, pz in pts[::4])
            if line_d > 1.4 and vat(x, fl + 1, z) == AIR:
                put(x, fl + 1, z, tb("pointed_dripstone|thickness=tip,vertical_direction=up,waterlogged=false"))
                put(x, fl, z, tb("dripstone_block"))

    # the chamber: spore blossom, spring pool, dripleaf, moss, azalea, mushrooms
    ccx, ccz = int(round(CX)), int(round(CZ))
    top_y = max(y for (x, y, z) in air if x == ccx and z == ccz)
    put(ccx, top_y, ccz, tb("spore_blossom"))
    pool = [(ccx + dx, ccz + dz) for dx, dz in ((1, 1), (2, 1), (1, 2), (2, 2), (3, 2), (2, 3), (0, 2))]
    for (x, z) in pool:
        if (x, z) in floor and floor[(x, z)][1] == cfl:
            put(x, cfl, z, WATER)
            put(x, cfl - 1, z, tb("clay"))
    for (x, z), (dep, fl) in floor.items():
        if dep < cdepth - 0.1 or (x, z) in pool:
            continue
        near_pool = any(abs(x - px) + abs(z - pz) == 1 for px, pz in pool)
        r = h2(x, z, seed + 478)
        if vat(x, fl + 1, z) != AIR:
            continue
        if near_pool and fl == cfl:
            put(x, fl, z, MOSS)
            if r < 0.3:
                put(x, fl + 1, z, tb("big_dripleaf|facing=west,tilt=none,waterlogged=false"))
            elif r < 0.6:
                put(x, fl + 1, z, MOSS_CARPET)
        elif r < 0.25:
            put(x, fl, z, MOSS)
            if r < 0.08:
                put(x, fl + 1, z, tb("azalea") if r < 0.03 else rng.choice(MUSHROOMS))
    global CAVE_FLOOR
    CAVE_FLOOR = {f"{x},{z}": fl for (x, z), (dep, fl) in floor.items()}
    print(f"ledge cave: mouth at x={mx}, z={mz}, floor y {F0} at the mouth down to {F0 - 4}, "
          f"{len(air)} air blocks, chamber at x={ccx}, z={ccz}")
    return air, F0


cave_air, CAVE_F = build_ledge_cave()


# stray leaves: any poplar leaves not joined to a log through other leaves
# (a lone crown tip, a ragged rim cell) would float, so remove them
LEAF_SET = set(LEAVES)
leaf_idx = set()
for lid in LEAVES:
    k = vol.find(bytes([lid]))
    while k != -1:
        leaf_idx.add(k)
        k = vol.find(bytes([lid]), k + 1)
STEPS = (1, -1, W, -W, W * YB, -W * YB)                      # x, y, z neighbours in vol
LOGS = {LOG_Y, LOG_X, LOG_Z, WOOD}
seen_l = set()
n_stray = 0
for k0 in list(leaf_idx):
    if k0 in seen_l:
        continue
    comp, anchored = [k0], False
    seen_l.add(k0)
    j = 0
    while j < len(comp):
        k = comp[j]; j += 1
        for st in STEPS:
            n = k + st
            if 0 <= n < len(vol):
                if vol[n] in LOGS:
                    anchored = True
                elif n in leaf_idx and n not in seen_l:
                    seen_l.add(n)
                    comp.append(n)
    if not anchored:
        for k in comp:
            vol[k] = AIR
        n_stray += len(comp)
print(f"removed {n_stray} stray leaf blocks")

# footpath finishing pass (after trees, scatter and the tower): headroom under
# the canopy, and the half-steps again in case anything was built over them
LEAF_IDS = set(LEAVES) | {AZALEA, AZALEA_FLOWER}
for i in range(W * D):
    if tops[i] != DIRT_PATH:
        continue
    x, z = i % W, i // W
    h = height[i]
    for y in range(h + 1, h + 4):
        if vat(x, y, z) in LEAF_IDS:
            put(x, y, z, AIR)
    if i in path_half:
        put(x, h + 1, z, PATH_STEP)
    elif i not in cell_set and vat(x, h + 1, z) == AIR and any(
            0 <= j < W * D and tops[j] == DIRT_PATH and height[j] == h + 1 for j in (i - 1, i + 1, i - W, i + W)):
        put(x, h + 1, z, PATH_STEP)                         # the tower's and the yard's own paths
print(f"wizard tower at x={TOWER[0]}, z={TOWER[1]}, ground y={TOWER_L}, hat tip y~{TOWER_L + 47}")

# ------------------------------------------------------------------ preview
if args.preview:
    ramp = " .:-=+*#%@"
    print("height map (west/ocean on the left, '~' = water, '^' = snow-cap height):")
    for z in range(0, D, 10):
        row = ""
        for x in range(0, W, 5):
            h = height[z * W + x]
            if h < SEA:
                row += "~"
            elif h > SEA + 78:
                row += "^"
            else:
                row += ramp[min(9, (h - SEA) * 10 // 60)]
        print(row)

# ------------------------------------------------------------------- chunks
builds = []
for z0 in range(0, D, cs):
    z1 = min(z0 + cs, D)
    for y0 in range(Y0, TOP + 1, cs):
        y1 = min(y0 + cs, TOP + 1)
        for x0 in range(0, W, cs):
            x1 = min(x0 + cs, W)
            data = b"".join(
                vol[(z * YB + (y - Y0)) * W + x0:(z * YB + (y - Y0)) * W + x1]
                for z in range(z0, z1) for y in range(y0, y1))
            # all-air chunks are kept on purpose: they are one cheap fill box each,
            # and they clear whatever an earlier version of the map left there
            idx_of = {}
            cache = []
            blocks = []
            for m, g in groupby(data):
                run = sum(1 for _ in g)
                if m not in idx_of:
                    idx_of[m] = len(cache) + 1
                    cache.append(PALETTE[m])
                blocks.append(idx_of[m] if run == 1 else [run, idx_of[m]])
            builds.append({
                "BlockCache": cache,
                "Origin": [x0, y0, z0],
                "Size": [x1 - x0, y1 - y0, z1 - z0],
                "Blocks": blocks,
            })

d_out = os.path.join(REPO, "tools", "captures", args.token)
os.makedirs(d_out, exist_ok=True)
for f in os.listdir(d_out):                                 # stale chunks from a previous run
    if f.startswith("chunk_") and f.endswith(".json"):
        os.remove(os.path.join(d_out, f))
with open(os.path.join(d_out, "trees.json"), "w") as f:   # for previews / debugging
    json.dump(tree_list, f)
with open(os.path.join(d_out, "cave_floor.json"), "w") as f:
    json.dump(CAVE_FLOOR, f)
packed = 0
for n_, b in enumerate(builds, 1):
    payload = gzip.compress(json.dumps(b, separators=(",", ":")).encode(), mtime=0)
    b64 = base64.b64encode(payload).decode()
    packed += len(b64)
    with open(os.path.join(d_out, f"chunk_{n_:05d}.json"), "w") as f:
        json.dump({"i": n_, "total": len(builds), "data": b64}, f)

peak = max(height)
pi_ = height.index(peak)
print(f"region {W}x{YB}x{D}, {len(builds)} chunks of {cs}^3 "
      f"(all-air chunks included, so rebuilds clear stale blocks), {packed / 1e6:.2f} MB of base64 -> {d_out}")
print(f"{sum(n_trees.values())} trees: {n_trees}")
print(f"{n_slabs} step slabs (green_wool_slab on grass, smooth_sandstone_slab on sand)")
print(f"sea level y={SEA}, slab y {Y0}..{TOP}, highest column {peak} at x={pi_ % W}, z={pi_ // W}")
print("west edge is ocean; valley floor ~x 80-215; mountain horseshoe wraps the north, east "
      "and south, arms sink into the ocean west of x ~ 60")
if not args.no_pads:
    print(f"pads levelled to y={L}: plaza x={PX}, z={PZ}; shop x={STALL[0]}, z={STALL[1]}; "
          f"blacksmith x={SMITH[0]}, z={SMITH[1]}")
print(f"build with: tools/gen_spawnbuilds.py --send   (token {args.token})")