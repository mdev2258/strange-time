"""Turn an area's map data into meshes for Unreal: streets, kerbs, house shells and roofs.

    python tools/ue/build_area.py [--area walmer_road]

Reads unreal/Data/<area>.json (tools/ue/export_area.py) and writes
unreal/Saved/Area/<area>.mesh.json, which the editor script Python/make_area_level.py hands
to the C++ mesh builder (UAreaMeshLibrary). It's generated, so it isn't in git: delete it
and this script makes it again, byte for byte.

Everything stays in Unreal's units and axes: centimetres, X east, Y south, Z up.

The output is one mesh per CELL x CELL square, each a list of sections by material:
    {"cells": [{"name": "Cell_3_-2", "sections": [{"mat": "brick", "pos": [...], "nrm": [...],
                                                   "uv": [...], "idx": [...]}]}],
     "view": {"pos": [x, y, z], "yaw": deg}}
Every triangle's winding is free: the builder turns each one to face its normal.
UVs are in metres of world space, so tiling materials (Megascans) are the right size.
"""
import argparse
import json
import math
import os
import sys
import zlib
from collections import defaultdict

import shapely
from shapely.geometry import LineString, MultiLineString, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import split, unary_union

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "pompey"))
from kit_place import UNIT  # noqa: E402  a house's width (m) by style, as in the Godot map

CELL = 5000.0            # cm: a mesh (and later a World Partition cell) per 50 m square
PAVE_W = 200.0           # pavement width either side of a road
SINK = 30.0              # walls go this far below the ground, so slopes never show a gap
EAVE_OVERHANG = 20.0
CHIMNEY = (60.0, 110.0, 120.0)   # across the ridge, along it, above the ridge
TERRACE_STYLES = {"flat_terrace", "bay_terrace", "old_town", "interwar"}   # rows cut into houses
FLAT_KINDS = {"garage", "garages", "shed", "retail", "commercial", "industrial", "warehouse", "supermarket"}


def h01(*parts):
    """A stable 0..1 hash of anything, so a rebuild picks the same variations."""
    return (zlib.crc32(repr(parts).encode()) & 0xFFFFFF) / float(0x1000000)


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

    def flat(self, cell, mat, poly, z, up=True):
        """A horizontal polygon (holes allowed) at height z."""
        if poly.is_empty or poly.area < 1.0:
            return
        tris = shapely.constrained_delaunay_triangles(poly)
        pts, idx = [], []
        for t in tris.geoms:
            for x, y in list(t.exterior.coords)[:3]:
                idx.append(len(pts))
                pts.append((x, y, z))
        n = (0.0, 0.0, 1.0 if up else -1.0)
        self.tri_list(cell, mat, pts, [n] * len(pts), [(p[0] / 100, p[1] / 100) for p in pts], idx)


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


def build_ground(m, area, buildings_geom):
    """Roads at z = 0; everything else at pavement height, with kerbs between."""
    pave_h = area["pave_h_cm"]
    r = area["radius_m"] * 100.0
    bound = Point(0, 0).buffer(r + 3000.0, 32)

    road_parts, pave_parts = [], []
    for rd in area["roads"]:
        line = LineString(rd["points"])
        if line.length < 1.0:
            continue
        road_parts.append(line.buffer(rd["width_cm"] / 2.0, 8))
        if rd["type"] != "service":
            pave_parts.append(line.buffer(rd["width_cm"] / 2.0 + PAVE_W, 8))
    road = unary_union(road_parts).intersection(bound)
    pave = unary_union(pave_parts).difference(road).difference(buildings_geom).intersection(bound)
    rest = bound.difference(road).difference(pave).difference(buildings_geom)

    for geom, mat, z in ((road, "road", 0.0), (pave, "pavement", pave_h), (rest, "yard", pave_h)):
        for p in polys(geom):
            # Cut into cells, so each mesh stays local.
            x0, y0, x1, y1 = p.bounds
            for cx in range(math.floor(x0 / CELL), math.floor(x1 / CELL) + 1):
                for cy in range(math.floor(y0 / CELL), math.floor(y1 / CELL) + 1):
                    box = shapely.box(cx * CELL, cy * CELL, (cx + 1) * CELL, (cy + 1) * CELL)
                    for q in polys(p.intersection(box)):
                        if isinstance(q, Polygon):
                            m.flat((cx, cy), mat, q, z)

    # Kerbs: the edge of the road surface, facing into the road (the road is on each edge's left,
    # and Mesh.wall faces right, so walk each edge backwards).
    for p in polys(road):
        for a, b in ccw_edges(p):
            if Point(a).distance(Point(0, 0)) > r + 2900.0:
                continue      # the cut edge of the area, not a kerb
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            m.wall(cell_of(*mid), "kerb", b, a, -5.0, pave_h)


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


def pitched_roof(m, cell, frame, h, rise, wall_mat, seed, chimneys):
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

    # Chimney stacks on the party walls at each end of the ridge, centred on the wall.
    w, l, up = CHIMNEY
    for side in (-1.0, 1.0):
        if ha < 150.0:
            continue
        cx, cy, _ = P(side * ha, 0, 0)
        key = (round(cx / 50.0), round(cy / 50.0))
        if key in chimneys or h01("ch", seed, key) >= 0.75:
            continue
        chimneys.add(key)
        z0, z1 = h + rise - 80.0, h + rise + up
        sa = side * ha
        corners = [P(sa - l / 2, -w / 2, 0), P(sa + l / 2, -w / 2, 0), P(sa + l / 2, w / 2, 0), P(sa - l / 2, w / 2, 0)]
        sq = Polygon([(p[0], p[1]) for p in corners])
        for a, c in ccw_edges(sq):
            m.wall(cell, "brick", a, c, z0, z1)
        m.flat(cell, "roof_flat", sq, z1)


def build_house(m, b, chimneys):
    ring = [tuple(p) for p in b["ring"]]
    poly = Polygon(ring)
    if not poly.is_valid or poly.area < 1e4:
        return
    h = b["h_cm"]
    cell = cell_of(poly.centroid.x, poly.centroid.y)
    wall_mat = "brick" if b.get("brick", 1.0) >= 0.5 else "render"
    ccw = poly.exterior.is_ccw      # as plain numbers: a ccw ring has its outside on the right

    u = 0.0
    for i, a in enumerate(ring):
        c = ring[(i + 1) % len(ring)]
        if math.dist(a, c) < 0.5:
            continue
        # Mesh.wall faces right of a->c.
        if ccw:
            m.wall(cell, wall_mat, a, c, -SINK, h, u)
        else:
            m.wall(cell, wall_mat, c, a, -SINK, h, u)
        u += math.dist(a, c)

    if b.get("kind") in FLAT_KINDS or b.get("shed") or h > 1400.0:
        flat_roof(m, cell, poly, h, wall_mat, True)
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
            flat_roof(m, qcell, q, h, wall_mat, not rows)
        else:
            pitched_roof(m, qcell, f, h, rise, wall_mat, b["id"], chimneys)


def view_point(area):
    """Where the bench camera stands: on the pavement halfway along Walmer Road, at eye height,
    looking along it (the Street View spot for M2's side-by-side)."""
    best = None
    for rd in area["roads"]:
        if rd["name"] == "Walmer Road":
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


def build(area):
    m = Mesh()
    houses = [Polygon(b["ring"]) for b in area["buildings"] if len(b["ring"]) >= 3]
    chimneys = set()
    for b in area["buildings"]:
        if len(b["ring"]) >= 3:
            build_house(m, b, chimneys)
    build_ground(m, area, unary_union([p for p in houses if p.is_valid]))
    cells = []
    for (cx, cy), secs in sorted(m.cells.items()):
        cells.append({"name": f"Cell_{cx}_{cy}",
                      "sections": [{"mat": mat, **s} for mat, s in sorted(secs.items()) if s["idx"]]})
    return {"version": 1, "area": area["area"], "cell_cm": CELL, "cells": cells, "view": view_point(area)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--area", default="walmer_road")
    a = ap.parse_args()
    with open(os.path.join(ROOT, "unreal", "Data", f"{a.area}.json")) as f:
        area = json.load(f)
    out = build(area)
    path = os.path.join(ROOT, "unreal", "Saved", "Area", f"{a.area}.mesh.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(out, f, separators=(",", ":"))
    tris = sum(len(s["idx"]) // 3 for c in out["cells"] for s in c["sections"])
    print(f"{path}: {len(out['cells'])} cells, {tris} triangles ({os.path.getsize(path) // 1024} KB)")


if __name__ == "__main__":
    main()
