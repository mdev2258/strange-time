"""Build the Pompey map from OpenStreetMap data.

    python build_map.py OUT_DIR tile1.osm tile2.osm ...      (or one .pbf / Overpass .json)

Writes:
    OUT_DIR/assets/map/pompey.glb   chunked meshes; "-col" nodes get trimesh collision on import
    OUT_DIR/data/pompey.json        roads, walking graph, lamps, POIs, landmarks, story plots

The map is real Portsmouth (Southsea, Fratton, Old Portsmouth/Gunwharf) squashed to 60%
horizontally. Heights, road widths and pavements stay full size so people and cars fit.
Map data (c) OpenStreetMap contributors, ODbL.
"""
import hashlib
import json
import math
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

BOX = (50.776, -1.113, 50.806, -1.055)   # south, west, north, east
LAT0, LON0 = 50.791, -1.084
SQUASH = 0.6
CHUNK = 200.0
PAVE_H = 0.12          # kerb height: pavements sit this far above the road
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
FILL_FRONT = 4.2    # made-up terraced house frontage (m, already squashed-ish)
FILL_DEPTH = 6.5

LANDMARKS = {   # lat, lon fallbacks; refined from OSM names where possible
    "spinnaker": (50.79553, -1.10856),
    "fratton_park": (50.79637, -1.06391),
    "southsea_castle": (50.77826, -1.08886),
    "south_parade_pier": (50.78140, -1.06730),
    "clarence_pier": (50.78590, -1.09950),
    "fratton_station": (50.79629, -1.07390),
}

COS0 = math.cos(math.radians(LAT0))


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


def ring_segments(ring):
    c = list(ring.coords)
    return [(c[i], c[i + 1]) for i in range(len(c) - 1)]


# ---------------------------------------------------------------- minimap

MINIMAP_PPM = 1.5    # pixels per metre in pompey_minimap.png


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

def main():
    out_dir = sys.argv[1]
    paths = sys.argv[2:]
    ways, areas, nodes = load(paths, BOX)
    print(f"loaded {len(ways)} ways, {len(areas)} areas, {len(nodes)} nodes")

    x0, z1 = proj(BOX[1], BOX[0])
    x1, z0 = proj(BOX[3], BOX[2])
    bounds = box(x0, z0, x1, z1)
    print(f"map is {x1 - x0:.0f} x {z1 - z0:.0f} m")

    # ---- buildings first pass (used to tell land from sea)
    raw_buildings = []
    for w in ways:
        t = w["tags"]
        if "building" in t and t["building"] not in ("no", "roof", "construction") and w["closed"]:
            p = to_poly(proj_all(w["coords"]))
            if p is not None:
                raw_buildings.append((t, p))
    for a in areas:
        t = a["tags"]
        if "building" in t and t["building"] not in ("no", "roof"):
            for ring in a["rings"]:
                p = to_poly(proj_all(ring))
                if p is not None:
                    raw_buildings.append((t, p))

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
    plots, clear = {}, []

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
        plots[key] = {
            "x": round(ox, 2), "z": round(oz, 2), "rot": round(rot, 4), "w": width, "d": depth,
            "road": r["n"], "road_w": r["w"],
            "kerb": [round(p.x + nx * kerb, 2), round(p.y + nz * kerb, 2)],
            "kerb_rot": round(math.atan2(tx, tz), 4),
            "pave": [round(p.x + nx * (r["w"] / 2 + PAVE_W * 0.5), 2), round(p.y + nz * (r["w"] / 2 + PAVE_W * 0.5), 2)],
        }

    res = ("residential", "unclassified", "living_street")
    make_plot("neil_flat", 50.7982, -1.0688, res, 9.0, 7.0)
    make_plot("kane_flat", 50.7852, -1.0800, res, 9.0, 7.0)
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
            for k in range(n):
                s0, s1 = L * k / n, L * (k + 1) / n
                pa = (a[0] + ux * s0, a[1] + uz * s0)
                pb = (a[0] + ux * s1, a[1] + uz * s1)
                quad = Polygon([pa, pb, (pb[0] + ix * FILL_DEPTH, pb[1] + iz * FILL_DEPTH),
                                (pa[0] + ix * FILL_DEPTH, pa[1] + iz * FILL_DEPTH)])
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
                buildings.append(({"building": "terrace", "building:levels": str(storeys)},
                                  Polygon(lot.simplify(0.05).exterior), 1_000_000 + rng_k))
                filled += 1
    print(f"filled {filled} made-up terraced houses")
    beach_land = unary_union(beach_land).buffer(0) if beach_land else Polygon()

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
              ("beach", beach, BEACH_Y), ("beach", beach_land.difference(road_surface), PAVE_H), ("pier", piers.difference(road_surface), PAVE_H)]
    for ix in range(nx_):
        for iz in range(nz_):
            cb = box(x0 + ix * CHUNK, z0 + iz * CHUNK, x0 + (ix + 1) * CHUNK, z0 + (iz + 1) * CHUNK)
            for mat, geom, y in layers:
                if geom.is_empty:
                    continue
                for p in polys_of(geom.intersection(cb)):
                    if p.area > 0.05:
                        add_flat(get(ground, (ix, iz)), mat, p, y)

    # Kerbs: the edge of the road surface, facing into the road.
    for p in polys_of(road_surface):
        for ring in [shapely.geometry.polygon.orient(p, 1.0).exterior] + list(shapely.geometry.polygon.orient(p, 1.0).interiors):
            for a, b in ring_segments(ring):
                dx, dz = b[0] - a[0], b[1] - a[1]
                L = math.hypot(dx, dz)
                if L < 1e-3:
                    continue
                mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                if not land_all.buffer(0.5).contains(Point(mid)):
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

    # Buildings.
    flat_kinds = {"apartments", "flats", "hotel", "commercial", "retail", "office", "civic", "public", "school",
                  "college", "university", "hospital", "industrial", "warehouse", "train_station",
                  "transportation", "sports_centre", "stadium", "grandstand", "supermarket", "church",
                  "cathedral", "chapel", "garage", "garages", "shed", "kiosk", "service", "toilets", "bunker"}
    n_pitched = 0
    for t, p, src in buildings:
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
        if hgt is None:
            if levels is None:
                levels = {"apartments": 4, "flats": 4, "hotel": 4, "commercial": 3, "retail": 2, "office": 3,
                          "civic": 3, "public": 3, "school": 2, "college": 3, "university": 3, "hospital": 4,
                          "supermarket": 2}.get(kind)
            if levels is not None:
                hgt = levels * 2.8 + 0.5
            else:
                hgt = {"church": 11.0, "cathedral": 16.0, "chapel": 8.0, "industrial": 8.0, "warehouse": 8.0,
                       "train_station": 8.0, "transportation": 6.0, "sports_centre": 9.0, "stadium": 10.0,
                       "grandstand": 10.0, "garage": 2.6, "garages": 2.6, "shed": 2.4, "hut": 2.4,
                       "kiosk": 2.8, "service": 3.0, "toilets": 3.0, "bunker": 3.0}.get(kind, 6.1)
        hgt = min(hgt, 80.0) + PAVE_H
        seed = h01("b", src)
        brick = 1.0 if (seed * 7.31) % 1.0 < 0.62 else 0.0
        lit = 0.08 + 0.3 * ((seed * 13.7) % 1.0)
        col = [seed, brick, lit, 1.0]
        p = shapely.geometry.polygon.orient(p, 1.0)
        c = p.centroid
        key = chunk_of(c.x, c.y)
        wm = get(walls, key)
        for a, b in ring_segments(p.exterior):
            dx, dz = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dz)
            if L < 0.05:
                continue
            add_wall_strip(wm, "walls", a, b, 0.0, hgt, (dz / L, -dx / L), uv1=[L, hgt], col=col)

        rm = get(roofs, key)
        rect = p.minimum_rotated_rectangle
        fill = p.area / max(rect.area, 1e-6)
        pitched = False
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
                    # gable end, in wall material, with no windows (uv1.y = hgt)
                    tri = np.array([P(side * ha, -hb, hgt), P(side * ha, hb, hgt), P(side * ha, 0, hgt + rise)])
                    gn = np.tile([ua[0] * side, 0.0, ua[1] * side], (3, 1))
                    guv = np.array([[0, hgt], [2 * hb, hgt], [hb, hgt + rise]])
                    rm.add("walls", tri, gn, guv, fix_winding(tri, np.array([0, 1, 2]), gn),
                           uv1=np.tile([2 * hb, hgt], (3, 1)), col=np.tile(col, (3, 1)))
                n_pitched += 1
        if not pitched:
            add_flat(rm, "roof_flat", p, hgt)
    print(f"{n_pitched} pitched roofs")

    # ---- write the glb
    meshes = {}
    for (ix, iz), m in sorted(ground.items()):
        meshes[f"ground_{ix}_{iz}-col"] = m
    for (ix, iz), m in sorted(walls.items()):
        meshes[f"walls_{ix}_{iz}-col"] = m
    for (ix, iz), m in sorted(roofs.items()):
        meshes[f"roofs_{ix}_{iz}"] = m
    os.makedirs(os.path.join(out_dir, "assets", "map"), exist_ok=True)
    write_glb(os.path.join(out_dir, "assets", "map", "pompey.glb"), meshes,
              ["road", "pave", "kerb", "grass", "water", "rail", "beach", "pier", "seawall", "walls", "roof", "roof_flat"])

    # ---- minimap picture, GTA radar style
    draw_minimap(os.path.join(out_dir, "assets", "map", "pompey_minimap.png"), (x0, z0, x1, z1), [
        ((34, 52, 64), land_all, (34, 52, 64)),
        ((150, 150, 152), road_surface, (66, 68, 70)),
        ((50, 74, 48), green, None),
        ((40, 64, 82), water, None),
        ((58, 54, 50), rail, None),
        ((112, 102, 82), beach.union(beach_land.difference(road_surface)), None),
        ((92, 76, 60), piers, None),
        ((40, 41, 45), unary_union([p for _, p, _ in buildings]), None),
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
    bld_tree = shapely.STRtree([p for _, p, _ in buildings])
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
            if not near and not road_prep.contains(pt) and land.contains(pt) and len(bld_tree.query(pt, predicate="intersects")) == 0 \
                    and not clear_geom.contains(pt):
                lamps.append([round(lx, 2), round(lz, 2), round(-nx2, 3), round(-nz2, 3)])
                grid.setdefault(cell, []).append((lx, lz))
            s += 30.0
            k += 1
    print(f"{len(lamps)} lamps")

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
        "credit": "Map data (c) OpenStreetMap contributors, ODbL. Squashed to 60% horizontally.",
        "squash": SQUASH, "origin": [LAT0, LON0],
        "bounds": [round(x0, 1), round(z0, 1), round(x1, 1), round(z1, 1)],
        "pave_h": PAVE_H,
        "minimap_ppm": MINIMAP_PPM,
        "roads": [{"t": r["t"], "w": r["w"], "n": r["n"], "p": [round(v, 2) for xy in part.coords for v in xy]}
                  for r in roads for part in lines_of(r["line"].intersection(bounds)) if part.length > 1.0],
        "graph": {"nodes": gnodes, "edges": edges},
        "lamps": lamps,
        "plots": plots,
        "landmarks": {k: [round(v[0], 1), round(v[1], 1)] for k, v in landmarks.items()},
        "pois": pois,
    }
    os.makedirs(os.path.join(out_dir, "data"), exist_ok=True)
    with open(os.path.join(out_dir, "data", "pompey.json"), "w") as f:
        json.dump(data, f, separators=(",", ":"))
    print("done")


if __name__ == "__main__":
    main()
