#!/usr/bin/env python3
"""Generate the texture atlas for the Pelican Bicycle entity.

Output: textures/pelican_bike_entity.png  (256x256, 8x8 grid of 32px tiles)
The tile order must match the TILE_* indices used by gen_model.py.
"""
from pathlib import Path
import math
import random

from PIL import Image

TILE = 32
GRID = 8
ATLAS = TILE * GRID

TILES = [
    "feather_white", "feather_shade", "feather_dark", "beak_orange",
    "beak_light", "pouch_orange", "leg_orange", "eye_black",
    "frame_teal", "frame_dark", "tire_black", "tire_side",
    "chrome", "chrome_dark", "leather_brown", "leather_dark",
    "wicker", "wicker_dark", "fish_silver", "fish_blue",
    "gold", "gold_light", "lamp_yellow", "eye_white",
    "wing_grey", "tail_grey", "chain_dark", "red_accent",
    "frame_light", "feather_cream", "pouch_dark", "spoke_glint",
]
IDX = {name: i for i, name in enumerate(TILES)}


def px(r, g, b, a=255):
    return (int(max(0, min(255, r))), int(max(0, min(255, g))), int(max(0, min(255, b))), a)


def clamp(v, lo=0, hi=255):
    return max(lo, min(hi, v))


def mix(c1, c2, t):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


def noise(x, y, seed=0, amp=4):
    rnd = random.Random(seed * 7919 + x * 131 + y * 17)
    return rnd.uniform(-amp, amp)


def make_tile(name):
    """Return a 32x32 PIL image for a named material tile."""
    img = Image.new("RGBA", (TILE, TILE))
    p = img.load()
    rnd = random.Random(hash(name) & 0xFFFF)

    if name == "feather_white":
        base = (247, 243, 234)
        for y in range(TILE):
            for x in range(TILE):
                c = mix(base, (228, 226, 219), 0.25 * (y / TILE))
                n = noise(x, y, 1, 3)
                p[x, y] = px(c[0] + n, c[1] + n, c[2] + n)
        # scallop feathers
        for row in range(4):
            cy = 6 + row * 8
            off = 0 if row % 2 == 0 else 8
            for cx in range(-8, TILE + 8, 16):
                for t in range(-9, 10):
                    x = cx + off + t
                    y = cy + int(4 * math.cos(t / 9.0 * math.pi / 2))
                    if 0 <= x < TILE and 0 <= y < TILE:
                        p[x, y] = px(226, 225, 219)
                    if 0 <= x < TILE and 0 <= y - 1 < TILE:
                        p[x, y - 1] = px(255, 253, 248)

    elif name in ("feather_shade", "feather_cream"):
        base = (224, 222, 216) if name == "feather_shade" else (240, 234, 221)
        for y in range(TILE):
            for x in range(TILE):
                n = noise(x, y, 2, 3)
                p[x, y] = px(base[0] + n, base[1] + n, base[2] + n - 1)
        for row in range(4):
            cy = 5 + row * 8
            off = 0 if row % 2 else 8
            for cx in range(-8, TILE + 8, 16):
                for t in range(-9, 10):
                    x = cx + off + t
                    y = cy + int(4 * math.cos(t / 9.0 * math.pi / 2))
                    if 0 <= x < TILE and 0 <= y < TILE:
                        p[x, y] = px(base[0] - 22, base[1] - 22, base[2] - 20)

    elif name == "feather_dark":
        for y in range(TILE):
            for x in range(TILE):
                n = noise(x, y, 3, 4)
                p[x, y] = px(46 + n, 49 + n, 58 + n)
        for row in range(3):
            cy = 8 + row * 10
            for cx in range(-8, TILE + 8, 16):
                off = 0 if row % 2 else 8
                for t in range(-10, 11):
                    x = cx + off + t
                    y = cy + int(5 * math.cos(t / 10.0 * math.pi / 2))
                    if 0 <= x < TILE and 0 <= y < TILE:
                        p[x, y] = px(68, 72, 84)

    elif name in ("beak_orange", "beak_light"):
        top = (253, 191, 86) if name == "beak_orange" else (255, 212, 112)
        bot = (242, 156, 52) if name == "beak_orange" else (250, 180, 70)
        for y in range(TILE):
            for x in range(TILE):
                t = y / (TILE - 1)
                c = mix(top, bot, t)
                n = noise(x, y, 4, 3)
                p[x, y] = px(c[0] + n, c[1] + n, c[2] + n)
        # longitudinal streaks
        for k in range(5):
            y0 = 3 + k * 6
            for x in range(TILE):
                y = y0 + int(1.5 * math.sin(x / 5.0))
                if 0 <= y < TILE:
                    c = p[x, y]
                    p[x, y] = px(c[0] + 14, c[1] + 16, c[2] + 10)

    elif name in ("pouch_orange", "pouch_dark"):
        top = (249, 152, 84) if name == "pouch_orange" else (226, 116, 62)
        bot = (235, 118, 58) if name == "pouch_orange" else (206, 95, 50)
        for y in range(TILE):
            for x in range(TILE):
                t = y / (TILE - 1)
                c = mix(top, bot, t)
                # soft vertical folds
                fold = 0.5 + 0.5 * math.sin(x / TILE * math.pi * 4)
                c2 = mix(c, (255, 186, 120), 0.16 * fold)
                n = noise(x, y, 5, 2)
                p[x, y] = px(c2[0] + n, c2[1] + n, c2[2] + n)

    elif name == "leg_orange":
        for y in range(TILE):
            for x in range(TILE):
                n = noise(x, y, 6, 3)
                p[x, y] = px(241 + n, 138 + n, 42 + n)
        for row in range(4):
            cy = 4 + row * 8
            for cx in range(-4, TILE + 8, 12):
                for t in range(-5, 6):
                    x = cx + t
                    y = cy + int(3 * abs(t) / 5)
                    if 0 <= x < TILE and 0 <= y < TILE:
                        p[x, y] = px(208, 110, 28)

    elif name == "eye_black":
        for y in range(TILE):
            for x in range(TILE):
                p[x, y] = px(16, 17, 22 + (y % 3))
        p[8, 9] = px(96, 104, 124)
        p[9, 9] = px(72, 78, 96)
        p[8, 10] = px(78, 84, 102)

    elif name in ("frame_teal", "frame_dark", "frame_light"):
        if name == "frame_teal":
            base, hi, lo = (22, 158, 150), (96, 212, 202), (15, 126, 120)
        elif name == "frame_light":
            base, hi, lo = (108, 222, 212), (186, 246, 240), (70, 190, 180)
        else:
            base, hi, lo = (13, 104, 100), (44, 150, 144), (8, 80, 78)
        for y in range(TILE):
            for x in range(TILE):
                # diagonal gloss band
                d = (x + y * 0.55) % 24
                c = base
                if 3 <= d < 7:
                    c = mix(base, hi, 0.75)
                elif d < 3:
                    c = mix(base, lo, 0.4)
                n = noise(x, y, 7, 3)
                p[x, y] = px(c[0] + n, c[1] + n, c[2] + n)

    elif name == "tire_black":
        for y in range(TILE):
            for x in range(TILE):
                n = noise(x, y, 8, 3)
                c = (32, 34, 40)
                # tread chevrons
                d = (x * 2 + y) % 8
                if d in (0, 1):
                    c = (54, 57, 66)
                p[x, y] = px(c[0] + n, c[1] + n, c[2] + n)

    elif name == "tire_side":
        for y in range(TILE):
            for x in range(TILE):
                n = noise(x, y, 9, 2)
                c = (236, 226, 203)
                if y in (0, 1, 30, 31):
                    c = (206, 194, 170)
                if y in (15, 16):
                    c = (220, 208, 184)
                p[x, y] = px(c[0] + n, c[1] + n, c[2] + n)

    elif name in ("chrome", "chrome_dark", "spoke_glint"):
        if name == "chrome":
            a, b, hi, lo = (196, 204, 214), (228, 234, 240), (255, 255, 255), (132, 142, 154)
        elif name == "spoke_glint":
            a, b, hi, lo = (222, 228, 236), (246, 249, 252), (255, 255, 255), (160, 170, 182)
        else:
            a, b, hi, lo = (104, 112, 124), (138, 146, 158), (182, 190, 200), (72, 78, 90)
        for y in range(TILE):
            for x in range(TILE):
                t = y / (TILE - 1)
                # metallic horizontal bands
                c = mix(a, b, 0.5 + 0.5 * math.sin(t * math.pi))
                if 23 <= y <= 26:
                    c = mix(c, lo, 0.75)
                if 10 <= y <= 13:
                    c = mix(c, hi, 0.8)
                n = noise(x, y, 10, 2)
                p[x, y] = px(c[0] + n, c[1] + n, c[2] + n)

    elif name in ("leather_brown", "leather_dark"):
        base = (116, 72, 40) if name == "leather_brown" else (78, 48, 27)
        hi = (156, 106, 64) if name == "leather_brown" else (108, 72, 44)
        for y in range(TILE):
            for x in range(TILE):
                n = noise(x, y, 11, 5)
                p[x, y] = px(base[0] + n, base[1] + n, base[2] + n)
        # stitching along two edges
        for x in range(1, TILE - 1, 4):
            for yy in (3, TILE - 4):
                p[x, yy] = px(*hi)
                p[x + 1, yy] = px(*hi)

    elif name in ("wicker", "wicker_dark"):
        if name == "wicker":
            lt, dk, hl = (205, 160, 96), (156, 112, 58), (232, 194, 132)
        else:
            lt, dk, hl = (150, 108, 58), (106, 74, 38), (182, 138, 82)
        for y in range(TILE):
            for x in range(TILE):
                row = y // 4
                xx = (x + (0 if row % 2 == 0 else 4)) % 8
                if xx < 4:
                    c = lt if (y % 4) != 3 else dk
                    if xx == 0:
                        c = hl
                else:
                    c = dk if (y % 4) != 0 else mix(dk, lt, 0.5)
                n = noise(x, y, 12, 3)
                p[x, y] = px(c[0] + n, c[1] + n, c[2] + n)

    elif name in ("fish_silver", "fish_blue"):
        if name == "fish_silver":
            base, dark, hi = (172, 194, 212), (124, 150, 176), (226, 238, 248)
        else:
            base, dark, hi = (82, 126, 162), (56, 96, 132), (128, 172, 204)
        for y in range(TILE):
            for x in range(TILE):
                c = mix(base, hi, 0.25 * (1 - y / TILE))
                p[x, y] = px(*c)
        for row in range(4):
            cy = 4 + row * 8
            off = 0 if row % 2 == 0 else 5
            for cx in range(-4, TILE + 8, 10):
                for t in range(-5, 6):
                    x = cx + off + t
                    y = cy + int(4 * math.sin((t + 5) / 10.0 * math.pi))
                    if 0 <= x < TILE and 0 <= y < TILE:
                        p[x, y] = px(*dark)

    elif name in ("gold", "gold_light"):
        if name == "gold":
            top, bot, hi = (250, 208, 100), (206, 150, 50), (255, 238, 170)
        else:
            top, bot, hi = (255, 232, 148), (232, 182, 84), (255, 250, 214)
        for y in range(TILE):
            for x in range(TILE):
                c = mix(top, bot, y / TILE)
                # bright specular blob
                dx, dy = x - 11, y - 10
                if dx * dx + dy * dy < 26:
                    c = mix(c, hi, 0.85)
                n = noise(x, y, 13, 2)
                p[x, y] = px(c[0] + n, c[1] + n, c[2] + n)

    elif name == "lamp_yellow":
        for y in range(TILE):
            for x in range(TILE):
                dx, dy = x - 15.5, y - 15.5
                d = math.sqrt(dx * dx + dy * dy) / 16.0
                c = mix((255, 252, 222), (250, 206, 96), min(1.0, d * 1.1))
                p[x, y] = px(*c)

    elif name == "eye_white":
        for y in range(TILE):
            for x in range(TILE):
                n = noise(x, y, 14, 2)
                c = (252, 250, 244) if y < 24 else (228, 224, 214)
                p[x, y] = px(c[0] + n, c[1] + n, c[2] + n)

    elif name in ("wing_grey", "tail_grey"):
        base = (204, 210, 220) if name == "wing_grey" else (164, 172, 186)
        dark = (178, 186, 200) if name == "wing_grey" else (132, 140, 156)
        for y in range(TILE):
            for x in range(TILE):
                n = noise(x, y, 15, 3)
                p[x, y] = px(base[0] + n, base[1] + n, base[2] + n)
        for row in range(3):
            cy = 8 + row * 10
            off = 0 if row % 2 == 0 else 8
            for cx in range(-8, TILE + 8, 16):
                for t in range(-10, 11):
                    x = cx + off + t
                    y = cy + int(5 * math.cos(t / 10.0 * math.pi / 2))
                    if 0 <= x < TILE and 0 <= y < TILE:
                        p[x, y] = px(*dark)

    elif name == "chain_dark":
        for y in range(TILE):
            for x in range(TILE):
                n = noise(x, y, 16, 2)
                c = (54, 58, 66)
                if (x + y) % 6 in (0, 1):
                    c = (94, 100, 112)
                p[x, y] = px(c[0] + n, c[1] + n, c[2] + n)

    elif name == "red_accent":
        for y in range(TILE):
            for x in range(TILE):
                c = mix((226, 78, 68), (182, 48, 44), y / TILE)
                n = noise(x, y, 17, 3)
                p[x, y] = px(c[0] + n, c[1] + n, c[2] + n)
        for x in range(TILE):
            y = 8 + int(1.5 * math.sin(x / 4.0))
            p[x, y] = px(248, 138, 122)

    else:
        raise ValueError("unknown tile " + name)
    return img


def main():
    root = Path(__file__).resolve().parent.parent
    atlas = Image.new("RGBA", (ATLAS, ATLAS), (0, 0, 0, 0))
    for i, name in enumerate(TILES):
        tile = make_tile(name)
        gx, gy = i % GRID, i // GRID
        atlas.paste(tile, (gx * TILE, gy * TILE))
    out = root / "textures" / "pelican_bike_entity.png"
    atlas.save(out)
    print("wrote", out, atlas.size)

    # soft round dust puff used for particles
    dust = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    dp = dust.load()
    for y in range(16):
        for x in range(16):
            d = math.hypot(x - 7.5, y - 7.5) / 8.0
            a = max(0.0, 1.0 - d) ** 1.6
            a *= 0.9 + 0.1 * math.sin(x * 2.3 + y * 1.7)
            dp[x, y] = (236, 228, 210, int(max(0, min(255, a * 235))))
    dout = root / "textures" / "pelican_bike_dust.png"
    dust.save(dout)
    print("wrote", dout)


if __name__ == "__main__":
    main()