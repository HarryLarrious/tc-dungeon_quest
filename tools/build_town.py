#!/usr/bin/env python3
# Procedural map generator: a medieval seaside town for the dungeon quest.
#
#   ocean (west/left) -> beach -> docks -> town plaza (statue + spawn pad)
#       -> open-air blacksmith -> market stall -> houses -> mountains (east/right)
#
# It writes chunk files in exactly the layout tools/receiver.py stores
# (tools/captures/<token>/chunk_NNNNN.json, data = gzip+base64 of the build
# JSON), so tools/gen_spawnbuilds.py can pick them up and rebuild
# src/generated/spawnBuilds.tc.
#
# Usage: build_town.py [--token NAME] [--chunk N]
#   --chunk N  sub-region size (default 5 => 5x5x5 chunks)

import os
import sys
import json
import gzip
import base64
import random
import argparse
from collections import defaultdict

REPO = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))

# Ground truth for legal block names: the compiler's own block + item lists.
BLOCKS = set(json.load(open(os.path.expanduser(
    "~/Projects/mcp_servers/terracotta/compiler/src/data/block_ids.json"))))
ITEMS = set(json.load(open(os.path.expanduser(
    "~/Projects/mcp_servers/terracotta/compiler/src/data/item_ids.json"))))
VALID = BLOCKS | ITEMS

# Region: x = west..east (ocean at low x), y = 50..74, z = north/south
X0, X1 = 100, 159
Y0, Y1 = 50, 74
Z0, Z1 = 100, 159

SPAWN = (129, 55, 124)          # players spawn here, in front of the statue
STATUE = (133, 55, 124)         # statue base corner-ish anchor (center below)

grid = {}                       # (x,y,z) -> block name


used = set()


def setb(x, y, z, name):
    """Set one voxel, rejecting any name the compiler does not know."""
    if name not in VALID:
        raise SystemExit(f"unknown block name: {name}")
    used.add(name)
    if X0 <= x <= X1 and Y0 <= y <= Y1 and Z0 <= z <= Z1:
        grid[(x, y, z)] = name


def box(x0, y0, z0, x1, y1, z1, name):
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            for z in range(z0, z1 + 1):
                setb(x, y, z, name)


def rect(x0, z0, x1, z1, y, name):
    for x in range(x0, x1 + 1):
        for z in range(z0, z1 + 1):
            setb(x, y, z, name)


def post(x, z, y0, y1, name):
    for y in range(y0, y1 + 1):
        setb(x, y, z, name)


# deterministic noise so rebuilds are identical
random.Random(20261127)
rnd = random.Random(20261127)
noise = {}


def n2(x, z):
    k = (x, z)
    if k not in noise:
        noise[k] = rnd.random()
    return noise[k]


def smooth(x, z, scale):
    a = n2((x // scale) * scale, (z // scale) * scale)
    b = n2((x // scale) * scale + scale, (z // scale) * scale)
    c = n2((x // scale) * scale, (z // scale) * scale + scale)
    d = n2((x // scale) * scale + scale, (z // scale) * scale + scale)
    return (a + b + c + d) / 4.0


# --------------------------------------------------------------- terrain
OCEAN_EDGE = 118            # x <= this is water
TOWN_EDGE = 150            # x >= this starts rising into mountains


def ground(x, z):
    """Top solid block height for a column (below y=55)."""
    if x <= OCEAN_EDGE:
        return 51                                    # seabed
    if x < TOWN_EDGE:
        return 54                                    # flat town land
    t = (x - TOWN_EDGE) / (X1 - TOWN_EDGE)
    h = 54 + t * 20 + smooth(x, z, 7) * 6 - 2       # rising foothills
    return min(Y1, int(h))


for x in range(X0, X1 + 1):
    for z in range(Z0, Z1 + 1):
        h = ground(x, z)
        # subsoil
        for y in range(Y0, h):
            if x <= OCEAN_EDGE:
                setb(x, y, z, "sand")
            elif h <= 54:
                setb(x, y, z, "dirt" if n2(x, z) < 0.5 else "sand")
            else:
                setb(x, y, z, "granite" if h > 66 else "stone"
                     if h > 58 else "sandstone")
        # surface block
        if x <= OCEAN_EDGE:
            setb(x, h, z, "sand")
            for y in range(h + 1, 55):               # the sea, 3 deep
                setb(x, y, z, "water")
            if h < 54 and n2(x + 3, z) > 0.86:      # kelp forest
                for y in range(h + 1, min(54, h + 4)):
                    setb(x, y, z, "kelp")
        elif x <= OCEAN_EDGE + 6:
            setb(x, h, z, "sand")                   # beach
        elif h <= 54:
            setb(x, h, z, "grass_block")            # town ground
        elif h > 68:
            setb(x, h, z, "snow_block")             # snow caps
        elif h > 60:
            setb(x, h, z, "granite")                # high rock
        else:
            setb(x, h, z, "stone")

# plaza paving (replaces the grass surface under the town square)
rect(124, 112, 145, 138, 54, "cobblestone")
rect(124, 122, 145, 126, 54, "cobblestone")          # main street to the blacksmith

# --------------------------------------------------------------- docks
for z in range(121, 128):
    for x in range(108, 124):
        setb(x, 55, z, "oak_planks")                 # pier deck
        if x % 4 == 0 and z in (121, 127):
            post(x, z, Y0, 54, "oak_log")            # pilings
# a moored boat
for x in range(108, 114):
    for z in range(122, 126):
        setb(x, 56, z, "dark_oak_planks")
    setb(x, 57, 122, "dark_oak_log")
    setb(x, 57, 125, "dark_oak_log")
setb(111, 57, 124, "oak_log")                        # mast
for y in range(58, 62):
    setb(111, y, 124, "oak_log")
rect(112, 124, 114, 124, 59, "white_carpet")         # sail

# --------------------------------------------------------------- statue
# sandstone dais, granite column, golem-figure head, lit by copper lanterns
cx, cz = 133, 124
rect(cx - 2, cz - 2, cx + 2, cz + 2, 55, "cut_sandstone")
rect(cx - 1, cz - 1, cx + 1, cz + 1, 56, "chiseled_sandstone")
box(cx, 57, cz, cx, 61, cz, "granite")
setb(cx, 62, cz, "polished_granite")                 # head
setb(cx - 1, 59, cz, "granite_stairs")               # arms/shoulders
setb(cx + 1, 59, cz, "granite_stairs")
setb(cx, 63, cz, "copper_torch")                     # flame aloft
for dx, dz in ((-3, -3), (3, -3), (-3, 3), (3, 3)):
    post(cx + dx, cz + dz, 55, 57, "granite")
    setb(cx + dx, 58, cz + dz, "copper_lantern")

# spawn pad: blackstone ring on the ground in front of the statue
rect(SPAWN[0] - 1, SPAWN[2] - 1, SPAWN[0] + 1, SPAWN[2] + 1, 54, "polished_granite")
setb(SPAWN[0] - 2, 55, SPAWN[2], "torch")
setb(SPAWN[0] + 2, 55, SPAWN[2], "torch")

# --------------------------------------------------------------- blacksmith
# open air: partial roof only, so the forge and anvil sit under open sky
bx0, bz0, bx1, bz1 = 137, 116, 146, 125
rect(bx0, bz0, bx1, bz1, 54, "cobblestone")
for x in (bx0, bx1):
    for z in (bz0, bz1):
        post(x, z, 55, 59, "oak_log")                # corner posts
# lean-to roof along the back (north) side, front stays open air
for z in range(bz0, bz1 + 1):
    for x in range(bx0, bx1 + 1):
        setb(x, 60, z, "brick")
    setb(bx0 - 1 if x == bx0 else x, 59, z, "brick_stairs")
# forge hearth: stone hearth, fire in the middle, coal store
box(142, 55, 119, 144, 56, 121, "blackstone")
for x in range(142, 145):
    for z in range(119, 122):
        if not (x == 143 and z == 120):
            setb(x, 57, z, "blackstone")
setb(143, 57, 120, "campfire")                       # the forge fire
box(142, 55, 123, 143, 56, 124, "coal_block")        # coal pile
# anvil on a tree-block stump
setb(139, 55, 120, "oak_log")
setb(139, 56, 120, "anvil")
setb(140, 56, 120, "chipped_anvil")
# workbench + tool wall
box(138, 55, 117, 141, 56, 117, "crafting_table")
setb(141, 57, 117, "iron_bars")
setb(140, 57, 117, "iron_bars")
# water bucket + shelves of finished stock
setb(137, 55, 122, "chest")
setb(137, 56, 122, "oak_shelf")
setb(137, 56, 123, "oak_shelf")
for x in range(bx0, bx1 + 1, 3):
    for z in (bz0, bz1):
        setb(x, 58, z, "lantern")                    # hanging lamps

# --------------------------------------------------------------- market stall
mx0, mz0, mx1, mz1 = 125, 129, 134, 135
rect(mx0, mz0, mx1, mz1, 54, "cobblestone")
for x in (mx0, mx1):                                 # corner posts
    for z in (mz0, mz1):
        post(x, z, 55, 58, "oak_log")
# counter facing the plaza (south side of the stall)
box(mx0 + 1, 55, mz1 - 1, mx1 - 1, 56, mz1 - 1, "oak_planks")
setb(mx0 + 1, 57, mz1 - 1, "oak_shelf")
setb(mx1 - 1, 57, mz1 - 1, "oak_shelf")
# striped awning: plank frame at 58, carpet stripe on top at 59
for x in range(mx0, mx1 + 1):
    for z in range(mz0, mz1 + 1):
        setb(x, 58, z, "oak_planks")
        setb(x, 59, z, "red_carpet" if (x + z) % 2 == 0 else "white_carpet")
# goods
setb(mx0 + 2, 57, mz1 - 1, "decorated_pot")
setb(mx0 + 3, 57, mz1 - 1, "clay")
box(mx0, 55, mz0, mx0 + 1, 55, mz0 + 1, "barrel")
setb(mx0 + 1, 56, mz0, "barrel")
setb(mx1, mz1, 55, "chest")
rect(mx0 + 1, mz0 + 2, mx1 - 1, mz1 - 2, 55, "oak_planks")   # floor of the stall
for x in range(mx0 + 1, mx1, 2):
    setb(x, 55, mz1 - 2, "bush")                      # produce
setb(mx0 + 2, 58, mz1 - 1, "lantern")
setb(mx1 - 2, 58, mz1 - 1, "lantern")

# --------------------------------------------------------------- houses
def house(x0, z0, x1, z1, hwall, door_z, roof_tint="brick_wall"):
    """Simple medieval house: mud-brick walls, oak frame, plank floor, roof."""
    y0 = 55
    y1 = y0 + hwall - 1
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            for z in range(z0, z1 + 1):
                edge = x in (x0, x1) or z in (z0, z1)
                if not edge:
                    continue                        # interior stays air
                if (x, z) == (x0, door_z):
                    setb(x, y, z, "oak_door" if y <= y0 + 1 else "oak_log")
                elif (x, z) in ((x1, (z0 + z1) // 2)) and y >= y0 + 1:
                    setb(x, y, z, "glass_pane")
                elif y == y0 or y == y1:
                    setb(x, y, z, "oak_log")         # beam framing
                elif x in (x0, x1) and z in (z0, z1):
                    setb(x, y, z, "oak_log")         # corner posts
                else:
                    setb(x, y, z, "mud_bricks")
    # floor
    for x in range(x0, x1 + 1):
        for z in range(z0, z1 + 1):
            setb(x, y0, z, "oak_planks")
    # roof, one pitch toward the street
    ry = y1 + 1
    for x in range(x0 - 1, x1 + 2):
        for z in range(z0 - 1, z1 + 2):
            setb(x, ry, z, roof_tint)
    for z in range(z0 - 1, z1 + 2):
        setb(x0 - 1, ry + 1, z, "brick_stairs")
        setb(x1 + 1, ry + 1, z, "brick_stairs")
    # interior
    setb(x0 + 1, y0, z0 + 1, "chest")
    setb(x1 - 1, y0, z1 - 1, "campfire")
    setb(x0 + 1, y1 - 1, z0 + 1, "lantern")


house(124, 131, 131, 138, 4, 135)
house(136, 130, 143, 137, 4, 132)
house(124, 112, 130, 118, 4, 117)
house(144, 131, 150, 138, 4, 134)

# --------------------------------------------------------------- scenery
# trees + bushes + flowers around the town, and a path up the hills
for _ in range(46):
    x = rnd.randint(OCEAN_EDGE + 8, TOWN_EDGE - 1)
    z = rnd.randint(Z0, Z1)
    if grid.get((x, 54, z)) != "grass_block":
        continue
    t = rnd.randint(3, 5)
    for y in range(55, 55 + t):
        setb(x, y, z, "oak_log")
    for dx in range(-2, 3):
        for dz in range(-2, 3):
            for dy in range(t - 1, t + 2):
                if abs(dx) + abs(dz) + abs(dy - t) < 4 and (x + dx, z + dz) != (x, z):
                    setb(x + dx, 54 + dy, z + dz, "oak_leaves")
for _ in range(60):
    x = rnd.randint(OCEAN_EDGE + 4, TOWN_EDGE - 1)
    z = rnd.randint(Z0, Z1)
    pick = rnd.random()
    name = ("bush" if pick < 0.5 else "wildflowers" if pick < 0.8 else "short_grass")
    setb(x, 55, z, name)
for x in range(TOWN_EDGE + 1, X1, 3):                 # switchback path up the mountains
    for z in range(Z0, Z1, 6):
        zz = z + (x % 6)
        h = ground(x, zz)
        if h > 55:
            setb(x, h, zz, "cobblestone")

# --------------------------------------------------------------- emit chunks
ap = argparse.ArgumentParser()
ap.add_argument("--token", default="town-map")
ap.add_argument("--chunk", type=int, default=5)
args = ap.parse_args()
cs = max(1, args.chunk)
token = args.token

builds = []


def emit_chunk(x0, y0, z0):
    cache = []
    idx_of = {}
    blocks = []
    state = [None, 0]                 # [last name, run length]

    def flush():
        last, run = state
        if run > 0 and last is not None:
            idx = idx_of[last]
            blocks.append(idx if run == 1 else [run, idx])

    for z in range(z0, min(z0 + cs, Z1 + 1)):
        for y in range(y0, min(y0 + cs, Y1 + 1)):
            for x in range(x0, min(x0 + cs, X1 + 1)):
                name = grid.get((x, y, z), "air")
                if name == state[0]:
                    state[1] += 1
                    continue
                flush()
                state[0] = name
                if name not in idx_of:
                    idx_of[name] = len(cache) + 1
                    cache.append(name)
                state[1] = 1
    flush()
    if set(cache) != {"air"}:
        builds.append({
            "BlockCache": cache,
            "Origin": [x0, y0, z0],
            "Size": [min(cs, X1 + 1 - x0), min(cs, Y1 + 1 - y0), min(cs, Z1 + 1 - z0)],
            "Blocks": blocks,
        })


for z0 in range(Z0, Z1 + 1, cs):
    for y0 in range(Y0, Y1 + 1, cs):
        for x0 in range(X0, X1 + 1, cs):
            emit_chunk(x0, y0, z0)

d = os.path.join(REPO, "tools", "captures", token)
os.makedirs(d, exist_ok=True)
packed = 0
for i, b in enumerate(builds, 1):
    payload = gzip.compress(json.dumps(b, separators=(",", ":")).encode())
    b64 = base64.b64encode(payload).decode()
    packed += len(b64)
    with open(os.path.join(d, f"chunk_{i:05d}.json"), "w") as f:
        json.dump({"i": i, "total": len(builds), "data": b64}, f)
print(f"region {X1-X0+1}x{Y1-Y0+1}x{Z1-Z0+1}, {len(builds)} chunks of {cs}^3 "
      f"(air-only chunks skipped), {packed} bytes of base64")
print(f"spawn pad: {SPAWN}  (statue at x={cx} z={cz}, faces -x toward the sea)")
print(f"blacksmith: x 137-146 z 116-125, forge at 143,57,120, anvil at 139,56,120")
print(f"market stall: x 125-134 z 129-135, counter along z=134")
print(f"wrote {len(builds)} chunk files -> {d}")
