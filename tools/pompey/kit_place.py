"""Where the house kit (tools/kit/make_kit.py) goes on each building.

build_map.py calls facade() for every wall it builds. That decides the wall's
window grid and where its front door is, and returns the vertex colour that
tells the wall shader (shaders/building.gdshader) the same thing. The shader
then paints its windows exactly where we put the 3D sills, lintels and door
cases. Bays, chimneys, gutters and the clutter on the wall (alarm boxes,
dishes, meter boxes, downpipes) are added by their own calls.

The wall colour bytes are:
  r  per-building random (0..255)
  g  128 if brick, plus the number of window columns (0 = the shader's own guess)
  b  16 * lit level (lit chance = 0.04 + 0.02 * level) + storey code (height 2.5 + 0.1 * code; 0 = 2.8 m)
  a  64 * kind (1 shopfront, 2 bay, 3 wall) + door code:
       0 none, 1..31 one door in column code - 1,
       32..63 a door every `period` columns from column `offset` (a terrace row):
       period = 2 + (code - 32) // 4, offset = (code - 32) % 4

Instances are written per map tile as X_Z.kit: gzip of a JSON header line,
then little-endian int16s, 8 per instance (see write()).
"""
import gzip
import json
import math
import os
import struct

import numpy as np

CELL = 40.0               # kit cells: the game builds and LODs a cell at a time
WINDOW_SPACING = 2.6      # shader: window_spacing
GROUND = 0.06             # shader: ground (the pavement height)
FRAME = 0.07

# Instance colours (the game has the same list in scripts/kit_streamer.gd).
STONE_WHITE, STONE_CREAM, STONE_GREY, STONE_BUFF, CONCRETE = 0, 1, 2, 3, 4
ALARMS = [8, 9, 10, 11]
FASCIA0 = 12              # 12..17, the shader's FASCIAS in order
RENDER0 = 18              # 18..22, the shader's RENDERS in order
PALETTE = [
    (0.86, 0.85, 0.8), (0.86, 0.8, 0.66), (0.66, 0.65, 0.62), (0.78, 0.7, 0.55), (0.55, 0.55, 0.53),
    (0.05, 0.05, 0.05), (0.07, 0.2, 0.12), (0.07, 0.13, 0.3),
    (0.85, 0.68, 0.08), (0.6, 0.08, 0.06), (0.1, 0.2, 0.55), (0.85, 0.85, 0.83),
    (0.05, 0.12, 0.3), (0.4, 0.05, 0.05), (0.05, 0.25, 0.12), (0.04, 0.04, 0.04), (0.45, 0.35, 0.05), (0.3, 0.08, 0.3),
    (0.8, 0.78, 0.7), (0.75, 0.75, 0.75), (0.68, 0.74, 0.7), (0.68, 0.71, 0.8), (0.8, 0.7, 0.67),
    (0.45, 0.3, 0.12), (0.2, 0.21, 0.23), (0.3, 0.2, 0.1),
    (0.17, 0.17, 0.175), (0.34, 0.35, 0.37), (0.4, 0.37, 0.31), (0.3, 0.38, 0.29), (0.56, 0.4, 0.25),
]
WOOD = 23
CHARCOAL, BROWN = 24, 25
# Black and grey wheelie bins: sun-faded plastic, never as black as the paint black,
# or they vanish into the shade.
BIN_BLACK, BIN_GREY = 26, 27
FENCE_GREY, SHED_GREEN, FENCE_ORANGE = 28, 29, 30   # weathered softwood; a sage shed; fresh treated timber
BIN_COLS = [BIN_BLACK, BIN_BLACK, BIN_GREY, BIN_GREY, BIN_BLACK]
BIKE_COLS = [9, 10, 5, 11, 6, 24]
GREEN_CAB, YELLOW = 14, 8
# Front doors: the wall shader's DOORS, in the same order (maroon, navy, green, black,
# white, varnished wood), as palette colours.
DOOR_PAL = [13, 7, 6, 5, 11, WOOD]

# ---- real openings ("pockets"). Close up the wall shader cuts a hole where it
# would paint a window or door (only on walls whose UV2.x is negative), and
# a pocket part fills it: the reveal, set back frames and glass, or a panelled
# door. openings() is the shader's window grid, line for line, so the holes and
# the pockets meet. Windows are modelled for a POCKET_W x POCKET_H hole (frame
# included) and 9-sliced to fit; doors are always the same size.
POCKET_W, POCKET_H = 1.24, 1.54
DOOR_W, DOOR_H = 1.14, 2.17
M32 = 0xFFFFFFFF


def ihash(a, b, c, d):
    """The shaders' ihash() (shaders/wall.gdshaderinc): a 32-bit integer hash."""
    h = ((a * 73856093) ^ (b * 19349663) ^ (c * 83492791) ^ (d * 1640531527)) & M32
    h ^= h >> 16
    h = (h * 2146121005) & M32
    h ^= h >> 15
    h = (h * 1274126177) & M32
    h ^= h >> 16
    return h


def len_id(L):
    """floor(len * 4 + 0.5) in the shader's float32."""
    f = np.float32(L) * np.float32(4.0) + np.float32(0.5)
    return int(np.floor(f))


def window_r10(seed_byte, cell, floor_i, lid):
    return ihash(seed_byte, cell, floor_i, lid) & 1023


def door_look(seed_byte, cell, lid):
    """(index into DOOR_PAL, hall light on) for a front door: the shader's door_colour()."""
    return ihash(seed_byte, cell, 1000, lid) % 6, (ihash(seed_byte, lid, 1001, 0) & 1023) < 410


def openings(L, cols, height, storey, kind, door_code_v):
    """Every window and door the wall shader paints on a wall of length L and top
    `height` (world y): (cell, floor, u centre, hole bottom y, hole half width,
    hole height, is_door). y is world height; doors start at the pavement."""
    if L < 0.6:
        return []
    cells = cols if cols > 0 else max(1, int(math.floor(L / WINDOW_SPACING)))
    cw = L / cells
    bay = kind == 2
    out = []
    for cell in range(cells):
        if door_code_v < 32:
            door_col = cell == door_code_v - 1
        else:
            period = 2 + (door_code_v - 32) // 4
            door_col = cell % period == (door_code_v - 32) % 4
        f = 0
        while True:
            is_door = not bay and f == 0 and door_col and cw > 1.4
            half_w = cw * 0.38 if bay else (0.5 if is_door else min(0.55, cw * 0.32))
            y0 = 0.0 if is_door else 0.85
            y1 = 2.1 if is_door else storey - 0.55
            if not (f * storey + y1 + 0.25 < height - GROUND):
                if f > 0 or not is_door:
                    break
                f += 1          # no room for the door: the windows above may still fit
                continue
            if is_door:
                out.append((cell, 0, (cell + 0.5) * cw, GROUND, half_w + FRAME, y1 + FRAME, True))
            else:
                out.append((cell, f, (cell + 0.5) * cw, GROUND + f * storey + y0 - FRAME, half_w + FRAME,
                            y1 - y0 + 2 * FRAME, False))
            f += 1
    return out


def pack_pocket(seed_byte, brick, r10, litq, pal, door, hall):
    """32 bits of per-window data in the sz and colour slots (see kit_streamer.gd)."""
    v = seed_byte | (int(brick) << 8) | (r10 << 9) | (litq << 19) | (pal << 23) | (int(door) << 28) | (int(hall) << 29)
    lo, hi = v & 0xFFFF, v >> 16
    return (lo - 65536 if lo >= 32768 else lo) / 1000.0, hi


SASH_STYLES = {"flat_terrace", "bay_terrace", "owen_villa", "large_villa", "seafront", "old_town", "shopfront",
               "civic", "naval"}


def window_part(style, src, house):
    """Which window a house has: original timber sashes or (more often) white uPVC."""
    r = h01("win", src, house)
    if style in SASH_STYLES:
        keep = {"large_villa": 0.6, "owen_villa": 0.55, "seafront": 0.5, "old_town": 0.5, "civic": 0.7,
                "naval": 0.8}.get(style, 0.38)
        if r < keep:
            return "pk_sash2" if h01("win2", src) < (0.6 if style in ("owen_villa", "large_villa", "old_town",
                                                                        "civic", "naval") else 0.3) else "pk_sash"
    return "pk_upvc"


def frame_colour(part, src, house):
    if part == "pk_upvc":
        return 11
    r = h01("wcol", src, house)
    return STONE_WHITE if r < 0.7 else (STONE_CREAM if r < 0.9 else 5)


def door_part(style, colour_i, src):
    if DOOR_PAL[colour_i] == 11:
        return "pk_door_upvc"           # white: a plastic door
    if style in ("council", "modern", "interwar", "slab", "tower") or h01("dcomp", src) < 0.3:
        return "pk_door_comp"
    return "pk_door_vic"

HOUSE_STYLES = {"flat_terrace", "bay_terrace", "owen_villa", "large_villa", "seafront", "old_town", "interwar",
                "council", "modern", "shopfront"}


def h01(*parts):
    """Same as build_map.h01: a stable 0..1 from anything."""
    import hashlib
    return int(hashlib.md5(repr(parts).encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


def storey_code(storey):
    q = int(round((storey - 2.5) / 0.1))
    return max(1, min(15, q))


def storey_of(code):
    return 2.5 + 0.1 * code if code > 0 else 2.8


# Frontage of one house, by style: a long OSM outline is cut into houses this wide.
UNIT = {"flat_terrace": 4.6, "bay_terrace": 5.0, "old_town": 5.0, "interwar": 6.5, "owen_villa": 7.5,
        "large_villa": 8.0, "seafront": 6.0, "council": 5.5, "modern": 5.0, "shopfront": 5.0}


def door_code(doors, cols):
    """Code for the wall colour from a door spec: None, a column, or (period, offset)."""
    if doors is None:
        return 0
    if isinstance(doors, tuple):
        period, off = doors
        return 32 + (period - 2) * 4 + off
    return doors + 1 if doors < 31 else 0


def door_cells(doors, cols):
    if doors is None:
        return set()
    if isinstance(doors, tuple):
        period, off = doors
        return {c for c in range(cols) if c % period == off}
    return {doors}


def wall_colour(seed, brick, lit, kind, cols=0, door=0, storey=2.8):
    """The wall's vertex colour as 0..1 floats (see the module docstring)."""
    lit_q = max(0, min(15, int(round((lit - 0.04) / 0.02))))
    g = (128 if brick else 0) + max(0, min(127, cols))
    b = lit_q * 16 + storey_code(storey)
    a = kind * 64 + max(0, min(63, door))
    return [seed, g / 255.0, b / 255.0, a / 255.0]


class Spec:
    """How one building is dressed, picked from its housing style."""

    def __init__(self, style, brick, seed_byte, src):
        r = lambda k: h01("kit", k, src)
        self.style = style
        self.head = None          # over each window: lintel, hood, arch
        self.door = None          # case, canopy, porch
        self.step = style in HOUSE_STYLES and style not in ("council", "modern")
        self.sill = True
        self.sill_depth = 1.0
        render_tint = RENDER0 + int(seed_byte * 7) % 5
        self.stone = [STONE_WHITE, STONE_CREAM, STONE_BUFF, STONE_GREY][int(r("st") * 4)] if brick else render_tint
        if style == "flat_terrace":
            self.head = "arch" if brick else ("hood" if r("h") < 0.3 else None)
        elif style in ("bay_terrace", "shopfront"):
            self.head = ("lintel" if r("h") < 0.6 else "arch") if brick else "hood"
            self.door = "case" if r("d") < 0.55 and style == "bay_terrace" else None
        elif style in ("owen_villa", "seafront"):
            self.head = "hood"
            self.door = "case"
        elif style == "large_villa":
            self.head = "lintel" if brick else "hood"
            self.door = "case"
        elif style == "old_town":
            self.head = ("arch" if r("h") < 0.5 else "lintel") if brick else ("hood" if r("h") < 0.3 else None)
            self.door = "case" if r("d") < 0.35 else None
        elif style == "interwar":
            self.door = "porch" if r("d") < 0.5 else ("canopy" if r("d") < 0.8 else None)
        elif style == "council":
            self.stone = CONCRETE
            self.door = "canopy" if r("d") < 0.7 else None
        elif style == "modern":
            self.sill_depth = 0.6
            self.door = "canopy" if r("d") < 0.3 else None
        elif style in ("slab", "tower"):
            self.sill = False
        self.balcony = None
        if style in ("slab", "tower") or (style == "council" and r("bal") < 0.6):
            self.balcony = "balcony_panel" if r("bt") < 0.5 else "balcony_rail"
        elif style == "seafront" and r("bal") < 0.4:
            self.balcony = "balcony_rail"


class Kit:
    def __init__(self):
        self.items = {}           # tile key -> list of (part, x, y, z, yaw, sx, sy, sz, colour)
        self.counts = {}
        self.doors = []           # every front door: (x, z, nx, nz, ground y)

    # ---- low level
    def put(self, key, part, x, y, z, n, sx=1.0, sy=1.0, sz=1.0, colour=0):
        """A part at (x, y, z), its front facing the 2D unit vector n."""
        yaw = math.atan2(n[0], n[1])
        self.items.setdefault(key, []).append((part, x, y, z, yaw, sx, sy, sz, colour))
        self.counts[part] = self.counts.get(part, 0) + 1

    # ---- a wall
    def facade(self, key, a, b, n, hgt, storey, spec, seed_byte, brick, kind, front, party, house, src,
               bays=(), door_pref=None, cols=None, lit=0.1):
        """Lay out one wall: returns (cols, door code, cut) for wall_colour(); cut
        means it has pockets, so the shader may cut its holes. `bays` are
        (u0, u1, top) of the bays standing in front of this wall; door_pref is a
        column or (period, offset)."""
        L = math.dist(a, b)
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        if cols is None:
            cols = max(1, int(math.floor(L / WINDOW_SPACING))) if L >= 0.6 else 0
        cols = min(cols, 127)
        if cols <= 0:
            return 0, 0, False
        cw = L / cols
        # Front door: houses always have one on the street side, other walls sometimes.
        door = None
        if kind == 3 and cw > 1.4:
            if door_pref is not None:
                door = door_pref
            elif front and house:
                door = int(h01("door", src, round(a[0], 1)) * cols)
            elif h01("bdoor", src, round(a[0], 1)) < (0.3 if house else 0.4):
                door = int(h01("bdoorc", src, round(a[0], 1)) * cols)
        if isinstance(door, int) and (door >= 31 or any(b[0] - 0.7 < (door + 0.5) * cw < b[1] + 0.7 for b in bays)):
            door = None
        doors = door_cells(door, cols)
        code = door_code(door, cols)
        if party:
            return cols, code, False
        period = door[0] if isinstance(door, tuple) else None
        self.pockets(key, a, u, n, L, cols, hgt, storey, kind, code, spec, seed_byte, brick, lit, src, bays, period)
        top = hgt - GROUND
        y1w = storey - 0.55
        p = lambda uu, y, out=0.0: (a[0] + u[0] * uu + n[0] * out, y, a[1] + u[1] * uu + n[1] * out)
        floors = 0
        while floors * storey + y1w + 0.25 < top:
            floors += 1
        dressed = spec.style in HOUSE_STYLES or hgt < 16.0
        for f in range(floors):
            fy = GROUND + f * storey
            for c in range(cols):
                uc = (c + 0.5) * cw
                if any(b[0] - 0.1 < uc < b[1] + 0.1 and (f == 0 or fy < b[2]) for b in bays):
                    continue      # hidden behind a bay
                is_door = kind == 3 and f == 0 and c in doors
                if kind == 1 and f == 0:
                    continue      # shopfront: done by shopfront()
                if is_door:
                    self.door(key, p, uc, n, spec, front)
                    continue
                if not dressed:
                    continue
                half = (cw * 0.38) if kind == 2 else min(0.55, cw * 0.32)
                if spec.sill:
                    x, y, z = p(uc, fy + 0.85 - FRAME)
                    self.put(key, "sill", x, y, z, n, sx=2 * (half + 0.16), sz=spec.sill_depth, colour=spec.stone)
                if spec.head:
                    x, y, z = p(uc, fy + y1w + FRAME)
                    w = 2 * (half + 0.1) + (0.08 if spec.head == "lintel" else 0.0)
                    self.put(key, spec.head, x, y, z, n, sx=w if spec.head != "arch" else 2 * (half + FRAME),
                             colour=spec.stone)
                if spec.balcony and f >= 1 and c % 2 == 0 and front is not None and L > 7.0 \
                        and (spec.style != "seafront" or f == 1):
                    x, y, z = p(uc, fy)
                    deep = 0.55 if spec.style == "seafront" else 1.0
                    self.put(key, spec.balcony, x, y, z, n, sx=min(1.0, cw * 0.92 / 2.4), sz=deep, colour=CONCRETE)
        # Clutter on house fronts, house by house along a terrace row.
        if front and house and kind == 3 and floors >= 1:
            period = door[0] if isinstance(door, tuple) else cols
            for h in range(max(1, cols // period)):
                u0, uw = h * period * cw, period * cw
                hk = (src, round(a[0], 1), h)
                if uw > 2.4 and hgt < 13.0:
                    x, y, z = p(u0 + 0.14, GROUND)
                    self.put(key, "downpipe", x, y, z, n, sy=max(0.5, hgt - 0.3 - GROUND))
                    x, y, z = p(u0 + 0.14, hgt - 0.3)
                    self.put(key, "hopper", x, y, z, n)
                r = h01("clut", *hk)
                if floors >= 2 and r < 0.3:
                    uu = u0 + (cw if period >= 2 else uw * 0.7)
                    x, y, z = p(uu, GROUND + storey + 1.75)
                    if y + 0.45 < hgt:
                        self.put(key, "alarm_box", x, y, z, n, colour=ALARMS[int(r * 1000) % 4])
                r2 = h01("dish", *hk)
                if r2 < (0.25 if not brick else 0.15):
                    uu = u0 + (uw - 0.5 if period >= 2 else uw * 0.25)
                    x, y, z = p(uu, GROUND + (storey + 1.2 if floors >= 2 else 2.0))
                    self.put(key, "satellite", x, y, z, n)
            for h in range(max(1, cols // period)):
                self.front_clutter(key, p, n, h * period * cw, period * cw,
                                   [(d + 0.5) * cw for d in doors if h * period <= d < (h + 1) * period], (src, h))
            for d in sorted(doors):
                if h01("meter", src, d) < 0.3:
                    uu = (d + 0.5) * cw + (0.95 if d % 2 == 0 else -0.95)
                    x, y, z = p(uu, GROUND + 0.25)
                    self.put(key, "meter_box", x, y, z, n)
        return cols, code, True

    def pockets(self, key, a, u, n, L, cols, hgt, storey, kind, code, spec, seed_byte, brick, lit, src,
                bays=(), period=None, house=None):
        """A window or door pocket in every hole the shader will cut in this wall."""
        lid = len_id(L)
        litq = max(0, min(15, int(round((lit - 0.04) / 0.02))))
        for cell, f, uc, yb, hw, hh, is_door in openings(L, cols, hgt, storey, kind, code):
            if kind == 1 and L > 2.0 and yb + hh < GROUND + 3.35:
                continue          # all in the painted shopfront
            if any(b[0] - 0.05 < uc < b[1] + 0.05 and yb < b[2] for b in bays):
                continue          # behind a bay: closed in
            house_i = house if house is not None else (cell // period if period else 0)
            x, z = a[0] + u[0] * uc, a[1] + u[1] * uc
            if is_door:
                ci, hall = door_look(seed_byte, cell, lid)
                part = door_part(spec.style, ci, src * 7 + house_i)
                sz, colour = pack_pocket(seed_byte, brick, 0, litq, DOOR_PAL[ci], True, hall)
                self.put(key, part, x, yb, z, n, 1.0, 1.0, sz, colour)
                self.doors.append((x, z, n[0], n[1], yb))
            else:
                part = window_part(spec.style, src, house_i)
                r10 = window_r10(seed_byte, cell, f, lid)
                sz, colour = pack_pocket(seed_byte, brick, r10, litq, frame_colour(part, src, house_i), False, False)
                self.put(key, part, x, yb, z, n, 2 * hw / POCKET_W, hh / POCKET_H, sz, colour)

    def bay_facet(self, key, q0, q1, n, top, storey, spec, seed_byte, brick, lit, src, house=0):
        """Pockets for one face of a canted bay (a kind 2 wall from q0 to q1)."""
        L = math.dist(q0, q1)
        if L < 0.6:
            return False
        u = ((q1[0] - q0[0]) / L, (q1[1] - q0[1]) / L)
        self.pockets(key, q0, u, n, L, 0, top, storey, 2, 0, spec, seed_byte, brick, lit, src, house=house)
        return True

    def turned(self, n, ang):
        c, s_ = math.cos(ang), math.sin(ang)
        return (n[0] * c + n[1] * s_, -n[0] * s_ + n[1] * c)

    def front_clutter(self, key, p, n, u0, uw, doors, hk):
        """Wheelie bins, a food caddy, the odd plant pot, bike or bin bags in front
        of one house: by the wall, on the side away from the front door."""
        door_u = doors[0] if doors else u0 + uw * 0.25
        side = 1.0 if door_u < u0 + uw / 2 else -1.0
        base = u0 + uw - 0.45 if side > 0 else u0 + 0.45
        r = h01("bins", *hk)
        slot = 0
        if r < 0.7:
            cols = [BIN_COLS[int(h01("bc", *hk) * 5)]]
            if r < 0.4:
                cols.append(BIN_COLS[int(h01("bc2", *hk) * 5)])
            for i, c in enumerate(cols):
                uu = base - side * 0.68 * slot
                x, y, z = p(uu, GROUND, 0.45 + 0.05 * h01("bo", *hk, i))
                part = "st_bin_green" if i == 1 else "st_bin"
                self.put(key, part, x, y, z, self.turned(n, (h01("ba", *hk, i) - 0.5) * 0.5), colour=c)
                slot += 1
            if h01("cad", *hk) < 0.4:
                x, y, z = p(base - side * 0.68 * slot + side * 0.1, GROUND, 0.3)
                self.put(key, "st_caddy", x, y, z, self.turned(n, h01("ca", *hk) - 0.5),
                         colour=[BROWN, GREEN_CAB][int(h01("cc", *hk) * 2)])
                slot += 0.6
        if h01("bag", *hk) < 0.07:
            for i in range(1 + int(h01("bn", *hk) * 3)):
                x, y, z = p(base - side * (0.68 * slot + 0.35 * i), GROUND, 0.35 + 0.15 * (i % 2))
                self.put(key, "st_bag" if i % 2 else "st_bag2", x, y, z, self.turned(n, h01("bg", *hk, i) * 6.0),
                         sx=0.85 + 0.3 * h01("bs", *hk, i), sy=0.8 + 0.4 * h01("bh", *hk, i))
        if doors and h01("pot", *hk) < 0.14:
            x, y, z = p(door_u - side * 0.85, GROUND, 0.3)
            self.put(key, "st_pot", x, y, z, self.turned(n, h01("pa", *hk) * 6.0))
        elif doors and h01("bike", *hk) < 0.05 and uw > 3.0:
            x, y, z = p(door_u - side * 1.4, GROUND, 0.22)
            self.put(key, "st_bike", x, y, z, n, colour=BIKE_COLS[int(h01("bk", *hk) * 6)])

    def garden_wall(self, key, x, z, ang, length, hedge, k):
        """A front garden boundary along the pavement: a clipped hedge, or a dwarf
        brick wall with a coping, piers at the gate and sometimes railings."""
        u = (math.sin(ang), math.cos(ang))
        n = (u[1], -u[0])
        at = lambda d: (x + u[0] * d, z + u[1] * d)
        if hedge:
            units = max(1, int(round(length / 1.15)))
            step = length / units
            hh = 0.85 + 0.45 * h01("hh", k)
            for i in range(units):
                hx, hz = at(-length / 2 + step * (i + 0.5))
                flip = n if h01("hf", k, i) < 0.5 else (-n[0], -n[1])
                self.put(key, "st_hedge" if (i + k) % 2 else "st_hedge2", hx, GROUND, hz, flip,
                         sx=(step + 0.12) / 1.25, sy=hh * (0.95 + 0.1 * h01("hy", k, i)), sz=0.9 + 0.2 * h01("hz", k))
            return
        self.put(key, "st_wall", x, GROUND, z, n, sx=length)
        rail = h01("rail", k) < 0.3
        self.put(key, "st_coping", x, GROUND, z, n, sx=length + 0.04)
        if rail:
            units = max(1, int(round(length)))
            for i in range(units):
                rx, rz = at(-length / 2 + length * (i + 0.5) / units)
                self.put(key, "st_railing", rx, GROUND, rz, n, sx=length / units)
        for end in (-1, 1):
            if h01("pier", k, end) < 0.75:
                px, pz = at(end * (length / 2 - 0.12))
                self.put(key, "st_pier", px, GROUND, pz, n)

    def street(self, key, part, x, z, n, colour=0, sx=1.0, sy=1.0):
        self.put(key, part, x, GROUND, z, n, sx=sx, sy=sy, colour=colour)

    def door(self, key, p, uc, n, spec, front):
        x, y, z = p(uc, GROUND)
        if spec.door == "case" and front:
            self.put(key, "door_case", x, y, z, n, colour=spec.stone)
        elif spec.door == "canopy":
            x2, y2, z2 = p(uc, GROUND + 2.1 + FRAME + 0.22)
            self.put(key, "door_canopy", x2, y2, z2, n, colour=CONCRETE)
        elif spec.door == "porch" and front:
            x2, y2, z2 = p(uc, GROUND + 2.55)
            self.put(key, "porch_gable", x2, y2, z2, n)
        elif spec.head:
            x2, y2, z2 = p(uc, GROUND + 2.1 + FRAME)
            self.put(key, spec.head, x2, y2, z2, n, sx=2 * (0.5 + FRAME + 0.06), colour=spec.stone)
        if spec.step and front:
            self.put(key, "step", x, y, z, n, colour=STONE_GREY)

    def bay(self, key, mid, n, u, bw, top, storey, spec, two):
        """A canted bay centred on `mid` (on the wall), bw wide, its roof at `top`."""
        s = bw / 2.4
        self.put(key, "bay_cap", mid[0], top, mid[1], n, sx=s, colour=spec.stone)
        f = 0
        while GROUND + f * storey + 0.85 < top - 0.5:
            self.put(key, "bay_sill", mid[0], GROUND + f * storey + 0.85 - FRAME, mid[1], n, sx=s, colour=spec.stone)
            f += 1
        for side in (-1, 1):
            cx = mid[0] + u[0] * side * (bw / 2 - 0.35 * s) + n[0] * 0.6
            cz = mid[1] + u[1] * side * (bw / 2 - 0.35 * s) + n[1] * 0.6
            # Turn the post to bisect the corner.
            ang = math.atan2(n[0], n[1]) + side * math.radians(-30)
            self.put(key, "bay_post", cx, GROUND, cz, (math.sin(ang), math.cos(ang)), sy=top - 0.3 - GROUND,
                     colour=spec.stone)

    def shopfront(self, key, a, b, n, units, seed_byte):
        """Pilasters, consoles and a cornice for a row of `units` shops (the wall
        shader paints one shop per unit, with the same fascia colours)."""
        L = math.dist(a, b)
        if L <= 2.0:
            return
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        p = lambda uu, y: (a[0] + u[0] * uu, y, a[1] + u[1] * uu)
        uw = L / units
        len_id = math.floor(L * 4 + 0.5)
        for k in range(units):
            u0, u1 = k * uw, (k + 1) * uw
            for uu in ((u0 + 0.175,) if k else (0.175,)) + ((u1 - 0.175,) if k == units - 1 else ()):
                self.put(key, "shop_pilaster", *p(uu, GROUND), n, colour=STONE_WHITE)
            if k:   # a shared pier between neighbours
                self.put(key, "shop_pilaster", *p(u0 - 0.175, GROUND), n, colour=STONE_WHITE)
            for uu in (u0 + 0.43, u1 - 0.43):
                self.put(key, "shop_console", *p(uu, GROUND + 2.75), n, colour=STONE_WHITE)
            colour = FASCIA0 + int(seed_byte * 5 + len_id + k * 7) % 6
            self.put(key, "shop_cornice", *p((u0 + u1) / 2, GROUND + 3.35), n, sx=uw - 0.2, colour=colour)
            # On the pavement: an A-board, a pile of bin bags waiting for collection.
            hk = (seed_byte, len_id, k)
            if h01("ab", *hk) < 0.3 and uw > 3.0:
                ax, _, az = p(u0 + uw * (0.3 + 0.4 * h01("abu", *hk)), 0.0)
                self.put(key, "st_aboard", ax + n[0] * 1.3, GROUND, az + n[1] * 1.3, self.turned(n, math.pi / 2),
                         colour=colour)
            if h01("sb", *hk) < 0.12:
                for i in range(2 + int(h01("sbn", *hk) * 4)):
                    bx, _, bz = p(u0 + 0.6 + 0.4 * i, 0.0)
                    off = 0.35 + 0.3 * (i % 2)
                    self.put(key, "st_bag" if i % 2 else "st_bag2", bx + n[0] * off, GROUND, bz + n[1] * off,
                             self.turned(n, h01("sbr", *hk, i) * 6.0), sx=0.85 + 0.3 * h01("sbs", *hk, i))

    def chimney(self, key, x, z, y0, along, src, side):
        r = h01("chk", src, side)
        part = "chimney3" if r < 0.45 else "chimney2"
        self.put(key, part, x, y0, z, along, colour=0)
        if h01("aer", src, side) < 0.3:
            self.put(key, "aerial", x, y0, z, along)

    def gutter(self, key, e0, e1, y, out):
        L = math.dist(e0, e1)
        if L < 0.5:
            return
        k = int(math.ceil(L / 30.0))
        for i in range(k):      # int16 scale tops out at 32 m
            t0, t1 = i / k, (i + 1) / k
            mx = e0[0] + (e1[0] - e0[0]) * (t0 + t1) / 2
            mz = e0[1] + (e1[1] - e0[1]) * (t0 + t1) / 2
            self.put(key, "gutter", mx, y, mz, out, sx=L / k + 0.02)

    # ---- output
    def write(self, tile_dir, tile_origin, tile_size):
        """One X_Z.kit per tile. Header (JSON, one line):
            {"cell": 40, "parts": [...], "groups": [[part index, cell i, cell j, count], ...]}
        padded with spaces to a multiple of 4 bytes and preceded by its length
        (uint32), then for each group, `count` instances of 8 int16s:
            x, z  centimetres from the cell's corner     y  centimetres
            yaw   in 1/10430.4 radians (so +-pi fits)
            sx, sy, sz  in thousandths                    colour  index into PALETTE
        """
        parts = sorted(self.counts)
        pidx = {p: i for i, p in enumerate(parts)}
        total = 0
        for key, items in self.items.items():
            ox = tile_origin[0] + key[0] * tile_size
            oz = tile_origin[1] + key[1] * tile_size
            groups = {}
            for it in items:
                ci = min(int((it[1] - ox) // CELL), int(tile_size // CELL) - 1)
                cj = min(int((it[3] - oz) // CELL), int(tile_size // CELL) - 1)
                groups.setdefault((pidx[it[0]], max(ci, 0), max(cj, 0)), []).append(it)
            head, blobs = [], []
            for (pi, ci, cj), its in sorted(groups.items()):
                cx, cz = ox + ci * CELL, oz + cj * CELL
                arr = np.array([[round((it[1] - cx) * 100), round(it[2] * 100), round((it[3] - cz) * 100),
                                 round(it[4] * 10430.0), round(it[5] * 1000), round(it[6] * 1000),
                                 round(it[7] * 1000), it[8]] for it in its], dtype=np.int64)
                arr = np.clip(arr, -32768, 32767).astype("<i2")
                head.append([pi, ci, cj, len(its)])
                blobs.append(arr.tobytes())
            header = json.dumps({"cell": CELL, "parts": parts, "groups": head}, separators=(",", ":")).encode()
            header += b" " * (-len(header) % 4)     # keep the int16 data 4-byte aligned
            data = struct.pack("<I", len(header)) + header + b"".join(blobs)
            path = os.path.join(tile_dir, f"{key[0]}_{key[1]}.kit")
            with open(path, "wb") as fh:
                fh.write(gzip.compress(data, 9, mtime=0))
            total += os.path.getsize(path)
        return total
