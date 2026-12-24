"""Turn an area's map data into meshes for Unreal: streets, kerbs, house shells and roofs.

    python tools/ue/build_area.py [--area walmer_road]

Reads unreal/Data/<area>.json (tools/ue/export_area.py) and writes
unreal/Saved/Area/<area>.mesh.json, which the editor script Python/make_area_level.py hands
to the C++ mesh builder (UAreaMeshLibrary). It's generated, so it isn't in git: delete it
and this script makes it again, byte for byte.

A box area (export_area.py's "box_cm", streamed with World Partition) is written in pieces
instead, one per GRID streaming cell: unreal/Saved/Area/<area>/Grid_<x>_<y>.json, each with
its mesh cells and the instances standing in it, and <area>.mesh.json lists them.

Everything stays in Unreal's units and axes: centimetres, X east, Y south, Z up.

The output is one mesh per CELL x CELL square, each a list of sections by material:
    {"cells": [{"name": "Cell_3_-2", "sections": [{"mat": "brick", "pos": [...], "nrm": [...],
                                                   "uv": [...], "idx": [...]}]}],
     "view": {"pos": [x, y, z], "yaw": deg}}
Every triangle's winding is free: the builder turns each one to face its normal.
UVs are in metres of world space, so tiling materials (Megascans) are the right size.
"""
import argparse
import hashlib
import json
import math
import os
import struct
import sys
from collections import defaultdict

import shapely
from shapely.geometry import LineString, MultiLineString, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import split, unary_union

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "pompey"))
from kit_place import UNIT  # noqa: E402  a house's width (m) by style, as in the Godot map
import shopfronts  # noqa: E402

CELL = 5000.0            # cm: a mesh per 50 m square (a box area sets its own: "cell_cm")
GRID = 12800.0           # cm: World Partition's streaming cell, for box areas (a whole number of CELLs)
PAVE_W = 200.0           # pavement width either side of a road
SHOP_PAVE_W = 700.0      # and at most, up to the buildings, on a box area's shopping streets
SINK = 30.0              # walls go this far below the ground, so slopes never show a gap
EAVE_OVERHANG = 20.0
TERRACE_STYLES = {"flat_terrace", "bay_terrace", "old_town", "interwar"}   # rows cut into houses
FLAT_KINDS = {"garage", "garages", "shed", "retail", "commercial", "industrial", "warehouse", "supermarket"}


def h01(*parts):
    """A stable 0..1 hash of anything, so a rebuild picks the same variations."""
    # Not crc32: it's linear, so neighbouring ids ("w12#3", "w12#4") got the same door all along a row.
    return int.from_bytes(hashlib.blake2b(repr(parts).encode(), digest_size=4).digest(), "little") / 2.0 ** 32


class Mesh:
    """Triangles by cell, then by material."""

    def __init__(self):
        self.cells = defaultdict(lambda: defaultdict(lambda: {"pos": [], "nrm": [], "uv": [], "idx": []}))

    def tri_list(self, cell, mat, pts, nrm, uvs, idx):
        s = self.cells[cell][mat]
        base = len(s["pos"]) // 3
        for p, n, t in zip(pts, nrm, uvs):
            s["pos"] += [round(p[0], 1), round(p[1], 1), round(p[2], 1)]
            s["nrm"] += [round(n[0], 4), round(n[1], 4), round(n[2], 4)]
            s["uv"] += [round(t[0], 3), round(t[1], 3)]
        s["idx"] += [base + i for i in idx]

    def quad(self, cell, mat, a, b, c, d, n, uvs):
        self.tri_list(cell, mat, [a, b, c, d], [n] * 4, uvs, [0, 1, 2, 0, 2, 3])

    def wall_out(self, cell, mat, a, b, z0, z1, out):
        """wall(), turned to face the 2D direction out."""
        if (b[1] - a[1]) * out[0] - (b[0] - a[0]) * out[1] < 0:
            a, b = b, a
        self.wall(cell, mat, a, b, z0, z1)

    def wall(self, cell, mat, a, b, z0, z1, u0=0.0):
        """A vertical quad on the segment a-b (2D, cm), facing the outward normal to its right."""
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        n = (dy / L, -dx / L, 0.0)
        self.quad(cell, mat, (a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1), n,
                  [(u0 / 100, -z0 / 100), ((u0 + L) / 100, -z0 / 100), ((u0 + L) / 100, -z1 / 100),
                   (u0 / 100, -z1 / 100)])

    def wall_holes(self, cell, mat, a, b, z0, z1, holes, u0=0.0):
        """wall(), with rectangular holes cut in it: [(s0, s1, z0, z1)], s along a->b in cm."""
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        u = (dx / L, dy / L)
        n = (dy / L, -dx / L, 0.0)
        face = shapely.box(0.0, z0, L, z1).difference(unary_union([shapely.box(h[0], h[2], h[1], h[3]) for h in holes]))
        pts, idx = [], []
        for t in shapely.constrained_delaunay_triangles(face).geoms:
            for s, z in list(t.exterior.coords)[:3]:
                idx.append(len(pts))
                pts.append((s, z))
        self.tri_list(cell, mat, [(a[0] + u[0] * s, a[1] + u[1] * s, z) for s, z in pts], [n] * len(pts),
                      [((u0 + s) / 100, -z / 100) for s, z in pts], idx)

    def flat(self, cell, mat, poly, z, up=True, uv=None):
        """A horizontal polygon (holes allowed) at height z. uv maps (x, y) to UVs; by default
        world metres."""
        if poly.is_empty or poly.area < 1.0:
            return
        tris = shapely.constrained_delaunay_triangles(poly)
        pts, idx = [], []
        for t in tris.geoms:
            for x, y in list(t.exterior.coords)[:3]:
                idx.append(len(pts))
                pts.append((x, y, z))
        n = (0.0, 0.0, 1.0 if up else -1.0)
        uv = uv or (lambda x, y: (x / 100, y / 100))
        self.tri_list(cell, mat, pts, [n] * len(pts), [uv(p[0], p[1]) for p in pts], idx)


def cell_of(x, y):
    return (math.floor(x / CELL), math.floor(y / CELL))


def polys(geom):
    if geom.is_empty:
        return []
    return list(geom.geoms) if hasattr(geom, "geoms") else [geom]


def ccw_edges(poly):
    """Each edge of every ring of a polygon, wound so the polygon is on the edge's left."""
    p = orient(poly, 1.0)
    for ring in [p.exterior, *p.interiors]:
        c = list(ring.coords)
        for a, b in zip(c, c[1:]):
            if math.dist(a, b) > 0.5:
                yield a, b


# Megascans kerb stones (Fab "Street Curbs"): 104 cm long, 17 cm deep, 10 cm tall, origin at the
# bottom centre. Laid along every road edge, a 1 cm lip above the pavement so they cover the flat kerb.
KERBS = ["/Game/Fab/Megascans/3D/Street_Curbs_sepxW/Raw/sepxW_tier_0/StaticMeshes/sepxW_LOD0_TIER0_000",
         "/Game/Fab/Megascans/3D/Street_Curbs_sepxW/Raw/sepxW_tier_0/StaticMeshes/sepxW_LOD0_TIER0_001"]
KERB_L, KERB_HALF, KERB_TOP = 104.0, 8.7, 10.2


# Roads and pavements carry UVs in their road's frame, in metres: U along the road, V across it
# (the road: from its centre line; the pavement: out from the kerb, plus 100 x the road's flag
# pattern, which M_Ground reads back), so slab joints run square to the kerb and road patches
# line up with the road. Each segment claims the ground in its own strip; at bends and corners
# what's left takes the nearest segment's frame, like the cut slabs there.
SLAB_PATTERNS = 3        # M_Ground's: 600 x 600 stack bond, 450 x 450, 600 x 450 half-bond


def along_roads(area, geom, pavement, tiled=False):
    """geom cut into pieces, each with the uv function of its road segment: [(polygon, uv)].
    tiled (for big areas): a CELL square at a time, each claimed only by the segments near it;
    the same ground, but cut differently, so the small areas keep their bytes."""
    segs = []
    for i, rd in enumerate(sorted(area["roads"], key=lambda rd: -rd["width_cm"])):
        if pavement and rd["type"] == "service":
            continue
        half = rd["width_cm"] / 2.0
        k = int(h01("slabs", rd["name"] or i) * SLAB_PATTERNS)
        s0 = 0.0
        for a, b in zip(rd["points"], rd["points"][1:]):
            L = math.dist(a, b)
            if L < 1.0:
                continue
            segs.append((a, b, L, s0, half, k))
            s0 += L

    def frame(a, b, L, s0, half, k):
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        if pavement:
            return lambda x, y: ((s0 + (x - a[0]) * u[0] + (y - a[1]) * u[1]) / 100,
                                 (abs((x - a[0]) * u[1] - (y - a[1]) * u[0]) - half) / 100 + 100 * k)
        return lambda x, y: ((s0 + (x - a[0]) * u[0] + (y - a[1]) * u[1]) / 100,
                             ((x - a[0]) * u[1] - (y - a[1]) * u[0]) / 100)

    rects = [LineString([sg[0], sg[1]]).buffer(sg[4] + (PAVE_W + 100.0 if pavement else 50.0), cap_style="flat")
             for sg in segs]
    lines = [LineString([sg[0], sg[1]]) for sg in segs]

    def claim(g, near):
        out, taken = [], Polygon()
        for j in near:
            piece = g.intersection(rects[j]).difference(taken)
            taken = taken.union(rects[j])
            out += [(p, frame(*segs[j])) for p in polys(piece) if isinstance(p, Polygon)]
        for p in polys(g.difference(taken)):
            if isinstance(p, Polygon) and near:
                c = p.centroid
                out.append((p, frame(*segs[min(near, key=lambda j: lines[j].distance(c))])))
        return out

    if not tiled:
        return claim(geom, range(len(segs)))
    tree = shapely.STRtree(rects)
    out = []
    x0, y0, x1, y1 = geom.bounds
    for cx in range(math.floor(x0 / CELL), math.floor(x1 / CELL) + 1):
        for cy in range(math.floor(y0 / CELL), math.floor(y1 / CELL) + 1):
            tile = geom.intersection(shapely.box(cx * CELL, cy * CELL, (cx + 1) * CELL, (cy + 1) * CELL))
            if not tile.is_empty:
                near = sorted(int(j) for j in tree.query(tile))
                out += claim(tile, near or sorted(int(j) for j in tree.query_nearest(tile)))
    return out


def build_ground(m, area, buildings_geom, instances):
    """Roads at z = 0; everything else at pavement height, with kerbs between."""
    pave_h = area["pave_h_cm"]
    r = area["radius_m"] * 100.0
    if "box_cm" in area:
        x0, x1, y0, y1 = area["box_cm"]
        bound = shapely.box(x0 - 3000.0, y0 - 3000.0, x1 + 3000.0, y1 + 3000.0)
        edge = lambda p, b=area["box_cm"]: not (b[0] - 2900.0 < p.x < b[1] + 2900.0 and   # noqa: E731
                                                b[2] - 2900.0 < p.y < b[3] + 2900.0)
    else:
        bound = Point(0, 0).buffer(r + 3000.0, 32)
        edge = lambda p: p.distance(Point(0, 0)) > r + 2900.0      # noqa: E731

    road_parts, pave_parts = [], []
    for rd in area["roads"]:
        line = LineString(rd["points"])
        if line.length < 1.0:
            continue
        road_parts.append(line.buffer(rd["width_cm"] / 2.0, 8))
        if rd["type"] != "service":
            # A shopping street is paved right up to the shops.
            wide = SHOP_PAVE_W if ALL_WALLS and rd["name"] in SHOP_STREETS else PAVE_W
            pave_parts.append(line.buffer(rd["width_cm"] / 2.0 + wide, 8))
    road = unary_union(road_parts).intersection(bound)
    pave = unary_union(pave_parts).difference(road).difference(buildings_geom).intersection(bound)
    rest = bound.difference(road).difference(pave).difference(buildings_geom)

    for geom, mat, z in ((road, "road", 0.0), (pave, "pavement", pave_h), (rest, "yard", pave_h)):
        for p, uv in (along_roads(area, geom, mat == "pavement", "box_cm" in area) if mat != "yard"
                      else [(g, None) for g in polys(geom)]):
            # Cut into cells, so each mesh stays local.
            x0, y0, x1, y1 = p.bounds
            for cx in range(math.floor(x0 / CELL), math.floor(x1 / CELL) + 1):
                for cy in range(math.floor(y0 / CELL), math.floor(y1 / CELL) + 1):
                    box = shapely.box(cx * CELL, cy * CELL, (cx + 1) * CELL, (cy + 1) * CELL)
                    for q in polys(p.intersection(box)):
                        if isinstance(q, Polygon):
                            m.flat((cx, cy), mat, q, z, uv=uv)

    # Kerbs: the edge of the road surface, facing into the road (the road is on each edge's left,
    # and Mesh.wall faces right, so walk each edge backwards).
    for p in polys(road):
        for a, b in ccw_edges(p):
            if edge(Point(a)):
                continue      # the cut edge of the area, not a kerb
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            m.wall(cell_of(*mid), "kerb", b, a, -5.0, pave_h)      # fills the gaps on curves
            L = math.dist(a, b)
            if L < 30.0:
                continue
            u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
            side = (u[1], -u[0])                                   # the pavement's side
            k = max(1, round(L / KERB_L))
            yaw = math.degrees(math.atan2(u[1], u[0]))
            for i in range(k):
                s, o = (i + 0.5) * L / k, KERB_HALF - 3.0         # face 3 cm proud of the flat kerb wall
                xy = (a[0] + u[0] * s + side[0] * o, a[1] + u[1] * s + side[1] * o)
                put_at(instances, KERBS[int(h01("kerb", round(xy[0]), round(xy[1])) * 2)], xy, pave_h + (2.2 if ALL_WALLS else 1.0) - KERB_TOP,
                       yaw, L / k / KERB_L)
    road_markings(m, area, road, edge)


# Road markings and ironwork (UK sizes): double yellows 10 m round each junction, following the
# kerb; give-way lines across the mouth of each side road; a gully by the kerb every 25 m and a
# manhole cover down the middle every 40 m. Painted on 4 mm above the road.
LINE_Z = 0.4


def paint(m, mat, pts):
    poly = Polygon(pts)
    if poly.area > 1.0:
        c = poly.centroid
        m.flat(cell_of(c.x, c.y), mat, poly, LINE_Z)


# Puddles: ovals of water lying in the gutter, kept to the road. Their material (M_Puddle in
# make_area_level.py) shows them only as the street gets wet, growing from ragged middles.
PUDDLE_Z = 0.8


def puddle(m, road, c, u, n, k):
    """A puddle beside the kerb at c (u along the kerb, n into the road), sized by k in 0..1."""
    a, b = 80.0 + 220.0 * k, 35.0 + 50.0 * k                    # half length, half width
    o = b + 5.0
    pts = [(c[0] + u[0] * a * math.cos(t) + n[0] * (o + b * math.sin(t)),
            c[1] + u[1] * a * math.cos(t) + n[1] * (o + b * math.sin(t)))
           for t in (i * math.pi / 8 for i in range(16))]
    for p in polys(Polygon(pts).intersection(road)):
        if p.geom_type == "Polygon" and p.area > 1.0:
            m.flat(cell_of(p.centroid.x, p.centroid.y), "puddle", p, PUDDLE_Z)


def junctions(area):
    """The roads as lines, the junctions (road ends that meet others), and the mouths: a side
    road's end where it joins another road part-way along, as (line, road, end, the other road)."""
    lines = [(LineString(rd["points"]), rd) for rd in area["roads"] if len(rd["points"]) >= 2]
    found, mouths = [], []
    for i, (ls, rd) in enumerate(lines):
        for end in (0, -1):
            e = Point(rd["points"][end])
            touch = [j for j, (ls2, _) in enumerate(lines) if j != i and ls2.distance(e) < 50.0]
            inner = [j for j in touch if min(Point(lines[j][1]["points"][k]).distance(e) for k in (0, -1)) > 50.0]
            if inner or len(touch) >= 2:
                found.append(e)
            if inner and rd["type"] != "service":
                mouths.append((ls, rd, end, lines[inner[0]][1]))
    return lines, found, mouths


def road_markings(m, area, road, edge):
    lines, junctions_, mouths = junctions(area)
    if not junctions_:
        return
    zone = unary_union([j.buffer(1000.0, 8) for j in junctions_])

    for p in polys(road):
        run, count = 0.0, 0
        for a, b in ccw_edges(p):
            if edge(Point(a)):
                continue
            L = math.dist(a, b)
            if L < 1.0:
                continue
            u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
            n = (-u[1], u[0])                                    # into the road (it's on the left)
            at = lambda q, o: (q[0] + n[0] * o, q[1] + n[1] * o)
            seg = LineString([a, b]).intersection(zone)
            for piece in getattr(seg, "geoms", [seg]):
                if piece.is_empty or piece.length < 20.0:
                    continue
                q0, q1 = piece.coords[0], piece.coords[-1]
                for o0 in (10.0, 25.0):                           # two 75 mm lines, 75 mm apart
                    paint(m, "line_yellow", [at(q0, o0), at(q1, o0), at(q1, o0 + 7.5), at(q0, o0 + 7.5)])
            # Every 12.5 m along the kerb: a gully (every other one), and maybe a puddle in the
            # gutter (more often at a gully, where the water runs to).
            while run + L >= 1250.0:
                s = 1250.0 - run
                c = (a[0] + u[0] * s, a[1] + u[1] * s)
                k = h01("gully", round(c[0]), round(c[1]))
                gully, count = count % 2 == 0, count + 1
                if gully:
                    g0, g1 = (c[0] - u[0] * 25, c[1] - u[1] * 25), (c[0] + u[0] * 25, c[1] + u[1] * 25)
                    paint(m, "gully", [at(g0, 5.0), at(g1, 5.0), at(g1, 40.0), at(g0, 40.0)])
                if k < (0.6 if gully else 0.3):
                    puddle(m, road, c, u, n, k)
                a, L, run = c, L - s, 0.0
            run += L

    # Give way: two broken lines across the side road's left half, where it meets the main road.
    for ls, rd, end, major in mouths:
        d = major["width_cm"] / 2.0 + 30.0
        if ls.length < d + 100.0:
            continue
        c = ls.interpolate(d if end == 0 else ls.length - d)
        e = ls.interpolate(0.0 if end == 0 else ls.length)
        v = ((e.x - c.x) / d, (e.y - c.y) / d)                    # towards the junction
        w = (v[1], -v[0])                                         # the driver's left (Unreal's Y is south)
        half = rd["width_cm"] / 2.0 - 20.0
        P = lambda s, t: (c.x + w[0] * s + v[0] * t, c.y + w[1] * s + v[1] * t)
        s = 0.0
        while s < half:
            s1 = min(s + 60.0, half)
            for t0 in (0.0, -40.0):                              # 200 mm lines, 200 mm apart
                paint(m, "line_white", [P(s, t0), P(s1, t0), P(s1, t0 + 20.0), P(s, t0 + 20.0)])
            s += 90.0

    # A broken centre line down the shopping streets: 2 m marks, 4 m gaps, stopping at the junctions.
    for ls, rd in lines if ALL_WALLS else ():
        s = 300.0
        while rd.get("name") in SHOP_STREETS and s < ls.length - 500.0:
            c, e = ls.interpolate(s), ls.interpolate(s + 200.0)
            s += 600.0
            if zone.distance(c) > 0.0 or c.distance(e) < 100.0:
                v = ((e.x - c.x) / c.distance(e), (e.y - c.y) / c.distance(e))
                P = lambda t, w: (c.x + v[0] * t - v[1] * w, c.y + v[1] * t + v[0] * w)
                paint(m, "line_white", [P(0.0, -5.0), P(200.0, -5.0), P(200.0, 5.0), P(0.0, 5.0)])

    # Manhole covers down the middle.
    for ls, rd in lines:
        if rd["type"] == "service":
            continue
        s = 1500.0
        while s < ls.length - 500.0:
            c, c2 = ls.interpolate(s), ls.interpolate(s + 1.0)
            v = (c2.x - c.x, c2.y - c.y)
            k = math.hypot(*v) or 1.0
            v, w = (v[0] / k, v[1] / k), (-v[1] / k, v[0] / k)
            off = (h01("mh", round(c.x), round(c.y)) - 0.5) * 120.0
            P = lambda s_, t: (c.x + v[0] * t + w[0] * (s_ + off), c.y + v[1] * t + w[1] * (s_ + off))
            paint(m, "manhole", [P(-33, -33), P(33, -33), P(33, 33), P(-33, 33)])
            s += 4000.0


# Facades: holes in the street walls, filled by the house kit's pockets (tools/kit/make_kit.py),
# with sills, lintels and steps. Sizes as in tools/pompey/kit_place.py.
STOREY = {"flat_terrace": 280.0, "bay_terrace": 300.0, "interwar": 270.0, "old_town": 290.0}
WIN_W, WIN_H = 124.0, 154.0       # the hole a window pocket fills (POCKET_W, POCKET_H)
DOOR_W, DOOR_H = 114.0, 217.0
SILL_Z = 85.0                     # window bottom above its floor
STEP = 14.0                       # front doorstep
WINDOWS = [("pk_sash_L0", 0.35), ("pk_sash2_L0", 0.25), ("pk_upvc_L0", 0.4)]
DOORS = [("pk_door_vic_L0", 0.4), ("pk_door_upvc_L0", 0.35), ("pk_door_comp_L0", 0.25)]
# Painted doors' colours (the Godot map's DOOR_PAL); make_area_level.py has a paint_<colour> for each.
DOOR_PAINT = [("maroon", 0.2), ("navy", 0.2), ("green", 0.15), ("black", 0.2), ("white", 0.1), ("wood", 0.15)]
NO_FACADE = {"industrial", "outbuilding"}
# Box areas (the big ones) give every exposed wall openings, not just the street-facing ones, and
# put shopfronts on the ground floor along the shopping streets. A small area (Walmer Road) is
# built as it was: set by build().
ALL_WALLS = False
SHOP_STREETS = {"Fratton Road", "Kingston Road", "Albert Road", "Marmion Road", "Palmerston Road", "Elm Grove",
                "Castle Road", "Fawcett Road"}
SHOP_STYLES = TERRACE_STYLES | {"shopfront"}
SHOP_LINE = None           # the shopping streets' centre lines, set by build()
POIS = []                  # (kind, x, y) of the named places, set by build(): what each shop is
BOARDS = []                # (cell, a, b, z0, z1, out, name, livery): the shops' boards, drawn with the sign atlas
HANGS = []                 # (cell, 4 corners, normal, name, livery): the square signs (hanging, and the A-boards'), likewise
SHOPS = []                 # (name, x, y) of every shop so far: the next one won't take a near neighbour's name
# What's over the windows above the shops, by the building's wall: each block was built by someone else.
HEADS = {"brick": [("arch_L0", 0.45), ("lintel_L0", 0.3), ("hood_L0", 0.1), ("", 0.15)],
         "render": [("hood_L0", 0.5), ("lintel_L0", 0.2), ("", 0.3)]}
CLOSED = []                # (style, exposed wall length) of each building left with no openings
# Rendered houses are each painted their own colour: render_<n> is make_area_level.py's
# RENDER_PAINTS[n] (white, cream, magnolia, pale grey, pale blue, sage, primrose).
RENDER_PAINTS = [(0, 0.22), (1, 0.18), (2, 0.14), (3, 0.18), (4, 0.1), (5, 0.1), (6, 0.08)]
# What's round a front door, by style: the kit's Victorian case, the interwar tiled porch or a
# concrete canopy; "" is just the same head as the windows.
_CASE = [("door_case_L0", 0.5), ("", 0.5)]
SURROUNDS = {"flat_terrace": [("door_case_L0", 0.15), ("", 0.85)], "bay_terrace": _CASE, "old_town": _CASE,
             "large_villa": _CASE, "owen_villa": _CASE, "seafront": _CASE,
             "interwar": [("porch_gable_L0", 0.5), ("door_canopy_L0", 0.3), ("", 0.2)],
             "modern": [("door_canopy_L0", 0.7), ("", 0.3)], "council": [("door_canopy_L0", 0.7), ("", 0.3)]}
# Canted bays (tools/kit's BAY: 2.4 m wide at the wall, 0.6 m deep), with the Godot map's odds.
BAY_W, BAY_D = 240.0, 60.0
BAY_P = {"flat_terrace": 0.4, "bay_terrace": 0.95, "interwar": 0.9, "old_town": 0.1}
TWO_STOREY_BAY = {"bay_terrace": 0.9, "interwar": 0.85}


# Lock-up garages (export_area.py's GARAGES): an up-and-over door per bay on the street side,
# in one of make_area_level.py's GARAGE_PAINTS (white, green, brown, blue, grey).
GARAGE_BAY, GARAGE_DOOR_W, GARAGE_DOOR_H = 260.0, 210.0, 195.0
GARAGE_PAINTS = [(0, 0.4), (1, 0.15), (2, 0.15), (3, 0.1), (4, 0.2)]


def garage_doors(m, cell, b, p, q, pave_h, instances):
    L = math.dist(p, q)
    u = ((q[0] - p[0]) / L, (q[1] - p[1]) / L)
    out = (u[1], -u[0])
    yaw = round(math.degrees(math.atan2(u[1], u[0])), 2)
    n = max(1, round(L / GARAGE_BAY))
    for i in range(n):
        sc = (i + 0.5) * L / n
        at = lambda s, o: (p[0] + u[0] * s + out[0] * o, p[1] + u[1] * s + out[1] * o)
        mat = f"garage_door_{pick(GARAGE_PAINTS, 'gd', b['id'], i)}"
        z0, z1 = pave_h, pave_h + GARAGE_DOOR_H
        m.wall(cell, mat, at(sc - GARAGE_DOOR_W / 2, 3.0), at(sc + GARAGE_DOOR_W / 2, 3.0), z0, z1)
        put_at(instances, "lintel_L0", at(sc, 0.0), z1, yaw, (GARAGE_DOOR_W + 24.0) / 100.0)


def industrial(m, cell, b, p, q, h, pave_h, wall_mat, instances):
    """A warehouse or workshop wall: a row of high windows and a roller door every 25 m or so
    (painted onto the wall like the garages'). Returns the window holes."""
    L = math.dist(p, q)
    u = ((q[0] - p[0]) / L, (q[1] - p[1]) / L)
    out = (u[1], -u[0])
    yaw = round(math.degrees(math.atan2(u[1], u[0])), 2)
    at = lambda s, o=0.0: (p[0] + u[0] * s + out[0] * o, p[1] + u[1] * s + out[1] * o)
    doors = []
    if h > 450.0:
        nd = int(L // 2500.0)
        doors = [(k + 0.5) * L / nd for k in range(nd)] if nd else ([L / 2] if L > 700.0 else [])
    holes = []
    z0 = pave_h + 300.0
    if z0 + WIN_H <= h - 30.0:
        for k in range(int(L // 450.0)):
            sc = (k + 0.5) * L / int(L // 450.0)
            if any(abs(sc - d) < 330.0 for d in doors):
                continue
            holes.append((sc - WIN_W / 2, sc + WIN_W / 2, z0, z0 + WIN_H))
            put_at(instances, "pk_upvc_L0__" + wall_mat, at(sc), z0, yaw)
            put_at(instances, "sill_L0", at(sc), z0, yaw, (WIN_W + 16.0) / 100.0)
            put_at(instances, "lintel_L0", at(sc), z0 + WIN_H, yaw, (WIN_W + 24.0) / 100.0)
    for k, sc in enumerate(doors):
        mat = f"garage_door_{pick(GARAGE_PAINTS, 'ind', b['id'], k)}"
        z1 = pave_h + 360.0
        m.wall(cell, mat, at(sc - 200.0, 3.0), at(sc + 200.0, 3.0), pave_h, z1)
        put_at(instances, "lintel_L0", at(sc), z1, yaw, 4.24)
    return holes


def pick(options, *seed):
    r = h01(*seed)
    for name, p in options:
        if r < p:
            return name
        r -= p
    return options[-1][0]


def facade(m, cell, b, p, q, h, pave_h, wall_mat, instances, paint=None, side=False, shop=False):
    """The openings in one street wall p->q (outside on its right). Returns the holes as
    (s0, s1, z0, z1), s along p->q, and adds the kit parts that fill them to instances (the
    pockets as <part>__<wall_mat>, so their reveals match the wall).
    Terraces get a door and a window per house downstairs, doors all on the same side
    along the row, and often a canted bay in place of the window (built into m here);
    anything else a plain grid of windows. paint(house) is the material for a bay's walls.
    side: a wall that doesn't face a street (an end or a back): a plain grid of windows, even on a
    terrace. shop: the ground floor is shopfronts (big windows, a fascia board), flats above."""
    L = math.dist(p, q)
    u = ((q[0] - p[0]) / L, (q[1] - p[1]) / L)
    out = (u[1], -u[0])
    yaw = round(math.degrees(math.atan2(u[1], u[0])), 2)
    style = b.get("style")
    storey = STOREY.get(style, 280.0)
    floors = int(b.get("levels") or max(1, round((h - 56.0) / storey)))
    floor0 = pave_h + STEP
    at = lambda s, o=0.0: (p[0] + u[0] * s + out[0] * o, p[1] + u[1] * s + out[1] * o)

    def put(part, s, z, sx=1.0, sz=1.0):
        put_at(instances, part, at(s), z, yaw, sx, sz)

    terrace = style in TERRACE_STYLES and not side
    bays, bay_top = set(), 0.0
    if terrace:
        nh = max(1, round(L / (UNIT[style] * 100.0)))
        if L / nh < 330.0:
            return []                 # too narrow for a door and a window
        cols = 2 * nh
        side = 0 if h01("dside", b["id"]) < 0.5 else 1
        doors = {2 * k + side for k in range(nh)}
        if not shop and h01("bay", b["id"]) < BAY_P.get(style, 0.0) and min(BAY_W, L / cols * 0.85) >= 160.0:
            bays = {2 * k + 1 - side for k in range(nh)}
            two = h01("bay2", b["id"]) < TWO_STOREY_BAY.get(style, 0.0)
            bay_top = pave_h + (2 * storey - 5.0 if two else storey + 15.0)
            if bay_top + 64.0 > h + 20.0:        # the cap's roof would poke through the eaves
                bay_top = pave_h + storey + 15.0
    else:
        cols = int(L // (330.0 if shop else 260.0))
        if shop:
            doors = {c for c in range(cols) if c % 3 == 1 or cols == 1}
        elif side:
            doors = set()
        else:                        # a house or a block: a front door, then one every fifth window
            cols = max(cols, 2 if L >= 360.0 else 0)
            doors = {c for c in range(cols) if c % 5 == min(cols // 2, 2)}
    holes = []
    if shop:                         # the ground floor: a shopfront per house, or every 5 m or so
        ns = nh if terrace else max(1, round(L / 520.0))
        for j in range(ns if L / ns >= 300.0 else 0):
            s0, s1 = j * L / ns, (j + 1) * L / ns
            mid = at((s0 + s1) / 2, -400.0)
            trade, name, livery = shopfronts.choose(h01, (b["id"], j), POIS, mid, SHOPS)
            SHOPS.append((name, *mid))
            awning = None
            if h01("awning", name, j) < shopfronts.AWNINGS.get(trade, 0.0):
                awning = pick([("green", 0.3), ("maroon", 0.3), ("navy", 0.25), ("black", 0.15)], "awn", name) + \
                    ("*" if h01("stripe", name) < 0.5 else "")
            inside = 4 * shopfronts.INSIDE.get(trade, 0) + int(h01("inside", b["id"], j) * 4)
            hole, (f0, f1, z0, z1, o) = shopfronts.front(m, box, cell, at, u, out, s0, s1, pave_h, livery[0],
                                                         h01("sdoor", b["id"], j) < 0.5, inside, awning,
                                                         lambda k, *s: h01("front", k, b["id"], j, *s))
            holes.append(hole)
            for quad in shopfronts.outside(m, box, cell, at, u, out, s0, s1, pave_h, trade,
                                           lambda k, *s: h01("outside", k, b["id"], j, *s)):
                HANGS.append((cell, *quad, name, livery))
            BOARDS.append((cell, at(f0, o), at(f1, o), z0, z1, out, name, livery))
    fronted = bool(holes)
    oriels = set()                   # houses with a bay hung over the shop, in place of the first floor's two windows
    if fronted:
        band = lambda z0, z1, o: box(m, cell, "stone" if wall_mat == "brick" else "fascia", Polygon(      # noqa: E731
            [at(0.0, -1.0), at(L, -1.0), at(L, o), at(0.0, o)]), z0, z1)
        band(h - 34.0, h - 22.0, 6.0)
        for f in range(2, floors):
            band(floor0 + f * storey - 4.0, floor0 + f * storey + 10.0, 6.0)
        otop = floor0 + storey + SILL_Z + WIN_H + 12.0
        if terrace and floors > 1 and L / nh >= 380.0 and otop + 64.0 <= h + 20.0 and h01("oriel", b["id"]) < 0.45:
            oriels = set(range(nh))
        for j in oriels:
            bay(m, cell, at, (j + 0.5) * L / nh, BAY_W, yaw, floor0, storey, otop, pave_h, paint(j) if paint else wall_mat,
                pick(WINDOWS, "win", b["id"], j) + "__" + wall_mat, instances, base=pave_h + shopfronts.TOP + 12.0)
    for col in range(cols):
        sc = (col + 0.5) * L / cols
        house = col // 2 if terrace else col
        win = pick(WINDOWS, "win", b["id"], house) + "__" + wall_mat
        if col in bays:
            bay(m, cell, at, sc, min(BAY_W, L / cols * 0.85), yaw, floor0, storey, bay_top, pave_h,
                paint(house) if paint else wall_mat, win,
                instances)
        head = pick(HEADS["brick" if wall_mat == "brick" else "render"], "head", b["id"]) \
            if fronted or style in TERRACE_STYLES else "lintel_L0"
        for f in range(floors):
            zf = floor0 + f * storey
            if (f == 0 and fronted) or (f == 1 and col // 2 in oriels):
                continue
            if f == 0 and col in doors:
                holes.append((sc - DOOR_W / 2, sc + DOOR_W / 2, zf, zf + DOOR_H))
                door = pick(DOORS[1:] if style in ("modern", "council") else DOORS, "door", b["id"], house)
                if door != "pk_door_upvc_L0":
                    wall_mat_c = wall_mat + "__" + pick(DOOR_PAINT, "paint", b["id"], house)
                else:
                    wall_mat_c = wall_mat
                put(door + "__" + wall_mat_c, sc, zf)
                around = pick(SURROUNDS.get(style, [("", 1.0)]), "surround", b["id"], house)
                if around == "door_case_L0":
                    put(around, sc, zf)
                elif around:                        # the porch's eaves, or the canopy, above the fanlight
                    put(around, sc, zf + (240.0 if around == "porch_gable_L0" else DOOR_H + 12.0))
                elif head:
                    put(head, sc, zf + DOOR_H, (DOOR_W + (4.0 if head == "arch_L0" else 24.0)) / 100.0)
                put("step_L0", sc, zf - STEP)
                continue
            if f == 0 and shop and not (col in bays):
                sw, sh = min(L / cols * 0.92, 340.0), 230.0
                z0 = zf + 30.0
                holes.append((sc - sw / 2, sc + sw / 2, z0, z0 + sh))
                put(win, sc, z0, sw / WIN_W, sh / WIN_H)
                put("sill_L0", sc, z0, (sw + 16.0) / 100.0)
                fz = z0 + sh + 8.0                  # the fascia board over the shop, painted by shop
                fm = f"garage_door_{pick(GARAGE_PAINTS, 'shop', b['id'], col // 3)}"
                m.wall(cell, fm, at(sc - sw / 2 - 12.0, 3.0), at(sc + sw / 2 + 12.0, 3.0), fz, fz + 60.0)
                continue
            z0 = zf + SILL_Z
            if z0 + WIN_H > h - 30.0 or (col in bays and z0 < bay_top):
                continue
            holes.append((sc - WIN_W / 2, sc + WIN_W / 2, z0, z0 + WIN_H))
            put(win, sc, z0)
            put("sill_L0", sc, z0, (WIN_W + 16.0) / 100.0)
            if head:
                put(head, sc, z0 + WIN_H, (WIN_W + (4.0 if head == "arch_L0" else 24.0)) / 100.0)
    if doors and terrace:
        wall_clutter(instances, b, at, L, nh, out, yaw, pave_h, h, floor0 + (floors - 1) * storey, floors)
        for j in range(nh):              # where a phone line would come in: under the eaves, door end
            DROPS.append((*at((j + (0.85 if side else 0.15)) * L / nh, 2.0), h - 55.0, b["id"], j))
        for j in range(0 if shop else nh):              # wheelie bins by the wall, away from the door (or by the bay)
            r = h01("bins", b["id"], j)
            if r >= 0.7:
                continue
            o = 45.0 + (BAY_D if bays else 0.0)
            far = (j + 1) * L / nh - 45.0 if side == 0 else j * L / nh + 45.0
            for i in range(2 if r < 0.4 else 1):
                put_at(instances, "st_bin_green_L0" if i else "st_bin_L0", at(far + (75.0 * i if side else -75.0 * i), o),
                       pave_h, yaw + (h01("ba", b["id"], j, i) - 0.5) * 16.0)
    return holes


# Clutter on the terraces' fronts: downpipes on the party walls, alarm boxes between the
# upstairs windows, dishes on walls that face the satellite (south-south-east: Astra at 28E).
DISH_DIR = (math.sin(math.radians(145)), -math.cos(math.radians(145)))   # Unreal X east, Y south
ALARM_PAINT = [("white", 0.45), ("navy", 0.2), ("maroon", 0.2), ("black", 0.15)]


def wall_clutter(instances, b, at, L, nh, out, yaw, pave_h, h, zf_top, floors):
    hw = L / nh
    pipe_top = h - 45.0                  # the hopper's 23 cm reach the gutter (see pitched_roof)
    for k in range(1, nh):
        if h01("dp", b["id"], k) < 0.5:
            put_at(instances, "downpipe_L0", at(k * hw, 10.0), pave_h, yaw, 1.0, (pipe_top - pave_h) / 100.0)
            put_at(instances, "hopper_L0", at(k * hw, 10.0), pipe_top, yaw)
    if floors < 2:
        return
    sunny = out[0] * DISH_DIR[0] + out[1] * DISH_DIR[1] > 0.3
    for j in range(nh):
        if h01("alarm", b["id"], j) < 0.3:
            put_at(instances, "alarm_box_L0____" + pick(ALARM_PAINT, "ap", b["id"], j), at((j + 0.5) * hw),
                   zf_top + SILL_Z + WIN_H - 38.0, yaw)
        if sunny and h01("dish", b["id"], j) < 0.35:
            end = 1 if h01("de", b["id"], j) < 0.5 else 0
            put_at(instances, "satellite_L0", at((j + end) * hw + (35.0 if end == 0 else -35.0)),
                   zf_top + 120.0, yaw)


def put_at(instances, part, xy, z, yaw, sx=1.0, sz=1.0):
    t = [round(xy[0], 1), round(xy[1], 1), round(z, 1), round(yaw, 2), round(sx, 3)]
    instances.append({"part": part, "t": t + [round(sz, 3)] if sz != 1.0 else t})


def bay(m, cell, at, sc, bw, yaw, floor0, storey, top, pave_h, wall_mat, win, instances, base=None):
    """A canted bay bw wide centred sc along the wall (at(s, out) is a point on it), its
    roof at top: three walls with a window in each per floor, the kit's sill bands, corner
    posts and the cap (cornice and lead roof), in tools/kit's BAY shape. base: hung on the wall
    from there, first floor up, over a shop."""
    s = bw / 240.0
    ch = 35.0 * s
    a2, b2 = at(sc - bw / 2), at(sc + bw / 2)
    fa, fb = at(sc - bw / 2 + ch, BAY_D), at(sc + bw / 2 - ch, BAY_D)
    for q0, q1 in ((a2, fa), (fa, fb), (fb, b2)):
        ql = math.dist(q0, q1)
        qyaw = math.degrees(math.atan2(q1[1] - q0[1], q1[0] - q0[0]))
        hw = min(ql - 12.0, ql * 0.76 + 14.0)
        holes = []
        for f in range(4) if base is None else (1,):
            z0 = floor0 + f * storey + SILL_Z
            if z0 + WIN_H > top - 10.0:
                break
            holes.append((ql / 2 - hw / 2, ql / 2 + hw / 2, z0, z0 + WIN_H))
            mid = ((q0[0] + q1[0]) / 2, (q0[1] + q1[1]) / 2)
            put_at(instances, win, mid, z0, qyaw, hw / WIN_W)
        m.wall_holes(cell, wall_mat, q0, q1, -SINK if base is None else base, top, holes)
    mid = at(sc)
    put_at(instances, "bay_cap_L0", mid, top, yaw, s)
    if base is not None:
        box(m, cell, "stone", Polygon([a2, fa, fb, b2]).buffer(4.0, join_style=2), base - 9.0, base)
    f = 0 if base is None else 1
    while floor0 + f * storey + SILL_Z + WIN_H < top - 10.0:
        put_at(instances, "bay_sill_L0", mid, floor0 + f * storey + SILL_Z, yaw, s)
        f += 1
    for corner, side in ((fa, -1.0), (fb, 1.0)):
        foot = pave_h if base is None else base
        put_at(instances, "bay_post_L0", corner, foot, yaw - side * 30.0, 1.0, (top - 30.0 - foot) / 100.0)


# Parked cars, picked by the Godot game's weights, in its eight paints (make_area_level.py's
# CAR_PAINT). The van is our own (tools/ue/make_van.py); its materials, onto the area's.
CAR_WEIGHTS = [("supermini", 4), ("hatch", 5), ("saloon", 3), ("estate", 3), ("suv", 3), ("van", 2)]
CAR_MATS = {"Glass": "glass", "Rim": "alu", "Disc": "alu", "HeadLamp": "alu", "TailLamp": "taillamp",
            "Indicator": "indicator", "Tyre": "tyre", "PlateW": "paint_white", "PlateY": "plate_yellow"}
#                                                             # the rest (trim, bumpers, arches): black


# Parked cars are only bodies the player can drive (the Cars agent's Variety Pack set), so
# nicking one keeps its body: key -> (mesh, paint slot, lift (cm), share, the way the model faces
# (yaw)). Their paint is our M_carpaint_<variant>, put in the paint slot (AreaMeshLibrary's
# "<mesh>__<slot>=<material>"). The data's vans are pickups.
VP = "/Game/VehicleVarietyPack/Meshes/SM_"
# The lift puts the tyres on the road, measured on the wheels' vertices (not the meshes' padded bounds).
FAB_CARS = {"hatch": (VP + "Hatchback", "M_Hatchback_BODY", -0.4, 0.60, 0.0),
            "suv": (VP + "SUV", "M_Main", -3.0, 0.25, 0.0),
            "pickup": (VP + "Pickup", "Pickup_Body", 0.0, 0.10, 0.0),
            "sports": (VP + "SportsCar", "Mi_SportsCar_Body", 1.9, 0.05, 0.0)}


def parked_cars(area, instances):
    total = sum(w for _, w in CAR_WEIGHTS)
    for c in area["parked"]:
        x, y = c["pos"][:2]
        model = c.get("model") or pick([(n, w / total) for n, w in CAR_WEIGHTS], "car", round(x), round(y))
        if model == "van":
            key = "pickup"
        else:
            key = pick([(k, v[3]) for k, v in FAB_CARS.items()], "fabcar", round(x), round(y))
        mesh, slot, dz, _, face = FAB_CARS[key]
        put_at(instances, f"{mesh}__{slot}=M_carpaint_{c['variant'] % 8}", (x, y), dz, c["yaw"] - face)


def read_glb(path, world=False):
    """The meshes in a .glb: {node name: [(material, positions, normals, uvs, indices)]}. With
    world, positions are moved by their node's translation (the cars; the kit's are all at 0)."""
    with open(path, "rb") as f:
        d = f.read()
    jlen = struct.unpack_from("<I", d, 12)[0]
    g = json.loads(d[20:20 + jlen])
    blob = d[28 + jlen:]

    def acc(i):
        a = g["accessors"][i]
        bv = g["bufferViews"][a["bufferView"]]
        n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[a["type"]]
        fmt = {5126: "f", 5123: "H", 5125: "I"}[a["componentType"]] * n
        stride = bv.get("byteStride", struct.calcsize(fmt))
        start = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        return [struct.unpack_from("<" + fmt, blob, start + k * stride) for k in range(a["count"])]

    out = {}
    for node in g["nodes"]:
        if "mesh" not in node:
            continue
        prims = []
        for pr in g["meshes"][node["mesh"]]["primitives"]:
            at = pr["attributes"]
            pos = acc(at["POSITION"])
            if world and "translation" in node:      # ponytail: translation only, which is all the cars use
                tx, ty, tz = node["translation"]
                pos = [(x + tx, y + ty, z + tz) for x, y, z in pos]
            prims.append((g["materials"][pr["material"]]["name"], pos, acc(at["NORMAL"]),
                          acc(at["TEXCOORD_0"]) if "TEXCOORD_0" in at else None, [i[0] for i in acc(pr["indices"])]))
        out[node["name"]] = prims
    return out


def kit_meshes(parts):
    """The house kit's parts, in Unreal's units: one mesh each, named Kit_<part>. The kit is
    modelled x along the wall, y up, z into the wall (glTF); in Unreal that's X along the wall,
    Y into it, Z up, so a part's yaw is just the wall's direction. A part named <part>__<mat>
    has its reveal (the sides of the hole) in the wall's material; <part>__<mat>__<colour>, its
    paint in paint_<colour> too."""
    glb = read_glb(os.path.join(ROOT, "assets", "kit", "house_kit.glb"))
    cells = []
    for part in sorted(parts):
        secs = defaultdict(lambda: {"pos": [], "nrm": [], "uv": [], "idx": []})
        name, wall, paint = (part.split("__") + ["", ""])[:3]
        if name.startswith("car_"):          # car_<model>__<paint>: every node of the model, merged
            glb_car = read_glb(os.path.join(ROOT, "assets", "cars", "ue", name[4:] + ".glb"), True)
            prims = [("carpaint_" + wall if m == "Paint" else CAR_MATS.get(m, "iron"), *rest)
                     for v in glb_car.values() for m, *rest in v]
            wall = ""
        else:
            prims = glb[name]
        for mat, pos, nrm, uv, idx in prims:
            s = secs[wall if wall and mat == "reveal" else ("paint_" + paint if paint and mat == "paint" else mat)]
            base = len(s["pos"]) // 3
            for k, (x, y, z) in enumerate(pos):
                s["pos"] += [round(x * 100, 2), round(z * 100, 2), round(y * 100, 2)]
                nx, ny, nz = nrm[k]
                s["nrm"] += [round(nx, 4), round(nz, 4), round(ny, 4)]
                s["uv"] += [round(uv[k][0], 4), round(uv[k][1], 4)] if uv else [0.0, 0.0]
            s["idx"] += [base + i for i in idx]
        cells.append({"name": f"Kit_{part}", "sections": [{"mat": m, **s} for m, s in sorted(secs.items())]})
    return {"version": 1, "cells": cells}


def front_dir(ring, walls):
    """The direction of the longest wall that faces a road, or None."""
    best, d = 0.0, None
    for i, w in enumerate(walls):
        if w and w != "p":
            a, b = ring[i], ring[(i + 1) % len(ring)]
            L = math.dist(a, b)
            if L > best:
                best, d = L, ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
    return d


def roof_frame(poly, along_hint, min_fill=0.92):
    """For a near-rectangular footprint: the rectangle's centre, the unit vector along the ridge,
    the one across it, and the half lengths. The ridge runs along whichever side of the rectangle
    is nearest along_hint (a street-facing wall), or along the long side if there's no hint."""
    rect = poly.minimum_rotated_rectangle
    if not isinstance(rect, Polygon) or poly.area / max(rect.area, 1e-6) < min_fill:
        return None
    rc = list(rect.exterior.coords)[:4]
    e1 = (rc[1][0] - rc[0][0], rc[1][1] - rc[0][1])
    e2 = (rc[2][0] - rc[1][0], rc[2][1] - rc[1][1])
    l1, l2 = math.hypot(*e1), math.hypot(*e2)
    if min(l1, l2) < 150.0 or min(l1, l2) > 1600.0 or max(l1, l2) > 8000.0:
        return None
    u1, u2 = (e1[0] / l1, e1[1] / l1), (e2[0] / l2, e2[1] / l2)
    if along_hint is None:
        first = l1 >= l2
    else:
        d = along_hint
        first = abs(d[0] * u1[0] + d[1] * u1[1]) >= abs(d[0] * u2[0] + d[1] * u2[1])
    along, across = (u1, u2) if first else (u2, u1)
    ha, hb = (l1 / 2.0, l2 / 2.0) if first else (l2 / 2.0, l1 / 2.0)
    c = rect.centroid
    return (c.x, c.y), along, across, ha, hb


def split_row(poly, ring, walls, ccw, unit):
    """Cut a terrace row into houses: one OSM outline is often a whole row. Every street-facing
    wall is cut every `unit` (a house's width), straight back from the street. Returns
    [(house, direction of its street wall or None)], or None if no wall faces a street."""
    cuts, fronts = [], []
    for i, w in enumerate(walls):
        if not w or w == "p":
            continue
        a, c = ring[i], ring[(i + 1) % len(ring)]
        L = math.dist(a, c)
        if L < unit * 0.75:
            continue
        d = ((c[0] - a[0]) / L, (c[1] - a[1]) / L)
        inward = (-d[1], d[0]) if ccw else (d[1], -d[0])      # outward is on the right of a ccw ring
        fronts.append((LineString([a, c]), d))
        nh = max(1, round(L / unit))
        for k in range(1, nh):
            p = (a[0] + d[0] * L * k / nh, a[1] + d[1] * L * k / nh)
            cuts.append(LineString([(p[0] - inward[0] * 100, p[1] - inward[1] * 100),
                                    (p[0] + inward[0] * 3000, p[1] + inward[1] * 3000)]))
    if not fronts:
        return None
    pieces = polys(split(poly, MultiLineString(cuts))) if cuts else [poly]
    out = []
    for q in pieces:
        edge = q.boundary.buffer(2.0)
        line, d = max(fronts, key=lambda f: f[0].intersection(edge).length)
        out.append((q, d if line.intersection(edge).length > 50.0 else None))
    return out


def flat_roof(m, cell, poly, h, wall_mat, parapet):
    m.flat(cell, "roof_flat", poly, h)
    if parapet and h > 400.0:
        for a, c in ccw_edges(poly):
            m.wall(cell, wall_mat, a, c, h, h + 55.0)    # outside face (ccw_edges: outside on the right)
            m.wall(cell, wall_mat, c, a, h, h + 55.0)    # inside face
        m.flat(cell, wall_mat, poly.exterior.buffer(12.0, 1, join_style=2).intersection(poly), h + 55.0)


def pitched_roof(m, cell, frame, h, rise, wall_mat, seed, chimneys, instances):
    """A gable roof over the frame's rectangle, ridge along it, with chimney stacks at the ends
    (on the party walls). chimneys holds the stacks already built, so neighbours share one."""
    (rx, ry), ua, ub, ha, hb = frame
    hb_eave = hb + EAVE_OVERHANG

    def P(sa, sb, z):
        return (rx + ua[0] * sa + ub[0] * sb, ry + ua[1] * sa + ub[1] * sb, z)

    ze = h - EAVE_OVERHANG * rise / hb            # the eave, dropped along the pitch by the overhang
    slope = math.hypot(hb_eave, h + rise - ze)
    k = math.hypot(rise, hb)
    for side in (-1.0, 1.0):
        n = (ub[0] * side * rise / k, ub[1] * side * rise / k, hb / k)
        m.quad(cell, "slate", P(-ha, side * hb_eave, ze), P(ha, side * hb_eave, ze), P(ha, 0, h + rise),
               P(-ha, 0, h + rise), n,
               [(-ha / 100, slope / 100), (ha / 100, slope / 100), (ha / 100, 0), (-ha / 100, 0)])
        # Fascia under the eave.
        e0, e1 = P(-ha, side * hb_eave, ze), P(ha, side * hb_eave, ze)
        m.wall_out(cell, "fascia", e0[:2], e1[:2], ze - 22.0, ze, (ub[0] * side, ub[1] * side))
        # Gable end, in the wall's material.
        g = [P(side * ha, -hb, h), P(side * ha, hb, h), P(side * ha, 0, h + rise)]
        gn = (ua[0] * side, ua[1] * side, 0.0)
        m.tri_list(cell, wall_mat, g, [gn] * 3, [(0, -h / 100), (2 * hb / 100, -h / 100), (hb / 100, -(h + rise) / 100)],
                   [0, 1, 2])
        # The soffit: the gap under the overhang between the wall top and the fascia.
        m.quad(cell, "fascia", P(-ha, side * hb, h), P(ha, side * hb, h), P(ha, side * hb_eave, ze),
               P(-ha, side * hb_eave, ze), (0.0, 0.0, -1.0), [(0, 0), (1, 0), (1, 1), (0, 1)])
        # A gutter on the fascia (the kit's faces right of its yaw, so turn it to face out).
        o = (ub[0] * side, ub[1] * side)
        put_at(instances, "gutter_L0", P(0, side * hb_eave, 0)[:2], ze - 2.0,
               math.degrees(math.atan2(o[0], -o[1])), 2 * ha / 100.0)

    # Chimney stacks on the party walls at each end of the ridge, centred on the wall: the kit's,
    # with their pots (x across the ridge), and now and then an aerial strapped to one.
    for side in (-1.0, 1.0):
        if ha < 150.0:
            continue
        cx, cy, _ = P(side * ha, 0, 0)
        key = (round(cx / 50.0), round(cy / 50.0))
        if key in chimneys or h01("ch", seed, key) >= 0.75:
            continue
        chimneys.add(key)
        yaw = math.degrees(math.atan2(ub[1], ub[0]))
        put_at(instances, "chimney3_L0" if h01("chk", seed, key) < 0.45 else "chimney2_L0", (cx, cy), h + rise - 80.0, yaw)
        if h01("aer", seed, key) < 0.3:
            put_at(instances, "aerial_L0", (cx, cy), h + rise - 80.0, yaw)


def build_house(m, b, chimneys, pave_h, instances):
    ring = [tuple(p) for p in b["ring"]]
    poly = Polygon(ring)
    if not poly.is_valid or poly.area < 1e4:
        return
    h = b["h_cm"]
    cell = cell_of(poly.centroid.x, poly.centroid.y)
    wall_mat = "brick" if b.get("brick", 1.0) >= 0.5 else "render"
    paint = (lambda j: wall_mat) if wall_mat == "brick" else \
        (lambda j: f"render_{pick(RENDER_PAINTS, 'paint', b['id'], j)}")
    ccw = poly.exterior.is_ccw      # as plain numbers: a ccw ring has its outside on the right

    u, opened, bare = 0.0, False, 0.0
    for i, a in enumerate(ring):
        c = ring[(i + 1) % len(ring)]
        if math.dist(a, c) < 0.5:
            continue
        p, q = (a, c) if ccw else (c, a)      # Mesh.wall faces right of p->q
        street = b["walls"][i] not in ("", "p") and math.dist(a, c) >= 200.0
        side = ALL_WALLS and not street and b["walls"][i] == "" and math.dist(a, c) >= 300.0 and \
            b.get("kind") not in ("garage", "garages") and (not b.get("shed") or b.get("style") == "industrial")
        shop = False
        if ALL_WALLS and street and b.get("style") == "shopfront":
            shop = True
        elif ALL_WALLS and street and SHOP_LINE is not None and b.get("style") in SHOP_STYLES:
            shop = SHOP_LINE.distance(Point((a[0] + c[0]) / 2, (a[1] + c[1]) / 2)) < 1500.0
        holes = []
        if street and b.get("kind") == "garages":
            garage_doors(m, cell, b, p, q, pave_h, instances)
        elif (street or side) and b.get("style") == "industrial" and ALL_WALLS:        # warehouses are "sheds" too
            holes = industrial(m, cell, b, p, q, h, pave_h, wall_mat, instances)
        elif (street or side) and b.get("style") not in NO_FACADE and not b.get("shed") and \
                (h <= 1600.0 or ALL_WALLS):
            holes = facade(m, cell, b, p, q, h, pave_h, wall_mat, instances, paint, side=not street, shop=shop)
        opened = opened or bool(holes) or (street and b.get("kind") == "garages")
        if not holes and b["walls"][i] != "p":
            bare += math.dist(a, c)
        if holes and wall_mat == "render" and b.get("style") in TERRACE_STYLES and street:
            L = math.dist(p, q)       # a wall per house, each in its own paint (as facade splits them)
            nh = max(1, round(L / (UNIT[b["style"]] * 100.0)))
            for j in range(nh):
                s0, s1 = j * L / nh, (j + 1) * L / nh
                pj = (p[0] + (q[0] - p[0]) * s0 / L, p[1] + (q[1] - p[1]) * s0 / L)
                qj = (p[0] + (q[0] - p[0]) * s1 / L, p[1] + (q[1] - p[1]) * s1 / L)
                hj = [(h0 - s0, h1 - s0, z0, z1) for h0, h1, z0, z1 in holes if s0 <= (h0 + h1) / 2 < s1]
                m.wall_holes(cell, paint(j), pj, qj, -SINK, h, hj, u + s0)
        elif holes:
            m.wall_holes(cell, paint(0), p, q, -SINK, h, holes, u)
        else:
            m.wall(cell, paint(0), p, q, -SINK, h, u)
        u += math.dist(a, c)

    if not opened:
        CLOSED.append((b.get("style"), bare))
    if b.get("kind") in FLAT_KINDS or b.get("shed") or h > 1400.0:
        flat_roof(m, cell, poly, h, paint(0), b.get("kind") not in ("garage", "garages"))
        return
    style = b.get("style")
    rows = split_row(poly, ring, b["walls"], ccw, UNIT[style] * 100.0) if style in TERRACE_STYLES else None
    if rows:
        frames = [(q, roof_frame(q, d, 0.85)) for q, d in rows]
    else:
        frames = [(poly, roof_frame(poly, front_dir(ring, b["walls"])))]
    # One pitch for the whole row, so the houses' ridges line up.
    hbs = sorted(f[4] for _, f in frames if f)
    rise = min(max(hbs[len(hbs) // 2] * 0.7, 80.0), 350.0) if hbs else 0.0
    for q, f in frames:
        qcell = cell_of(q.centroid.x, q.centroid.y)
        if f is None:
            flat_roof(m, qcell, q, h, paint(0), not rows)
        else:
            pitched_roof(m, qcell, f, h, rise, paint(0), b["id"], chimneys, instances)


def view_point(area):
    """Where the bench camera stands: on the pavement halfway along Walmer Road (or the area's
    "view_road"), at eye height, looking along it (the Street View spot for M2's side-by-side)."""
    best = None
    for rd in area["roads"]:
        if rd["name"] == (area.get("view_road") or "Walmer Road"):
            line = LineString(rd["points"])
            if best is None or line.length > best[0].length:
                best = (line, rd["width_cm"])
    if best is None:
        return {"pos": [0.0, 0.0, 170.0], "yaw": 0.0}
    line, width = best
    s = line.length / 2
    p, q = line.interpolate(s), line.interpolate(min(s + 500.0, line.length))
    d = (q.x - p.x, q.y - p.y)
    L = math.hypot(*d)
    d = (d[0] / L, d[1] / L)
    side = width / 2 + PAVE_W / 2
    return {"pos": [round(p.x - d[1] * side, 1), round(p.y + d[0] * side, 1), 170.0],
            "yaw": round(math.degrees(math.atan2(d[1], d[0])), 2)}


def garden_walls(area, instances):
    """Front garden boundaries from the data: a clipped hedge, or a dwarf brick wall with a
    stone coping, piers at the ends and sometimes railings (the Godot map's kit_place.py).
    A gate is cut wherever one of our front doors faces the wall, with piers either side."""
    z = area["pave_h_cm"]
    doors = [i["t"][:2] for i in instances if i["part"].startswith("pk_door")]
    for g in area["garden_walls"]:
        x, y = g["pos"][:2]
        L, yaw = g["length_cm"], g["yaw"]
        u = (math.cos(math.radians(yaw)), math.sin(math.radians(yaw)))
        at = lambda d: (x + u[0] * d, y + u[1] * d)
        k = (round(x), round(y))
        # The wall as pieces [a, b] along u, with gates cut out; ends flagged as gate sides.
        cuts = sorted(a for a, p in ((u[0] * (dx - x) + u[1] * (dy - y), abs(u[0] * (dy - y) - u[1] * (dx - x)))
                                     for dx, dy in doors) if p < 600.0 and -L / 2 - 50.0 < a < L / 2 + 50.0)
        pieces, a0, gate0 = [], -L / 2, False
        for c in cuts:
            if c - 55.0 > a0 + 20.0:
                pieces.append((a0, c - 55.0, gate0, True))
            a0, gate0 = max(a0, c + 55.0), True
        if L / 2 > a0 + 20.0:
            pieces.append((a0, L / 2, gate0, False))
        for pi, (a, b, ga, gb) in enumerate(pieces):
            pl, mid = b - a, at((a + b) / 2)
            if g["hedge"]:
                n = max(1, round(pl / 115.0))
                hh = 0.85 + 0.45 * h01("hh", *k)
                for i in range(n):
                    put_at(instances, "st_hedge_L0" if i % 2 else "st_hedge2_L0", at(a + pl / n * (i + 0.5)), z,
                           yaw + (180.0 if h01("hf", *k, pi, i) < 0.5 else 0.0), (pl / n + 12.0) / 125.0, hh)
                continue
            put_at(instances, "st_wall_L0", mid, z, yaw, pl / 100.0)
            put_at(instances, "st_coping_L0", mid, z, yaw, (pl + 4.0) / 100.0)
            if h01("rail", *k) < 0.3:
                n = max(1, round(pl / 100.0))
                for i in range(n):
                    put_at(instances, "st_railing_L0", at(a + pl / n * (i + 0.5)), z, yaw, pl / n / 100.0)
            if pl < 110.0:                       # room for one pier: on the gate side
                if ga or gb:
                    put_at(instances, "st_pier_L0", at(a + 21.0 if ga else b - 21.0), z, yaw)
                continue
            for end, gate, s in ((-1, ga, a + 12.0), (1, gb, b - 12.0)):
                if gate or h01("pier", *k, end) < 0.75:
                    put_at(instances, "st_pier_L0", at(s), z, yaw)

def box(m, cell, mat, poly, z0, z1):
    """A prism on a footprint polygon: sides, top, and a bottom (seen from below)."""
    for a, c in ccw_edges(poly):
        m.wall(cell, mat, a, c, z0, z1)
    m.flat(cell, mat, poly, z1)
    if z0 > 1.0:
        pts = list(poly.exterior.coords)[:-1]
        if poly.exterior.is_ccw:
            pts.reverse()                              # clockwise from above = facing down
        m.tri_list(cell, mat, [(x, y, z0) for x, y in pts], [(0.0, 0.0, -1.0)] * len(pts),
                   [(x / 100, y / 100) for x, y in pts], [i for k in range(1, len(pts) - 1) for i in (0, k, k + 1)])


def street_lamps(m, area):
    """The data's lamps as the Godot game builds them: a steel column, a short arm over the
    road, a flat LED head with its glowing lens underneath (lamp_glow, lit at night)."""
    for l in area["lamps"]:
        x, y, z = l["pos"]
        t = (math.cos(math.radians(l["yaw"])), math.sin(math.radians(l["yaw"])))
        cell = cell_of(x, y)
        rect = lambda d, hl, hw: Polygon([(x + t[0] * (d + a) - t[1] * b, y + t[1] * (d + a) + t[0] * b)
                                          for a, b in ((-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw))])
        box(m, cell, "lamp_steel", Point(x, y).buffer(13.0, 2), z, z + 60.0)
        box(m, cell, "lamp_steel", Point(x, y).buffer(8.0, 2), z + 60.0, z + 520.0)
        box(m, cell, "lamp_steel", rect(45.0, 45.0, 4.0), z + 511.0, z + 519.0)
        box(m, cell, "lamp_steel", rect(90.0, 25.0, 25.0), z + 515.0, z + 527.0)
        box(m, cell, "lamp_glow", rect(90.0, 20.0, 20.0), z + 510.0, z + 515.0)


# The map data only has lamps on roads 5.5 m and wider (tools/pompey), so narrow terraced streets
# like Walmer Road had none, and there are long gaps elsewhere. UK residential streets have 5-6 m
# columns about 30 m apart (the data's own spacing), along one side of a narrow street and
# staggered on a wider one.
LAMP_GAP = 3000.0          # cm: no new lamp where one already stands this near, in sight
LAMP_STAGGER_W = 700.0     # a road this wide or more takes each side in turn
LAMP_KERB = 35.0           # cm behind the kerb


def fill_lamps(area, instances):
    """The data's lamps, plus new ones (marked "gen") along every street but the service roads
    wherever none stands within LAMP_GAP."""
    lines = junctions(area)[0]
    streets = [(ls, rd) for ls, rd in lines if rd["type"] != "service"]
    corners = junctions({"roads": [rd for _, rd in streets]})[1]
    stree = shapely.STRtree([ls for ls, _ in streets])
    for i, j in zip(*stree.query([ls for ls, _ in streets], predicate="crosses")):    # crossroads mid-line
        if i < j:
            corners += list(shapely.get_parts(streets[i][0].intersection(streets[j][0])))

    def strip(o, length, r):
        x, y = o["pos"][:2]
        u = (math.cos(math.radians(o["yaw"])) * length / 2, math.sin(math.radians(o["yaw"])) * length / 2)
        return LineString([(x - u[0], y - u[1]), (x + u[0], y + u[1])]).buffer(r, cap_style="flat")

    # Where a column can't stand: junctions (10 m), roads, buildings (4 m off a lock-up's doors),
    # front doors, bins, trees, street furniture, parked cars and garden walls.
    built = [(Polygon(b["ring"]), b) for b in area["buildings"] if len(b["ring"]) >= 3]
    no = [c.buffer(1000.0) for c in corners]
    no += [ls.buffer(rd["width_cm"] / 2.0 + 10.0) for ls, rd in lines]
    no += [p.buffer(400.0 if b.get("kind") == "garages" else 40.0) for p, b in built]
    no += [Point(i["t"][:2]).buffer(200.0 if i["part"].startswith("pk_door") else 60.0)
           for i in instances if i["part"].startswith(("pk_door", "st_bin"))]
    no += [Point(o["pos"][:2]).buffer(250.0) for o in area.get("trees", [])]
    no += [Point(o["pos"][:2]).buffer(150.0) for o in area.get("furniture", [])]
    no += [strip(c, 500.0, 125.0) for c in area.get("parked", [])]
    no += [strip(g, g["length_cm"], 30.0) for g in area.get("garden_walls", [])]
    blocked = shapely.STRtree(no)
    walls = shapely.STRtree([p for p, _ in built])

    lamps, grid = list(area["lamps"]), defaultdict(list)
    square = lambda x, y: (int(x // LAMP_GAP), int(y // LAMP_GAP))
    for l in lamps:
        grid[square(*l["pos"][:2])].append(tuple(l["pos"][:2]))

    def lit(x, y):
        cx, cy = square(x, y)
        return any(math.dist((x, y), q) < LAMP_GAP and not walls.query(LineString([(x, y), q]), predicate="intersects").size
                   for i in (-1, 0, 1) for j in (-1, 0, 1) for q in grid.get((cx + i, cy + j), ()))

    def inside(x, y):
        if "box_cm" in area:
            x0, x1, y0, y1 = area["box_cm"]
            return x0 <= x <= x1 and y0 <= y <= y1
        return math.hypot(x, y) <= area["radius_m"] * 100.0

    # ponytail: greedy, a metre at a time and in the data's road order; no lux calculation.
    for ls, rd in streets:
        if rd["points"][-1] < rd["points"][0]:       # so the side doesn't hang on which way the way was drawn
            ls = LineString(rd["points"][::-1])
        o = rd["width_cm"] / 2.0 + LAMP_KERB
        side = 1 if h01("lside", rd["name"] or round(rd["points"][0][0])) < 0.5 else -1
        s = 0.0
        while s <= ls.length:
            c, c1, c2 = ls.interpolate(s), ls.interpolate(max(s - 50.0, 0.0)), ls.interpolate(min(s + 50.0, ls.length))
            k = math.hypot(c2.x - c1.x, c2.y - c1.y) or 1.0
            nx, ny = -(c2.y - c1.y) / k, (c2.x - c1.x) / k
            for sd in (side, -side):
                x, y = c.x + nx * o * sd, c.y + ny * o * sd
                if inside(x, y) and not blocked.query(Point(x, y), predicate="intersects").size and not lit(x, y):
                    lamps.append({"pos": [round(x, 1), round(y, 1), area["pave_h_cm"]], "seafront": False, "gen": True,
                                  "yaw": round(math.degrees(math.atan2(-ny * sd, -nx * sd)), 2)})
                    grid[square(x, y)].append((x, y))
                    if rd["width_cm"] >= LAMP_STAGGER_W:
                        side = -sd
                    break
            s += 100.0
    print(f"{len(area['lamps'])} mapped lamps + {len(lamps) - len(area['lamps'])} generated")
    return lamps


# Street furniture, all simple shapes built into the cells like the lamps. Telegraph poles
# every ~40 m down one side of each residential street, each feeding drop wires to the houses
# near it (about half have a line) at a bracket under the eaves, sagging a little; none that
# would pass through a building. At the corners of side roads: now and then a pillar box, a
# green telecom cabinet, a pair of bollards. The data's litter bins.
DROPS = []                 # (x, y, z, building id, house): filled in by facade()
POLES = []                 # (x, y) of the telegraph poles, for the index (make_area_level keeps the start clear of them)
POLE_EVERY, POLE_H, POLE_REACH = 4000.0, 850.0, 2600.0


def cylinder(m, mat, x, y, r, z0, z1, sides=3):
    box(m, cell_of(x, y), mat, Point(x, y).buffer(r, sides), z0, z1)


def cable(m, a, b, mat="iron", w=0.9):
    """A drop wire from a to b (3D, cm): a thin three-sided tube sagging like a catenary. (Long
    thin triangles are Nanite's slow path: six segments, three sides, ~0.3 ms for them all.)"""
    sag = 10.0 + 0.02 * math.dist(a, b)
    n = 6
    pts = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t - sag * 4 * t * (1 - t))
           for t in (i / n for i in range(n + 1))]
    hx, hy = b[0] - a[0], b[1] - a[1]
    k = math.hypot(hx, hy) or 1.0
    sx, sy = -hy / k, hx / k                                 # across the wire, level
    ring = [(sx * w * math.cos(t), sy * w * math.cos(t), w * math.sin(t))
            for t in (math.pi / 2, math.pi / 2 + 2 * math.pi / 3, math.pi / 2 + 4 * math.pi / 3)]
    cell = cell_of((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    for p, q in zip(pts, pts[1:]):
        for c0, c1 in zip(ring, ring[1:] + ring[:1]):
            nn = ((c0[0] + c1[0]) / w, (c0[1] + c1[1]) / w, (c0[2] + c1[2]) / w)
            m.quad(cell, mat, (p[0] + c1[0], p[1] + c1[1], p[2] + c1[2]), (q[0] + c1[0], q[1] + c1[1], q[2] + c1[2]),
                   (q[0] + c0[0], q[1] + c0[1], q[2] + c0[2]), (p[0] + c0[0], p[1] + c0[1], p[2] + c0[2]),
                   nn, [(0, 0), (1, 0), (1, 1), (0, 1)])


def street_furniture(m, area, houses):
    pave_h = area["pave_h_cm"]
    tree = shapely.STRtree(houses)
    clear = lambda x, y, r=40.0: not tree.query(Point(x, y).buffer(r), predicate="intersects").size
    lines, junctions_, mouths = junctions(area)
    near_junction = unary_union([j.buffer(800.0) for j in junctions_]) if junctions_ else Point(0, 0).buffer(0)

    poles = []
    for ls, rd in lines:
        if rd["type"] != "residential" or ls.length < POLE_EVERY:
            continue
        sd = 1.0 if h01("pside", rd["name"], round(ls.length)) < 0.5 else -1.0
        s = POLE_EVERY / 2
        while s < ls.length - 600.0:
            c, c2 = ls.interpolate(s), ls.interpolate(s + 1.0)
            v = (c2.x - c.x, c2.y - c.y)
            k = math.hypot(*v) or 1.0
            o = rd["width_cm"] / 2.0 + 45.0
            x, y = c.x - v[1] / k * o * sd, c.y + v[0] / k * o * sd
            if clear(x, y) and not near_junction.contains(Point(x, y)) \
                    and all(math.dist((x, y), l["pos"][:2]) > 150.0 for l in area["lamps"] if l.get("gen")):
                poles.append((x, y))
                POLES.append((round(x, 1), round(y, 1)))
                cylinder(m, "pole_wood", x, y, 12.0, pave_h, pave_h + 300.0)
                cylinder(m, "pole_wood", x, y, 10.5, pave_h + 300.0, pave_h + 600.0)
                cylinder(m, "pole_wood", x, y, 9.0, pave_h + 600.0, pave_h + POLE_H)
                cylinder(m, "iron", x, y, 10.0, pave_h + POLE_H, pave_h + POLE_H + 4.0)
                cylinder(m, "iron", x, y, 13.0, pave_h + POLE_H - 90.0, pave_h + POLE_H - 60.0, 2)  # the DP
                for z in range(260, 760, 45):                                            # steps
                    a = math.radians(h01("step", round(x), z) * 360)
                    box(m, cell_of(x, y), "iron", LineString([(x, y), (x + 22 * math.cos(a), y + 22 * math.sin(a))])
                        .buffer(1.2, 1), pave_h + z, pave_h + z + 2.4)
            s += POLE_EVERY * (0.9 + 0.2 * h01("pgap", round(x), round(y)))
    if poles:
        ptree = shapely.STRtree([Point(p) for p in poles])
        for x, y, z, bid, j in DROPS:
            if h01("drop", bid, j) > 0.55:
                continue
            i = int(ptree.nearest(Point(x, y)))
            px, py = poles[i]
            d = math.hypot(x - px, y - py)
            if d > POLE_REACH or d < 200.0:
                continue
            tip = (px + (x - px) / d * 10.0, py + (y - py) / d * 10.0, pave_h + POLE_H - 75.0)
            end = (x - (x - px) / d * 60.0, y - (y - py) / d * 60.0)
            if tree.query(LineString([tip[:2], end]), predicate="intersects").size:
                continue
            cable(m, tip, (x, y, z))

    for ls, rd, end, major in mouths:
        e = ls.interpolate(0.0 if end == 0 else ls.length)
        hk = h01("mouth", round(e.x), round(e.y))
        back = major["width_cm"] / 2.0 + PAVE_W + 80.0
        if ls.length < back + 300.0:
            continue
        c = ls.interpolate(back if end == 0 else ls.length - back)
        c2 = ls.interpolate(back + 1.0 if end == 0 else ls.length - back - 1.0)
        v = (c2.x - c.x, c2.y - c.y)                       # away from the junction
        k = math.hypot(*v) or 1.0
        v = (v[0] / k, v[1] / k)
        w = (-v[1], v[0])
        o = rd["width_cm"] / 2.0 + 55.0
        corner = lambda sd, t=0.0: (c.x + w[0] * o * sd + v[0] * t, c.y + w[1] * o * sd + v[1] * t)
        if hk < 0.14:                                       # pillar box
            x, y = corner(1.0)
            if clear(x, y):
                cylinder(m, "iron", x, y, 31.0, pave_h, pave_h + 8.0)
                cylinder(m, "postbox_red", x, y, 28.0, pave_h + 8.0, pave_h + 140.0)
                cylinder(m, "postbox_red", x, y, 32.0, pave_h + 140.0, pave_h + 150.0)
                cylinder(m, "postbox_red", x, y, 26.0, pave_h + 150.0, pave_h + 160.0)
                cylinder(m, "postbox_red", x, y, 16.0, pave_h + 160.0, pave_h + 164.0)
                sx, sy = x - v[0] * 26.0, y - v[1] * 26.0      # the slot faces the main road
                box(m, cell_of(x, y), "iron", Polygon([(sx + w[0] * 13 - v[0] * 3, sy + w[1] * 13 - v[1] * 3),
                                                       (sx - w[0] * 13 - v[0] * 3, sy - w[1] * 13 - v[1] * 3),
                                                       (sx - w[0] * 13 + v[0] * 2, sy - w[1] * 13 + v[1] * 2),
                                                       (sx + w[0] * 13 + v[0] * 2, sy + w[1] * 13 + v[1] * 2)]),
                    pave_h + 118.0, pave_h + 122.0)
        elif hk < 0.4:                                      # telecom cabinet, at the back of the pavement
            ob = (rd["width_cm"] / 2.0 + PAVE_W - 28.0) / o
            x, y = corner(-ob, 400.0)
            rect = lambda hl, hw: Polygon([(x + v[0] * a + w[0] * b, y + v[1] * a + w[1] * b)
                                           for a, b in ((-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw))])
            if not tree.query(rect(60.0, 25.0), predicate="intersects").size:
                box(m, cell_of(x, y), "cabinet_green", rect(55.0, 20.0), pave_h, pave_h + 120.0)
                box(m, cell_of(x, y), "cabinet_green", rect(58.0, 23.0), pave_h + 120.0, pave_h + 125.0)
        if h01("bollards", round(e.x), round(e.y)) < 0.3:   # a pair on each corner
            for sd in (1.0, -1.0):
                for t in (-60.0, -150.0):
                    x, y = corner(sd, t)
                    if clear(x, y, 15.0):
                        cylinder(m, "iron", x, y, 7.0, pave_h, pave_h + 90.0)
                        cylinder(m, "iron", x, y, 8.5, pave_h + 90.0, pave_h + 96.0)
                        cylinder(m, "paint_white", x, y, 7.3, pave_h + 72.0, pave_h + 80.0)

    for f in area["furniture"]:
        if f["kind"] == "bin":                              # litter bin
            x, y, _ = f["pos"]
            cylinder(m, "iron", x, y, 24.0, pave_h, pave_h + 95.0)
            cylinder(m, "iron", x, y, 26.0, pave_h + 95.0, pave_h + 100.0)


# Signs, textured from one atlas made here from the road data (Saved/Area/signs.png, imported as
# T_signs): a street name plate on two legs at the mouth of each named side road, at the back of
# its pavement, facing the road it leaves; at a one-way street's mouth, the blue one-way arrow
# where you may turn in, or a pair of no-entry signs where you may not; and Portsmouth's 20 mph
# repeaters, back to back on about half the lamp columns of the 20 mph streets (OSM's maxspeed;
# residential streets without one count as 20). OSM has no parking zones here, so no zone signs.
SIGNS = "signs"            # the atlas and its material; a box area has its own (main)
SIGNS_PNG = os.path.join(ROOT, "unreal", "Saved", "Area", "signs.png")
PLATE_PX, PLATE_H, ROUNDEL_R = 112, 25.0, 15.0
NO_ENTRY_R, ONE_WAY = 30.0, (60.0, 30.0)            # cm: radius; width, height
SIGN_Z = 210.0                                      # bottom of a post-mounted sign over the pavement


def sign_atlas(names, size=2048):
    """Draw the atlas; return the UV rect (u0, v0, u1, v1) of each symbol ("20", "no_entry",
    "one_way", its arrow pointing right) and of each name's plate. Twice the size if they don't fit."""
    from PIL import Image, ImageDraw, ImageFont
    pad = 8
    img = Image.new("RGB", (size, size), (255, 255, 255))
    d = ImageDraw.Draw(img)
    red, blue = (200, 16, 30), (0, 48, 135)
    d.ellipse((pad, pad, 256 - pad, 256 - pad), fill=red)
    d.ellipse((pad + 26, pad + 26, 256 - pad - 26, 256 - pad - 26), fill=(255, 255, 255))
    d.text((128, 128), "20", font=ImageFont.truetype("arialbd.ttf", 120), fill=(0, 0, 0), anchor="mm")
    d.ellipse((256 + pad, pad, 512 - pad, 256 - pad), fill=red)
    d.rectangle((256 + 44, 128 - 22, 512 - 44, 128 + 22), fill=(255, 255, 255))
    d.rectangle((512 + pad, pad, 1024 - pad, 256 - pad), fill=blue, outline=(255, 255, 255), width=8)
    d.rectangle((512 + 70, 128 - 22, 1024 - 150, 128 + 22), fill=(255, 255, 255))
    d.polygon([(1024 - 160, 128 - 70), (1024 - 60, 128), (1024 - 160, 128 + 70)], fill=(255, 255, 255))
    rects = {"20": (0, 0, 256, 256), "no_entry": (256, 0, 512, 256), "one_way": (512, 0, 1024, 256)}
    font = ImageFont.truetype("arialbd.ttf", 64)
    x, y = 1024 + pad, pad
    sw, sh = shopfronts.SIGN_PX
    for name, livery in sorted({(b[6], b[7]) for b in BOARDS}):      # the shops' boards
        if x + sw > size - pad:
            x, y = pad, max(y + sh + pad, 256 + pad)
        if y + sh < size:
            shopfronts.sign(d, (x, y, x + sw, y + sh), name, livery, h01)
        rects["shop:" + name] = (x + 2, y + 2, x + sw - 2, y + sh - 2)
        x += sw + pad
    sq = shopfronts.SQUARE_PX
    for name, livery in sorted({(b[3], b[4]) for b in HANGS}):
        if x + sq > size - pad:
            x, y = pad, y + sq + pad
        if y + sq < size:
            shopfronts.square(d, (x, y, x + sq, y + sq), name, livery, h01)
        rects["hang:" + name] = (x + 2, y + 2, x + sq - 2, y + sq - 2)
        x += sq + pad
        sh = sq
    if BOARDS:
        x, y = pad, max(y + sh + pad, 256 + pad)
    for n in sorted(names):
        w = int(d.textlength(n.upper(), font=font)) + 2 * 44
        if x + w > size - pad:
            x, y = pad, y + PLATE_PX + 2 * pad
            if y < 256:
                y = 256 + pad
        d.rectangle((x, y, x + w - 1, y + PLATE_PX - 1), fill=(255, 255, 255), outline=(0, 0, 0), width=6)
        d.text((x + w / 2, y + PLATE_PX / 2), n.upper(), font=font, fill=(0, 0, 0), anchor="mm")
        rects[n] = (x, y, x + w, y + PLATE_PX)
        x += w + 2 * pad
    if y + PLATE_PX > size:
        assert size < 8192, "sign atlas full"
        return sign_atlas(names, size * 2)
    os.makedirs(os.path.dirname(SIGNS_PNG), exist_ok=True)
    img.save(SIGNS_PNG)
    return {k: (a / size, b / size, c / size, e / size) for k, (a, b, c, e) in rects.items()}


def street_signs(m, area, houses):
    pave_h = area["pave_h_cm"]
    tree = shapely.STRtree(houses)
    lines, _, mouths = junctions(area)
    uv = sign_atlas({mo[1]["name"] for mo in mouths if mo[1]["name"]})

    def face(cell, c, f, half_w, z0, z1, r, mat=SIGNS):
        """A textured quad centred on c (2D), facing f, half_w wide, showing atlas rect r."""
        w = (-f[1], f[0])                                  # the viewer's left, looking at it (Y is south)
        a = (c[0] + w[0] * half_w, c[1] + w[1] * half_w)  # (Unreal faces are clockwise from the front)
        b = (c[0] - w[0] * half_w, c[1] - w[1] * half_w)
        m.quad(cell, mat, (a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1),
               (f[0], f[1], 0.0), [(r[0], r[3]), (r[2], r[3]), (r[2], r[1]), (r[0], r[1])])

    def disc(cell, c, z, f, r, rad=ROUNDEL_R, mat=SIGNS):
        """A roundel, a 16-gon, centred on c (2D) at height z, facing f."""
        w = (-f[1], f[0])
        cu, cv, hu, hv = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2, (r[2] - r[0]) / 2, (r[3] - r[1]) / 2
        ring = [(math.sin(t), math.cos(t)) for t in (2 * math.pi * i / 16 for i in range(16))]
        pts = [(c[0], c[1], z)] + [(c[0] + w[0] * s * rad, c[1] + w[1] * s * rad, z + k * rad) for s, k in ring]
        m.tri_list(cell, mat, pts, [(f[0], f[1], 0.0)] * 17,
                   [(cu, cv)] + [(cu - s * hu, cv - k * hv) for s, k in ring],
                   [i for j in range(16) for i in (0, 1 + j, 1 + (j + 1) % 16)])

    for cell, a, b, z0, z1, out, name, _ in BOARDS:
        c = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        face(cell, c, out, math.dist(a, b) / 2, z0, z1, uv["shop:" + name])

    for cell, pts, n, name, _ in HANGS:
        u0, v0, u1, v1 = uv["hang:" + name]
        m.quad(cell, SIGNS, *pts, n, [(u1, v1), (u0, v1), (u0, v0), (u1, v0)])      # seen from in front, +p is on the right

    def mouth_frame(ls, end, t):
        """The point t cm into a side road from its mouth, and the unit vector further in."""
        c = ls.interpolate(t if end == 0 else ls.length - t)
        c2 = ls.interpolate(t + 1.0 if end == 0 else ls.length - t - 1.0)
        k = math.hypot(c2.x - c.x, c2.y - c.y) or 1.0
        return c, ((c2.x - c.x) / k, (c2.y - c.y) / k)

    for ls, rd, end, major in mouths:
        e = ls.interpolate(0.0 if end == 0 else ls.length)
        t = major["width_cm"] / 2.0 + PAVE_W + 60.0
        if not rd["name"] or ls.length < t + 300.0 or h01("plate", round(e.x), round(e.y)) > 0.85:
            continue
        c, v = mouth_frame(ls, end, t)
        r = uv[rd["name"]]
        half = PLATE_H * (r[2] - r[0]) / (r[3] - r[1]) / 2
        o = rd["width_cm"] / 2.0 + PAVE_W - 20.0           # the back of its pavement
        for sd in ((1.0, -1.0) if h01("pside", round(e.x)) < 0.5 else (-1.0, 1.0)):
            x, y = c.x - v[1] * o * sd, c.y + v[0] * o * sd
            plate = LineString([(x - v[1] * half, y + v[0] * half), (x + v[1] * half, y - v[0] * half)])
            if tree.query(plate.buffer(15.0), predicate="intersects").size:
                continue
            cell, z0 = cell_of(x, y), pave_h + 65.0
            back = plate.buffer(1.5, cap_style="flat")
            box(m, cell, "iron", back, z0, z0 + PLATE_H)
            face(cell, (x - v[0] * 1.6, y - v[1] * 1.6), (-v[0], -v[1]), half, z0, z0 + PLATE_H, r)
            for s in (-0.8, 0.8):                          # the legs, behind it
                cylinder(m, "iron", x - v[1] * half * s + v[0] * 4.5, y + v[0] * half * s + v[1] * 4.5,
                         3.0, pave_h, z0 + PLATE_H - 2.0, 4)
            break

    for ls, rd, end, major in mouths:                       # one-way streets
        if not rd.get("oneway"):
            continue
        t = major["width_cm"] / 2.0 + PAVE_W + 200.0       # past the pillar box and bollards
        if ls.length < t + 300.0:
            continue
        c, v = mouth_frame(ls, end, t)
        w = (-v[1], v[0])
        o = rd["width_cm"] / 2.0 + 40.0                     # by the kerb
        post = lambda sd: (c.x + w[0] * o * sd, c.y + w[1] * o * sd)
        if rd["oneway"] == (1 if end == 0 else -1):         # the traffic goes in: an arrow pointing in
            for sd in (1.0, -1.0):
                x, y = post(sd)
                if tree.query(Point(x, y).buffer(ONE_WAY[0] / 2 + 10.0), predicate="intersects").size:
                    continue
                cell, z0 = cell_of(x, y), pave_h + SIGN_Z
                cylinder(m, "lamp_steel", x, y, 3.5, pave_h, z0 + ONE_WAY[1], 4)
                for s in (1.0, -1.0):                       # both faces, read from the main road
                    f = (w[0] * s, w[1] * s)
                    r = uv["one_way"]                       # the arrow points to the face's right
                    if -f[1] * v[0] + f[0] * v[1] > 0:      # the viewer's left lies into the road: flip it
                        r = (r[2], r[1], r[0], r[3])
                    face(cell, (x + f[0] * 4.0, y + f[1] * 4.0), f, ONE_WAY[0] / 2, z0, z0 + ONE_WAY[1], r)
                break
        else:                                               # it comes out here: no entry, both sides
            for sd in (1.0, -1.0):
                x, y = post(sd)
                if tree.query(Point(x, y).buffer(NO_ENTRY_R + 10.0), predicate="intersects").size:
                    continue
                cell, zc = cell_of(x, y), pave_h + SIGN_Z + NO_ENTRY_R
                cylinder(m, "lamp_steel", x, y, 3.5, pave_h, zc + NO_ENTRY_R - 5.0, 4)
                disc(cell, (x - v[0] * 4.0, y - v[1] * 4.0), zc, (-v[0], -v[1]), uv["no_entry"], NO_ENTRY_R)
                disc(cell, (x - v[0] * 3.6, y - v[1] * 3.6), zc, (v[0], v[1]), uv["no_entry"], NO_ENTRY_R,
                     "lamp_steel")                         # its grey back

    slow = [ls for ls, rd in lines if rd.get("mph") == 20 or (rd["type"] == "residential" and not rd.get("mph"))]
    stree = shapely.STRtree(slow)
    for l in area["lamps"]:
        x, y, z = l["pos"]
        if h01("repeater", round(x), round(y)) > 0.5 or not slow:
            continue
        if slow[int(stree.nearest(Point(x, y)))].distance(Point(x, y)) > 900.0:
            continue
        a = math.radians(l["yaw"])                          # the arm reaches over the road
        f = (-math.sin(a), math.cos(a))                     # along it
        for sd in (1.0, -1.0):
            disc(cell_of(x, y), (x + f[0] * sd * 8.6, y + f[1] * sd * 8.6), z + 250.0, (f[0] * sd, f[1] * sd), uv["20"])


def build(area):
    m = Mesh()
    houses = [Polygon(b["ring"]) for b in area["buildings"] if len(b["ring"]) >= 3]
    chimneys, instances = set(), []
    DROPS.clear()
    POLES.clear()
    BOARDS.clear()
    HANGS.clear()
    SHOPS.clear()
    POIS[:] = [(p["kind"], *p["pos"][:2]) for p in area.get("pois", [])]
    for b in area["buildings"]:
        if len(b["ring"]) >= 3:
            build_house(m, b, chimneys, area["pave_h_cm"], instances)
    build_ground(m, area, unary_union([p for p in houses if p.is_valid]), instances)
    garden_walls(area, instances)
    parked_cars(area, instances)
    area = {**area, "lamps": fill_lamps(area, instances)}
    street_lamps(m, area)
    street_furniture(m, area, houses)
    street_signs(m, area, houses)
    by = defaultdict(lambda: [0, 0.0])
    for style, bare in CLOSED:
        by[style][0] += 1
        by[style][1] += bare / 100.0
    print(f"{len(CLOSED)} of {len(area['buildings'])} buildings with no openings; by style (count, bare wall m): "
          + ", ".join(f"{k} {v[0]}/{v[1]:.0f}" for k, v in sorted(by.items(), key=lambda kv: -kv[1][0])))
    cells = []
    for (cx, cy), secs in sorted(m.cells.items()):
        cells.append({"name": f"Cell_{cx}_{cy}",
                      "sections": [{"mat": mat, **s} for mat, s in sorted(secs.items()) if s["idx"]]})
    return {"version": 1, "area": area["area"], "cell_cm": CELL, "cells": cells, "instances": instances,
            "view": view_point(area), "poles": POLES[:], "lamps": area["lamps"]}


def split_grid(out, folder):
    """Write out's cells and instances in pieces, one per GRID square (folder/Grid_<x>_<y>.json),
    and return the index: out without them, plus "grids" (the pieces' paths) and "parts" (every
    instance's part, for the editor to get ready)."""
    k = round(GRID / CELL)
    pieces = defaultdict(lambda: {"cells": [], "instances": []})
    for c in out["cells"]:
        cx, cy = (int(v) for v in c["name"].split("_")[1:])
        pieces[(cx // k, cy // k)]["cells"].append(c)
    for i in out["instances"]:
        pieces[(math.floor(i["t"][0] / GRID), math.floor(i["t"][1] / GRID))]["instances"].append(i)
    os.makedirs(folder, exist_ok=True)
    for f in os.listdir(folder):
        os.remove(os.path.join(folder, f))
    grids = []
    for (gx, gy), piece in sorted(pieces.items()):
        p = os.path.join(folder, f"Grid_{gx}_{gy}.json")
        with open(p, "w") as f:
            f.write(json.dumps(piece, separators=(",", ":")))
        grids.append(os.path.relpath(p, os.path.dirname(folder)).replace(os.sep, "/"))
    print(f"{folder}: {len(grids)} streaming cells of {GRID / 100:.0f} m")
    return {**{key: v for key, v in out.items() if key not in ("cells", "instances")},
            "grid_cm": GRID, "grids": grids, "parts": sorted({i["part"] for i in out["instances"]})}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--area", default="walmer_road")
    a = ap.parse_args()
    with open(os.path.join(ROOT, "unreal", "Data", f"{a.area}.json")) as f:
        area = json.load(f)
    global CELL, SIGNS, SIGNS_PNG, ALL_WALLS, SHOP_LINE
    CELL = area.get("cell_cm", CELL)
    ALL_WALLS = "box_cm" in area
    shops = [LineString(r["points"]) for r in area["roads"] if r.get("name") in SHOP_STREETS and len(r["points"]) >= 2]
    SHOP_LINE = unary_union(shops) if ALL_WALLS and shops else None
    if "box_cm" in area:
        SIGNS = f"signs_{a.area}"
        SIGNS_PNG = os.path.join(ROOT, "unreal", "Saved", "Area", f"{SIGNS}.png")
    out = build(area)
    path = os.path.join(ROOT, "unreal", "Saved", "Area", f"{a.area}.mesh.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tris = sum(len(s["idx"]) // 3 for c in out["cells"] for s in c["sections"])
    print(f"{path}: {len(out['cells'])} cells, {tris} triangles, {len(out['instances'])} kit parts")
    if "box_cm" in area:
        out = split_grid(out, os.path.join(os.path.dirname(path), a.area))
    with open(path, "w") as f:
        f.write(json.dumps(out, separators=(",", ":")))       # not json.dump: that's the slow, pure-Python encoder
    # A box area has its own kit (make_area_level.py rebuilds it), so building it leaves the others' alone.
    kit_path = os.path.join(ROOT, "unreal", "Saved", "Area", f"{a.area}.kit.mesh.json" if "box_cm" in area else "kit.mesh.json")
    with open(kit_path, "w") as f:
        json.dump(kit_meshes({p for p in out.get("parts") or {i["part"] for i in out["instances"]} if not p.startswith("/")}), f,
                  separators=(",", ":"))
    print(f"{kit_path}: {os.path.getsize(kit_path) // 1024} KB")


if __name__ == "__main__":
    main()
