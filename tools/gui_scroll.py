#!/usr/bin/env python3
"""Paint the scroll chest menu: resourcepack/.../gui/container/generic_54.png.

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


def roll(im, y0, rows, end_rx):
    """A roll across the whole width, its open end on the left."""
    h = len(rows)
    cy = y0 + h / 2
    ry = h / 2
    lcx, rcx = end_rx, 176 - 2.5
    for y in range(y0, y0 + h):
        for x in range(176):
            px, py = x + 0.5, y + 0.5
            v = (py - cy) / ry
            u = (px - lcx) / end_rx
            d = (u * u + v * v) ** 0.5
            if px < lcx and d > 1.0:
                put(im, x, y, (0, 0, 0, 0))            # outside the left end
            elif d <= 1.0:
                put(im, x, y, roll_end(px - lcx, py - cy, end_rx, ry))
            else:
                ur = (px - rcx) / 2.5
                dr = (ur * ur + v * v) ** 0.5
                if px > rcx and dr > 1.0:
                    put(im, x, y, (0, 0, 0, 0))        # rounded right end
                elif px > rcx and dr > 0.72:
                    put(im, x, y, INK)
                else:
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", type=pathlib.Path)
    ap.add_argument("--assets", type=pathlib.Path, help="vanilla assets/minecraft dir (for preview)")
    a = ap.parse_args()
    tex = paint()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tex.save(OUT)
    print("wrote", OUT.relative_to(ROOT))
    if a.preview:
        preview(tex, a.preview, a.assets)
        print("previews in", a.preview)


if __name__ == "__main__":
    main()
