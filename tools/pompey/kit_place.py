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
]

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

    # ---- low level
    def put(self, key, part, x, y, z, n, sx=1.0, sy=1.0, sz=1.0, colour=0):
        """A part at (x, y, z), its front facing the 2D unit vector n."""
        yaw = math.atan2(n[0], n[1])
        self.items.setdefault(key, []).append((part, x, y, z, yaw, sx, sy, sz, colour))
        self.counts[part] = self.counts.get(part, 0) + 1

    # ---- a wall
    def facade(self, key, a, b, n, hgt, storey, spec, seed_byte, brick, kind, front, party, house, src,
               bays=(), door_pref=None, cols=None):
        """Lay out one wall: returns (cols, door code) for wall_colour(). `bays` are
        (u0, u1, top) of the bays standing in front of this wall; door_pref is a
        column or (period, offset)."""
        L = math.dist(a, b)
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        if cols is None:
            cols = max(1, int(math.floor(L / WINDOW_SPACING))) if L >= 0.6 else 0
        if cols <= 0:
            return 0, 0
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
            return cols, code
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
            for d in sorted(doors):
                if h01("meter", src, d) < 0.3:
                    uu = (d + 0.5) * cw + (0.95 if d % 2 == 0 else -0.95)
                    x, y, z = p(uu, GROUND + 0.25)
                    self.put(key, "meter_box", x, y, z, n)
        return cols, code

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
