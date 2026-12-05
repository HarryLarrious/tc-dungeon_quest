#!/usr/bin/env python3
"""Paint the scroll menus: gui/container/generic_54.png (chests) and
gui/container/inventory.png (survival inventory), in resourcepack/.

The chest screen draws generic_54 in two pieces (26.3 ContainerScreen):
  top    texture rows 0 .. 18*rows+16   (title + chest slots)
  bottom texture rows 126 .. 221        (inventory label + player slots)
so every texture row from 17 to 125 must work as the last row before the
bottom piece. Anything that changes down the page (the rolls) lives in rows
0-16 and 126-221; rows 17-125 only vary across x and per 18 px slot row.

The menu is a scroll unrolled top to bottom, with big curls like a hand-held
scroll: the top roll fills the title band (the title is written on it) and the
bottom roll carries the hotbar, which sets the hotbar apart the way vanilla's
gap does. Each roll shows its open spiral end on the left. The sheet between
them is ruled by hand as a ledger whose cells are the slots. Each mark has a job:
  - roll shading (light from above) and outline       -> the rolls read as round
  - open spiral at each roll's left end                -> they read as rolled paper, not bars
  - rolls 2 px wider than the sheet                    -> the curl is bigger than the sheet
  - dark crease where the sheet goes into a roll       -> the sheet runs into the roll
  - burnt, worn rim down the sheet's sides             -> old, handled paper
  - quill rules, heavier where each stroke starts      -> drawn by hand; they mark the slots
  - heavy rules around each group, light between cells -> groups read at a glance
  - shade along each cell's top and left               -> slots pressed into the page

Run:  python3 tools/gui_scroll.py [--preview OUT_DIR --assets VANILLA_ASSETS_DIR]
Then  python3 tools/build_pack.py
"""
import argparse
import pathlib

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "resourcepack/assets/minecraft/textures/gui/container/generic_54.png"

# palette: aged parchment and sepia ink, picked by hand
P0 = (204, 188, 150)   # roll crest
P1 = (190, 170, 128)   # paper
P2 = (176, 153, 111)   # paper shade
P3 = (156, 129, 87)    # deep shade, worn rim
P4 = (126, 98, 62)     # roll end
INK = (52, 34, 20)     # outlines, start of a quill stroke
INK2 = (84, 58, 35)    # quill rule body
INK3 = (110, 81, 52)   # light rule

SHEET_L, SHEET_R = 2, 173   # sheet's side edges; the rolls run 0-175

# Roll shading, one colour per row, outline to outline (light from above).
# Top roll: rows 0-17; the title (y 6-12) sits on its lit band; row 17 is the
# roll's lower outline and closes the top of the chest grid.
TOP_ROLL = [INK, P3, P2, P1, P0, P0, P0, P1, P1, P1, P1, P1, P2, P2, P2, P3, P4, INK]
# Bottom roll: rows 193-221; hotbar items (198-213) sit on its front.
BOT_ROLL = ([INK, P4, P3, P2, P1] + [P0] * 5 + [P1] * 8 + [P2] * 4
            + [P2, P2, P3, P3, P4, P4, INK])
TOP_Y, BOT_Y = 0, 193

# rule weights: section rules frame a group of slots, cell rules split it
SECTION = [126, 139]
CELL_H = [35, 53, 71, 89, 107, 157, 175]
BANDS = [(18, 126), (140, 193)]   # sheet rows with vertical rules
HOTBAR = (197, 215)               # hotbar rules, drawn on the bottom roll


def blank():
    return Image.new("RGBA", (256, 256), (0, 0, 0, 0))


def put(im, x, y, c):
    if 0 <= x < 256 and 0 <= y < 256:
        im.putpixel((x, y), c + (255,) if len(c) == 3 else c)


def rule_h(im, y, x0, x1, heavy):
    """Rule drawn left to right with a quill: the nib is loaded at the start."""
    for i, x in enumerate(range(x0, x1 + 1)):
        if heavy:
            put(im, x, y, INK if i < 4 else INK2)
        else:
            put(im, x, y, INK2 if i < 3 else INK3)


def sheet(im):
    # side profile, outside in: cut edge, burnt rim, worn paper, paper
    side = [INK2, P4, P3]
    for y in range(17, 194):
        for x in range(SHEET_L, SHEET_R + 1):
            d = min(x - SHEET_L, SHEET_R - x)
            put(im, x, y, side[d] if d < len(side) else P1)


def roll(im, y0, rows, end_rx=None):
    """A roll across the whole width. With end_rx its left end is open (the
    spiral shows); without, both ends are simply rounded (small rolls)."""
    h = len(rows)
    cy = y0 + h / 2
    ry = h / 2
    cap = min(2.5, h / 2)
    lcx = end_rx if end_rx else cap
    rcx = 176 - cap
    for y in range(y0, y0 + h):
        for x in range(176):
            px, py = x + 0.5, y + 0.5
            v = (py - cy) / ry
            if end_rx:
                u = (px - lcx) / end_rx
                d = (u * u + v * v) ** 0.5
                if px < lcx and d > 1.0:
                    put(im, x, y, (0, 0, 0, 0))
                    continue
                if d <= 1.0:
                    put(im, x, y, roll_end(px - lcx, py - cy, end_rx, ry))
                    continue
            cx = lcx if px < lcx else rcx if px > rcx else None
            if cx is not None:
                uc = (px - cx) / cap
                dc = (uc * uc + v * v) ** 0.5
                if dc > 1.0:
                    put(im, x, y, (0, 0, 0, 0))     # rounded end
                    continue
                if dc > 0.72:
                    put(im, x, y, INK)
                    continue
            put(im, x, y, rows[y - y0])


def roll_end(dx, dy, rx, ry):
    """The open end of a roll, seen at an angle (dx, dy from its centre).
    Outline; the outer layer's lit cut edge; the dark gap inside it; one more
    layer of paper, set towards the lower right so the rings read as a curl
    winding in, not as a target; the dark core."""
    d = ((dx / rx) ** 2 + (dy / ry) ** 2) ** 0.5
    if d > 0.8:
        return INK
    if d > 0.58:
        return P0                                     # outer layer's cut edge
    ix, iy = dx - 0.6, dy - ry * 0.12                 # inner layer, off-centre
    di = ((ix / (rx * 0.5)) ** 2 + (iy / (ry * 0.5)) ** 2) ** 0.5
    if 0.55 < di <= 1.0:
        return P3                                     # next layer in
    return INK if di <= 0.55 else INK2                # core / gap


def ledger(im):
    # chest slots: a light rule above every slot row after the first (the top
    # roll's outline closes the first) and the closing heavy rule at 126, the
    # first row of the bottom piece. Player slots: heavy rule at 139, three
    # rows, closed by the bottom roll. Outer rules at x 7 and 168, cell rules
    # at 25 ... 151.
    for y in SECTION:
        rule_h(im, y, 7, 168, heavy=True)
    for y in CELL_H:
        rule_h(im, y, 7, 168, heavy=False)
    for y0, y1 in BANDS:
        for y in range(y0, y1):
            if y in SECTION or y in CELL_H:
                continue
            put(im, 7, y, INK2)
            put(im, 168, y, INK2)
            for x in range(25, 152, 18):
                put(im, x, y, INK3)
    # each cell is pressed into the page: a shade along its top and left inside the rules
    for y in [17] + [y for y in SECTION + CELL_H if y != 126]:
        for x in range(8, 168):
            if (x - 7) % 18 and im.getpixel((x, y + 1))[:3] == P1:
                put(im, x, y + 1, P2)
    for x in [8] + list(range(26, 153, 18)):
        for y0, y1 in BANDS:
            for y in range(y0, y1):
                if im.getpixel((x, y))[:3] == P1:
                    put(im, x, y, P2)
    # ink pools a little where a rule meets a section rule
    for x in [7, 168] + list(range(25, 152, 18)):
        for y in SECTION:
            put(im, x, y, INK)


def hotbar(im):
    # ruled on the bottom roll's front, in the lighter ink of a curved surface
    for y in HOTBAR:
        rule_h(im, y, 8, 168, heavy=False)
    # (the roll's open end closes the left side; its outline is the rule)
    for y in range(HOTBAR[0] + 1, HOTBAR[1]):
        for x in [168] + list(range(25, 152, 18)):
            put(im, x, y, INK3)


def paint():
    im = blank()
    sheet(im)
    ledger(im)
    roll(im, TOP_Y, TOP_ROLL, 4.0)
    roll(im, BOT_Y, BOT_ROLL, 4.0)
    hotbar(im)
    return im


# ---------- survival inventory (inventory.png, 176 x 166) ----------
#
# Kept plain on purpose: only the armour column, the inventory and the hotbar
# are ruled. The crafting grid, its result and the off hand are left as plain
# paper (their slots still work, they are just not drawn), and the pack blanks
# the things the game draws there itself: the armour/shield slot icons, the
# recipe book button and the "Crafting" title (see blank_extras()).
# The armour slots start at y 7, so the top roll here is a small one (rows
# 0-5); the bottom roll matches the chest's and carries the hotbar. The player
# model stays where the game puts it (x 26-75, y 8-78), on the paper.

INV_OUT = ROOT / "resourcepack/assets/minecraft/textures/gui/container/inventory.png"
INV_TOP_ROLL = [INK, P0, P1, P2, P3, INK]
INV_BOT_Y = 137                 # bottom roll rows 137-165, hotbar items at y 142
PACK = ROOT / "resourcepack/assets/minecraft"


def box(im, fx, fy, cols, rows, close_bottom=True):
    """A ruled group of slots: heavy outer rules, light rules between cells,
    each cell pressed into the page along its top and left."""
    x1, y1 = fx + 18 * cols - 1, fy + 18 * rows - 1
    for j in range(1, rows):
        rule_h(im, fy + 18 * j, fx, x1, heavy=False)
    for y in range(fy + 1, y1 + 1):
        if (y - fy) % 18:
            for i in range(1, cols):
                put(im, fx + 18 * i, y, INK3)
    for y in range(fy + 1, y1 + 1):
        if (y - fy) % 18:
            for x in range(fx + 1, x1):
                if (x - fx) % 18 == 1 or (y - fy) % 18 == 1:
                    if im.getpixel((x, y))[:3] == P1:
                        put(im, x, y, P2)
    rule_h(im, fy, fx, x1, heavy=True)
    if close_bottom:
        rule_h(im, y1, fx, x1, heavy=True)
    for y in range(fy, y1 + 1 if close_bottom else y1 + 2):
        put(im, fx, y, INK2)
        put(im, x1, y, INK2)
    for x in (fx, x1):
        put(im, x, fy, INK)
        if close_bottom:
            put(im, x, y1, INK)


def blank_extras():
    """Transparent stand-ins for game-drawn bits the menus don't show,
    and an empty title for the inventory's crafting grid."""
    import json
    for name, size in (("container/slot/helmet", (16, 16)), ("container/slot/chestplate", (16, 16)),
                       ("container/slot/leggings", (16, 16)), ("container/slot/boots", (16, 16)),
                       ("container/slot/shield", (16, 16)), ("recipe_book/button", (20, 18)),
                       ("recipe_book/button_highlighted", (20, 18)),
                       # no hover glow on slots, in every menu
                       ("container/slot_highlight_back", (24, 24)),
                       ("container/slot_highlight_front", (24, 24))):
        out = PACK / f"textures/gui/sprites/{name}.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGBA", size, (0, 0, 0, 0)).save(out)
    lang = PACK / "lang/en_us.json"
    lang.parent.mkdir(parents=True, exist_ok=True)
    lang.write_text(json.dumps({"container.crafting": ""}, indent=2) + "\n")


# ---------- panel item (dq:panel) ----------
#
# A 72 x 16 card that an item in an armour slot draws in the blank area to the
# right of the player model (dq:item/panel model: scale 4, translation 80, so
# an item at panel x 8 draws at x 97-168, on its own slot's row). Darker than
# the page with an ink outline, so it reads as something placed on the page.

PANEL_OUT = ROOT / "resourcepack/assets/dq/textures/item/panel.png"


def paint_panel():
    im = Image.new("RGBA", (72, 16), (0, 0, 0, 0))
    for y in range(16):
        for x in range(72):
            edge = x in (0, 71) or y in (0, 15)
            put(im, x, y, INK2 if edge else P2)
    for x in range(1, 71):
        put(im, x, 1, P1)              # lit top inside the outline: it sits on the page
    for (x, y) in ((0, 0), (71, 0), (0, 15), (71, 15)):
        put(im, x, y, (0, 0, 0, 0))    # rounded corners
    return im


def paint_inventory():
    im = blank()
    side = [INK2, P4, P3]
    for y in range(6, INV_BOT_Y):
        for x in range(SHEET_L, SHEET_R + 1):
            d = min(x - SHEET_L, SHEET_R - x)
            put(im, x, y, side[d] if d < len(side) else P1)
    for x in range(SHEET_L + 1, SHEET_R):
        put(im, x, 6, P3)                                  # crease under the top roll
    box(im, 7, 7, 1, 4)                                    # armour
    box(im, 7, 83, 9, 3, close_bottom=False)               # inventory: the roll closes it
    roll(im, 0, INV_TOP_ROLL)
    roll(im, INV_BOT_Y, BOT_ROLL, 4.0)
    for y in (INV_BOT_Y + 4, INV_BOT_Y + 22):              # hotbar, ruled on the roll
        rule_h(im, y, 8, 168, heavy=False)
    for y in range(INV_BOT_Y + 5, INV_BOT_Y + 22):
        for x in [168] + list(range(25, 152, 18)):
            put(im, x, y, INK3)
    return im


# ---------- stat items (dq:stat_spell, dq:stat_physical, dq:stat_stamina) ----------
#
# Each goes in one of the top three armour slots. It draws its icon in its own
# slot and the panel card beside it (same offset as dq:panel), with a number
# field on the card. The field's texture is a marker, not a picture: each
# texel holds its own position (R = 200 + x, G = 240 + y) and the stat
# (B = 160 + stat). The pack's core/item shader spots those texels and writes
# the item's number there in the Minecraft font; the number is the item's
# potion colour (0xRRGGBB), passed in as the face's tint.

STATS = [("spell", 0), ("physical", 1), ("stamina", 2), ("points", 3)]   # name, stat index (number colour in core/item.fsh)
FIELD_W, FIELD_H = 36, 8      # 6 digits of 6 px, 7 px glyphs + 1 px shadow
FIELD_X, FIELD_Y = 6, 4       # where the field sits on the 72 x 16 card
DQ = ROOT / "resourcepack/assets/dq"


# Icons, drawn by hand one pixel at a time. Light falls from the top left, as
# on the scroll. Each icon has an ink outline in its own darkest hue (not
# black, so it sits on the paper like coloured ink), and every other mark has
# a job:
#   spell power    a cut crystal: lit left face, shaded right face, and a bright
#                  ridge where the facets meet
#   physical power a crimson sword: bright cutting edge, red fuller, dark back
#                  edge; iron crossguard lit along its top; a wrapped grip
#                  (alternating light and dark turns); a gem pommel
#   stamina        a green tonic flask: two-tone cork; a glass highlight down the
#                  left; a bright meniscus line; two bubbles; the liquid
#                  darkens to the bottom right
ICONS = {
    "spell": ("""
................
.......oo.......
......o1wo......
.....o11w3o.....
....o111w33o....
...o2111w334o...
...o2211w344o...
...o221w3344o...
...o221w3344o...
...o22w33444o...
...o22w33444o...
....o2w3344o....
.....o2w34o.....
......o234o.....
.......oo.......
................
""", {"o": (44, 18, 70), "4": (84, 40, 140), "3": (124, 68, 198), "2": (166, 112, 236),
      "1": (206, 164, 255), "w": (244, 228, 255)}),
    "physical": ("""
..............o.
.............o1o
............o12o
...........o123o
..........o123o.
....o....o123o..
...ogo..o123o...
...odGoo123o....
....odG123o.....
.....odGoo......
....oLodGo......
...olo.oddo.....
.ooLo...oo......
oRro............
orro............
.oo.............
""", {"o": (54, 14, 16), "1": (255, 214, 204), "2": (226, 84, 74), "3": (140, 30, 34),
      "G": (168, 158, 166), "g": (120, 110, 120), "d": (76, 66, 78),
      "L": (156, 100, 62), "l": (102, 62, 38), "R": (236, 72, 64), "r": (146, 30, 30)}),
    "stamina": ("""
................
......oooo......
.....oCCCco.....
.....occcco.....
......oWgo......
......oWgo......
....ooWgggoo....
...oWgggggggo...
..oWgggggggggo..
.ow11111111113o.
.ow21222222333o.
.ow22221222333o.
.o222122223334o.
..o3222223344o..
...o33344444o...
....oooooooo....
""", {"o": (22, 52, 26), "4": (30, 96, 40), "3": (54, 146, 56), "2": (96, 200, 82),
      "1": (168, 238, 128), "w": (224, 255, 204), "g": (206, 220, 198), "W": (250, 252, 244),
      "C": (176, 126, 78), "c": (124, 84, 48)}),
    # stat points left to spend: a gold star, lit on its upper-left arms and
    # shaded down its right side, so it reads as a raised gold token
    "points": ("""
................
.......oo.......
......o12o......
......o12o......
.....o1123o.....
.ooooo1123ooooo.
.o111112222333o.
..o1111222233o..
...o11122233o...
....o122223o....
....o122233o....
...o122o.o233o..
...o12o...o33o..
..o12o.....o3o..
..ooo.......oo..
................
""", {"o": (70, 42, 10), "1": (255, 236, 150), "2": (240, 190, 60), "3": (186, 118, 28)}),
}


def paint_stat_icon(name):
    art, pal = ICONS[name]
    rows = art.strip("\n").split("\n")
    assert len(rows) == 16 and all(len(r) == 16 for r in rows), name
    im = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch != ".":
                im.putpixel((x, y), pal[ch] + (255,))
    return im


def paint_field(stat):
    im = Image.new("RGBA", (FIELD_W, FIELD_H))
    for y in range(FIELD_H):
        for x in range(FIELD_W):
            im.putpixel((x, y), (200 + x, 240 + y, 160 + stat, 255))
    return im


def stat_model(name):
    """The card (as dq:item/panel), the icon in the slot and the number field."""
    fx0 = 8.25 + FIELD_X / 4
    fy1 = 10 - FIELD_Y / 4
    return {
        "textures": {"panel": "dq:item/panel", "icon": f"dq:item/stat_{name}",
                     "field": f"dq:item/stat_{name}_field", "particle": f"dq:item/stat_{name}"},
        "gui_light": "front",
        "elements": [
            {"from": [8.25, 6, 7.9], "to": [26.25, 10, 8.1],
             "faces": {"south": {"uv": [0, 0, 16, 16], "texture": "#panel"},
                       "north": {"uv": [16, 0, 0, 16], "texture": "#panel"}}},
            {"from": [fx0, fy1 - FIELD_H / 4, 8.15], "to": [fx0 + FIELD_W / 4, fy1, 8.15], "shade": False,
             "faces": {"south": {"uv": [0, 0, 16, 16], "texture": "#field", "tintindex": 0}}},
            # in the item's own slot: model x -14..-10, y 6..10 (see dq:item/panel)
            {"from": [-14, 6, 8], "to": [-10, 10, 8],
             "faces": {"south": {"uv": [0, 0, 16, 16], "texture": "#icon"}}},
        ],
        "display": {"gui": {"translation": [80, 0, 0], "scale": [4, 4, 1]},
                    "head": {"scale": [0, 0, 0]}},
    }


def write_stats():
    import json
    (DQ / "textures/item").mkdir(parents=True, exist_ok=True)
    (DQ / "models/item").mkdir(parents=True, exist_ok=True)
    (DQ / "items").mkdir(parents=True, exist_ok=True)
    for name, stat in STATS:
        paint_stat_icon(name).save(DQ / f"textures/item/stat_{name}.png")
        paint_field(stat).save(DQ / f"textures/item/stat_{name}_field.png")
        (DQ / f"models/item/stat_{name}.json").write_text(json.dumps(stat_model(name), indent=2) + "\n")
        # only drawn in inventories: in the helmet slot it would sit on the player's head
        item = {"model": {"type": "minecraft:select", "property": "minecraft:display_context",
                          "cases": [{"when": "gui", "model": {
                              "type": "minecraft:model", "model": f"dq:item/stat_{name}",
                              "tints": [{"type": "minecraft:potion", "default": 0}]}}],
                          "fallback": {"type": "minecraft:empty"}},
                "oversized_in_gui": True}
        (DQ / f"items/stat_{name}.json").write_text(json.dumps(item, indent=2) + "\n")


DIGITS = [14,17,25,21,19,17,14, 4,6,4,4,4,4,31, 14,17,16,12,2,17,31, 14,17,16,12,16,17,14,
          24,20,18,17,31,16,16, 31,1,15,16,16,17,14, 12,2,1,15,17,17,14, 31,17,16,8,4,4,4,
          14,17,17,14,17,17,14, 14,17,17,30,16,8,6]
SHADER_COLOURS = [(0.73, 0.45, 1.0), (1.0, 0.36, 0.33), (0.40, 0.93, 0.36), (1.0, 0.82, 0.30)]


def shade_field(field, n):
    """What core/item.fsh draws for a number field showing n (for previews)."""
    out = Image.new("RGBA", field.size, (0, 0, 0, 0))
    s = str(n)
    def on(d, col, row):
        return 0 <= col <= 4 and 0 <= row <= 6 and DIGITS[d * 7 + row] >> col & 1
    for y in range(field.height):
        for x in range(field.width):
            r, g, b, a = field.getpixel((x, y))
            cell, col, row = (r - 200) // 6, (r - 200) % 6, g - 240
            if cell >= len(s):
                continue
            d = int(s[cell])
            tint = SHADER_COLOURS[b - 160]
            if on(d, col, row):
                out.putpixel((x, y), tuple(round(c * 255) for c in tint) + (255,))
            elif on(d, col - 1, row - 1):
                out.putpixel((x, y), tuple(round(c * 64) for c in tint) + (255,))
    return out


# ---------- top-left HUD (fonts dq:hud, dq:space; shaders core/text.vsh/fsh) ----------
#
# The HUD is drawn from boss bar titles built by the plot code (src/ui/hud.tc)
# as MiniMessage. Boss bar 1 holds the portrait, level badge and both bars;
# each piece is followed by a negative space as wide as the piece, so every
# piece starts at the centre of the screen and the title is 0 wide. Boss bar 2
# holds only the player's name (its width can't be known server-side), which
# the shader centres over the bars. Both boss bars are white, and the white
# boss bar sprites are blank.
#
# Pieces are told apart by colour; core/text.vsh moves each to its place:
#   #FD<seg><pal>FB   text/glyph piece `seg`, drawn in palette colour `pal`
#   #FC<seg><pal>FB   its shadow
#   #FA<bar>0<fill>   bar `bar` (0 health, 1 xp), filled fill/255 of the way
# A bar texture is ink (kept as drawn) and grey (the bar's body): core/text.fsh
# paints grey texels the bar's colour where filled and dark paper where not,
# scaled by the grey (200 = the colour itself; lighter = highlight).
#
# Layout, in GUI pixels from the HUD's corner:
#   frame (0, 0) 32 x 32, head (4, 4) 8 x 8 at 3x, level badge (0, 22) 21 x 11
#   name centred on x 82, top 1;   health bar (34, 11) 96 x 13;   xp bar (34, 25) 96 x 11
#   health text (37, 14);  xp text (37, 27)
#   coins: paper plate (34, 37), 12 tall, 6 * digits + 18 wide (left end 15,
#   one 6 px middle per digit, right end 3); coin icon + count in gold (37, 39)

FONT = ROOT / "resourcepack/assets/dq/font"
FONT_TEX = ROOT / "resourcepack/assets/dq/textures/font"
HP_W, HP_H = 96, 13
XP_W, XP_H = 96, 11
BAR_GREY = {"hi": 236, "body": 200, "low": 156}


def paint_hud_frame():
    """Portrait card: paper with an ink rim and an inked ring round the head,
    shaded inside the ring's top and left so the face sits in a recess."""
    im = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    for y in range(32):
        for x in range(32):
            edge = x in (0, 31) or y in (0, 31)
            put(im, x, y, INK2 if edge else P2)
    for x in range(1, 31):
        put(im, x, 1, P1)                          # lit top
        put(im, x, 30, P3)                         # shaded bottom
    for (x, y) in ((0, 0), (31, 0), (0, 31), (31, 31)):
        put(im, x, y, (0, 0, 0, 0))
    for i in range(3, 29):                         # ring round the head (4..27)
        for (x, y) in ((i, 3), (i, 28), (3, i), (28, i)):
            put(im, x, y, INK)
    return im


def paint_hud_badge():
    """Level badge: a dark ink tab with a worn light edge along its top."""
    w, h = 21, 11                                 # room for 3 digits
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for y in range(h):
        for x in range(w):
            edge = x in (0, w - 1) or y in (0, h - 1)
            put(im, x, y, INK if edge else (74, 52, 32))
    for x in range(1, w - 1):
        put(im, x, 1, (104, 78, 50))               # worn top edge catches light
    for (x, y) in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        put(im, x, y, (0, 0, 0, 0))
    return im


def paint_hud_bar(w, h):
    """A ribbon: square end at the portrait, swallowtail notch at the right.
    Ink outline; the body is grey (lit top row, shaded bottom row)."""
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    mid = (h - 1) / 2
    depth = 3

    def right(y):                                  # last column of the ribbon on row y
        return w - 1 - max(0, depth - int(abs(y - mid) + 0.5) + 1) if abs(y - mid) < depth else w - 1

    for y in range(h):
        r = right(y)
        for x in range(0, r + 1):
            g = BAR_GREY["hi"] if y == 1 else BAR_GREY["low"] if y == h - 2 else BAR_GREY["body"]
            put(im, x, y, (g, g, g))
    # ink outline: every body pixel with an empty or off-image neighbour
    body = {(x, y) for y in range(h) for x in range(w) if im.getpixel((x, y))[3]}
    for (x, y) in body:
        if any((x + dx, y + dy) not in body for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            put(im, x, y, INK)
    return im


# coin: a gold piece lit from the top left, with a darker stamped ring on its face
HUD_COIN = ("""
..ooo..
.ow11o.
ow1dd3o
o1d1d3o
o1dd23o
.o233o.
..ooo..
""", {"o": (70, 42, 10), "w": (255, 246, 200), "1": (255, 220, 110), "2": (232, 176, 50),
      "3": (176, 110, 24), "d": (196, 132, 30)})


def paint_hud_coin():
    art, pal = HUD_COIN
    im = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
    for y, row in enumerate(art.strip("\n").split("\n")):
        for x, ch in enumerate(row):
            if ch != ".":
                im.putpixel((x, y), pal[ch] + (255,))
    return im


COIN_PLATE_H = 12


def paint_coin_plate(w):
    """Paper plate behind the coins, in the portrait frame's style: ink rim,
    lit top, shaded bottom, rounded corners."""
    h = COIN_PLATE_H
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for y in range(h):
        for x in range(w):
            edge = x in (0, w - 1) or y in (0, h - 1)
            put(im, x, y, INK2 if edge else P2)
    for x in range(1, w - 1):
        put(im, x, 1, P1)
        put(im, x, h - 2, P3)
    for (x, y) in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        put(im, x, y, (0, 0, 0, 0))
    return im


def coin_plate_pieces():
    """Left end (15), middle (6) and right end (3) of the plate, cut from one."""
    full = paint_coin_plate(15 + 6 + 3)
    return (full.crop((0, 0, 15, COIN_PLATE_H)), full.crop((15, 0, 21, COIN_PLATE_H)),
            full.crop((21, 0, 24, COIN_PLATE_H)))


def write_hud():
    import json
    FONT.mkdir(parents=True, exist_ok=True)
    FONT_TEX.mkdir(parents=True, exist_ok=True)
    for f in FONT_TEX.glob("hud_*.png"):
        f.unlink()                                 # drop pieces from older layouts
    paint_hud_frame().save(FONT_TEX / "hud_frame.png")
    paint_hud_badge().save(FONT_TEX / "hud_badge.png")
    paint_hud_bar(HP_W, HP_H).save(FONT_TEX / "hud_hp_bar.png")
    paint_hud_bar(XP_W, XP_H).save(FONT_TEX / "hud_xp_bar.png")
    paint_hud_coin().save(FONT_TEX / "hud_coin.png")
    for part, im in zip(("left", "mid", "right"), coin_plate_pieces()):
        im.save(FONT_TEX / f"hud_coin_plate_{part}.png")
    # ascent 7 puts every glyph's top on the title line's top, like the text
    hud = {"providers": [
        {"type": "bitmap", "file": "dq:font/hud_frame.png", "height": 32, "ascent": 7, "chars": ["f"]},
        {"type": "bitmap", "file": "dq:font/hud_badge.png", "height": 11, "ascent": 7, "chars": ["b"]},
        {"type": "bitmap", "file": "dq:font/hud_hp_bar.png", "height": HP_H, "ascent": 7, "chars": ["h"]},
        {"type": "bitmap", "file": "dq:font/hud_xp_bar.png", "height": XP_H, "ascent": 7, "chars": ["x"]},
        {"type": "bitmap", "file": "dq:font/hud_coin.png", "height": 8, "ascent": 7, "chars": ["c"]},
        {"type": "bitmap", "file": "dq:font/hud_coin_plate_left.png", "height": COIN_PLATE_H, "ascent": 7, "chars": ["["]},
        {"type": "bitmap", "file": "dq:font/hud_coin_plate_mid.png", "height": COIN_PLATE_H, "ascent": 7, "chars": ["="]},
        {"type": "bitmap", "file": "dq:font/hud_coin_plate_right.png", "height": COIN_PLATE_H, "ascent": 7, "chars": ["]"]},
    ]}
    (FONT / "hud.json").write_text(json.dumps(hud, indent=2) + "\n")
    # spaces, one per bit: "1".."8" = -1 .. -128 px, "a".."h" = +1 .. +128 px
    adv = {c: -(1 << i) for i, c in enumerate("12345678")}
    adv.update({c: 1 << i for i, c in enumerate("abcdefgh")})
    (FONT / "space.json").write_text(json.dumps({"providers": [{"type": "space", "advances": adv}]}, indent=2) + "\n")
    for part in ("white_background", "white_progress"):
        out = PACK / f"textures/gui/sprites/boss_bar/{part}.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGBA", (182, 5), (0, 0, 0, 0)).save(out)


HUD_PALETTE = [(1.0, 1.0, 1.0), (1.0, 0.84, 0.30)]   # 0 white, 1 gold
BAR_COLOURS = [(15, 153, 22), (148, 108, 153)]       # health #0F9916, xp #946C99
BAR_EMPTY = (102, 75, 45)                            # dark paper #664B2D


def shade_bar(bar, colour, fill):
    """What core/text.fsh draws for a bar texture filled `fill` (0..1)."""
    out = bar.copy()
    w = bar.width
    for y in range(bar.height):
        for x in range(w):
            r, g, b, a = bar.getpixel((x, y))
            if a and r == g == b:
                base = colour if (fill >= 1 or x < 1 + fill * (w - 5)) else BAR_EMPTY
                k = r / 200
                out.putpixel((x, y), tuple(min(255, round(c * k)) for c in base) + (255,))
    return out


def preview_hud(out_dir, assets):
    """The HUD as the shaders draw it, at 4x, on a sky-coloured backdrop."""
    font = Image.open(assets / "textures/font/ascii.png").convert("RGBA")
    widths = []
    for o in range(256):
        gx, gy = (o % 16) * 8, (o // 16) * 8
        w = 0
        for dx in range(8):
            if any(font.getpixel((gx + dx, gy + dy))[3] for dy in range(8)):
                w = dx + 1
        widths.append(w if o != 32 else 3)
    c = Image.new("RGBA", (138, 56), (120, 160, 220, 255))
    ox, oy = 3, 3

    def text(s, x, y, pal):
        col = tuple(round(v * 255) for v in HUD_PALETTE[pal])
        sh = tuple(round(v * 64) for v in HUD_PALETTE[pal])
        mc_text(c, font, widths, s, x + 1, y + 1, sh)
        mc_text(c, font, widths, s, x, y, col)

    def width(s):
        return sum(widths[ord(ch)] + 1 for ch in s)

    c.alpha_composite(paint_hud_frame(), (ox, oy))
    skin = Image.open(assets / "textures/entity/player/wide/steve.png").convert("RGBA")
    face = skin.crop((8, 8, 16, 16))
    face.alpha_composite(skin.crop((40, 8, 48, 16)))
    c.alpha_composite(face.resize((24, 24), Image.NEAREST), (ox + 4, oy + 4))
    c.alpha_composite(paint_hud_badge(), (ox, oy + 22))
    lvl = "12"
    lvl = "154"
    text(lvl, ox + (21 - (width(lvl) - 1)) // 2, oy + 24, 1)
    name = "Steve"
    text(name, ox + 82 - width(name) // 2, oy + 1, 1)
    c.alpha_composite(shade_bar(paint_hud_bar(HP_W, HP_H), BAR_COLOURS[0], 18 / 20), (ox + 34, oy + 11))
    c.alpha_composite(shade_bar(paint_hud_bar(XP_W, XP_H), BAR_COLOURS[1], 25075 / 191108), (ox + 34, oy + 25))
    text("HP", ox + 34 + 3, oy + 14, 0)
    v = "18 / 20"
    text(v, ox + 34 + HP_W - 6 - (width(v) - 1), oy + 14, 0)
    text("EXP", ox + 34 + 3, oy + 27, 0)
    v = "25.0K / 191K"
    text(v, ox + 34 + XP_W - 6 - (width(v) - 1), oy + 27, 0)
    coin = paint_hud_coin()
    sh = Image.new("RGBA", coin.size, (0, 0, 0, 0))
    for y in range(8):
        for x in range(8):
            r, g, b, a = coin.getpixel((x, y))
            if a:
                sh.putpixel((x, y), (r // 4, g // 4, b // 4, 255))
    v = "5.03Q"
    left, mid, right = coin_plate_pieces()
    tw = 6 * len(v) - (4 if "." in v else 0)       # "." is 2 px, not 6
    c.alpha_composite(left, (ox + 34, oy + 37))
    for i in range(len(v) - 1):
        c.alpha_composite(mid, (ox + 34 + 15 + 6 * i, oy + 37))
    c.alpha_composite(mid, (ox + 34 + 15 + tw - 6, oy + 37))   # last middle ends where the text does
    c.alpha_composite(right, (ox + 34 + 15 + tw, oy + 37))
    c.alpha_composite(sh, (ox + 38, oy + 40))
    c.alpha_composite(coin, (ox + 37, oy + 39))
    text(v, ox + 37 + 12, oy + 39, 1)
    c.resize((c.width * 4, c.height * 4), Image.NEAREST).save(out_dir / "hud_x4.png")


# ---------- preview: chests of 1-6 rows as the game would cut them ----------

def mc_text(canvas, font, widths, s, x, y, color=(64, 64, 64)):
    for ch in s:
        o = ord(ch)
        gx, gy = (o % 16) * 8, (o // 16) * 8
        for dy in range(8):
            for dx in range(8):
                if font.getpixel((gx + dx, gy + dy))[3] > 0:
                    canvas.putpixel((x + dx, y + dy), color + (255,))
        x += widths[o] + 1


def preview(tex, out_dir, assets):
    out_dir.mkdir(parents=True, exist_ok=True)
    font = Image.open(assets / "textures/font/ascii.png").convert("RGBA")
    widths = []
    for o in range(256):
        gx, gy = (o % 16) * 8, (o // 16) * 8
        w = 0
        for dx in range(8):
            if any(font.getpixel((gx + dx, gy + dy))[3] for dy in range(8)):
                w = dx + 1
        widths.append(w if o != 32 else 3)
    items = [Image.open(assets / f"textures/item/{n}.png").convert("RGBA") for n in
             ("diamond_sword", "apple", "book", "golden_apple", "iron_pickaxe", "map",
              "potion", "bread", "coal", "emerald")]
    sheets = []
    for rows in range(1, 7):
        h = 114 + rows * 18
        c = Image.new("RGBA", (176, h), (0, 0, 0, 0))
        c.alpha_composite(tex.crop((0, 0, 176, rows * 18 + 17)), (0, 0))
        c.alpha_composite(tex.crop((0, 126, 176, 222)), (0, rows * 18 + 17))
        mc_text(c, font, widths, "Quest Chest", 8, 6)
        mc_text(c, font, widths, "Inventory", 8, h - 94)
        k = 0
        for r in range(rows):
            for col in (0, 3, 4, 8):
                c.alpha_composite(items[k % len(items)], (8 + col * 18, 18 + r * 18)); k += 1
        base = rows * 18 + 17 + 14
        for col in range(0, 9, 2):
            c.alpha_composite(items[(col + 3) % len(items)], (8 + col * 18, base))
        for col in range(9):
            c.alpha_composite(items[col % len(items)], (8 + col * 18, base + 58))
        sheets.append(c)
    bg = (54, 60, 70, 255)
    for rows, c in zip((1, 3, 6), (sheets[0], sheets[2], sheets[5])):
        big = Image.new("RGBA", (c.width + 16, c.height + 16), bg)
        big.alpha_composite(c, (8, 8))
        big.resize((big.width * 4, big.height * 4), Image.NEAREST).save(out_dir / f"chest_{rows}rows_x4.png")
    strip = Image.new("RGBA", (6 * 184 + 8, 8 + 222 + 8), bg)
    for i, c in enumerate(sheets):
        strip.alpha_composite(c, (8 + i * 184, 8))
    strip.resize((strip.width * 2, strip.height * 2), Image.NEAREST).save(out_dir / "all_sizes_x2.png")


def preview_inventory(tex, out_dir, assets):
    font = Image.open(assets / "textures/font/ascii.png").convert("RGBA")
    widths = []
    for o in range(256):
        gx, gy = (o % 16) * 8, (o // 16) * 8
        w = 0
        for dx in range(8):
            if any(font.getpixel((gx + dx, gy + dy))[3] for dy in range(8)):
                w = dx + 1
        widths.append(w if o != 32 else 3)
    items = [Image.open(assets / f"textures/item/{n}.png").convert("RGBA") for n in
             ("diamond_sword", "apple", "book", "golden_apple", "iron_pickaxe", "map",
              "potion", "bread", "coal", "emerald")]
    pad = 8
    c = Image.new("RGBA", (176 + pad + 8, 166 + 16), (54, 60, 70, 255))
    ox, oy = pad, 8
    c.alpha_composite(tex.crop((0, 0, 176, 166)), (ox, oy))
    for i, (x, y) in enumerate(()):   # the armour slots hold the stat items
        c.alpha_composite(items[i % len(items)], (ox + x, oy + y))
    for col in range(0, 9, 3):
        c.alpha_composite(items[(col + 4) % len(items)], (ox + 8 + col * 18, oy + 84))
    for i, ((name, stat), n) in enumerate(zip(STATS, (42, 1250, 980, 3))):   # stat items
        c.alpha_composite(paint_stat_icon(name), (ox + 8, oy + 8 + 18 * i))
        c.alpha_composite(paint_panel(), (ox + 97, oy + 8 + 18 * i))
        c.alpha_composite(shade_field(paint_field(stat), n), (ox + 97 + FIELD_X, oy + 8 + 18 * i + FIELD_Y))
    for col in range(9):
        c.alpha_composite(items[col % len(items)], (ox + 8 + col * 18, oy + 142))
    # stand-in for the player model, where the game draws it (front view, default skin)
    skin = Image.open(assets / "textures/entity/player/wide/steve.png").convert("RGBA")
    fig = Image.new("RGBA", (16, 32), (0, 0, 0, 0))
    for src, dst in (((8, 8, 16, 16), (4, 0)), ((20, 20, 28, 32), (4, 8)), ((44, 20, 48, 32), (0, 8)),
                     ((36, 52, 40, 64), (12, 8)), ((4, 20, 8, 32), (4, 20)), ((20, 52, 24, 64), (8, 20))):
        fig.alpha_composite(skin.crop(src), dst)
    fig = fig.resize((30, 60), Image.NEAREST)
    bx0, by0 = 26, 8
    c.alpha_composite(fig, (ox + bx0 + 10, oy + by0 + 6))
    c.resize((c.width * 4, c.height * 4), Image.NEAREST).save(out_dir / "inventory_x4.png")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", type=pathlib.Path)
    ap.add_argument("--assets", type=pathlib.Path, help="vanilla assets/minecraft dir (for preview)")
    a = ap.parse_args()
    tex = paint()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tex.save(OUT)
    inv = paint_inventory()
    inv.save(INV_OUT)
    blank_extras()
    PANEL_OUT.parent.mkdir(parents=True, exist_ok=True)
    paint_panel().save(PANEL_OUT)
    write_stats()
    write_hud()
    print("wrote", OUT.relative_to(ROOT), "and", INV_OUT.relative_to(ROOT))
    if a.preview:
        preview(tex, a.preview, a.assets)
        preview_inventory(inv, a.preview, a.assets)
        preview_hud(a.preview, a.assets)
        print("previews in", a.preview)


if __name__ == "__main__":
    main()
