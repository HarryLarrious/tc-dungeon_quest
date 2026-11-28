#!/usr/bin/env python3
# Procedural terrain for the whole 300x300 Mega plot: ocean to the west (left),
# coast + beach, rolling plains in the middle, ridged mountains to the east
# (right) with snow caps. Terrain only — trees, roads and buildings are built
# in-game on top of it.
#
# It writes chunk files in the same layout tools/receiver.py stores, so
# tools/gen_spawnbuilds.py picks them up and rebuilds
# src/generated/spawnBuilds.tc.
#
# Usage: build_terrain.py [--token NAME] [--chunk N] [--seed N] [--y0 N] [--top N]
#   --chunk N   sub-region edge (default 15 => 15x15x15 chunks)
#               a 300x300x80 region at 5^3 is ~29k chunks and will not
#               compile or run; 15 is the coarsest sensible for hand-building
#               on top of (15^3 => 2400 chunks).
#
# The whole slab is carved: every column is written from the slab floor to
# CARVE_TOP (solid ground, water up to sea level, air above), so the landform
# comes out the same regardless of the plot's existing terrain.

import os
import sys
import json
import gzip
import base64
import array
import math
import argparse

REPO = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))

VALID = set(json.load(open(os.path.expanduser(
    "~/Projects/mcp_servers/terracotta/compiler/src/data/block_ids.json")))) | \
    set(json.load(open(os.path.expanduser(
        "~/Projects/mcp_servers/terracotta/compiler/src/data/item_ids.json"))))

W = 300                             # x extent (west -> east)
D = 300                             # z extent
Y0 = 44                             # slab floor
TOP = 124                           # carve ceiling (everything above is left alone)
SEA = 64                            # sea surface height
YB = TOP - Y0 + 1

PALETTE = [
    "air",                 # 0
    "water",               # 1
    "sand",                # 2
    "gravel",              # 3
    "kelp",                # 4
    "grass_block",         # 5
    "short_grass",         # 6
    "bush",                # 7
    "dirt",                # 8
    "coarse_dirt",         # 9
    "sandstone",           # 10
    "stone",               # 11
    "mossy_cobblestone",   # 12
    "cobblestone",         # 13
    "granite",             # 14
    "polished_granite",    # 15
    "snow_block",          # 16
    "red_sandstone",       # 17
]
for _p in PALETTE:
    if _p not in VALID:
        raise SystemExit(f"unknown block name in palette: {_p}")


def h2(x, z, seed):
    """Hash-based lattice value noise in [0,1]."""
    h = (x * 374761393 + z * 668265263 + seed * 144665) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h ^= h >> 16
    return (h & 0x7FFFFFFF) / 0x7FFFFFFF


def smooth(v):
    return v * v * (3 - 2 * v)


def fbm(x, z, seed, scale, octaves, gain=0.5, lac=2.0):
    """Smooth fBm from bilinear-interpolated value noise."""
    total = norm = 0.0
    amp = 1.0
    freq = 1.0 / scale
    for _ in range(octaves):
        fx, fz = x * freq, z * freq
        ix, iz = math.floor(fx), math.floor(fz)
        u, v = smooth(fx - ix), smooth(fz - iz)
        a = h2(ix, iz, seed) * (1 - u) + h2(ix + 1, iz, seed) * u
        b = h2(ix, iz + 1, seed) * (1 - u) + h2(ix + 1, iz + 1, seed) * u
        total += amp * (a * (1 - v) + b * v)
        norm += amp
        amp *= gain
        freq *= lac
    return total / norm


def ridged(x, z, seed, scale, octaves):
    """Ridged multifractal — sharp mountain spines."""
    total = norm = 0.0
    amp = 1.0
    freq = 1.0 / scale
    for _ in range(octaves):
        fx, fz = x * freq, z * freq
        ix, iz = math.floor(fx), math.floor(fz)
        u, v = smooth(fx - ix), smooth(fz - iz)
        a = h2(ix, iz, seed) * (1 - u) + h2(ix + 1, iz, seed) * u
        b = h2(ix, iz + 1, seed) * (1 - u) + h2(ix + 1, iz + 1, seed) * u
        n = a * (1 - v) + b * v
        total += amp * (1 - abs(2 * n - 1)) ** 2
        norm += amp
        amp *= 0.5
        freq *= 2.0
    return total / norm


ap = argparse.ArgumentParser()
ap.add_argument("--token", default="terrain-map")
ap.add_argument("--chunk", type=int, default=15)
ap.add_argument("--seed", type=int, default=1727)
args = ap.parse_args()
cs = max(2, args.chunk)
seed = args.seed

# ---------------------------------------------------------------- heightmap
height = array.array("h", [0] * (W * D))
surface = array.array("b", [0] * (W * D))

for z in range(D):
    for x in range(W):
        wx = x / (W - 1)                      # 0 = west/ocean, 1 = east/peaks

        hills = fbm(x, z, seed, 46, 5) * 11 + fbm(x, z, seed + 9, 13, 3) * 4
        ridge = ridged(x, z, seed + 3, 34, 5)
        # plains flatten between the coast and the foothills
        flat = 1.0 - 0.75 * math.exp(-((wx - 0.44) ** 2) / 0.012)
        east = (max(0.0, (wx - 0.55) / 0.45)) ** 1.6
        # coastal shelf: deep sea in the west ramps up to dry land by x ~ 0.36W
        t = min(1.0, max(0.0, (wx - 0.18) / 0.18))
        shelf = t * t * (3 - 2 * t)

        h = SEA - 14 + 22 * shelf + hills * flat + east * (6 + ridge * 34)
        h = int(round(h))
        h = max(Y0 + 1, min(TOP - 1, h))
        height[z * W + x] = h

# beach fringe: step the coast down to a sandy shelf over a few passes
for _pass in range(5):
    prev = array.array("h", height)
    for z in range(D):
        for x in range(W):
            i = z * W + x
            h = prev[i]
            if h <= SEA + 1:
                continue
            near_water = (x == 0 or z == 0 or x == W - 1 or z == D - 1
                          or prev[i - 1] < SEA or prev[i + 1] < SEA
                          or prev[i - W] < SEA or prev[i + W] < SEA)
            if near_water and h > SEA + 1:
                height[i] = SEA + 1
    if height == prev:
        break

# ---------------------------------------------------------------- biomes
def pick_surface(h, x, z):
    """Top block for a column from its height."""
    if h < SEA - 4:
        r = h2(x, z, seed + 21)
        if r > 0.90 and h > SEA - 12:
            return 4                            # kelp bed near the shore edge
        return 3 if r < 0.34 else 2             # gravel / sand seabed
    if h < SEA:
        return 2                                # shallow water floor: sand
    if h <= SEA + 1:
        return 2                                # beach
    if h <= SEA + 15:
        r = h2(x + 7, z - 3, seed + 31)
        if r > 0.965:
            return 7                            # bush
        if r > 0.93:
            return 6                            # tuft of grass
        return 5                                # grass
    if h <= SEA + 22:
        r = h2(x - 11, z + 5, seed + 41)
        return 12 if r > 0.80 else 5 if r < 0.16 else 13   # rocky ground
    if h <= SEA + 34:
        r = h2(x + 2, z + 2, seed + 51)
        return 11 if r < 0.30 else 14 if r > 0.78 else 10  # stone/granite/rock
    return 16                                   # snow caps


vol = array.array("h", [0] * (W * YB * D))      # [z][y][x] -> palette index


def col_index(y, z, x):
    return (z * YB + (y - Y0)) * W + x


for z in range(D):
    for x in range(W):
        h = height[z * W + x]
        top = pick_surface(h, x, z)
        for y in range(Y0, TOP + 1):
            if y <= h:
                d = h - y
                if d == 0:
                    m = top
                elif d <= 3:
                    m = 8 if top in (5, 6, 7, 13, 12) else 2 if top == 4 else 11
                elif d <= 9:
                    m = 10 if top in (2, 3, 4) else 11
                else:
                    m = 11 if top in (2, 3, 4, 5, 6, 7, 13, 12) else 14
            elif y <= SEA:
                m = 1                            # water fill
            else:
                m = 0                            # carved air
            vol[col_index(y, z, x)] = m

# ---------------------------------------------------------------- chunks
builds = []
for z0 in range(0, D, cs):
    for y0 in range(Y0, TOP + 1, cs):
        for x0 in range(0, W, cs):
            idx_of = {}
            cache = []
            blocks = []
            last = None
            run = 0
            for z in range(z0, min(z0 + cs, D)):
                zb = z * YB
                for y in range(y0, min(y0 + cs, TOP + 1)):
                    base = (zb + (y - Y0)) * W
                    for x in range(x0, min(x0 + cs, W)):
                        m = vol[base + x]
                        if m == last:
                            run += 1
                            continue
                        if run:
                            blocks.append(idx_of[last] if run == 1 else [run, idx_of[last]])
                        last = m
                        run = 1
                        if m not in idx_of:
                            idx_of[m] = len(cache) + 1
                            cache.append(PALETTE[m])
            if run:
                blocks.append(idx_of[last] if run == 1 else [run, idx_of[last]])
            if set(cache) == {"air"}:
                continue                         # all-air chunk, nothing to place
            builds.append({
                "BlockCache": cache,
                "Origin": [x0, y0, z0],
                "Size": [min(cs, W - x0), min(cs, TOP + 1 - y0), min(cs, D - z0)],
                "Blocks": blocks,
            })

d = os.path.join(REPO, "tools", "captures", args.token)
os.makedirs(d, exist_ok=True)
for f in os.listdir(d):                       # stale chunks from a previous run
    if f.startswith("chunk_") and f.endswith(".json"):
        os.remove(os.path.join(d, f))
packed = 0
for i, b in enumerate(builds, 1):
    payload = gzip.compress(json.dumps(b, separators=(",", ":")).encode())
    b64 = base64.b64encode(payload).decode()
    packed += len(b64)
    with open(os.path.join(d, f"chunk_{i:05d}.json"), "w") as f:
        json.dump({"i": i, "total": len(builds), "data": b64}, f)

xs = [x for c in builds for x in (c["Origin"][0],)]
print(f"region {W}x{TOP-Y0+1}x{D}, {len(builds)} chunks of {cs}^3 "
      f"(all-air chunks skipped), {packed/1e6:.2f} MB of base64 -> {d}")
print(f"sea level y={SEA}, slab y {Y0}..{TOP}, highest column {max(height)} "
      f"at x={height.index(max(height)) % W}, z={height.index(max(height)) // W}")
print("west edge is ocean; plains ~x 120-170; mountains rise east of x ~190")
print(f"build with: tools/gen_spawnbuilds.py --send   (token {args.token})")
