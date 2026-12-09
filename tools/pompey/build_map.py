"""Build the Pompey map from OpenStreetMap data.

    python build_map.py OUT_DIR tile1.osm tile2.osm ...      (or one .pbf / Overpass .json)

Writes:
    OUT_DIR/assets/map/tiles/X_Z.tile   one glTF binary per 400 m tile: ground, walls, roofs
    OUT_DIR/assets/map/tiles/floor.tile the whole island's ground as one flat collision mesh
    OUT_DIR/data/pompey.json            roads, walking graph, lamps, POIs, landmarks, story plots

The map is the whole of Portsea Island at real scale, plus the bridges off it. The game
streams the tiles near you (scripts/map_streamer.gd). The .tile files are gzipped .glb; the
extension stops Godot importing hundreds of them in the editor.
Each house's look comes from the housing-style zones (zones.py, data/housing_zones.json).
Map data (c) OpenStreetMap contributors, ODbL.
"""
import glob
import hashlib
import json
import math
import time
import os
import sys

import mapbox_earcut as earcut
import numpy as np
import shapely
from shapely.geometry import LineString, MultiLineString, MultiPolygon, Point, Polygon, box
from shapely.ops import linemerge, polygonize, unary_union

sys.path.insert(0, os.path.dirname(__file__))
from glb import Mesh, write_glb  # noqa: E402
from osm_load import load  # noqa: E402
from zones import ZONES as ZONES_PATH, classify_loaded, zone_shapes
import kit_place  # noqa: E402

BOX = (50.7745, -1.1165, 50.8480, -1.0215)   # south, west, north, east: Portsea Island
LAT0, LON0 = 50.791, -1.084
SQUASH = 1.0
CHUNK = 400.0          # tile size: one streamed file each
PAVE_H = 0.06          # kerb height: low enough to walk up without jumping
PAVE_W = 1.8           # pavement kept clear of buildings beside each road
SEA_WALL_DEPTH = 2.5
BEACH_Y = -0.35

ROAD_W = {
    "motorway": 10.0, "trunk": 9.0, "primary": 8.5, "secondary": 7.5, "tertiary": 7.0,
    "motorway_link": 6.0, "trunk_link": 6.0, "primary_link": 6.0, "secondary_link": 6.0, "tertiary_link": 6.0,
    "unclassified": 6.0, "residential": 6.0, "living_street": 5.0, "service": 4.0, "road": 6.0,
}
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
# Open land (no building on it) that's a yard: tarmac, not a back garden.
YARD = {
    "landuse": {"industrial", "commercial", "retail", "garages", "military", "depot"},
    "amenity": {"school", "college", "hospital", "university", "fuel", "bus_station", "kindergarten",
                "community_centre", "library", "police", "fire_station", "car_wash", "marketplace"},
    "leisure": {"stadium", "sports_centre", "marina"},
}
# ...and land left to go wild: railway land off the tracks, building sites, brownfield.
SCRUB = {"landuse": {"railway", "brownfield", "construction"}}
GARDEN_REACH = 26.0  # a house's back garden goes no further than this from the house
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


FLAT_STATS = {"fixed": 0}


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
    # Earcut can go wrong on rings that touch themselves or a hole (shapely is fine
    # with those): long thin triangles spike out across the ground. If the triangles
    # don't add up to the polygon, triangulate it the careful way instead.
    t = verts[idx.reshape(-1, 3)]
    tri_area = 0.5 * np.abs((t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1])
                            - (t[:, 2, 0] - t[:, 0, 0]) * (t[:, 1, 1] - t[:, 0, 1])).sum()
    if abs(tri_area - poly.area) > max(0.05, 0.002 * poly.area):
        FLAT_STATS["fixed"] += 1
        try:
            tris = [q for q in shapely.constrained_delaunay_triangles(poly.buffer(0)).geoms if q.area > 1e-6]
        except shapely.errors.GEOSException:
            tris = []
        if not tris:
            return
        verts = np.asarray([c for q in tris for c in q.exterior.coords[:3]], np.float64)
        idx = np.arange(len(verts), dtype=np.int64)
    pos = np.column_stack([verts[:, 0], np.full(len(verts), y), verts[:, 1]])
    nrm = np.tile([0.0, 1.0, 0.0], (len(verts), 1))
    idx = fix_winding(pos, idx, nrm)
    mesh.add(material, pos, nrm, verts * uv_scale, idx)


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


# ---------------------------------------------------------------- the land between

def tagged_polys(ways, areas, table):
    """Every closed way or multipolygon tagged with one of table's key -> values."""
    out = []
    for w in ways:
        if w["closed"] and any(w["tags"].get(k) in v for k, v in table.items()):
            p = to_poly(proj_all(w["coords"]))
            if p is not None:
                out.append(p)
    for a in areas:
        if any(a["tags"].get(k) in v for k, v in table.items()):
            out += [p for p in (to_poly(proj_all(r)) for r in a["rings"]) if p is not None]
    return out


class Local:
    """A big geometry in pieces, to ask quickly what of it is round here."""

    def __init__(self, geoms):
        self.parts = [q for g in geoms for q in polys_of(g)]
        self.tree = shapely.STRtree(self.parts) if self.parts else None

    def near(self, region, pad=3.0):
        """What of it lies within region's bounding box (plus pad)."""
        if self.tree is None:
            return Polygon()
        x0, z0, x1, z1 = region.bounds
        x0, z0, x1, z1 = x0 - pad, z0 - pad, x1 + pad, z1 + pad
        idx = self.tree.query(box(x0, z0, x1, z1))
        if not len(idx):
            return Polygon()
        # Clipped: the corridor, say, is one polygon the size of the island.
        bits = []
        for i in idx:
            q = self.parts[int(i)]
            try:
                q = shapely.clip_by_rect(q, x0, z0, x1, z1)
            except shapely.errors.GEOSException:
                q = q.intersection(box(x0, z0, x1, z1))
            if not q.is_valid:
                q = q.buffer(0)
            bits += polys_of(q)
        try:
            return unary_union(bits)
        except shapely.errors.GEOSException:
            return unary_union([b.buffer(0) for b in bits])


def _gated(line, walls, k, hedge):
    """Low front garden walls along a line, with a gap for the gate in the longest run."""
    coords = list(line.simplify(0.3).coords)
    segs = [(a, b) for a, b in zip(coords, coords[1:]) if math.dist(a, b) > 0.6]
    if not segs:
        return
    longest = max(range(len(segs)), key=lambda i: math.dist(*segs[i]))
    for i, (a, b) in enumerate(segs):
        L = math.dist(a, b)
        ux, uz = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        runs = [(0.0, L)]
        if i == longest and L > 2.2:
            g = L * (0.25 if h01("og", k) < 0.5 else 0.75)
            runs = [(0.0, g - 0.45), (g + 0.45, L)]
        for g0, g1 in runs:
            if g1 - g0 > 0.3:
                m = (g0 + g1) / 2
                walls.append([round(a[0] + ux * m, 2), round(a[1] + uz * m, 2), round(math.atan2(ux, uz), 3),
                              round(g1 - g0, 2), hedge])


def share_open_land(ways, areas, blocks, buildings, beds, corridor, roads, road_tree, zcfg, out):
    """Share out the land inside each block that nothing else has claimed. Each
    house (anything small and house-like) gets the bit nearest it, cut up with
    Voronoi cells: in front, a front garden with a low wall; behind, a back garden
    (lawn, paved yard, patio and lawn, or let go) fenced from its neighbours,
    sometimes with a shed. Railway land and building sites go to scrub, retail
    parks, schools and works to tarmac yards. Whatever's left is paving near a
    building and grass verge further off. Returns the area shared out (m2)."""
    lawns, patios, yards, scrub, verges, fence_lines, yard_wall_lines, sheds, front_walls = out
    house_kinds = HOUSEISH | {"terrace"}
    # One seed per house: OSM often maps a whole terrace as one long building, so
    # those get a seed every 5 m along the row.
    seeds, owner = [], []
    for t, p, _ in buildings:
        if t.get("building", "yes") not in house_kinds:
            continue
        if p.area <= 260.0:
            seeds.append(p.representative_point())
            owner.append(p)
            continue
        mrr = p.minimum_rotated_rectangle
        if p.area > 4000.0 or not isinstance(mrr, Polygon):
            continue
        c = list(mrr.exterior.coords)
        e = sorted([(c[0], c[1]), (c[1], c[2])], key=lambda ab: math.dist(*ab))
        (a, b), short = e[1], e[0]
        if math.dist(*short) > 16.0:
            continue                                  # a block of flats, not a row
        L = math.dist(a, b)
        ux, uz = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        # Along the row's centre line: the long edge, shifted to the middle.
        ox = (c[0][0] + c[2][0]) / 2 - (a[0] + b[0]) / 2
        oz = (c[0][1] + c[2][1]) / 2 - (a[1] + b[1]) / 2
        n = max(1, round(L / 5.0))
        for i in range(n):
            d = L * (i + 0.5) / n
            seeds.append(Point(a[0] + ux * d + ox, a[1] + uz * d + oz))
            owner.append(p)
    house_tree = shapely.STRtree(seeds)
    bpolys = [p for _, p, _ in buildings]
    all_tree = shapely.STRtree(bpolys)
    bed = Local(beds)
    zone_yard, zone_paved = [], []
    for z, g in zone_shapes(zcfg, ways):
        polys = [Polygon([(x, -y) for x, y in q.exterior.coords]) for q in polys_of(g)]
        if z["style"] == "industrial":
            zone_yard += polys
        elif z["style"] in ("naval", "gunwharf", "city_centre", "civic"):
            zone_paved += polys
    yard_z = Local(tagged_polys(ways, areas, YARD) + zone_yard)
    scrub_z = Local(tagged_polys(ways, areas, SCRUB))
    paved_z = Local(zone_paved)
    corr = Local([corridor])

    def to_road(pt):
        r = roads[int(road_tree.nearest(pt))]
        return r["line"].distance(pt) - r["w"] / 2

    total = 0.0
    for bi, blk in enumerate(polys_of(blocks)):
        if blk.area < 20.0:
            continue
        near_b = [bpolys[int(i)] for i in all_tree.query(blk)]
        blds = unary_union(near_b) if near_b else Polygon()
        open_ = blk.difference(blds).difference(bed.near(blk))
        open_ = unary_union([q for q in polys_of(open_) if q.area > 1.0])
        if open_.is_empty:
            continue
        total += open_.area
        sz, yz, pz = scrub_z.near(blk), yard_z.near(blk), paved_z.near(blk)
        nonres = unary_union([sz, yz, pz])
        res = open_.difference(nonres) if not nonres.is_empty else open_
        claimed = []
        h_idx = [int(i) for i in house_tree.query(blk, predicate="intersects")]
        if h_idx and not res.is_empty:
            pts = [seeds[i] for i in h_idx]
            if len(pts) == 1:
                cells = [blk.envelope.buffer(GARDEN_REACH)]
            else:
                vor = shapely.voronoi_polygons(shapely.MultiPoint(pts), extend_to=blk.envelope.buffer(60.0),
                                               ordered=True)
                cells = list(vor.geoms)
            cb = corr.near(blk.buffer(2.0))
            cb7, cb9 = cb.buffer(0.7), cb.buffer(0.9)
            cb_prep = shapely.prepared.prep(cb7) if not cb.is_empty else None
            runs = []
            for hi, cell in zip(h_idx, cells):
                hp, seed = owner[hi], seeds[hi]
                k = (round(seed.x), round(seed.y))
                g = cell.intersection(res).intersection(hp.buffer(GARDEN_REACH, quad_segs=2))
                for j, piece in enumerate(polys_of(g)):
                    if piece.area < 2.0:
                        continue
                    claimed.append(piece)
                    r = h01("gd", *k, j)
                    if piece.buffer(-0.5).is_empty:
                        patios.append(piece)         # a sliver: no room for a wall, let alone a lawn
                        continue
                    street = cb_prep is not None and cb_prep.intersects(piece)
                    front = street and to_road(piece.centroid) < to_road(seed) - 0.5
                    if front:
                        (lawns if r < 0.5 else patios).append(piece)
                        line = piece.exterior.intersection(cb7)
                        for ln in lines_of(linemerge(line) if line.geom_type == "MultiLineString" else line):
                            if ln.length > 0.8:
                                _gated(ln, front_walls, (k, j), 1 if h01("oh", *k) < 0.3 else 0)
                        continue
                    if piece.area < 25.0:
                        (patios if r < 0.75 else lawns).append(piece)
                    elif r < 0.5:
                        lawns.append(piece)
                    elif r < 0.72:
                        patios.append(piece)
                    elif r < 0.88:
                        pat = piece.intersection(hp.buffer(3.0, quad_segs=2))
                        patios += polys_of(pat)
                        lawns += polys_of(piece.difference(pat))
                    else:
                        scrub.append(piece)          # let go
                    runs.append(piece.exterior)
                    # A shed at the far end of the bigger ones.
                    if piece.area > 35.0 and h01("sh", *k, j) < 0.35:
                        far = piece.difference(hp.buffer(5.0)).buffer(-1.25)
                        if not far.is_empty:
                            c = far.representative_point()
                            dx, dz = seed.x - c.x, seed.y - c.y
                            dl = math.hypot(dx, dz) or 1.0
                            sheds.append((c.x, c.y, dx / dl, dz / dl, h01("sc", *k)))
            if runs:
                # Fences between the gardens: each shared edge once, none along a house.
                lines = unary_union(runs).difference(blds.buffer(0.4))
                for ln in lines_of(linemerge(lines) if lines.geom_type == "MultiLineString" else lines):
                    if ln.length < 0.8:
                        continue
                    if cb_prep is not None:
                        on_street = ln.intersection(cb9)
                        rest = ln.difference(cb9)
                        yard_wall_lines += [q for q in lines_of(linemerge(on_street) if on_street.geom_type ==
                                            "MultiLineString" else on_street) if q.length > 0.8]
                        ln_parts = lines_of(linemerge(rest) if rest.geom_type == "MultiLineString" else rest)
                    else:
                        ln_parts = [ln]
                    for q in ln_parts:
                        if q.length > 0.8:
                            m = q.interpolate(0.5, normalized=True)
                            fence_lines.append((q, "fence" if h01("fw", round(m.x), round(m.y)) < 0.55 else "wall"))
        rest = open_.difference(unary_union(claimed)) if claimed else open_
        if rest.is_empty:
            continue
        if not sz.is_empty:
            scrub += polys_of(rest.intersection(sz))
            rest = rest.difference(sz)
        if not yz.is_empty:
            yards += polys_of(rest.intersection(yz))
            rest = rest.difference(yz)
        if not pz.is_empty:
            rest = rest.difference(pz)                 # stays paving
        if not rest.is_empty:
            verges += polys_of(rest.difference(blds.buffer(2.5)))
    return total


def bay_lines(p):
    """White lines for a surface car park: back-to-back rows of 2.4 x 4.8 m bays
    with 6 m aisles, square to its longest side."""
    if p.area < 150.0:
        return Polygon()
    mrr = p.minimum_rotated_rectangle
    if not isinstance(mrr, Polygon):
        return Polygon()
    c = list(mrr.exterior.coords)
    e1 = (c[1][0] - c[0][0], c[1][1] - c[0][1])
    e2 = (c[2][0] - c[1][0], c[2][1] - c[1][1])
    u = e1 if math.hypot(*e1) >= math.hypot(*e2) else e2
    ul = math.hypot(*u)
    u = (u[0] / ul, u[1] / ul)
    v = (-u[1], u[0])
    o = c[0]
    pu = [(x - o[0]) * u[0] + (z - o[1]) * u[1] for x, z in p.exterior.coords]
    pv = [(x - o[0]) * v[0] + (z - o[1]) * v[1] for x, z in p.exterior.coords]
    u0, u1, v0, v1 = min(pu), max(pu), min(pv), max(pv)

    def rect(a0, b0, a1, b1):
        return Polygon([(o[0] + u[0] * a + v[0] * b, o[1] + u[1] * a + v[1] * b)
                        for a, b in ((a0, b0), (a1, b0), (a1, b1), (a0, b1))])

    lines = []
    s_ = v0 + 0.8
    while s_ + 4.8 <= v1 - 0.6:
        depth = 9.6 if s_ + 9.6 <= v1 - 0.6 else 4.8
        t = u0 + 1.0
        while t <= u1 - 1.0:
            lines.append(rect(t - 0.05, s_, t + 0.05, s_ + depth))
            t += 2.4
        if depth > 5.0:
            lines.append(rect(u0 + 1.0, s_ + 4.75, u1 - 1.0, s_ + 4.85))
        s_ += depth + 6.0
    if not lines:
        return Polygon()
    return unary_union(lines).intersection(p.buffer(-0.6))


def track_parts(tracks, ballast):
    """Concrete sleepers every 0.7 m and the two rails, standard gauge, wherever
    there's ballast to lay them on."""
    sleepers, rails = [], []
    for ln in tracks:
        ln = ln.simplify(0.1)
        if ln.length < 2.0:
            continue
        for side in (-0.75, 0.75):
            off = ln.offset_curve(side)
            for q in lines_of(off):
                rails.append(q.buffer(0.036, cap_style="flat"))
        d = 0.35
        while d < ln.length:
            p = ln.interpolate(d)
            q = ln.interpolate(min(d + 0.5, ln.length))
            r = ln.interpolate(max(d - 0.5, 0.0))
            tx, tz = q.x - r.x, q.y - r.y
            tl = math.hypot(tx, tz) or 1.0
            tx, tz = tx / tl, tz / tl
            nx, nz = -tz * 1.3, tx * 1.3
            tx, tz = tx * 0.13, tz * 0.13
            sleepers.append(Polygon([(p.x - nx - tx, p.y - nz - tz), (p.x + nx - tx, p.y + nz - tz),
                                     (p.x + nx + tx, p.y + nz + tz), (p.x - nx + tx, p.y - nz + tz)]))
            d += 0.7
    keep = shapely.prepared.prep(ballast)
    sleepers = [q for q in sleepers if keep.contains(q.centroid)]
    rails = unary_union(rails).intersection(ballast) if rails else Polygon()
    return MultiPolygon(sleepers) if sleepers else Polygon(), rails


# ---------------------------------------------------------------- the build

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
            width = ROAD_W[hw]
            try:
                width = max(width, float(t.get("lanes", 0)) * 3.1)
            except ValueError:
                pass
            roads.append({"line": line, "w": width, "t": hw, "n": t.get("name", ""), "refs": w.get("refs")})
        elif hw in WALK_W and t.get("footway") != "sidewalk":
            walks.append({"line": line, "w": WALK_W[hw], "t": hw, "n": t.get("name", ""), "refs": w.get("refs")})
    for w in ways:
        t = w["tags"]
        if t.get("amenity") == "parking" and w["closed"] and t.get("parking", "surface") == "surface":
            p = to_poly(proj_all(w["coords"]))
            if p is not None:
                parking.append(p)
    print(f"{len(roads)} roads, {len(walks)} walks, {len(parking)} car parks")

    road_surface = unary_union([r["line"].buffer(r["w"] / 2, quad_segs=4) for r in roads] + parking)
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
    blocked = corridor.union(clear_geom)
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
    for z, g in zone_shapes(zcfg, ways):
        if z["style"] in ("naval", "industrial", "gunwharf", "city_centre", "civic"):
            for q in polys_of(g):
                nofill.append(Polygon([(x, -y) for x, y in q.exterior.coords]))
    nofill_prep = shapely.prepared.prep(unary_union(nofill).union(clear_geom)) if nofill else shapely.prepared.prep(clear_geom)
    osm_tree = shapely.STRtree([p for _, p, _ in buildings])
    osm_polys = [p for _, p, _ in buildings]
    blocks = land.difference(corridor).difference(clear_geom)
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
    garden_grass = unary_union(garden_grass) if garden_grass else Polygon()
    garden_paved = unary_union(garden_paved) if garden_paved else Polygon()
    print(f"{len(garden_walls)} front garden walls")
    t0 = time.time()

    # ---- ground layers
    land_all = land.union(piers)
    pave = land.difference(road_surface).difference(beach_land)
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
    green = unary_union(green).intersection(pave) if green else Polygon()
    water = []
    for w in ways:
        if w["closed"] and w["tags"].get("natural") == "water":
            p = to_poly(proj_all(w["coords"]))
            if p is not None:
                water.append(p)
    water = unary_union(water).intersection(land).difference(road_surface) if water else Polygon()
    # Ballast under the tracks (the rest of the railway's land is scrub, below).
    rail, tracks = [], []
    for w in ways:
        t = w["tags"]
        if t.get("railway") in ("rail", "light_rail") and t.get("tunnel") != "yes" and t.get("bridge") != "yes":
            ln = LineString(proj_all(w["coords"]))
            tracks.append(ln)
            rail.append(ln.buffer(1.7, cap_style="flat"))
    rail = unary_union(rail).intersection(pave).difference(green) if rail else Polygon()
    green = green.difference(water)
    print(f"ground polygons {time.time() - t0:.0f} s")

    # ---- the land behind and between the buildings. It used to be paving slabs
    # wall to wall: every terrace's back gardens, retail parks, the goods yard.
    t0 = time.time()
    lawns, patios, yards, scrub, verges = [], [], [], [], []
    fence_lines, yard_wall_lines, sheds = [], [], []
    open_land = share_open_land(
        ways, areas, blocks=blocks, buildings=buildings, beds=[green, water, rail, beach_land,
        garden_grass, garden_paved, clear_geom], corridor=corridor, roads=roads, road_tree=road_tree,
        zcfg=json.load(open(ZONES_PATH)),
        out=(lawns, patios, yards, scrub, verges, fence_lines, yard_wall_lines, sheds, garden_walls))
    lawns = unary_union(lawns) if lawns else Polygon()
    patios = unary_union(patios) if patios else Polygon()
    yards = unary_union(yards) if yards else Polygon()
    scrub = unary_union(scrub) if scrub else Polygon()
    verges = unary_union(verges) if verges else Polygon()
    print(f"open land: {open_land / 1e6:.2f} km2 shared out; {len(fence_lines)} fence runs, "
          f"{len(yard_wall_lines)} yard walls, {len(sheds)} sheds ({time.time() - t0:.0f} s)")

    # Car parks: painted bays. Railway: sleepers and rails.
    bays = unary_union([bay_lines(p) for p in parking]) if parking else Polygon()
    sleepers, rails = track_parts(tracks, rail)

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

    layers = [("road", road_surface, 0.0), ("pave", pave, PAVE_H), ("grass", green, PAVE_H + 0.02),
              ("water", water, PAVE_H + 0.03), ("rail", rail, PAVE_H + 0.02),
              ("beach", beach, BEACH_Y), ("beach", beach_land.difference(road_surface), PAVE_H),
              ("grass", garden_grass, PAVE_H + 0.03), ("pave", garden_paved, PAVE_H + 0.02), ("pier", piers.difference(road_surface), PAVE_H),
              ("grass", lawns, PAVE_H + 0.03), ("pave", patios, PAVE_H + 0.02), ("road", yards, PAVE_H + 0.02),
              ("scrub", scrub, PAVE_H + 0.025), ("grass", verges, PAVE_H + 0.025), ("paint", bays, 0.012),
              ("kerb", sleepers, PAVE_H + 0.06), ("steel", rails, PAVE_H + 0.17)]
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

    print(f"ground layers {time.time() - t0:.0f} s ({FLAT_STATS['fixed']} polygons re-triangulated)")
    # The rails' sides (their tops are a ground layer).
    for p in polys_of(rails):
        p = shapely.geometry.polygon.orient(p, 1.0)
        for a, b in ring_segments(p.exterior):
            dx, dz = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dz)
            if L > 1e-3:
                mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                add_wall_strip(get(ground, chunk_of(*mid)), "steel", a, b, PAVE_H + 0.04, PAVE_H + 0.17, (dz / L, -dx / L))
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

    # Sea wall round the land, facing the water (skip the map's cut edges).
    edge = bounds.exterior.buffer(0.5)
    for p in polys_of(land_all):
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
        gw_line = land.boundary.intersection(gw_zone.buffer(10.0))
        for ln in lines_of(linemerge(gw_line) if gw_line.geom_type == "MultiLineString" else gw_line):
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

    # Front garden walls and hedges, as kit parts (props.gd gives them collision).
    for k, (gx, gz, ang, glen, hedge) in enumerate(garden_walls):
        kit.garden_wall(chunk_of(gx, gz), gx, gz, ang, glen, hedge, k)

    # Back gardens: close-board fences and brick yard walls between them, tall
    # walls where they meet the street (with collision), and the odd shed.
    n_fence = 0
    for ln, kind in fence_lines + [(q, "street") for q in yard_wall_lines]:
        coords = list(ln.simplify(0.25).coords)
        k = h01("fc", round(coords[0][0]), round(coords[0][1]))
        colour = [kit_place.FENCE_ORANGE, kit_place.WOOD, kit_place.FENCE_GREY][int(k * 3)]
        for a, b in zip(coords, coords[1:]):
            L = math.dist(a, b)
            if L < 0.3:
                continue
            ux, uz = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            n = (uz, -ux)
            mx, mz = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            # Fence bays are 1.8 m; walls go in lengths of up to 8 m (the kit's
            # scales are int16 thousandths).
            part, bay = ("st_fence", 1.8) if kind == "fence" else ("st_yardwall", 8.0)
            nb = max(1, math.ceil(L / bay))
            step = L / nb
            for i in range(nb):
                fx, fz = a[0] + ux * step * (i + 0.5), a[1] + uz * step * (i + 0.5)
                if kind == "fence":
                    kit.street(chunk_of(fx, fz), part, fx, fz, n, colour=colour, sx=step / 1.8)
                else:
                    kit.street(chunk_of(fx, fz), part, fx, fz, n, sx=step + 0.08)
            n_fence += 1
            if kind == "street":
                garden_walls.append([round(mx, 2), round(mz, 2), round(math.atan2(ux, uz), 3), round(L, 2), 2])
    for shx, shz, shnx, shnz, hc in sheds:      # (not nx_/nz_: chunk_of needs those)
        kit.street(chunk_of(shx, shz), "st_shed", shx, shz, (shnx, shnz),
                   colour=[kit_place.WOOD, kit_place.FENCE_GREY, kit_place.SHED_GREEN, kit_place.BROWN][int(hc * 4)])
    print(f"{n_fence} fence and wall runs, {len(sheds)} sheds")

    def party_wall(a, b, n, me):
        pt = Point((a[0] + b[0]) / 2 + n[0] * 0.35, (a[1] + b[1]) / 2 + n[1] * 0.35)
        return any(int(j) != me for j in btree.query(pt, predicate="intersects"))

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
        info = raw_style[src] if src < len(raw_style) else None
        st = info["style"] if info else (style_near(p) if src >= 1_000_000 else "civic")
        osm_given = levels is not None or hgt is not None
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
    print(f"{n_pitched} pitched roofs, {n_chimneys} chimneys, {n_bays} bay windows, {n_shops} shopfronts, {len(bins)} bins")

    # ---- write the tiles: one glTF binary per CHUNK square, streamed by the game.
    # Node names ending "-col" get trimesh collision when the game loads them.
    tile_dir = os.path.join(out_dir, "assets", "map", "tiles")
    os.makedirs(tile_dir, exist_ok=True)
    for old_tile in glob.glob(os.path.join(tile_dir, "*.tile")):
        os.remove(old_tile)
    materials = ["road", "pave", "kerb", "grass", "water", "rail", "beach", "pier", "scrub", "paint", "steel", "seawall", "walls", "roof",
                 "roof_flat", "modern", "floor"]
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
    for q in polys_of(land_all.simplify(1.5).buffer(0)):
        if q.area > 20.0:
            add_flat(floor, "floor", q, -0.01)
    write_glb(os.path.join(tile_dir, "floor.tile"), {"floor-colonly": floor}, materials)
    gzip_in_place(os.path.join(tile_dir, "floor.tile"))
    print(f"{len(tile_list)} tiles, {total / 1e6:.1f} MB")

    # ---- minimap picture, GTA radar style
    draw_minimap(os.path.join(out_dir, "assets", "map", "pompey_minimap.png"), (x0, z0, x1, z1), [
        ((34, 52, 64), land_all, (34, 52, 64)),
        ((150, 150, 152), road_surface, (66, 68, 70)),
        ((50, 74, 48), green, None),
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
                    edges.append([nid(refs[start]), nid(refs[i]), gw["w"], gw["t"], pts])
                start = i
    print(f"graph: {len(gnodes)} nodes, {len(edges)} edges")

    # ---- street lamps
    lamps, grid = [], {}
    land_p = shapely.prepared.prep(land)
    bld_tree = shapely.STRtree([p for _, p, _ in buildings] + special_polys)
    road_prep = shapely.prepared.prep(road_surface)
    for r in roads:
        if r["w"] < 5.5:
            continue
        line, k = r["line"], 0
        s = 8.0
        while s < line.length - 4.0:
            p = line.interpolate(s)
            q = line.interpolate(min(s + 1, line.length))
            tx, tz = q.x - p.x, q.y - p.y
            tl = math.hypot(tx, tz) or 1.0
            side = 1 if k % 2 == 0 else -1
            nx2, nz2 = -tz / tl * side, tx / tl * side
            lx, lz = p.x + nx2 * (r["w"] / 2 + 0.35), p.y + nz2 * (r["w"] / 2 + 0.35)
            pt = Point(lx, lz)
            cell = (int(lx // 10), int(lz // 10))
            near = any(math.dist((lx, lz), o) < 14 for dx in (-1, 0, 1) for dz in (-1, 0, 1) for o in grid.get((cell[0] + dx, cell[1] + dz), []))
            if not near and not road_prep.contains(pt) and land_p.contains(pt) and len(bld_tree.query(pt, predicate="intersects")) == 0 \
                    and not clear_geom.contains(pt):
                lamps.append([round(lx, 2), round(lz, 2), round(-nx2, 3), round(-nz2, 3)])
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
                    if common_prep.contains(tp) and not keep_clear.contains(tp) and not landmark_clear.contains(tp) and h01("av", round(tp.x), round(tp.y)) < 0.85:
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
                            groynes.append([round(pt.x, 2), round(pt.y, 2), round(pt.x + nx2 * (d + 6.0), 2),
                                            round(pt.y + nz2 * (d + 6.0), 2)])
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
            if land_p.contains(fp) and not road_prep.contains(fp) and not bld_tree.query(fp, predicate="intersects").size:
                seafront = near_coast.contains(fp)
                kind = "bench" if seafront else "bin"
                # Benches face the sea / road; bins just sit there.
                furniture.append([kind, round(fx, 2), round(fz, 2), round(math.atan2(-nx2, -nz2), 3)])
                kit.street(chunk_of(fx, fz), "st_bench" if seafront else "st_litter", fx, fz, (-nx2, -nz2))
            s_ += 55.0 if not near_coast.contains(pt) else 22.0
    # Benches beyond the main roads: along the paths in the parks and the Common,
    # along the prom facing the sea, and down the pedestrian precincts.
    n_bench = 0
    green_prep = shapely.prepared.prep(green)
    beach_prep = shapely.prepared.prep(beach_land)

    def bench_at(x, z, face):
        nonlocal n_bench
        fp = Point(x, z)
        if not land_p.contains(fp) or road_prep.contains(fp) or bld_tree.query(fp.buffer(1.0), predicate="intersects").size:
            return False
        furniture.append(["bench", round(x, 2), round(z, 2), round(math.atan2(face[0], face[1]), 3)])
        kit.street(chunk_of(x, z), "st_bench", x, z, face)
        n_bench += 1
        return True

    for wi, w in enumerate(walks):
        if "line" not in w or w["line"].length < 20.0:
            continue
        line = w["line"]
        precinct = w["t"] == "pedestrian"
        gap = 35.0 if precinct else 45.0
        s_ = h01("bo", wi) * gap
        while s_ < line.length - 3.0:
            pt = line.interpolate(s_)
            if precinct or green_prep.contains(pt):
                q = line.interpolate(min(s_ + 1.0, line.length))
                r = line.interpolate(max(s_ - 1.0, 0.0))
                tl = math.hypot(q.x - r.x, q.y - r.y) or 1.0
                sd = 1.0 if h01("bs", wi, round(s_)) < 0.5 else -1.0
                nx2, nz2 = -(q.y - r.y) / tl * sd, (q.x - r.x) / tl * sd
                off = w["w"] / 2 + 0.7
                bx, bz = pt.x + nx2 * off, pt.y + nz2 * off
                if precinct or green_prep.contains(Point(bx, bz)):
                    bench_at(bx, bz, (-nx2, -nz2))
            s_ += gap
    for pi, flat in enumerate(prom):
        ln = LineString(list(zip(flat[0::2], flat[1::2])))
        s_ = 8.0 + h01("po", pi) * 10.0
        while s_ < ln.length - 4.0:
            pt = ln.interpolate(s_)
            q = ln.interpolate(min(s_ + 1.0, ln.length))
            r = ln.interpolate(max(s_ - 1.0, 0.0))
            tl = math.hypot(q.x - r.x, q.y - r.y) or 1.0
            nx2, nz2 = -(q.y - r.y) / tl, (q.x - r.x) / tl
            for sd in (1.0, -1.0):                       # whichever side is the prom
                bx, bz = pt.x + nx2 * sd * 2.4, pt.y + nz2 * sd * 2.4
                if land_p.contains(Point(bx, bz)) and not beach_prep.contains(Point(bx, bz)):
                    bench_at(bx, bz, (-nx2 * sd, -nz2 * sd))
                    break
            s_ += 28.0
    print(f"{len(furniture)} bits of street furniture ({n_bench} benches in parks, on the prom and in precincts)")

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
            if land_p.contains(fp) and not road_prep.contains(fp) and not bld_tree.query(fp.buffer(0.6), predicate="intersects").size:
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
        "lamps": lamps,
        "parked": parked,
        "trees": trees,
        "bins": bins,
        "chimneys": chimneys,
        "garden_walls": garden_walls,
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
        "extras": extras,
    }
    os.makedirs(os.path.join(out_dir, "data"), exist_ok=True)
    with open(os.path.join(out_dir, "data", "pompey.json"), "w") as f:
        json.dump(data, f, separators=(",", ":"))
    print("done")


if __name__ == "__main__":
    main()
