"""Build the Pompey map from OpenStreetMap data.

    python build_map.py OUT_DIR tile1.osm tile2.osm ...      (or one .pbf / Overpass .json)

Writes:
    OUT_DIR/assets/map/tiles/X_Z.tile   one glTF binary per 400 m tile: ground, walls, roofs
    OUT_DIR/assets/map/tiles/floor.tile the whole island's ground as one flat collision mesh
    OUT_DIR/assets/map/tiles/decks.tile the flyovers, bridges and ramps (heights.py), with collision
    OUT_DIR/data/pompey.json            roads, walking graph, lamps, POIs, landmarks, story plots

The map is the whole of Portsea Island at real scale, plus the bridges off it. The game
streams the tiles near you (scripts/map_streamer.gd). The .tile files are gzipped .glb; the
extension stops Godot importing hundreds of them in the editor.
Each house's look comes from the housing-style zones (zones.py, data/housing_zones.json).
Map data (c) OpenStreetMap contributors, ODbL.
"""
import glob
import hashlib
import gzip
import json
import math
import time
import os
import sys

import mapbox_earcut as earcut
import numpy as np
import shapely
from shapely.geometry import LineString, MultiLineString, MultiPolygon, Point, Polygon, box
from shapely.ops import linemerge, polygonize, substring, unary_union

sys.path.insert(0, os.path.dirname(__file__))
from glb import Mesh, write_glb  # noqa: E402
from osm_load import load  # noqa: E402
from zones import ZONES as ZONES_PATH, classify_loaded, zone_shapes
import kit_place  # noqa: E402
from seafront import Seafront, SEA_ROADS  # noqa: E402
import seafront  # noqa: E402
import heights  # noqa: E402
from roads_cfg import RAIL_GRADE, Roads, parse_width  # noqa: E402
import sheds  # noqa: E402

BOX = (50.7745, -1.1165, 50.8480, -1.0215)   # south, west, north, east: Portsea Island
LAT0, LON0 = 50.791, -1.084
SQUASH = 1.0
CHUNK = 400.0          # tile size: one streamed file each
PAVE_H = 0.06          # kerb height: low enough to walk up without jumping
PAVE_W = 1.8           # pavement kept clear of buildings beside each road
SEA_WALL_DEPTH = 4.0   # the sea wall's face goes down past the sea (SEA_LEVEL) to the seabed
SEA_LEVEL = -2.0       # mid tide, two metres below the prom (world_builder.gd/landmarks.gd match)
# The beach, by distance d (m) out from the sea wall: shingle banked against the wall, a
# berm, then a steep shingle face down into the sea, flattening off underwater.
BEACH_WALL_Y = -0.9    # shingle at the foot of the wall
BEACH_BERM_Y = -0.7    # the top of the berm...
BEACH_BERM_D = 6.0     # ...this far out
BEACH_GRADE = 1.0 / 8.0
BEACH_BOTTOM = -3.8
BEACH_CELL = 4.0       # grid the sloped part's cut into

# Carriageway widths (kerb to kerb) when nothing better is known: OSM's width tag, or
# its lanes at data/roads.json's lane width, or for the streets the gap between the
# houses either side (gap_width below).
ROAD_W = {
    "motorway": 10.0, "trunk": 9.0, "primary": 8.5, "secondary": 7.5, "tertiary": 7.0,
    "motorway_link": 6.0, "trunk_link": 6.0, "primary_link": 6.0, "secondary_link": 6.0, "tertiary_link": 6.0,
    "unclassified": 6.0, "residential": 6.0, "living_street": 5.0, "service": 4.0, "road": 6.0,
}
GAP_ROADS = {"residential", "unclassified", "living_street", "tertiary"}
GAP_K = 0.46           # carriageway / building line to building line, on a terraced street
GAP_MIN, GAP_MAX = 5.0, 8.0
SIDEWALK_W = 2.0       # a pavement, kerb to back (only matters on bridges, and to tell sides apart)
BARRIER_OFF = 0.7      # crash barrier this far out from the carriageway's edge
WALK_W = {"pedestrian": 5.0, "footway": 2.0, "path": 2.0, "steps": 2.0, "cycleway": 2.5}
GREEN = {
    "leisure": {"park", "garden", "common", "recreation_ground", "pitch", "playground", "golf_course",
                "nature_reserve", "dog_park", "miniature_golf"},
    "landuse": {"grass", "recreation_ground", "meadow", "village_green", "cemetery", "allotments",
                "greenfield", "flowerbed"},
    "natural": {"grassland", "scrub", "wood", "heath"},
}
# Land we never fill with made-up terraces.
NO_FILL = {
    "landuse": {"industrial", "commercial", "retail", "railway", "cemetery", "grass", "recreation_ground",
                "military", "construction", "brownfield", "religious", "allotments", "garages"},
    "leisure": {"park", "pitch", "stadium", "sports_centre", "playground", "garden", "common",
                "recreation_ground", "golf_course", "marina", "swimming_pool"},
    "amenity": {"school", "parking", "college", "hospital", "university", "place_of_worship", "fuel",
                "grave_yard", "bus_station", "kindergarten", "community_centre", "library"},
    "natural": {"water", "beach", "scrub", "wood", "grassland"},
}
FILL_FRONT = 4.8    # made-up terraced house frontage (m)
FILL_DEPTH = 8.5
DEBUG_FILL = [] if os.environ.get("DEBUG_FILL") else None
GARDEN = 2.2        # front garden between pavement and house on quiet streets

# Housing styles (zones.py): storeys when OSM doesn't say, and odds of brick (vs render),
# of a bay window, and of that bay going up both floors.
STYLE_STOREYS = {"flat_terrace": 2, "bay_terrace": 2, "interwar": 2, "owen_villa": 3, "large_villa": 3,
                 "seafront": 4, "old_town": 3, "council": 3, "modern": 2, "shopfront": 3, "city_centre": 4,
                 "naval": 3, "slab": 6, "tower": 12}
STOREY_H = {"flat_terrace": 2.8, "bay_terrace": 3.0, "interwar": 2.7, "owen_villa": 3.3, "large_villa": 3.2,
            "seafront": 3.3, "old_town": 3.0, "council": 2.7, "modern": 2.6, "shopfront": 3.1, "slab": 2.7,
            "tower": 2.7}
BRICK_P = {"flat_terrace": 0.75, "bay_terrace": 0.55, "interwar": 0.35, "owen_villa": 0.05, "large_villa": 0.85,
           "seafront": 0.25, "old_town": 0.5, "council": 0.85, "slab": 0.8, "tower": 0.35, "modern": 0.85,
           "shopfront": 0.6, "naval": 0.95}
BAY_P = {"flat_terrace": 0.4, "bay_terrace": 0.95, "interwar": 0.9, "large_villa": 0.8, "seafront": 0.7,
         "owen_villa": 0.25, "old_town": 0.1, "council": 0.0, "modern": 0.1}
TWO_STOREY_BAY = {"flat_terrace": 0.0, "bay_terrace": 0.9, "interwar": 0.85, "large_villa": 0.8, "seafront": 0.9,
                  "owen_villa": 0.5}
HOUSEISH = {"yes", "house", "terrace", "residential", "semidetached_house", "detached", "semi", "apartments",
            "flats", "dormitory"}

LANDMARKS = {   # lat, lon fallbacks; refined from OSM names where possible
    "spinnaker": (50.79553, -1.10856),
    "fratton_park": (50.79637, -1.06391),
    "southsea_castle": (50.77826, -1.08886),
    "south_parade_pier": (50.78140, -1.06730),
    "clarence_pier": (50.78590, -1.09950),
    "fratton_station": (50.79629, -1.07390),
}

COS0 = math.cos(math.radians(LAT0))
RC = Roads()


def sidewalks(t, spec):
    """Pavement width (left, right of the way's direction): OSM's sidewalk tags if it has
    them, else data/roads.json's default for the road. "separate" (drawn as its own
    footway) and "no" both mean none alongside."""
    def yes(v):
        return v in ("yes", "both")
    v = t.get("sidewalk")
    if v is None and "sidewalk:both" in t:
        v = "both" if yes(t["sidewalk:both"]) else "no"
    if v is None and ("sidewalk:left" in t or "sidewalk:right" in t):
        return (SIDEWALK_W if yes(t.get("sidewalk:left")) else 0.0, SIDEWALK_W if yes(t.get("sidewalk:right")) else 0.0)
    if v is None:
        v = spec.get("sidewalk", "both")
    return {"both": (SIDEWALK_W, SIDEWALK_W), "left": (SIDEWALK_W, 0.0), "right": (0.0, SIDEWALK_W),
            "yes": (SIDEWALK_W, SIDEWALK_W)}.get(v, (0.0, 0.0))


OLD_SQUASH = 0.6     # a few spots below were measured on the old 60% map


def old(x, z):
    return (x / OLD_SQUASH * SQUASH, z / OLD_SQUASH * SQUASH)


def proj(lon, lat):
    return ((lon - LON0) * COS0 * 111320.0 * SQUASH, -(lat - LAT0) * 110574.0 * SQUASH)


def proj_all(coords):
    return [proj(lon, lat) for lon, lat in coords]


def h01(*parts):
    d = hashlib.md5(("|".join(str(p) for p in parts)).encode()).digest()
    return int.from_bytes(d[:4], "little") / 2**32


def polys_of(g):
    if g is None or g.is_empty:
        return []
    if isinstance(g, Polygon):
        return [g]
    if isinstance(g, MultiPolygon):
        return list(g.geoms)
    if hasattr(g, "geoms"):
        out = []
        for x in g.geoms:
            out += polys_of(x)
        return out
    return []


def gzip_in_place(path):
    """Tiles are stored gzipped (about 4.5x smaller); the game unzips them as it loads."""
    import gzip
    raw = open(path, "rb").read()
    with open(path, "wb") as f:
        f.write(gzip.compress(raw, 9, mtime=0))


def clip(geom, cb):
    """geom inside the box cb, quickly: clip_by_rect is linear, intersection with a
    whole-island polygon per tile is not. Tidied with buffer(0) since clipping can leave
    slivers that touch themselves."""
    x0, z0, x1, z1 = cb.bounds
    try:
        g = shapely.clip_by_rect(geom, x0, z0, x1, z1)
    except shapely.errors.GEOSException:
        return geom.intersection(cb)      # clip_by_rect can make a degenerate ring; do it the slow way
    return g if g.is_valid else g.buffer(0)


def lines_of(g):
    if g.is_empty:
        return []
    if g.geom_type == "LineString":
        return [g]
    return [x for x in getattr(g, "geoms", []) if x.geom_type == "LineString"]


def to_poly(ring):
    if len(ring) < 4:
        return None
    p = Polygon(ring)
    if not p.is_valid:
        p = p.buffer(0)
    return p if not p.is_empty else None


# ---------------------------------------------------------------- mesh helpers

def fix_winding(pos, idx, nrm):
    """Make every triangle counter-clockwise seen from its normal's side (glTF front face)."""
    t = idx.reshape(-1, 3)
    a, b, c = pos[t[:, 0]], pos[t[:, 1]], pos[t[:, 2]]
    face = np.cross(b - a, c - a)
    flip = (face * nrm[t[:, 0]]).sum(axis=1) < 0
    t[flip] = t[flip][:, [0, 2, 1]]
    return t.reshape(-1)


def add_flat(mesh, material, poly, y, uv_scale=1.0):
    """Triangulate a polygon (with holes) lying flat at height y."""
    poly = shapely.geometry.polygon.orient(poly, 1.0)
    rings = [np.asarray(poly.exterior.coords[:-1], np.float64)]
    rings += [np.asarray(r.coords[:-1], np.float64) for r in poly.interiors]
    rings = [r for r in rings if len(r) >= 3]
    if not rings:
        return
    verts = np.concatenate(rings)
    ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
    idx = earcut.triangulate_float64(verts, ends).astype(np.int64)
    if len(idx) == 0:
        return
    pos = np.column_stack([verts[:, 0], np.full(len(verts), y), verts[:, 1]])
    nrm = np.tile([0.0, 1.0, 0.0], (len(verts), 1))
    idx = fix_winding(pos, idx, nrm)
    mesh.add(material, pos, nrm, verts * uv_scale, idx)


def add_flat_h(mesh, material, poly, yfun, step=3.0):
    """Like add_flat, but each vertex at its own height yfun((x, z)): a sloping floor.
    The outline is cut into `step` m pieces first so the slope follows it."""
    poly = shapely.geometry.polygon.orient(shapely.segmentize(poly, step), 1.0)
    rings = [np.asarray(poly.exterior.coords[:-1], np.float64)]
    rings += [np.asarray(r.coords[:-1], np.float64) for r in poly.interiors]
    rings = [r for r in rings if len(r) >= 3]
    if not rings:
        return
    verts = np.concatenate(rings)
    ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
    idx = earcut.triangulate_float64(verts, ends).astype(np.int64)
    if len(idx) == 0:
        return
    pos = np.column_stack([verts[:, 0], [yfun((x, z)) for x, z in verts], verts[:, 1]])
    nrm = np.tile([0.0, 1.0, 0.0], (len(verts), 1))
    idx = fix_winding(pos, idx, nrm)
    mesh.add(material, pos, nrm, verts.copy(), idx)


def add_wall_quad(mesh, material, a, b, ya, yb, y1, normal):
    """Vertical quad from a to b (2D points), its foot at ya..yb and its top at y1."""
    L = math.dist(a, b)
    if L < 1e-3:
        return
    pos = np.array([[a[0], ya, a[1]], [b[0], yb, b[1]], [b[0], y1, b[1]], [a[0], y1, a[1]]])
    n3 = np.tile([normal[0], 0.0, normal[1]], (4, 1))
    uv0 = np.array([[0, ya], [L, yb], [L, y1], [0, y1]])
    idx = fix_winding(pos, np.array([0, 1, 2, 0, 2, 3]), n3)
    mesh.add(material, pos, n3, uv0, idx)


def add_barrier(mesh, line, step=3.2):
    """A steel crash barrier along `line`: a W-beam rail 0.45-0.75 m up (solid both
    ways) on slim posts every `step` m."""
    for seg in lines_of(line):
        pts = list(shapely.segmentize(seg, step).coords)
        for a, b in zip(pts, pts[1:]):
            L = math.dist(a, b)
            if L < 0.05:
                continue
            n = (-(b[1] - a[1]) / L, (b[0] - a[0]) / L)
            add_wall_strip(mesh, "barrier", a, b, 0.45, 0.75, n)
            add_wall_strip(mesh, "barrier", b, a, 0.45, 0.75, (-n[0], -n[1]))
            u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
            add_box(mesh, "barrier", a[0], a[1], u, 0.04, 0.05, PAVE_H, 0.7, top="barrier")


def add_bank(mesh, sf, corridor, cell=3.0):
    """Southsea Castle's grass bank (seafront.py): a sloped surface cut into grid cells,
    prom along the walk on top and on the paths, with the sea wall's face below the top."""
    area = sf.bank_area
    if area.is_empty:
        return
    area = shapely.segmentize(area, cell)
    walk = sf._coast.buffer(seafront.GLACIS_PROM).union(corridor.buffer(1.0))
    x0, z0, x1, z1 = area.bounds
    n_tri = 0
    for mat, part in (("prom", area.intersection(walk)), ("grass", area.difference(walk))):
        for poly in polys_of(part.buffer(0)):
            gx = x0
            while gx < x1:
                gz = z0
                while gz < z1:
                    box_ = shapely.box(gx, gz, gx + cell, gz + cell)
                    for q in polys_of(poly.intersection(box_)):
                        if q.area < 0.01:
                            continue
                        q = shapely.geometry.polygon.orient(q, 1.0)
                        rings = [np.asarray(q.exterior.coords[:-1], np.float64)]
                        rings += [np.asarray(r.coords[:-1], np.float64) for r in q.interiors]
                        rings = [r for r in rings if len(r) >= 3]
                        if not rings:
                            continue
                        v = np.concatenate(rings)
                        ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
                        idx = earcut.triangulate_float64(v, ends).astype(np.int64)
                        if len(idx) == 0:
                            continue
                        y = sf.bank_h(v[:, 0], v[:, 1]) + 0.02
                        pos = np.column_stack([v[:, 0], y, v[:, 1]])
                        t = idx.reshape(-1, 3)
                        fn = np.cross(pos[t[:, 2]] - pos[t[:, 0]], pos[t[:, 1]] - pos[t[:, 0]])
                        fn[fn[:, 1] < 0] *= -1
                        nrm = np.zeros_like(pos)
                        for k in range(3):
                            np.add.at(nrm, t[:, k], fn)
                        nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
                        idx = fix_winding(pos, idx, nrm)
                        mesh.add(mat, pos, nrm, v.copy(), idx)
                        n_tri += len(idx) // 3
                    gz += cell
                gx += cell
    # The faces where the bank stands above the ground: down from the edge of the top.
    n_wall, top = 0, 0.0
    for poly in polys_of(area):
        ring = shapely.geometry.polygon.orient(poly, 1.0).exterior
        c = np.asarray(ring.coords)
        hs = sf.bank_h(c[:, 0], c[:, 1]) + 0.02
        top = max(top, float(hs.max()))
        for i in range(len(c) - 1):
            if max(hs[i], hs[i + 1]) < 0.06:
                continue
            a, b = c[i], c[i + 1]
            d = b - a
            L = math.hypot(*d)
            if L < 1e-3:
                continue
            out = (d[1] / L, -d[0] / L)       # outward, for a counter-clockwise ring
            pos = np.array([[a[0], -0.6, a[1]], [b[0], -0.6, b[1]], [b[0], hs[i + 1], b[1]], [a[0], hs[i], a[1]]])
            n3 = np.tile([out[0], 0.0, out[1]], (4, 1))
            uv0 = np.array([[0, -0.6], [L, -0.6], [L, hs[i + 1]], [0, hs[i]]])
            mesh.add("seawall", pos, n3, uv0, fix_winding(pos, np.array([0, 1, 2, 0, 2, 3]), n3))
            n_wall += 1
    print(f"castle bank: {area.area / 1e4:.2f} ha, {n_tri} triangles, {n_wall} wall quads, top {top:.1f} m")


def beach_y(d):
    """Height of the beach (numpy array of distances out from the sea wall)."""
    d = np.asarray(d, float)
    k = np.clip(d / BEACH_BERM_D, 0.0, 1.0)
    up = BEACH_WALL_Y + (BEACH_BERM_Y - BEACH_WALL_Y) * k * (2.0 - k)
    down = BEACH_BERM_Y - np.maximum(d - BEACH_BERM_D, 0.0) * BEACH_GRADE
    y = np.where(d < BEACH_BERM_D, up, down)
    return np.maximum(y, BEACH_BOTTOM)


BEACH_SLOPE_D = BEACH_BERM_D + (BEACH_BERM_Y - BEACH_BOTTOM) / BEACH_GRADE   # where it reaches the bottom


def add_beach(mesh, beach, wall_lines, cell=BEACH_CELL):
    """The beach in one chunk: sloped near the wall, flat on the seabed beyond. Wet
    (darker, through vertex colour) round the waterline."""
    if beach.is_empty:
        return
    near = beach.intersection(wall_lines.buffer(BEACH_SLOPE_D)) if not wall_lines.is_empty else Polygon()
    far = beach.difference(near) if not near.is_empty else beach
    for p in polys_of(far.buffer(0)):
        if p.area > 0.05:
            add_flat(mesh, "beach", p, BEACH_BOTTOM)
    if near.is_empty:
        return
    x0, z0, x1, z1 = near.bounds
    xs = np.arange(math.floor(x0 / cell) * cell, x1, cell)
    zs = np.arange(math.floor(z0 / cell) * cell, z1, cell)
    if not len(xs) or not len(zs):
        return
    gx, gz = np.meshgrid(xs, zs)
    boxes = shapely.box(gx.ravel(), gz.ravel(), gx.ravel() + cell, gz.ravel() + cell)
    near = shapely.segmentize(near.buffer(0), cell)
    shapely.prepare(near)
    boxes = boxes[shapely.intersects(near, boxes)]
    pieces = shapely.intersection(near, boxes)
    P, N, U, C, I, base = [], [], [], [], [], 0
    for g in pieces:
        for q in polys_of(g):
            if q.area < 0.01:
                continue
            q = shapely.geometry.polygon.orient(q, 1.0)
            rings = [np.asarray(q.exterior.coords[:-1], np.float64)]
            rings += [np.asarray(r.coords[:-1], np.float64) for r in q.interiors]
            rings = [r for r in rings if len(r) >= 3]
            if not rings:
                continue
            v = np.concatenate(rings)
            ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
            idx = earcut.triangulate_float64(v, ends).astype(np.int64)
            if len(idx) == 0:
                continue
            P.append(v)
            I.append(idx + base)
            base += len(v)
    if not P:
        return
    v = np.concatenate(P)
    idx = np.concatenate(I)
    d = shapely.distance(shapely.points(v[:, 0], v[:, 1]), wall_lines)
    y = beach_y(d)
    pos = np.column_stack([v[:, 0], y, v[:, 1]])
    t = idx.reshape(-1, 3)
    fn = np.cross(pos[t[:, 2]] - pos[t[:, 0]], pos[t[:, 1]] - pos[t[:, 0]])
    fn[fn[:, 1] < 0] *= -1
    nrm = np.zeros_like(pos)
    for k in range(3):
        np.add.at(nrm, t[:, k], fn)
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
    # Wet shingle: dark from just above the waterline down.
    wet = np.clip((SEA_LEVEL + 0.6 - y) / 0.5, 0.0, 1.0)
    shade = 1.0 - 0.42 * wet
    col = np.column_stack([shade, shade, shade * 0.97, np.ones_like(shade)])
    idx = fix_winding(pos, idx, nrm)
    mesh.add("beach", pos, nrm, v.copy(), idx, col=col)


def add_wall_strip(mesh, material, a, b, y0, y1, normal, uv1=None, col=None):
    """Vertical quad from a to b (2D points), y0..y1, facing `normal` (2D)."""
    L = math.dist(a, b)
    if L < 1e-3:
        return
    pos = np.array([[a[0], y0, a[1]], [b[0], y0, b[1]], [b[0], y1, b[1]], [a[0], y1, a[1]]])
    n3 = np.tile([normal[0], 0.0, normal[1]], (4, 1))
    uv0 = np.array([[0, y0], [L, y0], [L, y1], [0, y1]])
    idx = fix_winding(pos, np.array([0, 1, 2, 0, 2, 3]), n3)
    mesh.add(material, pos, n3, uv0, idx,
             uv1=None if uv1 is None else np.tile(uv1, (4, 1)),
             col=None if col is None else np.tile(col, (4, 1)))


def add_box(mesh, material, cx, cz, u, hu, hv, y0, y1, uv1=None, col=None, top="roof_flat"):
    """Upright box centred on (cx, cz): half-sizes hu along unit vector u, hv across it."""
    v = (-u[1], u[0])
    pts = [(cx - u[0] * hu - v[0] * hv, cz - u[1] * hu - v[1] * hv),
           (cx + u[0] * hu - v[0] * hv, cz + u[1] * hu - v[1] * hv),
           (cx + u[0] * hu + v[0] * hv, cz + u[1] * hu + v[1] * hv),
           (cx - u[0] * hu + v[0] * hv, cz - u[1] * hu + v[1] * hv)]
    ring = Polygon(pts)
    ring = shapely.geometry.polygon.orient(ring, 1.0)
    c = list(ring.exterior.coords)
    for i in range(4):
        a, b = c[i], c[i + 1]
        L = math.dist(a, b)
        n = ((b[1] - a[1]) / L, -(b[0] - a[0]) / L)
        add_wall_strip(mesh, material, a, b, y0, y1, n,
                       uv1=None if uv1 is None else [L, uv1], col=col)
    if top:
        add_flat(mesh, top, ring, y1)


def ring_segments(ring):
    c = list(ring.coords)
    return [(c[i], c[i + 1]) for i in range(len(c) - 1)]


# ---------------------------------------------------------------- minimap

MINIMAP_PPM = 0.6    # pixels per metre in pompey_minimap.png


def draw_minimap(path, bounds, layers, land_colour):
    """Rasterise map layers to a PNG (drawn 2x then shrunk, for smooth edges).
    layers: (colour, geometry, hole colour or None). Image x = east, y = south."""
    from PIL import Image, ImageDraw
    x0, z0, x1, z1 = bounds
    ss = 2
    k = MINIMAP_PPM * ss
    w, h = int(math.ceil((x1 - x0) * k)), int(math.ceil((z1 - z0) * k))
    img = Image.new("RGB", (w, h), (34, 52, 64))
    d = ImageDraw.Draw(img)

    def px(coords):
        return [((x - x0) * k, (z - z0) * k) for x, z in coords]

    for i, (colour, geom, hole) in enumerate(layers):
        if geom is None or geom.is_empty:
            continue
        # The first layer is the land: everything outside it stays sea.
        fill = land_colour if i == 0 else colour
        for p in polys_of(geom):
            if len(p.exterior.coords) >= 3:
                d.polygon(px(p.exterior.coords), fill=fill)
            for r in p.interiors:
                if len(r.coords) >= 3:
                    d.polygon(px(r.coords), fill=hole if hole is not None else land_colour)
    img = img.resize((w // ss, h // ss), Image.LANCZOS)
    img.quantize(64, method=Image.Quantize.MEDIANCUT).save(path, optimize=True)  # ~1.8 MB not 5


# ---------------------------------------------------------------- the build

def ue_building(t, p, src, kind, style, hgt, levels, osm_given, brick, seed, made_up, gunwharf, shed,
                party_wall, facing_road):
    """One building for the Unreal rebuild: outline, height, style, and what each wall faces.

    Each wall (ring[i] to ring[i + 1]) gets "p" for a party wall (another building right behind it),
    the type of road it fronts ("primary", "residential"...), or "" for a side or back wall.
    The ring is counter-clockwise in x/z, closed implicitly."""
    ring = list(p.exterior.coords)[:-1]
    walls = []
    for i, a in enumerate(ring):
        b = ring[(i + 1) % len(ring)]
        L = math.dist(a, b)
        if L < 0.05:
            walls.append("")
            continue
        n = ((b[1] - a[1]) / L, -(b[0] - a[0]) / L)
        if L > 0.3 and party_wall(a, b, n):
            walls.append("p")
            continue
        road = facing_road(a, b, n) if L > 2.0 else None
        walls.append(road["t"] if road is not None else "")
    rec = {"id": src, "kind": kind, "style": style, "h": round(hgt, 2), "brick": brick, "seed": seed,
           "ring": [[round(x, 2), round(z, 2)] for x, z in ring], "walls": walls}
    if levels is not None:
        rec["levels"] = levels
    if osm_given:
        rec["osm_height"] = True
    if made_up:
        rec["made_up"] = True
    if gunwharf:
        rec["gunwharf"] = True
    if shed:
        rec["shed"] = True
    for k in ("name", "shop", "amenity", "addr:street", "addr:housenumber"):
        if k in t:
            rec[k.replace("addr:", "")] = t[k]
    return rec


def main():
    out_dir = sys.argv[1]
    paths = sys.argv[2:]
    T0 = time.time()
    ways, areas, nodes = load(paths, BOX)
    print(f"loaded {len(ways)} ways, {len(areas)} areas, {len(nodes)} nodes")
    styled = {id(b["ring"]): b for b in classify_loaded(ways, areas, nodes)[1]}
    print(f"{len(styled)} buildings styled from the housing zones")

    x0, z1 = proj(BOX[1], BOX[0])
    x1, z0 = proj(BOX[3], BOX[2])
    bounds = box(x0, z0, x1, z1)
    print(f"map is {x1 - x0:.0f} x {z1 - z0:.0f} m")

    # ---- buildings first pass (used to tell land from sea)
    raw_buildings, raw_style = [], []
    for w in ways:
        t = w["tags"]
        if "building" in t and t["building"] not in ("no", "roof", "construction") and w["closed"]:
            p = to_poly(proj_all(w["coords"]))
            if p is not None:
                raw_buildings.append((t, p))
                raw_style.append(styled.get(id(w["coords"])))
    for a in areas:
        t = a["tags"]
        if "building" in t and t["building"] not in ("no", "roof"):
            for ring in a["rings"]:
                p = to_poly(proj_all(ring))
                if p is not None:
                    raw_buildings.append((t, p))
                    raw_style.append(styled.get(id(ring)))
    # Made-up houses (below) copy the style of the nearest real house.
    house_styles = {"flat_terrace", "bay_terrace", "interwar", "owen_villa", "large_villa", "council", "modern",
                    "old_town", "seafront"}
    style_pts = [(raw_buildings[i][1].centroid, st["style"]) for i, st in enumerate(raw_style)
                 if st and st["style"] in house_styles]
    style_tree = shapely.STRtree([pt for pt, _ in style_pts])

    def style_near(p):
        if not style_pts:
            return "flat_terrace"
        return style_pts[int(style_tree.nearest(p.centroid))][1]

    # ---- land: cut the box up with the coastline, keep the faces full of buildings
    coast = [LineString(proj_all(w["coords"])) for w in ways if w["tags"].get("natural") == "coastline"]
    land = bounds
    if coast:
        lines = unary_union([bounds.exterior] + [c.intersection(bounds.buffer(1.0)) for c in coast])
        faces = list(polygonize(lines))
        cents = np.array([p.representative_point() for _, p in raw_buildings], dtype=object)
        keep = []
        for f in faces:
            n = int(shapely.contains(f, cents).sum())
            if n >= 3 and n / max(f.area, 1.0) > 2e-5:
                keep.append(f)
        if keep:
            land = unary_union(keep)
    land = land.buffer(0)
    print(f"land {land.area / 1e6:.2f} km2 of {bounds.area / 1e6:.2f}")

    # ---- piers and beaches live outside the land polygon
    pier_polys, beach_polys = [], []
    for w in ways:
        t = w["tags"]
        if t.get("man_made") == "pier":
            pts = proj_all(w["coords"])
            if w["closed"]:
                p = to_poly(pts)
                if p is not None:
                    pier_polys.append(p)
            elif len(pts) >= 2:
                pier_polys.append(LineString(pts).buffer(3.0, cap_style="flat"))
        if t.get("natural") in ("beach", "sand", "shingle") and w["closed"]:
            p = to_poly(proj_all(w["coords"]))
            if p is not None:
                beach_polys.append(p)
    for a in areas:
        if a["tags"].get("natural") in ("beach", "sand", "shingle"):
            beach_polys += [p for p in (to_poly(proj_all(r)) for r in a["rings"]) if p is not None]
    piers = unary_union(pier_polys).intersection(bounds).difference(land) if pier_polys else Polygon()
    beach = unary_union(beach_polys).intersection(bounds).difference(land).difference(piers) if beach_polys else Polygon()

    # ---- roads
    roads, walks, parking = [], [], []
    for w in ways:
        t = w["tags"]
        hw = t.get("highway")
        if hw is None or t.get("tunnel") in ("yes", "building_passage") or t.get("area") == "yes":
            if hw in ("pedestrian",) and t.get("area") == "yes" and w["closed"]:
                p = to_poly(proj_all(w["coords"]))
                if p is not None:
                    walks.append({"poly": p})
            continue
        pts = proj_all(w["coords"])
        if len(pts) < 2:
            continue
        line = LineString(pts).simplify(0.2)
        if hw in ROAD_W:
            if hw == "service" and t.get("service") in ("parking_aisle", "drive-through"):
                continue
            spec = RC.spec(hw, t, line)
            width, src = ROAD_W[hw], "type"
            try:
                lanes = float(t.get("lanes", 0))
            except ValueError:
                lanes = 0.0
            tagged = parse_width(t.get("width"))
            if tagged and 2.5 < tagged < 30.0:
                width, src = tagged, "width"
            elif lanes > 0:
                width, src = lanes * spec.get("lane_w", 3.1) + 2 * spec.get("strip", 0.0), "lanes"
            roads.append({"line": line, "w": width, "t": hw, "n": t.get("name", ""), "refs": w.get("refs"),
                          "src": src, "oneway": t.get("oneway") in ("yes", "1", "-1") or t.get("junction") == "roundabout",
                          "sw": sidewalks(t, spec), "verge": float(spec.get("verge", 0.0)),
                          "barrier": spec.get("barrier", "none")})
        elif hw in WALK_W and t.get("footway") != "sidewalk":
            walks.append({"line": line, "w": WALK_W[hw], "t": hw, "n": t.get("name", ""), "refs": w.get("refs")})
    for w in ways:
        t = w["tags"]
        if t.get("amenity") == "parking" and w["closed"] and t.get("parking", "surface") == "surface":
            p = to_poly(proj_all(w["coords"]))
            if p is not None:
                parking.append(p)
    print(f"{len(roads)} roads, {len(walks)} walks, {len(parking)} car parks")

    # ---- streets OSM gives no width or lanes for: as wide as the gap between the
    # houses either side says (a Southsea terrace is ~16 m front to front, ~7 m of it road)
    bld_polys = [p for _, p in raw_buildings]
    bld_tree0 = shapely.STRtree(bld_polys)
    gap_ws = []
    for r in roads:
        if r["src"] != "type" or r["t"] not in GAP_ROADS or r["line"].length < 30.0:
            continue
        line, gaps, s_ = r["line"], [], 5.0
        while s_ < line.length - 5.0:
            p = line.interpolate(s_)
            q = line.interpolate(min(s_ + 1.0, line.length))
            tl = math.hypot(q.x - p.x, q.y - p.y) or 1.0
            nx, nz = -(q.y - p.y) / tl, (q.x - p.x) / tl
            ds = []
            for sd in (1.0, -1.0):
                ray = LineString([(p.x + nx * sd * 2.5, p.y + nz * sd * 2.5), (p.x + nx * sd * 16.0, p.y + nz * sd * 16.0)])
                hits = bld_tree0.query(ray, predicate="intersects")
                if len(hits) == 0:
                    break
                ds.append(min(p.distance(bld_polys[int(i)].intersection(ray)) for i in hits))
            if len(ds) == 2:
                gaps.append(ds[0] + ds[1])
            s_ += 10.0
        if len(gaps) >= 3:
            r["w"] = min(max(GAP_K * float(np.median(gaps)), GAP_MIN), GAP_MAX)
            r["src"] = "gap"
            gap_ws.append(r["w"])
    if gap_ws:
        print(f"widths from the gap between the houses: {len(gap_ws)} streets, "
              f"{np.percentile(gap_ws, 10):.1f} / {np.median(gap_ws):.1f} / {np.percentile(gap_ws, 90):.1f} m (10th / median / 90th)")
    print("width sources:", {k: sum(1 for r in roads if r["src"] == k) for k in ("width", "lanes", "gap", "type")})

    # ---- heights: the flyovers and bridges, and their ramps (heights.py)
    node_ll = {}
    for w in ways:
        for ref, ll in zip(w.get("refs") or [], w["coords"]):
            node_ll[ref] = ll
    rail_lines = [LineString(proj_all(w["coords"])) for w in ways
                  if w["tags"].get("railway") in ("rail", "light_rail") and w["tags"].get("tunnel") != "yes"]
    tags_of = {tuple(w["refs"]): w["tags"] for w in ways if w.get("refs")}

    # ---- railway cuttings (data/roads.json): the line runs below the streets, between
    # brick retaining walls where the lineside fence stands. Nothing's built in them.
    CUT_EDGE = 3.4         # as build_rail.py's FENCE_OFF: the fence stands on the lip
    cut_geom = Polygon()
    if RC.cuttings and rail_lines:
        rl = unary_union(rail_lines)
        parts = []
        for a, b, depth, half in RC.cuttings:
            L = math.dist(a, b)
            ux, uz = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            ext = depth / RAIL_GRADE * 0.9      # where the cutting's < ~10 cm deep
            band = LineString([(a[0] - ux * ext, a[1] - uz * ext), (b[0] + ux * ext, b[1] + uz * ext)]).buffer(
                half, cap_style="flat")
            parts.append(rl.intersection(band).buffer(CUT_EDGE, cap_style="flat").intersection(band))
        cut_geom = unary_union(parts).buffer(0)
        print(f"railway cuttings: {cut_geom.area:.0f} m2")
    land_prep0 = shapely.prepared.prep(land)

    def over_water(line):
        # 2: a bridge over the sea (cut out of the land), 1: over a lake or a dock, 0: neither.
        off = line.difference(land).length if not land_prep0.contains(line) else 0.0
        if off > 0.25 * line.length:
            return 2
        return 1 if any(wp.intersects(line) for wp in water_polys) else 0
    water_polys = [q for q in (to_poly(proj_all(w["coords"])) for w in ways
                               if w["closed"] and (w["tags"].get("natural") == "water" or w["tags"].get("waterway") == "dock"))
                   if q is not None]
    H = heights.solve([{"refs": x["refs"], "t": x["t"], "w": x["w"], "tags": tags_of.get(tuple(x["refs"]), {}), "n": x["n"],
                        "sw": x.get("sw")}
                       for x in roads + walks if "line" in x and x.get("refs")],
                      lambda ref: proj(*node_ll[ref]) if ref in node_ll else None, rail_lines,
                      roads=RC, over_water=over_water)

    def on_ground(x):
        """The bits of road x that are on the ground (all of it, unless it's on a deck)."""
        pr = H.profile(x.get("refs"))
        if pr is None:
            return x["line"]
        ds = np.linspace(0.0, pr.d[-1], max(2, int(pr.d[-1] / 1.0) + 1))
        hs = np.interp(ds, pr.d, pr.h)
        parts, a = [], None
        for d, hv in zip(ds, hs):
            if hv <= heights.EPS and a is None:
                a = d
            elif hv > heights.EPS and a is not None:
                parts.append((a, d))
                a = None
        if a is not None:
            parts.append((a, pr.d[-1]))
        return MultiLineString([substring(pr.line, a, b) for a, b in parts if b - a > 0.5]) if parts else LineString()

    road_surface = unary_union([on_ground(r).buffer(r["w"] / 2, quad_segs=4) for r in roads] + parking)
    road_surface = road_surface.intersection(land.union(piers)).simplify(0.05).buffer(0)
    corridor = unary_union(
        [r["line"].buffer(r["w"] / 2 + PAVE_W, quad_segs=3) for r in roads]
        + [x["line"].buffer(x["w"] / 2 + 0.3, quad_segs=2) for x in walks if "line" in x]
        + [x["poly"] for x in walks if "poly" in x] + parking)
    road_tree = shapely.STRtree([r["line"] for r in roads])

    # ---- story plots: bulldoze a bit of Pompey for our own buildings
    plots, clear, plot_roads = {}, [], {}
    # The flats are real houses on the street: nothing's bulldozed, and once the
    # kit has put the front doors in, the nearest one becomes the way in (an
    # interior below ground, through a door teleport).
    REAL_PLOTS = ("neil_flat", "kane_flat")

    def pick_road(lat, lon, types, name=None):
        x, z = proj(lon, lat)
        best, bd = None, 1e18
        for r in roads:
            if r["t"] not in types or (name and r["n"] != name) or (not name and not r["n"]):
                continue
            d = r["line"].distance(Point(x, z))
            if d < bd:
                best, bd = r, d
        if best is None and name:
            return pick_road(lat, lon, types)
        return best, Point(x, z)

    def make_plot(key, lat, lon, types, width, depth, name=None, side=None):
        if side is None:
            # Whichever side of the road has room: least road, sea or other plot in the way.
            best = None
            for sd in (1.0, -1.0):
                make_plot(key, lat, lon, types, width, depth, name, sd)
                poly = clear.pop()
                bad = poly.intersection(road_surface).area + poly.difference(land).area * 2
                bad += sum(poly.intersection(c).area for c in clear) * 4
                if best is None or bad < best[0]:
                    best = (bad, sd)
            return make_plot(key, lat, lon, types, width, depth, name, best[1])
        r, target = pick_road(lat, lon, types, name)
        line = r["line"]
        s = line.project(target)
        s = min(max(s, width), line.length - width) if line.length > 2 * width else line.length / 2
        p = line.interpolate(s)
        q = line.interpolate(min(s + 1.0, line.length))
        pp = line.interpolate(max(s - 1.0, 0.0))
        tx, tz = q.x - pp.x, q.y - pp.y
        tl = math.hypot(tx, tz) or 1.0
        tx, tz = tx / tl, tz / tl
        nx, nz = -tz * side, tx * side             # away from the road, into the plot
        off = r["w"] / 2 + PAVE_W
        ox, oz = p.x + nx * off, p.y + nz * off    # front-centre of the plot, back of pavement
        rot = math.atan2(nx, nz)                   # local +Z (depth) points away from the road
        corners = []
        for lx, lz in ((-width / 2 - 1, -0.3), (width / 2 + 1, -0.3), (width / 2 + 1, depth + 1), (-width / 2 - 1, depth + 1)):
            corners.append((ox + lx * math.cos(rot) + lz * math.sin(rot), oz - lx * math.sin(rot) + lz * math.cos(rot)))
        clear.append(Polygon(corners))
        kerb = r["w"] / 2 - 1.1
        plot_roads[key] = r
        plots[key] = {
            "x": round(ox, 2), "z": round(oz, 2), "rot": round(rot, 4), "w": width, "d": depth,
            "road": r["n"], "road_w": r["w"],
            "kerb": [round(p.x + nx * kerb, 2), round(p.y + nz * kerb, 2)],
            "kerb_rot": round(math.atan2(tx, tz), 4),
            "pave": [round(p.x + nx * (r["w"] / 2 + PAVE_W * 0.5), 2), round(p.y + nz * (r["w"] / 2 + PAVE_W * 0.5), 2)],
        }

    res = ("residential", "unclassified", "living_street")
    make_plot("neil_flat", 50.7982, -1.0688, res, 9.0, 7.0)
    clear.pop()
    make_plot("kane_flat", 50.7852, -1.0800, res, 9.0, 7.0)
    clear.pop()
    make_plot("pub", 50.7857, -1.0735, ("tertiary", "secondary", "residential", "unclassified"), 16.0, 12.0, name="Albert Road")
    make_plot("shop", 50.7990, -1.0788, ("primary", "secondary", "tertiary", "residential"), 10.0, 12.0, name="Fratton Road")
    make_plot("police", 50.7958, -1.0905, ("primary", "secondary", "tertiary", "trunk"), 18.0, 12.0, name="Winston Churchill Avenue")
    make_plot("garages", 50.7945, -1.0715, res, 28.0, 14.0)
    clear_geom = unary_union(clear)
    print("plots:", {k: (v["road"], v["x"], v["z"]) for k, v in plots.items()})

    # ---- buildings: trim to land, keep clear of roads, pavements and our plots
    blocked = corridor.union(clear_geom).union(cut_geom)
    blocked_tree = shapely.prepared.prep(blocked)
    landmarks = {k: proj(lon, lat) for k, (lat, lon) in LANDMARKS.items()}
    buildings = []
    for i, (t, p) in enumerate(raw_buildings):
        name = t.get("name", "")
        if "Spinnaker" in name:
            c = p.centroid
            landmarks["spinnaker"] = (c.x, c.y)
            continue
        if blocked_tree.intersects(p):
            p = p.difference(blocked)
        p = p.intersection(land.union(piers))
        for part in polys_of(p):
            if part.area < 3.0:
                continue
            part = part.simplify(0.1)
            if part.is_empty or part.area < 3.0:
                continue
            buildings.append((t, Polygon(part.exterior), i))
    print(f"{len(buildings)} buildings (from {len(raw_buildings)})")

    # ---- OSM's Portsmouth is patchy: plenty of terraced streets have no
    # building outlines at all. Fill empty street frontage with terraces.
    nofill = []
    for w in ways:
        t = w["tags"]
        if w["closed"] and any(t.get(k) in v for k, v in NO_FILL.items()):
            p = to_poly(proj_all(w["coords"]))
            if p is not None:
                nofill.append(p)
    for a in areas:
        if any(a["tags"].get(k) in v for k, v in NO_FILL.items()):
            nofill += [p for p in (to_poly(proj_all(r)) for r in a["rings"]) if p is not None]
    # ...nor inside the zones that aren't housing: the Dockyard, the industrial estates, the city centre.
    zcfg = json.load(open(ZONES_PATH))
    ind_land = []     # the industrial estates, for the palisade fencing (sheds.py)
    for z, g in zone_shapes(zcfg, ways):
        if z["style"] in ("naval", "industrial", "gunwharf", "city_centre", "civic"):
            for q in polys_of(g):
                nofill.append(Polygon([(x, -y) for x, y in q.exterior.coords]))
                if z["style"] == "industrial":
                    ind_land.append(nofill[-1])
    for w in ways:
        if w["closed"] and w["tags"].get("landuse") in ("industrial", "port"):
            q = to_poly(proj_all(w["coords"]))
            if q is not None:
                ind_land.append(q)
    for a in areas:
        if a["tags"].get("landuse") in ("industrial", "port"):
            ind_land += [q for q in (to_poly(proj_all(r)) for r in a["rings"]) if q is not None]
    ind_land = unary_union(ind_land).buffer(0) if ind_land else Polygon()
    # ...nor on the seafront: the Common, the prom, the gardens (data/seafront.json).
    sf = Seafront(proj, proj_all, to_poly)
    nofill += sf.no_fill()
    # ...nor in the middle of a roundabout, nor fronting the motorway, nor under a flyover.
    rings = [LineString(proj_all(w["coords"])) for w in ways
             if w["tags"].get("junction") in ("roundabout", "circular") and w["tags"].get("highway")]
    if rings:
        nofill += [f for f in polygonize(unary_union(rings)) if f.area < 40000.0]
    nofill += [r["line"].buffer(r["w"] / 2 + 25.0) for r in roads if r["t"] in heights.MOTORWAY]
    if not H.footprint.is_empty:
        nofill.append(H.footprint.buffer(8.0))
    nofill_prep = shapely.prepared.prep(unary_union(nofill).union(clear_geom)) if nofill else shapely.prepared.prep(clear_geom)
    nofill_list = [q for g in nofill for q in polys_of(g)]
    nofill_tree = shapely.STRtree(nofill_list)
    osm_tree = shapely.STRtree([p for _, p, _ in buildings])
    osm_polys = [p for _, p, _ in buildings]
    blocks = land.difference(corridor).difference(clear_geom).difference(cut_geom)
    # The seafront: anything between the last road and the sea. Never houses;
    # if OSM hasn't put anything there either, it's shingle.
    coast_geom = land.boundary.difference(bounds.exterior.buffer(1.0))
    beach_land = [unary_union(beach_polys).intersection(land)] if beach_polys else []
    green_pre = unary_union([to_poly(proj_all(w["coords"])) for w in ways if w["closed"]
                             and any(w["tags"].get(k) in v for k, v in GREEN.items())
                             and to_poly(proj_all(w["coords"])) is not None])
    filled = 0
    rng_k = 0
    garden_grass, garden_paved, garden_walls = [], [], []
    for blk in polys_of(blocks):
        if blk.area < 60.0:
            continue
        blk = shapely.geometry.polygon.orient(blk.simplify(0.8), 1.0)
        if blk.is_empty or not isinstance(blk, Polygon):
            continue
        if blk.distance(coast_geom) < 3.0:
            osm_cover = sum(osm_polys[int(i)].intersection(blk).area for i in osm_tree.query(blk))
            if osm_cover < 0.15 * blk.area and blk.intersection(green_pre).area < 0.5 * blk.area:
                beach_land.append(blk)
            continue
        storeys = 3 if h01("st", round(blk.centroid.x), round(blk.centroid.y)) < 0.15 else 2
        used = []
        for a, b in ring_segments(blk.exterior):
            L = math.dist(a, b)
            if L < 3.0:
                continue
            n = max(1, round(L / FILL_FRONT))
            ux, uz = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            ix, iz = -uz, ux                                  # inward (ring is CCW)
            # Quiet streets get front gardens; shopping streets come straight to the pavement.
            mid = Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            near = roads[int(road_tree.nearest(mid))]
            busy = near["t"] in ("primary", "secondary", "tertiary", "trunk") and near["line"].distance(mid) < near["w"] / 2 + 6
            sb = 0.0 if busy else GARDEN
            depth = sb + FILL_DEPTH
            for k in range(n):
                s0, s1 = L * k / n, L * (k + 1) / n
                pa = (a[0] + ux * s0, a[1] + uz * s0)
                pb = (a[0] + ux * s1, a[1] + uz * s1)
                quad = Polygon([pa, pb, (pb[0] + ix * depth, pb[1] + iz * depth),
                                (pa[0] + ix * depth, pa[1] + iz * depth)])
                lot = quad.intersection(blk)
                if used:
                    lot = lot.difference(unary_union(used))
                lot = max(polys_of(lot), key=lambda q: q.area, default=None)
                if lot is None or lot.area < 12.0:
                    continue
                mrr = lot.minimum_rotated_rectangle
                mc = list(mrr.exterior.coords) if isinstance(mrr, Polygon) else []
                if len(mc) < 4 or min(math.dist(mc[0], mc[1]), math.dist(mc[1], mc[2])) < 2.6:
                    continue
                c = lot.representative_point()
                if nofill_prep.contains(c):
                    continue
                # Nor on the strip between a road and a park: a lot that's mostly park isn't a house.
                if sum(nofill_list[int(i)].intersection(lot).area for i in nofill_tree.query(lot)) > 0.2 * lot.area:
                    continue
                hits = osm_tree.query(lot.buffer(0.6), predicate="intersects")
                if any(osm_polys[int(i)].intersection(lot.buffer(0.6)).area > 1.0 for i in hits):
                    continue
                used.append(lot)
                rng_k += 1
                house_poly = lot
                if sb > 0:
                    yard = Polygon([pa, pb, (pb[0] + ix * sb, pb[1] + iz * sb), (pa[0] + ix * sb, pa[1] + iz * sb)])
                    hq = Polygon([(pa[0] + ix * sb, pa[1] + iz * sb), (pb[0] + ix * sb, pb[1] + iz * sb),
                                  (pb[0] + ix * depth, pb[1] + iz * depth), (pa[0] + ix * depth, pa[1] + iz * depth)])
                    house_poly = max(polys_of(lot.intersection(hq)), key=lambda q: q.area, default=None)
                    garden = lot.intersection(yard)
                    if house_poly is None or house_poly.area < 10.0:
                        continue
                    if not garden.is_empty:
                        (garden_grass if h01("gg", rng_k) < 0.55 else garden_paved).append(garden)
                    # Low front wall or hedge along the pavement, with a gap for the gate.
                    seg = s1 - s0
                    if seg > 2.2:
                        gate = seg * (0.25 if h01("gt", rng_k) < 0.5 else 0.75)
                        hedge = 1 if h01("hg", rng_k) < 0.3 else 0
                        for g0, g1 in ((0.0, gate - 0.45), (gate + 0.45, seg)):
                            if g1 - g0 > 0.3:
                                gm = (s0 + (g0 + g1) / 2)
                                gx = a[0] + ux * gm + ix * 0.12
                                gz = a[1] + uz * gm + iz * 0.12
                                garden_walls.append([round(gx, 2), round(gz, 2), round(math.atan2(ux, uz), 3),
                                                     round(g1 - g0, 2), hedge])
                buildings.append(({"building": "terrace"},
                                  Polygon(house_poly.simplify(0.05).exterior), 1_000_000 + rng_k))
                filled += 1
    print(f"filled {filled} made-up terraced houses ({time.time() - T0:.0f} s)")
    beach_land = unary_union(beach_land).buffer(0) if beach_land else Polygon()
    # The seafront's open land: grass inland of the sea road, the prom (and shingle) beyond it.
    water_pre = unary_union([q for q in (to_poly(proj_all(w["coords"])) for w in ways
                                         if w["closed"] and w["tags"].get("natural") == "water") if q is not None])
    sf_grass, sf_prom, sf_shingle = sf.ground(
        land, roads, road_surface, corridor, blocks, coast_geom, green_pre, water_pre,
        unary_union(beach_polys).intersection(land) if beach_polys else Polygon(),
        [p for _, p, src in buildings if src < 1_000_000])
    beach_land = beach_land.difference(sf_prom).union(sf_shingle).buffer(0)
    sf_prom = sf_prom.difference(road_surface)
    print(f"seafront: {sf_grass.area / 1e4:.1f} ha grass, {sf_prom.area / 1e4:.1f} ha prom, "
          f"{sf_shingle.area / 1e4:.1f} ha shingle")
    garden_grass = unary_union(garden_grass) if garden_grass else Polygon()
    garden_paved = unary_union(garden_paved) if garden_paved else Polygon()
    print(f"{len(garden_walls)} front garden walls")
    t0 = time.time()

    # ---- ground layers
    land_all = land.union(piers)
    # OSM's coastline runs part way down the beach, so some of the shingle is "land". It all
    # slopes down from the real sea wall as one beach; solid is the land that isn't beach.
    beach_on_land = beach_land.difference(road_surface).buffer(0)
    beach_all = beach.union(beach_on_land).buffer(0)
    solid = land_all.difference(beach_on_land).buffer(0)
    pave = land.difference(road_surface).difference(beach_land).difference(sf_prom)

    # Verges: rough grass beside the roads with no pavement (the motorway, the trunk
    # road, the slip roads; data/roads.json), and the land locked inside their junctions.
    vz = []
    for r in roads:
        if r["verge"] <= 0.0:
            continue
        g = on_ground(r)
        if g.is_empty:
            continue
        for side, swv in ((1.0, r["sw"][0]), (-1.0, r["sw"][1])):
            if swv <= 0.0:
                vz.append(g.buffer(side * (r["w"] / 2 + r["verge"]), single_sided=True))
    big_lines = [r["line"] for r in roads if r["verge"] > 0.0]
    minor_tree = shapely.STRtree([r["line"] for r in roads if r["verge"] <= 0.0] or [Point(0, 0)])
    n_locked = 0
    for f in polygonize(unary_union(big_lines)) if big_lines else []:
        if f.area > 60000.0 or len(bld_tree0.query(f, predicate="intersects")) or len(minor_tree.query(f, predicate="intersects")):
            continue
        vz.append(f)
        n_locked += 1
    walk_surf = unary_union([x["line"].buffer(x["w"] / 2) for x in walks if "line" in x]
                            + [x["poly"] for x in walks if "poly" in x])
    verge = unary_union(vz).intersection(pave).difference(walk_surf).buffer(0) if vz else Polygon()
    pave = pave.difference(verge)
    print(f"verges {verge.area / 1e4:.1f} ha ({n_locked} pieces of land locked inside junctions)")
    green = []
    for w in ways:
        t = w["tags"]
        if w["closed"] and any(t.get(k) in v for k, v in GREEN.items()):
            p = to_poly(proj_all(w["coords"]))
            if p is not None:
                green.append(p)
    for a in areas:
        if any(a["tags"].get(k) in v for k, v in GREEN.items()):
            green += [p for p in (to_poly(proj_all(r)) for r in a["rings"]) if p is not None]
    green.append(sf_grass)
    green = unary_union(green).intersection(pave) if green else Polygon()
    water = []
    for w in ways:
        if w["closed"] and w["tags"].get("natural") == "water":
            p = to_poly(proj_all(w["coords"]))
            if p is not None:
                water.append(p)
    water = unary_union(water).intersection(land).difference(road_surface) if water else Polygon()
    rail = []
    for w in ways:
        t = w["tags"]
        if t.get("railway") in ("rail", "light_rail") and t.get("tunnel") != "yes" and t.get("bridge") != "yes":
            rail.append(LineString(proj_all(w["coords"])).buffer(1.7, cap_style="flat"))
        if t.get("landuse") == "railway" and w["closed"]:
            p = to_poly(proj_all(w["coords"]))
            if p is not None:
                rail.append(p)
    rail = unary_union(rail).intersection(pave).difference(green) if rail else Polygon()
    green = green.difference(water)
    print(f"ground polygons {time.time() - t0:.0f} s")

    # ---- chunked meshes
    nx_ = int(math.ceil((x1 - x0) / CHUNK))
    nz_ = int(math.ceil((z1 - z0) / CHUNK))
    ground = {}
    walls = {}
    roofs = {}

    def chunk_of(x, z):
        return (min(max(int((x - x0) // CHUNK), 0), nx_ - 1), min(max(int((z - z0) // CHUNK), 0), nz_ - 1))

    def get(d, key):
        if key not in d:
            d[key] = Mesh()
        return d[key]

    # Nothing on the ground over the railway cutting: it has its own floor and walls (below).
    if not cut_geom.is_empty:
        pave, green, water, rail, verge = (g.difference(cut_geom) for g in (pave, green, water, rail, verge))
        garden_grass, garden_paved = garden_grass.difference(cut_geom), garden_paved.difference(cut_geom)
    layers = [("road", road_surface, 0.0), ("pave", pave, PAVE_H), ("grass", green, PAVE_H + 0.02),
              ("verge", verge, PAVE_H + 0.01),
              ("water", water, PAVE_H + 0.03), ("rail", rail, PAVE_H + 0.02),
              ("grass", garden_grass, PAVE_H + 0.03), ("pave", garden_paved, PAVE_H + 0.02), ("pier", piers.difference(road_surface), PAVE_H),
              ("prom", sf_prom, PAVE_H)]
    t0 = time.time()
    for ix in range(nx_):
        for iz in range(nz_):
            cb = box(x0 + ix * CHUNK, z0 + iz * CHUNK, x0 + (ix + 1) * CHUNK, z0 + (iz + 1) * CHUNK)
            for mat, geom, y in layers:
                if geom.is_empty:
                    continue
                for p in polys_of(clip(geom, cb)):
                    if p.area > 0.05:
                        add_flat(get(ground, (ix, iz)), mat, p, y)
            if not beach_all.is_empty:
                bb = clip(beach_all, cb)
                if not bb.is_empty:
                    walls_here = solid.boundary.intersection(cb.buffer(BEACH_SLOPE_D + 5.0))
                    add_beach(get(ground, (ix, iz)), bb, walls_here)

    print(f"ground layers {time.time() - t0:.0f} s")
    # Kerbs: the edge of the road surface, facing into the road.
    land_near = shapely.prepared.prep(land_all.buffer(0.5))
    for p in polys_of(road_surface):
        for ring in [shapely.geometry.polygon.orient(p, 1.0).exterior] + list(shapely.geometry.polygon.orient(p, 1.0).interiors):
            for a, b in ring_segments(ring):
                dx, dz = b[0] - a[0], b[1] - a[1]
                L = math.hypot(dx, dz)
                if L < 1e-3:
                    continue
                mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                if not land_near.contains(Point(mid)):
                    continue
                add_wall_strip(get(ground, chunk_of(*mid)), "kerb", a, b, -0.05, PAVE_H, (-dz / L, dx / L))

    # The railway cutting: a ballast-and-cinders floor sloping down to the line's depth
    # and back, and brick retaining walls up to the lip, facing in.
    def cut_y(q):
        return -RC.rail_depth(q)
    if not cut_geom.is_empty:
        (ca, cc), (cb_, cd) = chunk_of(*cut_geom.bounds[:2]), chunk_of(*cut_geom.bounds[2:])
        for ix in range(ca, cb_ + 1):
            for iz in range(cc, cd + 1):
                cb = box(x0 + ix * CHUNK, z0 + iz * CHUNK, x0 + (ix + 1) * CHUNK, z0 + (iz + 1) * CHUNK)
                for part in polys_of(clip(cut_geom, cb)):
                    if part.area > 0.05:
                        add_flat_h(get(ground, (ix, iz)), "cess", part, cut_y)
        for p in polys_of(cut_geom):
            p = shapely.geometry.polygon.orient(shapely.segmentize(p, 3.0), 1.0)
            for ring in [p.exterior] + list(p.interiors):
                for a, b in ring_segments(ring):
                    ya, yb = cut_y(a), cut_y(b)
                    if ya > -0.03 and yb > -0.03:
                        continue
                    L = math.dist(a, b)
                    if L < 1e-3:
                        continue
                    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                    add_wall_quad(get(ground, chunk_of(*mid)), "brick", a, b, ya, yb, PAVE_H,
                                  (-(b[1] - a[1]) / L, (b[0] - a[0]) / L))

    # Crash barriers (data/roads.json): along the verge, and down the middle of a dual
    # carriageway. They drive on the left, so a one-way carriageway's verge is on its
    # left and the central reservation on its right. Broken at junctions and slip roads.
    ref_count = {}
    for r in roads:
        for ref in r["refs"] or []:
            ref_count[ref] = ref_count.get(ref, 0) + 1
    jzone = unary_union([Point(proj(*node_ll[ref])).buffer(14.0) for ref, c in ref_count.items()
                         if c >= 2 and ref in node_ll])
    no_barrier = shapely.prepared.prep(road_surface.buffer(0.25).union(jzone).union(H.footprint).union(cut_geom))
    no_barrier_g = road_surface.buffer(0.25).union(jzone).union(H.footprint).union(cut_geom)
    barrier_m = 0.0
    for r in roads:
        b = r["barrier"]
        if b not in ("edge", "median", "both"):
            continue
        g = on_ground(r)
        if g.is_empty:
            continue
        flip = -1.0 if tags_of.get(tuple(r["refs"] or ()), {}).get("oneway") == "-1" else 1.0
        if r["oneway"]:
            sides = ([1.0] if b in ("edge", "both") else []) + ([-1.0] if b in ("median", "both") else [])
        else:
            sides = [1.0, -1.0] if b in ("edge", "both") else []
        for sd in sides:
            for seg in lines_of(g):
                off = seg.offset_curve(sd * flip * (r["w"] / 2 + BARRIER_OFF))
                if off.is_empty:
                    continue
                if no_barrier.intersects(off):
                    off = off.difference(no_barrier_g)
                for piece in lines_of(off) if off.geom_type != "MultiLineString" else list(off.geoms):
                    if piece.length < 8.0:
                        continue
                    k = 0.0
                    while k < piece.length:       # ~50 m bits, so each sits in its own tile
                        bit = substring(piece, k, min(k + 50.0, piece.length))
                        if bit.length > 0.5:
                            m = bit.interpolate(0.5, normalized=True)
                            add_barrier(get(walls, chunk_of(m.x, m.y)), bit)
                        k += 50.0
                    barrier_m += piece.length
    print(f"crash barriers: {barrier_m / 1000:.1f} km")

    # Sea wall round the land, facing the water (skip the map's cut edges).
    edge = bounds.exterior.buffer(0.5)
    for p in polys_of(solid):
        p = shapely.geometry.polygon.orient(p, 1.0)
        for ring in [p.exterior] + list(p.interiors):
            for a, b in ring_segments(ring):
                mid = Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                if edge.contains(mid):
                    continue
                dx, dz = b[0] - a[0], b[1] - a[1]
                L = math.hypot(dx, dz)
                if L < 1e-3:
                    continue
                add_wall_strip(get(ground, chunk_of(mid.x, mid.y)), "seawall", a, b, -SEA_WALL_DEPTH, PAVE_H, (dz / L, -dx / L))

    # Shops: named shop/amenity points from OSM.
    SHOP_AMENITY = {"cafe", "pub", "bar", "restaurant", "fast_food", "bank", "pharmacy", "post_office",
                    "bureau_de_change", "ice_cream", "takeaway", "betting", "dentist", "doctors", "veterinary"}
    shop_pts = [Point(*proj(n["lon"], n["lat"])) for n in nodes
                if "shop" in n["tags"] or n["tags"].get("amenity") in SHOP_AMENITY]
    shop_tree = shapely.STRtree(shop_pts) if shop_pts else None
    road_prep = shapely.prepared.prep(road_surface)
    plot_kerbs = [tuple(v["kerb"]) for v in plots.values()]

    def facing_road(a, b, n):
        """The road this wall looks onto (within a few metres), or None."""
        mx, mz = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        for d in (2.6, 4.5, 6.5):
            pt = Point(mx + n[0] * d, mz + n[1] * d)
            if road_prep.contains(pt):
                return roads[int(road_tree.nearest(pt))]
        return None

    BAY_KINDS = {"house", "terrace", "residential", "yes", "semidetached_house", "detached", "semi"}
    SHOP_ROADS = {"primary", "secondary", "tertiary"}
    BAY, SHOP = 170.0 / 255.0, 85.0 / 255.0
    bins, furniture, chimneys = [], [], []
    n_bays = n_shops = n_chimneys = 0

    # Buildings.
    flat_kinds = {"apartments", "flats", "hotel", "commercial", "retail", "office", "civic", "public", "school",
                  "college", "university", "hospital", "industrial", "warehouse", "train_station",
                  "transportation", "sports_centre", "stadium", "grandstand", "supermarket", "church",
                  "cathedral", "chapel", "garage", "garages", "shed", "kiosk", "service", "toilets", "bunker"}
    n_pitched = 0

    # ---- landmarks. The game draws its own stations, piers, castle and so on
    # (scripts/landmarks.gd): their OSM outlines are taken out here and exported.
    # Gunwharf Quays keeps its outlines but is clad in glass and panels, not brick.
    named = {}
    for w in ways:
        if w["closed"] and w["tags"].get("name"):
            q = to_poly(proj_all(w["coords"]))
            if q is not None:
                named.setdefault(w["tags"]["name"], []).append((w["tags"], q))
    for a in areas:
        if a["tags"].get("name"):
            for r in a["rings"][:1]:
                q = to_poly(proj_all(r))
                if q is not None:
                    named.setdefault(a["tags"]["name"], []).append((a["tags"], q))

    def named_area(name, pred=lambda t: True):
        qs = [q for t, q in named.get(name, []) if pred(t)]
        return unary_union(qs) if qs else Polygon()

    gw_zone = named_area("Gunwharf Quays", lambda t: t.get("landuse") == "retail").buffer(4.0)
    for n in ("Blake House", "Arethusa House", "East Side Plaza"):
        gw_zone = gw_zone.union(named_area(n).buffer(1.0))
    gw_prep = shapely.prepared.prep(gw_zone) if not gw_zone.is_empty else None
    GW_HERITAGE = {"The Vulcan Building", "The Old Customs House", "The Lighthouse"}
    clarence = named_area("Clarence Pier", lambda t: "building" not in t).buffer(3.0)

    def special_of(t, p):
        kind, name, c = t.get("building", ""), t.get("name", ""), p.centroid
        if kind == "train_station":
            for k, at, r in (("harbour_station", (-1000, -395), 130), ("pns_station", (-280, -505), 70),
                             ("fratton_station", (427, -364), 60)):
                if math.dist((c.x, c.y), old(*at)) < r / OLD_SQUASH:
                    return k
        if name == "Fratton Railway Station" or (kind == "roof" and math.dist((c.x, c.y), old(427, -360)) < 14):
            return "fratton_station"
        if name == "Landing Craft LCT 7074":
            return "lct"
        if name == "Southsea Hoverport":
            return "hoverport"
        if name == "Southsea Castle":
            return "castle"
        if name == "Pyramids Centre":
            return "pyramids"
        if math.dist((c.x, c.y), old(330, 792)) < 50:
            return "south_parade_pier"
        if not clarence.is_empty and clarence.contains(c):
            return "clarence_pier"
        return None

    def rect_of(p):
        """[centre x, z, long side, short side, rot] - rot turns +z onto the long side."""
        mrr = p.minimum_rotated_rectangle
        rc = list(mrr.exterior.coords)[:4]
        e1 = (rc[1][0] - rc[0][0], rc[1][1] - rc[0][1])
        e2 = (rc[2][0] - rc[1][0], rc[2][1] - rc[1][1])
        long_, short = (e1, e2) if math.hypot(*e1) >= math.hypot(*e2) else (e2, e1)
        L1, L2 = math.hypot(*long_), math.hypot(*short)
        lv = (long_[0] / L1, long_[1] / L1)
        return [round(mrr.centroid.x, 2), round(mrr.centroid.y, 2), round(L1, 2), round(L2, 2),
                round(math.atan2(lv[0], lv[1]), 4)]

    def ring_of(p):
        return [round(v, 2) for xy in shapely.geometry.polygon.orient(p, 1.0).exterior.coords[:-1] for v in xy]

    special = {}
    for t, p, src in buildings:
        if src >= 1_000_000:
            continue
        k = special_of(t, p)
        if k is None:
            continue
        special.setdefault(k, []).append({"n": t.get("name", ""), "r": rect_of(p), "p": ring_of(p)})
    # Other things the game builds on: the memorial's enclosure, the marina, Warrior's jetty.
    extras = {}
    mem = named_area("Royal Naval War Memorial")
    if not mem.is_empty:
        extras["memorial"] = rect_of(mem)
    marina = named_area("Gunwharf Quays Marina").difference(land)
    if not marina.is_empty:
        extras["marina"] = rect_of(max(polys_of(marina), key=lambda q: q.area))
    jetty = named_area("HMS Warrior Jetty")
    if not jetty.is_empty:
        r = rect_of(jetty)
        nx2, nz2 = math.cos(r[4]), -math.sin(r[4])          # across the jetty
        for sd in (1.0, -1.0):
            off = r[3] / 2 + 7.5
            sx, sz = r[0] + nx2 * off * sd, r[1] + nz2 * off * sd
            if not land.contains(Point(sx, sz)) and not piers.contains(Point(sx, sz)):
                extras["warrior"] = [round(sx, 2), round(sz, 2), r[4]]
                break
    # Gunwharf's waterfront, for the boardwalk railings.
    gw_edge = []
    if gw_prep is not None:
        for ln in lines_of(linemerge(land.boundary.intersection(gw_zone.buffer(10.0)))):
            if ln.length > 4.0:
                gw_edge.append([round(v, 2) for xy in ln.simplify(0.5).coords for v in xy])
    extras["gw_edge"] = gw_edge
    if not clarence.is_empty:
        extras["clarence"] = rect_of(named_area("Clarence Pier", lambda t: "building" not in t))
    # A timber boardwalk along Gunwharf's waterfront.
    if gw_prep is not None and not gw_zone.is_empty:
        deck = land.boundary.buffer(4.0).intersection(land).intersection(gw_zone).difference(road_surface)
        deck = deck.difference(unary_union([p for _, p, _ in buildings]).buffer(0.5))
        for ix in range(nx_):
            for iz in range(nz_):
                cb = box(x0 + ix * CHUNK, z0 + iz * CHUNK, x0 + (ix + 1) * CHUNK, z0 + (iz + 1) * CHUNK)
                for q in polys_of(clip(deck, cb)):
                    if q.area > 0.5:
                        add_flat(get(ground, (ix, iz)), "pier", q, PAVE_H + 0.035)
    # The marina: a pontoon spine with fingers, yachts in the berths (only on open water).
    fingers, yachts = [], []
    if "marina" in extras:
        mcx, mcz, mL, mW, mrot = extras["marina"]
        open_water = shapely.prepared.prep(named_area("Gunwharf Quays Marina").difference(land.buffer(2.0)).difference(piers.buffer(1.0)))
        az, ax = (math.sin(mrot), math.cos(mrot)), (math.cos(mrot), -math.sin(mrot))

        def at(lx, lz):
            return (mcx + ax[0] * lx + az[0] * lz, mcz + ax[1] * lx + az[1] * lz)

        for spine_x in (-mW * 0.22, mW * 0.22):
            zs = [z_ for z_ in np.arange(-mL / 2 + 4, mL / 2 - 4, 1.0) if open_water.contains(Point(*at(spine_x, z_)))]
            if len(zs) < 8:
                continue
            za, zb = zs[0], zs[-1]
            c = at(spine_x, (za + zb) / 2)
            fingers.append([round(c[0], 2), round(c[1], 2), round(zb - za, 2), 2.2, mrot])
            k = 0
            for z_ in np.arange(za + 2.0, zb - 1.0, 6.0):
                for sd in (-1.0, 1.0):
                    fc = at(spine_x + sd * 5.1, z_)
                    if open_water.contains(Point(*fc)) and open_water.contains(Point(*at(spine_x + sd * 9.5, z_))):
                        fingers.append([round(fc[0], 2), round(fc[1], 2), 8.0, 0.8, round(mrot + math.pi / 2, 4)])
                        yc = at(spine_x + sd * 5.6, z_ + 3.0)
                        if h01("yacht", k, sd) < 0.8 and open_water.contains(Point(*yc)):
                            yachts.append([round(yc[0], 2), round(yc[1], 2),
                                           round(mrot + (math.pi / 2 if sd > 0 else -math.pi / 2), 4),
                                           round(7.5 + h01("yl", k, sd) * 4.0, 2), int(h01("yc", k, sd) * 4)])
                k += 1
    extras["fingers"] = fingers
    extras["yachts"] = yachts
    print(f"marina: {len(fingers)} pontoons, {len(yachts)} yachts")
    special_src = set()
    special_polys = []
    for t, p, src in buildings:
        if src < 1_000_000 and special_of(t, p) is not None:
            special_src.add(id(p))
            special_polys.append(p)
    buildings = [b for b in buildings if id(b[1]) not in special_src]
    # Beach huts and seafront shelters: the game builds those (landmarks.gd), not the wall mesher.
    sf_huts, sf_shelters, keep = [], [], []
    for t, p, src in buildings:
        if src < 1_000_000 and (Seafront.is_hut(t) or sf.is_hut_row(t)):
            sf_huts.append(rect_of(p))
        elif src < 1_000_000 and Seafront.is_shelter(t) and sf.open_prep.contains(p.centroid):
            sf_shelters.append(rect_of(p))
        else:
            keep.append((t, p, src))
    buildings = keep
    print(f"seafront: {len(sf_huts)} beach hut rows, {len(sf_shelters)} shelters")
    print("landmark outlines:", {k: len(v) for k, v in special.items()})
    gw_named = {}
    for t, p, src in buildings:
        if t.get("name") in GW_HERITAGE:
            gw_named[t["name"]] = rect_of(p)
    n_modern = 0
    # OSM has Gunwharf's outlet shops as one 100 m block; really they're rows of
    # shops along open-air streets. Cut streets through anything that big.
    cut = []
    for t, p, src in buildings:
        c = p.centroid
        if gw_prep is not None and src < 1_000_000 and p.area > 3000.0 and gw_prep.contains(c):
            cx_, cz_, L1, L2, rot = rect_of(p)
            u, v = (math.sin(rot), math.cos(rot)), (math.cos(rot), -math.sin(rot))
            strips = []
            for a0, a1, b0, b1 in ((-L1, L1, -5.0, 5.0), (-L1 * 0.28 - 5, -L1 * 0.28 + 5, -L2, L2),
                                   (L1 * 0.28 - 5, L1 * 0.28 + 5, -L2, L2)):
                strips.append(Polygon([(cx_ + u[0] * a + v[0] * b, cz_ + u[1] * a + v[1] * b)
                                       for a, b in ((a0, b0), (a1, b0), (a1, b1), (a0, b1))]))
            for k, q in enumerate(polys_of(p.difference(unary_union(strips)))):
                if q.area > 20.0:
                    cut.append((t, Polygon(q.exterior), src * 10 + k))
        else:
            cut.append((t, p, src))
    buildings = cut

    # The house kit (tools/kit), and which walls are party walls (another
    # building right behind them), so nothing gets stuck on those.
    kit = kit_place.Kit()
    bpolys = [p for _, p, _ in buildings]
    btree = shapely.STRtree(bpolys)
    shed = sheds.Builder(add_wall_strip, add_flat, fix_winding, road_prep, btree, bpolys,
                         shapely.prepared.prep(land))

    # Front garden walls and hedges, as kit parts (props.gd gives them collision).
    for k, (gx, gz, ang, glen, hedge) in enumerate(garden_walls):
        kit.garden_wall(chunk_of(gx, gz), gx, gz, ang, glen, hedge, k)

    def party_wall(a, b, n, me):
        pt = Point((a[0] + b[0]) / 2 + n[0] * 0.35, (a[1] + b[1]) / 2 + n[1] * 0.35)
        return any(int(j) != me for j in btree.query(pt, predicate="intersects"))

    ue_buildings = []      # the same buildings as data, for the Unreal rebuild (tools/ue)
    for bi, (t, p, src) in enumerate(buildings):
        kind = t.get("building", "yes")
        levels = None
        try:
            levels = float(t.get("building:levels", "").split(";")[0])
        except ValueError:
            pass
        hgt = None
        try:
            hgt = float(t.get("height", "").replace("m", "").strip())
        except ValueError:
            pass
        real = sf.building(t.get("name", "")) if src < 1_000_000 else None
        if real is not None:      # the big seafront blocks and hotels, from Street View
            levels, hgt = float(real["levels"]), None
        info = raw_style[src] if src < len(raw_style) else None
        st = info["style"] if info else (style_near(p) if src >= 1_000_000 else "civic")
        osm_given = levels is not None or hgt is not None
        if real is not None:
            st = "seafront"
        if st in ("tower", "slab") and info and info.get("levels"):
            levels, hgt, osm_given = float(info["levels"]), None, True
        if not osm_given and kind in HOUSEISH and st in STYLE_STOREYS:
            levels = STYLE_STOREYS[st]
            if st in ("flat_terrace", "bay_terrace", "modern") and h01("st3", src) < 0.08:
                levels += 1
        if hgt is None:
            if levels is None:
                levels = {"apartments": 4, "flats": 4, "hotel": 4, "commercial": 3, "retail": 2, "office": 3,
                          "civic": 3, "public": 3, "school": 2, "college": 3, "university": 3, "hospital": 4,
                          "supermarket": 2}.get(kind)
            if levels is not None:
                hgt = levels * STOREY_H.get(st, 2.8) + 0.5
            else:
                hgt = {"church": 11.0, "cathedral": 16.0, "chapel": 8.0, "industrial": 8.0, "warehouse": 8.0,
                       "train_station": 8.0, "transportation": 6.0, "sports_centre": 9.0, "stadium": 10.0,
                       "grandstand": 10.0, "garage": 2.6, "garages": 2.6, "shed": 2.4, "hut": 2.4,
                       "kiosk": 2.8, "service": 3.0, "toilets": 3.0, "bunker": 3.0}.get(kind, 6.1)
        hgt = min(hgt, 80.0) + PAVE_H
        seed = h01("b", src)
        brick = 1.0 if (seed * 7.31) % 1.0 < BRICK_P.get(st, 0.62) else 0.0
        if real is not None and "brick" in real:
            brick = float(real["brick"])
        lit = 0.08 + 0.3 * ((seed * 13.7) % 1.0)
        storey = kit_place.storey_of(kit_place.storey_code(STOREY_H.get(st, 2.8)))
        seed_byte = int(round(seed * 255))
        col = kit_place.wall_colour(seed, brick, lit, 3, 0, 0, storey)     # gables and parapets
        spec = kit_place.Spec(st, brick, seed_byte, src)
        p = shapely.geometry.polygon.orient(p, 1.0)
        c = p.centroid
        key = chunk_of(c.x, c.y)
        wm = get(walls, key)
        made_up = src >= 1_000_000
        ue_buildings.append(ue_building(t, p, src, kind, st, hgt, levels, osm_given, brick, seed_byte, made_up,
                                        gw_prep is not None and not made_up and gw_prep.contains(c)
                                        and t.get("name") not in GW_HERITAGE,
                                        sheds.is_shed(st, kind, levels if osm_given else None, p),
                                        lambda a, b, n: party_wall(a, b, n, bi), facing_road))
        if gw_prep is not None and not made_up and gw_prep.contains(c) and t.get("name") not in GW_HERITAGE:
            # Gunwharf: 0 glass, 1 white panels and ribbon windows, 2 shops, 3 the Lipstick.
            name = t.get("name", "")
            if "East Side Plaza" in name:
                style, hgt = 3, 101.0
            elif kind in ("apartments", "residential", "flats"):
                style = 1
            elif hgt > 18.0:
                style = 0
            else:
                style, hgt = 2, max(hgt, 9.0)
            mcol = [seed, style / 3.0, lit, 0.0]
            for a, b in ring_segments(p.exterior):
                L = math.dist(a, b)
                if L < 0.05:
                    continue
                n = ((b[1] - a[1]) / L, -(b[0] - a[0]) / L)
                add_wall_strip(wm, "modern", a, b, 0.0, hgt, n, uv1=[L, hgt], col=mcol)
                rm = get(roofs, key)
                add_wall_strip(rm, "modern", a, b, hgt, hgt + 0.9, n, uv1=[L, -1.0], col=mcol)
                add_wall_strip(rm, "roof_flat", b, a, hgt, hgt + 0.9, (-n[0], -n[1]))
            add_flat(get(roofs, key), "roof_flat", p, hgt)
            n_modern += 1
            continue
        if sheds.is_shed(st, kind, levels if osm_given else None, p):
            # Industrial estates: clad sheds, roller shutters, yards (sheds.py).
            if not osm_given:
                hgt = shed.eaves(p, src, kind) + PAVE_H
            shed.build(wm, get(roofs, key), t, p, src, bi, hgt, PAVE_H, facing_road, party_wall)
            continue
        house = kind in BAY_KINDS and hgt <= 14.0 and st not in ("council", "slab", "tower", "industrial", "naval")
        shop = st == "shopfront" or (("shop" in t or kind in ("retail", "commercial")) and hgt < 16.0)
        if not shop and shop_tree is not None and hgt < 20.0:
            shop = len(shop_tree.query(p.buffer(3.0), predicate="intersects")) > 0
        wants_bay = house and not shop and h01("bay", src) < BAY_P.get(st, 0.45)
        two_storey = h01("bay2", src) < TWO_STOREY_BAY.get(st, 0.35) and hgt > 6.5
        bay_top = PAVE_H + (2 * storey - 0.05 if two_storey else storey + 0.15)
        houseish = kind in HOUSEISH or made_up
        for a, b in ring_segments(p.exterior):
            dx, dz = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dz)
            if L < 0.05:
                continue
            n = (dz / L, -dx / L)
            u = (dx / L, dz / L)
            party = L > 0.3 and party_wall(a, b, n, bi)
            road = facing_road(a, b, n) if L > 2.0 and not party else None
            wkind, bays, door_pref, cols = 3, [], None, None
            if road is not None:
                shop_odds = {"primary": 0.55, "secondary": 0.45, "tertiary": 0.15}.get(road["t"], 0.0)
                is_shop = shop or (made_up and h01("shop", src) < shop_odds)
                if is_shop:
                    wkind = 1
                    n_shops += 1
                    shops_here = max(1, int(round(L / 5.5)))
                    cols = 2 * shops_here
                    kit.shopfront(key, a, b, n, shops_here, seed_byte)
                elif house and L >= 3.8:
                    # House fronts: a long OSM outline is a terrace row, so cut it into
                    # houses, each a door and a window (or a canted bay) wide, doors
                    # all on the same side, like every other street in Southsea.
                    nh = max(1, int(round(L / kit_place.UNIT.get(st, 5.0))))
                    if nh >= 2:
                        cols = 2 * nh
                        off = 0 if h01("dside", src) < 0.5 else 1
                        door_pref = (2, off)
                        bay_cells = [2 * k + 1 - off for k in range(nh)]
                    elif L < 7.0:
                        cols = 2
                        door_pref = 0 if h01("dside", src) < 0.5 else 1
                        bay_cells = [1 - door_pref]
                    else:
                        cols = int(L // kit_place.WINDOW_SPACING)
                        door_pref = int(h01("door", src) * cols)
                        bay_cells = [door_pref + 1 if door_pref + 1 < cols else door_pref - 1]
                    cw = L / cols
                    bw = min(2.4, cw * 0.85)
                    ch = 0.35 * bw / 2.4
                    bcol = kit_place.wall_colour(seed, brick, lit, 2, 0, 0, storey)
                    for bay_cell in (bay_cells if wants_bay and bw >= 1.6 else []):
                        sc = (bay_cell + 0.5) * cw
                        a2 = (a[0] + u[0] * (sc - bw / 2), a[1] + u[1] * (sc - bw / 2))
                        b2 = (a[0] + u[0] * (sc + bw / 2), a[1] + u[1] * (sc + bw / 2))
                        fa = (a2[0] + u[0] * ch + n[0] * 0.6, a2[1] + u[1] * ch + n[1] * 0.6)
                        fb = (b2[0] - u[0] * ch + n[0] * 0.6, b2[1] - u[1] * ch + n[1] * 0.6)
                        for q0, q1 in ((a2, fa), (fa, fb), (fb, b2)):
                            ql = math.dist(q0, q1)
                            qn = ((q1[1] - q0[1]) / ql, -(q1[0] - q0[0]) / ql)
                            cut = kit.bay_facet(key, q0, q1, qn, bay_top, storey, spec, seed_byte, brick, lit, src,
                                                house=bay_cell // 2 if nh >= 2 else 0)
                            add_wall_strip(wm, "walls", q0, q1, 0.0, bay_top, qn, uv1=[-ql if cut else ql, bay_top],
                                           col=bcol)
                        add_flat(wm, "roof_flat", Polygon([a2, fa, fb, b2]).buffer(0.08, join_style=2), bay_top + 0.02)
                        kit.bay(key, ((a2[0] + b2[0]) / 2, (a2[1] + b2[1]) / 2), n, u, bw, bay_top, storey, spec, two_storey)
                        bays.append((sc - bw / 2, sc + bw / 2, bay_top))
                        n_bays += 1
            ncols, door_code, cut = kit.facade(key, a, b, n, hgt, storey, spec, seed_byte, brick, wkind,
                                               road is not None, party, houseish and hgt < 16.0, src,
                                               bays=bays, door_pref=door_pref, cols=cols, lit=lit)
            wcol = kit_place.wall_colour(seed, brick, lit, wkind, ncols, door_code, storey)
            # A negative length tells the wall shader it may cut real holes here.
            add_wall_strip(wm, "walls", a, b, 0.0, hgt, n, uv1=[-L if cut else L, hgt], col=wcol)

        rm = get(roofs, key)
        rect = p.minimum_rotated_rectangle
        fill = p.area / max(rect.area, 1e-6)
        pitched = False
        if src >= 1_000_000 and DEBUG_FILL is not None:
            DEBUG_FILL.append((round(fill, 2), kind, round(hgt, 1)))
        if kind not in flat_kinds and hgt < 14.0 and fill > 0.92 and isinstance(rect, Polygon):
            rc = list(rect.exterior.coords)[:4]
            e1 = (rc[1][0] - rc[0][0], rc[1][1] - rc[0][1])
            e2 = (rc[2][0] - rc[1][0], rc[2][1] - rc[1][1])
            l1, l2 = math.hypot(*e1), math.hypot(*e2)
            if 1.5 < min(l1, l2) and max(l1, l2) < 80 and min(l1, l2) < 16:
                pitched = True
                # Ridge runs parallel to the nearest road, like a terrace.
                ridx = road_tree.nearest(c)
                rl = roads[int(ridx)]["line"]
                s = rl.project(c)
                q1, q2 = rl.interpolate(max(s - 2, 0)), rl.interpolate(min(s + 2, rl.length))
                rdx, rdz = q2.x - q1.x, q2.y - q1.y
                u1 = (e1[0] / l1, e1[1] / l1)
                along_is_e1 = abs(u1[0] * rdx + u1[1] * rdz) >= abs(-u1[1] * rdx + u1[0] * rdz)
                if math.hypot(rdx, rdz) < 1e-6 or rl.distance(c) > 40:
                    along_is_e1 = l1 >= l2
                ua = u1 if along_is_e1 else (e2[0] / l2, e2[1] / l2)
                ub = (e2[0] / l2, e2[1] / l2) if along_is_e1 else u1
                ha = (l1 if along_is_e1 else l2) / 2 + 0.2
                hb = (l2 if along_is_e1 else l1) / 2 + 0.2
                rise = min(max(hb * 0.7, 0.8), 3.5)
                cx, cz = rect.centroid.x, rect.centroid.y

                def P(sa, sb, y):
                    return [cx + ua[0] * sa + ub[0] * sb, y, cz + ua[1] * sa + ub[1] * sb]

                for side in (-1.0, 1.0):
                    quad = np.array([P(-ha, side * hb, hgt), P(ha, side * hb, hgt), P(ha, 0, hgt + rise), P(-ha, 0, hgt + rise)])
                    n = np.array([ub[0] * side * rise, hb, ub[1] * side * rise])
                    n = n / np.linalg.norm(n)
                    nn = np.tile(n, (4, 1))
                    slope = math.hypot(hb, rise)
                    uv = np.array([[-ha, 0], [ha, 0], [ha, slope], [-ha, slope]])
                    rm.add("roof", quad, nn, uv, fix_winding(quad, np.array([0, 1, 2, 0, 2, 3]), nn))
                    # Fascia board and gutter along the eave, hiding the gap under the overhang.
                    e0, e1 = P(-ha, side * hb, hgt), P(ha, side * hb, hgt)
                    fdir = (ub[0] * side, ub[1] * side)
                    add_wall_strip(rm, "roof_flat", (e0[0], e0[2]), (e1[0], e1[2]), hgt - 0.22, hgt + 0.02, fdir)
                    add_wall_strip(rm, "roof_flat", (e1[0], e1[2]), (e0[0], e0[2]), hgt - 0.22, hgt + 0.02, (-fdir[0], -fdir[1]))
                    kit.gutter(key, (e0[0], e0[2]), (e1[0], e1[2]), hgt + 0.02, fdir)
                    # gable end, in wall material, with no windows (uv1.y = hgt)
                    tri = np.array([P(side * ha, -hb, hgt), P(side * ha, hb, hgt), P(side * ha, 0, hgt + rise)])
                    gn = np.tile([ua[0] * side, 0.0, ua[1] * side], (3, 1))
                    guv = np.array([[0, hgt], [2 * hb, hgt], [hb, hgt + rise]])
                    rm.add("walls", tri, gn, guv, fix_winding(tri, np.array([0, 1, 2]), gn),
                           uv1=np.tile([2 * hb, hgt], (3, 1)), col=np.tile(col, (3, 1)))
                # Chimney stacks on the party walls (drawn by the game as instances).
                for side in (-1.0, 1.0):
                    if h01("ch", src, side) < 0.75 and ha > 1.2:
                        cxz = P(side * (ha - 0.4), 0.0, 0.0)
                        kit.chimney(key, cxz[0], cxz[2], hgt + rise - 0.8, ua, src, side)
                        n_chimneys += 1
                n_pitched += 1
        if not pitched:
            add_flat(rm, "roof_flat", p, hgt)
            if hgt > 4.0:
                # Parapet round the flat roof.
                for a, b in ring_segments(p.exterior):
                    L = math.dist(a, b)
                    if L < 0.05:
                        continue
                    n = ((b[1] - a[1]) / L, -(b[0] - a[0]) / L)
                    add_wall_strip(rm, "walls", a, b, hgt, hgt + 0.55, n, uv1=[L, hgt], col=col)
                    add_wall_strip(rm, "roof_flat", b, a, hgt, hgt + 0.55, (-n[0], -n[1]))
    if DEBUG_FILL:
        import collections
        print("fill", collections.Counter(round(f[0], 1) for f in DEBUG_FILL).most_common(8), DEBUG_FILL[:5])
    print(f"{n_modern} Gunwharf buildings")
    print(f"{shed.n} sheds, {shed.n_doors} roller shutters, {len(shed.yard)} bits of yard clutter, {len(shed.vans)} vans")
    fences = sheds.palisade(ways, proj_all, ind_land, road_surface, unary_union(bpolys), bounds)
    print(f"{len(fences)} runs of palisade fencing")
    print(f"{n_pitched} pitched roofs, {n_chimneys} chimneys, {n_bays} bay windows, {n_shops} shopfronts, {len(bins)} bins")

    # ---- write the tiles: one glTF binary per CHUNK square, streamed by the game.
    # Node names ending "-col" get trimesh collision when the game loads them.
    tile_dir = os.path.join(out_dir, "assets", "map", "tiles")
    os.makedirs(tile_dir, exist_ok=True)
    for old_tile in glob.glob(os.path.join(tile_dir, "*.tile")):
        os.remove(old_tile)
    materials = ["road", "pave", "kerb", "grass", "water", "rail", "beach", "pier", "prom", "seawall", "walls", "roof",
                 "roof_flat", "modern", "floor", "concrete", "brick", "verge", "barrier", "cess", "shed", "shed_roof"]
    tile_list, total = [], 0
    for key in sorted(set(ground) | set(walls) | set(roofs)):
        ix, iz = key
        meshes = {}
        if key in ground:
            meshes["ground-col"] = ground[key]
        if key in walls:
            meshes["walls-col"] = walls[key]
        if key in roofs:
            meshes["roofs"] = roofs[key]
        if all(m.empty() for m in meshes.values()):
            continue
        path = os.path.join(tile_dir, f"{ix}_{iz}.tile")
        write_glb(path, meshes, materials)
        gzip_in_place(path)
        total += os.path.getsize(path)
        tile_list.append([ix, iz])
    # The island's ground in one piece, collision only, always loaded: things far from
    # you (a parked car, the other character) need something to stand on while their
    # tile isn't. Flat at road level.
    floor = Mesh()
    for q in polys_of(solid.simplify(1.5).buffer(0).difference(cut_geom)):
        if q.area > 20.0:
            add_flat(floor, "floor", q, -0.01)
    for q in polys_of(cut_geom):
        add_flat_h(floor, "floor", q, lambda p: cut_y(p) - 0.01)
    write_glb(os.path.join(tile_dir, "floor.tile"), {"floor-colonly": floor}, materials)
    gzip_in_place(os.path.join(tile_dir, "floor.tile"))
    # The flyovers, bridges and ramps in one piece, always loaded and solid, like the floor.
    decks = Mesh()
    heights.build_decks(H, decks, shapely.prepared.prep(road_surface.union(unary_union(rail_lines).buffer(3.0))))
    add_bank(decks, sf, corridor)
    if not decks.empty():
        write_glb(os.path.join(tile_dir, "decks.tile"), {"decks-col": decks}, materials)
        gzip_in_place(os.path.join(tile_dir, "decks.tile"))
    print(f"{len(tile_list)} tiles, {total / 1e6:.1f} MB")

    # ---- minimap picture, GTA radar style
    draw_minimap(os.path.join(out_dir, "assets", "map", "pompey_minimap.png"), (x0, z0, x1, z1), [
        ((34, 52, 64), land_all, (34, 52, 64)),
        ((150, 150, 152), road_surface.union(H.footprint), (66, 68, 70)),
        ((50, 74, 48), green, None),
        ((62, 80, 52), verge, None),
        ((40, 64, 82), water, None),
        ((58, 54, 50), rail, None),
        ((112, 102, 82), beach.union(beach_land.difference(road_surface)), None),
        ((92, 76, 60), piers, None),
        ((40, 41, 45), unary_union([p for _, p, _ in buildings] + special_polys), None),
    ], land_colour=(66, 68, 70))

    # ---- walking / driving graph from OSM node ids
    graph_ways = [r for r in roads if r["t"] != "service"] + [w for w in walks if "line" in w and w["t"] == "pedestrian"]
    counts = {}
    for gw in graph_ways:
        for ref in gw["refs"] or []:
            counts[ref] = counts.get(ref, 0) + 1
    node_index, gnodes, edges = {}, [], []
    lookup = {}
    for w in ways:
        if w.get("refs"):
            for ref, ll in zip(w["refs"], w["coords"]):
                lookup[ref] = ll

    def nid(ref):
        if ref not in node_index:
            node_index[ref] = len(gnodes)
            x, z = proj(*lookup[ref])
            gnodes.append([round(x, 2), round(z, 2)])
        return node_index[ref]

    for gw in graph_ways:
        refs = gw["refs"] or []
        if len(refs) < 2:
            continue
        start = 0
        for i in range(1, len(refs)):
            if i == len(refs) - 1 or counts.get(refs[i], 0) >= 2:
                seg = [proj(*lookup[r]) for r in refs[start:i + 1]]
                line = LineString(seg).simplify(0.3) if len(seg) > 2 else LineString(seg)
                if line.length > 0.5 and bounds.contains(line):
                    pts = [round(v, 2) for xy in line.coords for v in xy]
                    edge = [nid(refs[start]), nid(refs[i]), gw["w"], gw["t"], pts]
                    pr = H.profile(refs)
                    if pr is not None:
                        # Off the ground: the height of each point, for spawning people up there.
                        ys = [round(pr.at(xy), 2) for xy in line.coords]
                        if max(ys) > heights.EPS:
                            edge.append(ys)
                    edges.append(edge)
                start = i
    print(f"graph: {len(gnodes)} nodes, {len(edges)} edges")

    # ---- street lamps
    lamps, grid = [], {}
    sf_sea_prep = shapely.prepared.prep(sf.seaward.buffer(4.0).union(sf_prom))
    land_p = shapely.prepared.prep(solid)    # not the shingle
    bld_tree = shapely.STRtree([p for _, p, _ in buildings] + special_polys)
    road_prep = shapely.prepared.prep(road_surface)
    for r in roads:
        if r["w"] < 5.5:
            continue
        line, k = r["line"], 0
        pr = H.profile(r["refs"])
        s = 8.0
        while s < line.length - 4.0:
            p = line.interpolate(s)
            q = line.interpolate(min(s + 1, line.length))
            tx, tz = q.x - p.x, q.y - p.y
            tl = math.hypot(tx, tz) or 1.0
            side = 1 if k % 2 == 0 else -1
            if r["n"] in SEA_ROADS and not sf.seaward.is_empty:
                # Along the prom the lamps stand on the sea side, every 30 m.
                for sd_ in (1, -1):
                    if sf_sea_prep.contains(Point(p.x - tz / tl * sd_ * (r["w"] / 2 + 3.0),
                                                  p.y + tx / tl * sd_ * (r["w"] / 2 + 3.0))):
                        side = sd_
            nx2, nz2 = -tz / tl * side, tx / tl * side
            hy = pr.at((p.x, p.y)) if pr is not None else 0.0
            if hy > 0.4:
                # Up on a deck: the post stands on the parapet (beyond the pavement, on a street's bridge).
                deck_sw = max(r["sw"]) if r["t"] not in heights.BIG else 0.0
                off = r["w"] / 2 + deck_sw + heights.PARAPET_W / 2
                lx, lz = p.x + nx2 * off, p.y + nz2 * off
                cell = (int(lx // 10), int(lz // 10))
                if not any(math.dist((lx, lz), o) < 14 for dx in (-1, 0, 1) for dz in (-1, 0, 1) for o in grid.get((cell[0] + dx, cell[1] + dz), [])):
                    lamps.append([round(lx, 2), round(lz, 2), round(-nx2, 3), round(-nz2, 3), round(hy + heights.PARAPET_H, 2)])
                    grid.setdefault(cell, []).append((lx, lz))
                s += 30.0
                k += 1
                continue
            lx, lz = p.x + nx2 * (r["w"] / 2 + 0.35), p.y + nz2 * (r["w"] / 2 + 0.35)
            pt = Point(lx, lz)
            cell = (int(lx // 10), int(lz // 10))
            near = any(math.dist((lx, lz), o) < 14 for dx in (-1, 0, 1) for dz in (-1, 0, 1) for o in grid.get((cell[0] + dx, cell[1] + dz), []))
            if not near and not road_prep.contains(pt) and land_p.contains(pt) and len(bld_tree.query(pt, predicate="intersects")) == 0 \
                    and not clear_geom.contains(pt) and not H.elevated((lx, lz)):
                lamp = [round(lx, 2), round(lz, 2), round(-nx2, 3), round(-nz2, 3)]
                bank = sf.bank_at(lx, lz)
                if sf.lamp_kind(lx, lz) or bank > 0.05:
                    # [4] height when not on the ground (up the castle bank), [5] seafront lamp
                    lamp += [round(bank, 2) if bank > 0.05 else None, sf.lamp_kind(lx, lz)]
                lamps.append(lamp)
                grid.setdefault(cell, []).append((lx, lz))
            s += 30.0
            k += 1
    print(f"{len(lamps)} lamps")

    # ---- parked cars: Southsea streets are lined with them
    PARK_ROADS = {"residential", "unclassified", "tertiary", "living_street"}
    parked = []
    corridor_lines = shapely.STRtree([r["line"] for r in roads])
    for ri, r in enumerate(roads):
        if r["t"] not in PARK_ROADS or r["line"].length < 22:
            continue
        line = r["line"]
        sides = (1.0, -1.0) if r["w"] >= 7.0 else ((1.0,) if h01("ps", ri) < 0.5 else (-1.0,))
        for sd in sides:
            s_ = 9.0 + h01("po", ri, sd) * 3.0
            while s_ < line.length - 9.0:
                if h01("pk", ri, sd, round(s_)) < 0.72:
                    pt = line.interpolate(s_)
                    q = line.interpolate(min(s_ + 1.0, line.length))
                    tx, tz = q.x - pt.x, q.y - pt.y
                    tl = math.hypot(tx, tz) or 1.0
                    tx, tz = tx / tl, tz / tl
                    off = r["w"] / 2 - 1.05
                    cx, cz = pt.x - tz * sd * off, pt.y + tx * sd * off
                    cp = Point(cx, cz)
                    ok = road_prep.contains(cp) and bounds.contains(cp)
                    ok = ok and all(math.dist((cx, cz), k) > 14.0 for k in plot_kerbs)
                    if ok:
                        # Not across a junction: no other road within 6 m.
                        for j in corridor_lines.query(cp.buffer(6.0)):
                            if int(j) != ri and roads[int(j)]["line"].distance(cp) < 6.0:
                                ok = False
                                break
                    if ok:
                        rot = math.atan2(tx, tz) + (math.pi if h01("pd", ri, round(s_)) < 0.5 else 0.0)
                        parked.append([round(cx, 2), round(cz, 2), round(rot, 3), int(h01("pc", ri, round(s_)) * 8)])
                s_ += 5.6
    print(f"{len(parked)} parked cars")
    parked += shed.vans

    # ---- trees in the parks and on the Common
    trees = []
    green_prep = shapely.prepared.prep(green.difference(water)) if not green.is_empty else None
    common = named_area("Southsea Common").intersection(green)
    common_prep = shapely.prepared.prep(common) if not common.is_empty else None
    landmark_clear = shapely.prepared.prep(unary_union(special_polys + [mem]).buffer(6.0))
    keep_clear = shapely.prepared.prep(corridor.buffer(1.5))
    if green_prep is not None:
        gx0, gz0, gx1, gz1 = green.bounds
        step = 10.0
        zz = gz0
        while zz < gz1:
            xx = gx0
            while xx < gx1:
                jx = xx + (h01("tx", round(xx), round(zz)) - 0.5) * 7.0
                jz = zz + (h01("tz", round(xx), round(zz)) - 0.5) * 7.0
                pt = Point(jx, jz)
                if landmark_clear.contains(pt):
                    pass
                elif common_prep is not None and common_prep.contains(pt):
                    pass    # the Common is open grass; its trees line the paths (below)
                elif sf.bank_at(jx, jz) > 0.05:
                    pass    # nothing planted on the castle bank
                elif sf.open_prep.contains(pt) and h01("tk", round(xx), round(zz)) > 0.07:
                    pass    # the seafront's lawns and pitch and putt: mown grass, the odd tree
                elif h01("tk", round(xx), round(zz)) < 0.45 and green_prep.contains(pt) and not keep_clear.contains(pt):
                    trees.append([round(jx, 2), round(jz, 2), round(0.75 + h01("ts", round(xx), round(zz)) * 0.6, 2)])
                xx += step
            zz += step
    if common_prep is not None:
        # Southsea Common: open grass, with avenues of trees along the paths and roads.
        n0 = len(trees)
        reach = common.buffer(15.0)
        for x in [w for w in walks if "line" in w] + roads:
            line = x["line"]
            if not line.intersects(reach):
                continue
            off = x["w"] / 2 + 2.4
            s_ = 4.0
            while s_ < line.length:
                pt = line.interpolate(s_)
                q = line.interpolate(min(s_ + 1.0, line.length))
                tx, tz = q.x - pt.x, q.y - pt.y
                tl = math.hypot(tx, tz) or 1.0
                for sd in (1.0, -1.0):
                    tp = Point(pt.x - tz / tl * off * sd, pt.y + tx / tl * off * sd)
                    if common_prep.contains(tp) and not keep_clear.contains(tp) and not landmark_clear.contains(tp) and h01("av", round(tp.x), round(tp.y)) < 0.85 \
                            and sf.bank_at(tp.x, tp.y) < 0.05:
                        trees.append([round(tp.x, 2), round(tp.y, 2), round(0.95 + h01("as", round(tp.x), round(tp.y)) * 0.35, 2)])
                s_ += 8.0
        print(f"{len(trees) - n0} avenue trees on the Common")
    print(f"{len(trees)} trees")

    # ---- timber groynes down the shingle, every 70 m along the beach
    groynes = []
    if not beach.is_empty:
        beach_prep = shapely.prepared.prep(beach.buffer(0.5))
        land_prep = shapely.prepared.prep(land_all)
        for ln in lines_of(linemerge(coast_geom) if coast_geom.geom_type != "LineString" else coast_geom):
            s_ = 35.0
            while s_ < ln.length - 10.0:
                pt = ln.interpolate(s_)
                q = ln.interpolate(min(s_ + 1.0, ln.length))
                tx, tz = q.x - pt.x, q.y - pt.y
                tl = math.hypot(tx, tz) or 1.0
                for sd in (1.0, -1.0):
                    nx2, nz2 = -tz / tl * sd, tx / tl * sd
                    probe = Point(pt.x + nx2 * 4.0, pt.y + nz2 * 4.0)
                    if beach_prep.contains(probe) and not land_prep.contains(probe):
                        d = 4.0
                        while d < 45.0 and beach_prep.contains(Point(pt.x + nx2 * d, pt.y + nz2 * d)):
                            d += 2.0
                        if d > 10.0:
                            # From the sea wall (OSM's coastline can be part way down the beach)
                            # out past the water's edge. [4], [5]: the top at each end.
                            back = min(solid.distance(pt), 40.0)
                            run = back + d + 6.0
                            groynes.append([round(pt.x - nx2 * back, 2), round(pt.y - nz2 * back, 2),
                                            round(pt.x + nx2 * (d + 6.0), 2), round(pt.y + nz2 * (d + 6.0), 2),
                                            round(float(beach_y(0.0)) + 0.9, 2),
                                            round(max(float(beach_y(run)), SEA_LEVEL - 0.6) + 0.5, 2)])
                        break
                s_ += 70.0
    print(f"{len(groynes)} groynes")

    # ---- cast-iron piles under the piers, and railings round their edges
    piles, pier_rails = [], []
    for pp in polys_of(piers):
        if pp.area < 40.0:
            continue
        px0, pz0, px1, pz1 = pp.bounds
        inner = shapely.prepared.prep(pp.buffer(-0.8))
        zz = pz0 + 2.0
        while zz < pz1:
            xx = px0 + 2.0
            while xx < px1:
                if inner.contains(Point(xx, zz)):
                    piles.append([round(xx, 1), round(zz, 1)])
                xx += 6.0
            zz += 6.0
        edge = pp.exterior.difference(land.buffer(1.0))
        for ln in lines_of(linemerge(edge) if edge.geom_type == "MultiLineString" else edge):
            if ln.length > 3.0:
                pier_rails.append([round(v, 2) for xy in ln.simplify(0.4).coords for v in xy])
    # The promenade: wherever shingle runs down from the sea wall.
    prom = []
    if not beach.is_empty:
        sea_side = beach.buffer(3.0)
        edge = coast_geom.intersection(sea_side)
        for ln in lines_of(linemerge(edge) if edge.geom_type == "MultiLineString" else edge):
            if ln.length > 6.0:
                if not sf.open_prep.contains(ln.interpolate(0.5, normalized=True)):
                    prom.append([round(v, 2) for xy in ln.simplify(0.6).coords for v in xy])
    print(f"{len(piles)} pier piles, {len(pier_rails)} pier rails, {len(prom)} prom railings")

    # ---- street furniture: litter bins on the main roads, benches on the seafront
    near_coast = shapely.prepared.prep(coast_geom.buffer(25.0))
    for ri, r in enumerate(roads):
        if r["t"] not in ("primary", "secondary", "tertiary") or r["line"].length < 30:
            continue
        line = r["line"]
        s_ = 15.0 + h01("fo", ri) * 20.0
        while s_ < line.length - 10.0:
            pt = line.interpolate(s_)
            q = line.interpolate(min(s_ + 1.0, line.length))
            tx, tz = q.x - pt.x, q.y - pt.y
            tl = math.hypot(tx, tz) or 1.0
            tx, tz = tx / tl, tz / tl
            sd = 1.0 if h01("fs", ri, round(s_)) < 0.5 else -1.0
            nx2, nz2 = -tz * sd, tx * sd
            fx, fz = pt.x + nx2 * (r["w"] / 2 + 0.45), pt.y + nz2 * (r["w"] / 2 + 0.45)
            fp = Point(fx, fz)
            if land_p.contains(fp) and not road_prep.contains(fp) and not bld_tree.query(fp, predicate="intersects").size \
                    and not H.elevated((fx, fz)) and sf.bank_at(fx, fz) < 0.05:
                seafront = near_coast.contains(fp)
                kind = "bench" if seafront else "bin"
                # Benches face the sea / road; bins just sit there.
                furniture.append([kind, round(fx, 2), round(fz, 2), round(math.atan2(-nx2, -nz2), 3)])
                kit.street(chunk_of(fx, fz), "st_bench" if seafront else "st_litter", fx, fz, (-nx2, -nz2))
            s_ += 55.0 if not near_coast.contains(pt) else 22.0
    print(f"{len(furniture)} bits of street furniture")

    # ---- the rest of what's on the pavement: phone cabinets, grit bins, cones,
    # bollards at the corners. Along every street, at the kerb.
    n_street = 0
    for ri, r in enumerate(roads):
        if r["t"] in ("service", "trunk", "motorway") or r["line"].length < 20:
            continue
        line = r["line"]
        s_ = 10.0 + h01("so", ri) * 60.0
        while s_ < line.length - 6.0:
            pt = line.interpolate(s_)
            q = line.interpolate(min(s_ + 1.0, line.length))
            tl = math.hypot(q.x - pt.x, q.y - pt.y) or 1.0
            tx, tz = (q.x - pt.x) / tl, (q.y - pt.y) / tl
            sd = 1.0 if h01("ss", ri, round(s_)) < 0.5 else -1.0
            nx2, nz2 = -tz * sd, tx * sd
            pick = h01("sk", ri, round(s_))
            part, back = ("st_cabinet", 0.55) if pick < 0.45 else (("st_grit", 0.6) if pick < 0.6 else
                                                                     (("st_cone", 0.3) if pick < 0.8 else ("st_bollard", 0.3)))
            fx, fz = pt.x + nx2 * (r["w"] / 2 + back), pt.y + nz2 * (r["w"] / 2 + back)
            fp = Point(fx, fz)
            if land_p.contains(fp) and not road_prep.contains(fp) and not bld_tree.query(fp.buffer(0.6), predicate="intersects").size \
                    and not H.elevated((fx, fz)) and sf.bank_at(fx, fz) < 0.05:
                key = chunk_of(fx, fz)
                face = (-nx2, -nz2)
                if part == "st_cabinet":
                    kit.street(key, part, fx, fz, face, colour=kit_place.GREEN_CAB)
                elif part == "st_grit":
                    kit.street(key, part, fx, fz, face, colour=kit_place.YELLOW)
                else:
                    for i in range(2 + int(h01("sn", ri, round(s_)) * 2)):
                        ox = (i - 0.5) * (1.6 if part == "st_bollard" else 1.1)
                        kit.street(key, part, fx + tx * ox, fz + tz * ox, face)
                n_street += 1
            s_ += 90.0 + h01("sg", ri, round(s_)) * 140.0
    print(f"{n_street} cabinets, grit bins, cones and bollards")

    # ---- the house kit, now everything's been placed
    for old_kit in glob.glob(os.path.join(tile_dir, "*.kit")):
        os.remove(old_kit)
    # ---- the story flats' front doors: the nearest real door facing the plot's road
    for key in REAL_PLOTS:
        pl, r = plots[key], plot_roads[key]
        best, bd = None, 1e18
        for dx, dz, nx, nz, dy in kit.doors:
            near = r["line"].interpolate(r["line"].project(Point(dx, dz)))
            to_road = (near.x - dx, near.y - dz)
            tl = math.hypot(*to_road) or 1.0
            if (nx * to_road[0] + nz * to_road[1]) / tl < 0.8 or tl > r["w"] / 2 + PAVE_W + 4.0:
                continue      # a back or side door, or not on this road
            d = math.hypot(dx - pl["x"], dz - pl["z"])
            if d < bd:
                best, bd = (dx, dz, nx, nz, dy), d
        if best is None:
            print(f"WARNING: no front door near {key}")
            continue
        dx, dz, nx, nz, dy = best
        # The car still parks at the plot's own kerb spot (kept clear of parked cars).
        pl.update({
            "door": [round(dx, 2), round(dz, 2)], "door_y": round(dy, 2),
            "door_n": [round(nx, 4), round(nz, 4)],
            "rot": round(math.atan2(-nx, -nz), 4),     # local +Z into the house
            "x": round(dx, 2), "z": round(dz, 2),
        })
        print(f"{key}: front door at ({dx:.1f}, {dz:.1f}), {bd:.1f} m from the plot")

    kit_bytes = kit.write(tile_dir, (x0, z0), CHUNK)
    print(f"house kit: {sum(kit.counts.values())} parts, {kit_bytes / 1e6:.1f} MB:",
          dict(sorted(kit.counts.items(), key=lambda kv: -kv[1])))

    # ---- POIs and landmarks
    pois = []
    for n in nodes:
        t = n["tags"]
        kind = t.get("amenity") or t.get("shop") or t.get("tourism") or t.get("historic") or t.get("railway")
        if kind and t.get("name"):
            x, z = proj(n["lon"], n["lat"])
            pois.append({"n": t["name"], "k": kind, "x": round(x, 1), "z": round(z, 1)})
    for w in ways:
        t = w["tags"]
        if t.get("leisure") == "stadium" and "Fratton" in t.get("name", ""):
            c = Polygon(proj_all(w["coords"])).centroid
            landmarks["fratton_park"] = (c.x, c.y)

    data = {
        "credit": "Map data (c) OpenStreetMap contributors, ODbL. Portsea Island at real scale.",
        "squash": SQUASH, "origin": [LAT0, LON0],
        "bounds": [round(x0, 1), round(z0, 1), round(x1, 1), round(z1, 1)],
        "pave_h": PAVE_H,
        "minimap_ppm": MINIMAP_PPM,
        "tiles": {"size": CHUNK, "x0": round(x0, 2), "z0": round(z0, 2), "list": tile_list},
        "roads": [{"t": r["t"], "w": r["w"], "n": r["n"], "p": [round(v, 2) for xy in part.coords for v in xy]}
                  for r in roads for part in lines_of(r["line"].intersection(bounds)) if part.length > 1.0],
        "graph": {"nodes": gnodes, "edges": edges},
        # Everything off the ground: [width, x, z, y, x, z, y...] along each deck's middle.
        "decks": [[d["w"] + 2 * heights.PARAPET_W] + [round(v, 2) for p in d["pts"] for v in p] for d in H.decks]
        + sf.bank_walk(),
        # The railway cuttings' boxes [x0, z0, x1, z1]: they dip below the sea, so the
        # game leaves the Solent and its seabed out of them.
        "cuttings": [[round(v, 1) for v in q.buffer(2.0).bounds] for q in polys_of(cut_geom)],
        "lamps": lamps,
        "parked": parked,
        "trees": trees,
        "bins": bins,
        "chimneys": chimneys,
        "garden_walls": garden_walls,
        # Industrial estates (sheds.py): [type, x, z, rot, variant] and [x1, z1, x2, z2, green].
        "yard": shed.yard,
        "fences": fences,
        "furniture": furniture,
        "plots": plots,
        "landmarks": {k: [round(v[0], 1), round(v[1], 1)] for k, v in landmarks.items()},
        "pois": pois,
        "special": special,
        "gunwharf": gw_named,
        "groynes": groynes,
        "piles": piles,
        "pier_rails": pier_rails,
        "prom": prom,
        "seafront": {
            "red_x": round(sf.red_x, 1),
            "edges": sf.edges(roads, walks, coast_geom, beach, beach_land, green),
            "huts": sf_huts,
            "hut_rows": sf.hand_huts(),
            "shelters": sf_shelters,
        },
        "extras": extras,
    }
    os.makedirs(os.path.join(out_dir, "data"), exist_ok=True)
    with open(os.path.join(out_dir, "data", "pompey.json"), "w") as f:
        json.dump(data, f, separators=(",", ":"))
    # For Unreal (tools/ue/export_area.py): every building's outline and what it is.
    ue_path = os.path.join(out_dir, "data", "ue", "buildings.json.gz")
    os.makedirs(os.path.dirname(ue_path), exist_ok=True)
    with gzip.open(ue_path, "wt") as f:
        json.dump({"version": 1, "units": "m, x east, z south (as pompey.json)", "buildings": ue_buildings},
                  f, separators=(",", ":"))
    print(f"{len(ue_buildings)} buildings written for Unreal")
    print("done")


if __name__ == "__main__":
    main()
