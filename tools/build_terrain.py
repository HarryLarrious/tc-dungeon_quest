#!/usr/bin/env python3
# Procedural terrain for the whole 300x300 Mega plot (dungeon-crawler spawn).
#
# Layout (x = west -> east, z = north -> south):
#   * open ocean on the west edge, sandy coast, a rolling grass valley
#   * a horseshoe of tall canyon-wall mountains: it runs along the north edge,
#     curves around the east (back) end, and returns along the south edge.
#     Both arms taper down and sink into the ocean in the west.
#   * mountain faces are near-vertical, ledged and banded with rock strata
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
if VALID is None:
    print("warning: terracotta block id lists not found, skipping name validation")

PALETTE = []
_IDX = {}


def block(name):
    if VALID is not None and name not in VALID:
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

# ---------------------------------------------------------------- heightmap
height = array.array("h", [0] * (W * D))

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
        if not args.no_pads:
            pw = pad_weight(x, z)
            if pw > 0:
                h = h * (1 - pw) + L * pw                   # level the building sites
        if h > CAP:
            h = CAP + 14 * (1 - math.exp(-(h - CAP) / 14.0))
        height[z * W + x] = max(Y0 + 1, min(TOP - 1, int(round(h))))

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

# ------------------------------------------------------------- rock strata
# Horizontal bands of stone/andesite/tuff/... so cliff faces read as layered rock.
# Each column shifts the bands a little (off) so layers undulate across the walls.
_rng = random.Random(seed * 7 + 1)
_MIX = [(STONE, 6), (ANDESITE, 3), (TUFF, 2), (GRANITE, 2), (DIORITE, 1), (CALCITE, 1)]
_pool = [m for m, w in _MIX for _ in range(w)]
STRATA = []
_last = None
while len(STRATA) < YB + 40:
    m = _rng.choice(_pool)
    if m == _last:
        continue
    _last = m
    STRATA += [m] * (_rng.choice([1, 2]) if m == CALCITE else _rng.choice([2, 3, 3, 4, 5, 6, 8]))

OFF = 10
ROCK = {}
for off in range(-OFF, OFF + 1):
    deep_y = Y0 + 10 + off // 2
    ROCK[off] = bytearray(DEEPSLATE if (Y0 + i) < deep_y else STRATA[i + off + OFF]
                          for i in range(YB))


# ------------------------------------------------------------------ surface
def pick_top(h, sl, x, z):
    """Surface block for a column, or None to leave the strata rock exposed."""
    if h < SEA - 3:                                         # sea floor
        if sl >= 3:
            return None
        r = h2(x, z, seed + 21)
        return GRAVEL if r < 0.18 else CLAY if r < 0.28 else SAND
    if h <= SEA + 1:                                        # beach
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
tops = bytearray([255] * (W * D))                           # surface block per column (255 = bare rock)
for z in range(D):
    for x in range(W):
        i = z * W + x
        h = height[i]
        sl = slope[i]
        n = h - Y0 + 1                                      # blocks of ground in this column
        off = max(-OFF, min(OFF, int((fbm(x, z, seed + 11, 60, 2) - 0.5) * 16)))
        col = bytearray(ROCK[off][:n])

        top = pick_top(h, sl, x, z)
        if top is not None:
            tops[i] = top
            col[n - 1] = top
            if top in (GRASS, COARSE, MOSS):
                for k in range(1, 4):
                    col[n - 1 - k] = DIRT
            elif top in (SAND, GRAVEL, CLAY):
                for k in range(1, 7):
                    col[n - 1 - k] = SAND if k <= 3 else SANDSTONE
            elif top == SNOW:
                col[n - 2] = SNOW

        if h < SEA:
            col += bytes([WATER]) * (SEA - h)
        col += bytes(YB - len(col))                         # air (index 0)

        plant, plen = ((AIR, 0) if (not args.no_pads and pad_weight(x, z) > 0.3)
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
        if slab is None or h < SEA or h + 1 > TOP:
            continue
        up = ((x > 0 and height[i - 1] == h + 1) or
              (x < W - 1 and height[i + 1] == h + 1) or
              (z > 0 and height[i - W] == h + 1) or
              (z < D - 1 and height[i + W] == h + 1))
        if up:
            vol[(z * YB + (h + 1 - Y0)) * W + x] = slab
            n_slabs += 1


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
            if not any(data):
                continue                                    # all-air chunk, nothing to place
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
      f"(all-air chunks skipped), {packed / 1e6:.2f} MB of base64 -> {d_out}")
print(f"{n_slabs} step slabs (green_wool_slab on grass, smooth_sandstone_slab on sand)")
print(f"sea level y={SEA}, slab y {Y0}..{TOP}, highest column {peak} at x={pi_ % W}, z={pi_ // W}")
print("west edge is ocean; valley floor ~x 80-215; mountain horseshoe wraps the north, east "
      "and south, arms sink into the ocean west of x ~ 60")
if not args.no_pads:
    print(f"pads levelled to y={L}: plaza x={PX}, z={PZ}; shop x={STALL[0]}, z={STALL[1]}; "
          f"blacksmith x={SMITH[0]}, z={SMITH[1]}")
print(f"build with: tools/gen_spawnbuilds.py --send   (token {args.token})")