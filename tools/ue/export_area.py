"""Cut an area of the island out of the map data, in Unreal's units and axes, for PCG.

    python3 tools/ue/export_area.py [--area walmer_road] [--centre X,Z | --plot neil_flat] [--radius 300]
    python3 tools/ue/export_area.py --area fratton_southsea          (a box: see AREAS)

Reads data/pompey.json and data/ue/buildings.json.gz (written by tools/pompey/build_map.py),
and data/ue/road_tags.json (one-way, speed limits: tools/ue/fetch_road_tags.py) if it's there,
and writes unreal/Data/<area>.json. The schema is in unreal/Data/README.md.

Unreal axes: X east, Y south, Z up, centimetres. The area's centre becomes Unreal's origin
(keeps numbers small near the player); "offset_m" says where that is on the island, in the
game's metres (x east, z south), so areas can be stitched back together.
"""
import argparse
import gzip
import json
import math
import os
from collections import defaultdict

from shapely import STRtree
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from build_area import SHOP_STREETS, STOREY, h01, polys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
CM = 100.0

# Named areas: the slice of town each milestone works in.
AREAS = {
    # M2's fidelity test: Neil's flat on Walmer Road and the streets round it.
    "walmer_road": {"plot": "neil_flat", "radius": 300.0},
    # M3: Acts 1-2 (Hollis Local, The Anchor, the Orchard Road lock-ups, Flat 2B, Neil's flat,
    # Fratton Park) and 150 m round them: [x0, x1, z0, z1] in game metres. Streamed with World
    # Partition, so its meshes are cut in 64 m cells (half a 128 m streaming cell) and the bench
    # camera stands on Fratton Road.
    "fratton_southsea": {"box": [135.0, 1568.0, -1049.0, 794.0], "cell_m": 64.0, "view_road": "Fratton Road"},
    # The seafront south of it, from Clarence Pier to the Cockleshell memorial and South Parade Pier
    # to the Castle. centre_of: the same origin as Fratton/Southsea, so the two levels line up.
    "southsea_seafront": {"box": [-1300.0, 1700.0, 794.0, 1500.0], "cell_m": 64.0, "view_road": "Clarence Esplanade",
                          "centre_of": "fratton_southsea"},
    # The look pass's test bed: a stretch of Albert Road, small enough to rebuild in minutes.
    "albert_road": {"box": [450.0, 900.0, 420.0, 580.0], "cell_m": 64.0, "view_road": "Albert Road",
                    "centre_of": "fratton_southsea"},
}

# Player starts in a box area: name -> story plot. Each stands on the pavement 0.9 m out from
# the plot's front door, facing the street. Both flats are "Flat 2B" in the Godot game: Neil's
# on Walmer Road (where the game starts) and Kane's "squat" on Napier Road.
STARTS = {"Neil_Start": "neil_flat", "Napier_2B": "kane_flat"}

# Lock-up garages OSM doesn't have, where build_map.py fills the frontage with made-up
# terraces instead: (x, z) in the game's metres and a radius. Made-up houses inside become a
# "garages" building (build_area.py gives it a door per bay), and their garden walls go.
GARAGES = [
    (877.6, -821.1, 15.0),     # Renny Road, by the Street View spot (Max)
]


# Shopping parades: OSM often draws a whole block of shops as one outline, which build_map.py takes
# for a warehouse (big, no house tag). In a box area, one that fronts a shopping street is cut into
# what's there: shops with flats over, 1 to 3 to a building, each building its own height and brick
# or render, PARADE_DEPTH deep, with single-storey extensions behind.
PARADE_KINDS = {"yes", "retail", "commercial"}
PARADE_DEPTH, PARADE_UNIT, PARADE_REACH = 10.0, 5.2, 15.0          # metres


def shop_parking(roads):
    """Cars in the bays along the shopping streets, which the game's map leaves empty (it parks only on
    side roads): (x, z, facing x, z, variant). In runs of six bays, on one side of the road or the other,
    or neither, and none within 12 m of a side road."""
    lines = [LineString(list(zip(r["p"][::2], r["p"][1::2]))) for r in roads if len(r["p"]) >= 4]
    kept = [r for r in roads if len(r["p"]) >= 4]
    for r, line in zip(kept, lines):
        if r.get("n") not in SHOP_STREETS:
            continue
        others = unary_union([o for q, o in zip(kept, lines) if q.get("n") != r["n"] and o.distance(line) < 5.0])
        for i in range(int((line.length - 12.0) // 5.8)):
            s = 9.0 + 5.8 * i
            p, q = line.interpolate(s), line.interpolate(s + 0.5)
            run = h01("bays", r["n"], round(line.coords[0][0]), i // 6)
            if run > 0.75 or h01("bay", round(p.x), round(p.y)) > 0.7 or p.distance(others) < 12.0:
                continue
            side = 1.0 if run < 0.375 else -1.0
            tx, tz = (q.x - p.x) * 2.0, (q.y - p.y) * 2.0
            off = side * (r["w"] / 2.0 - 1.05)
            yield round(p.x - tz * off, 2), round(p.y + tx * off, 2), tx * side, tz * side, int(h01("pc", round(p.x), i) * 8)


def parade(b, streets, shops):
    """b (game metres) cut into its parade: a list of buildings, or None if it isn't one. streets:
    the shopping streets' centre lines; shops: the named places' points."""
    if b.get("style") != "industrial" or not b.get("shed") or b.get("kind") not in PARADE_KINDS or streets.is_empty:
        return None
    poly = Polygon(b["ring"])
    if not poly.is_valid or (b["kind"] != "yes" and sum(poly.distance(s) < 3.0 for s in shops) < 2):
        return None             # a real superstore keeps its shed
    ring = b["ring"]
    walls = [(LineString([ring[i], ring[(i + 1) % len(ring)]]), w) for i, w in enumerate(b["walls"])
             if ring[i] != ring[(i + 1) % len(ring)]]
    simple = poly.simplify(0.5)
    c = list(simple.exterior.coords)
    fronts = []
    for p, q in zip(c, c[1:]):
        L = math.dist(p, q)
        mid = Point((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
        if L >= 4.0 and streets.distance(mid) < PARADE_REACH and \
                min(walls, key=lambda w: w[0].distance(mid))[1] not in ("", "p"):
            fronts.append((L, p, q))
    if not fronts:
        return None

    def record(g, n, **kw):
        g = max(polys(g.buffer(0)), key=lambda q: q.area)
        r = [list(v) for v in list(g.exterior.coords)[:-1]]
        ws = []
        for v0, v1 in zip(r, r[1:] + r[:1]):     # an edge of the old outline keeps its wall; a cut is a party wall
            e = LineString([v0, v1])
            on = [w for ls, w in walls if ls.buffer(0.6).contains(e.interpolate(0.5, normalized=True))
                  and ls.buffer(0.6).intersection(e).length > 0.6 * e.length]
            ws.append(on[0] if on else "p")
        return {**{k: v for k, v in b.items() if k not in ("shed", "levels", "name", "osm_height")},
                "id": b["id"] * 100 + n, "ring": r, "walls": ws, **kw}

    out, left = [], poly
    for L, p, q in sorted(fronts, reverse=True):
        u = ((q[0] - p[0]) / L, (q[1] - p[1]) / L)
        n = (-u[1], u[0])
        if not simple.contains(Point((p[0] + q[0]) / 2 + n[0] * 0.5, (p[1] + q[1]) / 2 + n[1] * 0.5)):
            n = (-n[0], -n[1])                  # inwards
        units = max(1, round(L / PARADE_UNIT))
        at = lambda s, o: (p[0] + u[0] * s + n[0] * o, p[1] + u[1] * s + n[1] * o)      # noqa: E731
        i = 0
        while i < units:
            k = min(1 + int(h01("parade", b["id"], round(p[0]), i) * 3), units - i)
            s0, s1 = i * L / units - (1.0 if i == 0 else 0.0), (i + k) * L / units + (1.0 if i + k == units else 0.0)
            strip = Polygon([at(s0, -1.0), at(s1, -1.0), at(s1, PARADE_DEPTH), at(s0, PARADE_DEPTH)])
            i += k
            piece = left.intersection(strip)
            for g in getattr(piece, "geoms", [piece]):
                if isinstance(g, Polygon) and g.area > 12.0:
                    j = len(out)
                    levels = 3 if h01("pstorey", b["id"], j) < 0.45 else 2
                    out.append(record(Polygon(g.exterior), j, kind="yes", style="flat_terrace", levels=levels,
                                      h=round(levels * STOREY["flat_terrace"] / CM + 0.56 + 0.3 * h01("ph", b["id"], j), 2),
                                      brick=1.0 if h01("pbrick", b["id"], j) < 0.6 else 0.0))
                    left = left.difference(g.buffer(0.01))
    for g in getattr(left, "geoms", [left]):
        if isinstance(g, Polygon) and g.area > 10.0:
            out.append(record(Polygon(g.exterior), len(out), kind="shed", style="outbuilding", shed=True, h=3.2))
    return out


def load_json(path):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt") as f:
        return json.load(f)


JOIN_CM = 3000.0     # pieces of road closer than 30 m are joined (GPS routes along shared points)


def join_roads(roads):
    """Roads join only where they share an exact point, and OSM leaves gaps: the area falls into
    pieces GPS can't route between. Each piece, biggest first, is joined to the growing main one
    if its nearest vertices are within JOIN_CM: its end moves onto that vertex, or, from its middle,
    a two-point stub of the same road goes there. Mutates roads."""
    comp = {}

    def find(a):
        while comp.setdefault(a, a) != a:
            comp[a] = comp[comp[a]]
            a = comp[a]
        return a

    key = lambda pt: (round(pt[0]), round(pt[1]))      # noqa: E731
    for r in roads:
        for a, b in zip(r["points"], r["points"][1:]):
            comp[find(key(a))] = find(key(b))
    pieces = defaultdict(list)
    for r in roads:
        pieces[find(key(r["points"][0]))].append(r)
    if len(pieces) < 2:
        return
    order = sorted(pieces, key=lambda k: -sum(len(r["points"]) for r in pieces[k]))
    main = [pt for r in pieces[order[0]] for pt in r["points"]]
    tree = STRtree([Point(pt) for pt in main])
    n = 0
    for k in order[1:]:
        best = None
        for r in pieces[k]:
            for i, pt in enumerate(r["points"]):
                j = int(tree.nearest(Point(pt)))
                d = math.dist(pt, main[j])
                if best is None or d < best[0]:
                    best = (d, r, i, main[j])
        d, r, i, target = best
        if 0.0 < d <= JOIN_CM:
            if i in (0, len(r["points"]) - 1):
                r["points"][i] = list(target)
            else:
                roads.append({**r, "points": [list(r["points"][i]), list(target)]})
            n += 1
        main += [pt for r2 in pieces[k] for pt in r2["points"]]
        tree = STRtree([Point(pt) for pt in main])
    print(f"roads: {len(pieces)} pieces, {n} joined within {JOIN_CM / 100:.0f} m")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--area", default="walmer_road", help="output name (and a preset, if it's one of AREAS)")
    ap.add_argument("--plot", help="centre on a story plot from pompey.json (neil_flat, pub...)")
    ap.add_argument("--centre", help="centre as X,Z in game metres")
    ap.add_argument("--radius", type=float, help="metres")
    ap.add_argument("--box", help="a box instead of a circle: X0,X1,Z0,Z1 in game metres")
    ap.add_argument("--out", help="output path (default unreal/Data/<area>.json)")
    a = ap.parse_args()

    preset = AREAS.get(a.area, {})
    pompey = load_json(os.path.join(ROOT, "data", "pompey.json"))
    bpath = os.path.join(ROOT, "data", "ue", "buildings.json.gz")
    if not os.path.exists(bpath):
        raise SystemExit(f"{bpath} is missing: run tools/pompey/build_map.py (README, 'Rebuilding the map') first")
    buildings = load_json(bpath)["buildings"]

    tpath = os.path.join(ROOT, "data", "ue", "road_tags.json")
    tagged = [(LineString(w["points"]), w) for w in load_json(tpath)["ways"]] if os.path.exists(tpath) else []
    ttree = STRtree([ls for ls, _ in tagged])

    def road_tags(ls, name):
        """OSM's oneway (1 along our points, -1 against) and maxspeed for a road, from the
        tagged way nearest its middle (fetch_road_tags.py); same name first."""
        mid = ls.interpolate(0.5, normalized=True)
        hits = [tagged[i] for i in ttree.query(mid.buffer(3.0)) if tagged[i][0].distance(mid) < 3.0]
        if not hits:
            return {}
        w_ls, w = min(hits, key=lambda h: (h[1]["name"] != name, h[0].distance(mid)))
        out = {}
        if w["mph"]:
            out["mph"] = w["mph"]
        if w["oneway"]:
            d = ls.project(mid)
            a, b = ls.interpolate(max(d - 1.0, 0.0)), ls.interpolate(min(d + 1.0, ls.length))
            e = w_ls.project(mid)
            c, f = w_ls.interpolate(max(e - 1.0, 0.0)), w_ls.interpolate(min(e + 1.0, w_ls.length))
            along = (b.x - a.x) * (f.x - c.x) + (b.y - a.y) * (f.y - c.y)
            out["oneway"] = w["oneway"] if along >= 0 else -w["oneway"]
        return out

    box = [float(v) for v in a.box.split(",")] if a.box else preset.get("box")
    if box:
        ob = AREAS[preset["centre_of"]]["box"] if preset.get("centre_of") else box
        cx, cz = (ob[0] + ob[1]) / 2, (ob[2] + ob[3]) / 2
    elif a.centre:
        cx, cz = (float(v) for v in a.centre.split(","))
    else:
        plot = pompey["plots"][a.plot or preset.get("plot", "neil_flat")]
        cx, cz = plot["x"], plot["z"]
    radius = round(math.hypot(box[1] - cx, box[3] - cz), 2) if box else a.radius or preset.get("radius", 300.0)

    def near(x, z, pad=0.0):
        if box:
            return box[0] - pad <= x <= box[1] + pad and box[2] - pad <= z <= box[3] + pad
        return math.hypot(x - cx, z - cz) <= radius + pad

    def garages(pts):
        return any(math.hypot(x - gx, z - gz) <= r for x, z in pts for gx, gz, r in GARAGES)

    def ue(x, z, y=0.0):
        """Game metres (x east, z south, y up) to Unreal centimetres around the area's centre."""
        return [round((x - cx) * CM, 1), round((z - cz) * CM, 1), round(y * CM, 1)]

    def yaw(dx, dz):
        """A direction in the game's x/z plane as an Unreal yaw in degrees (0 = east, 90 = south)."""
        return round(math.degrees(math.atan2(dz, dx)), 2)

    pave = pompey.get("pave_h", 0.06)
    out = {
        "version": 1,
        "area": a.area,
        "units": "cm; X east, Y south, Z up; origin at offset_m",
        "offset_m": [round(cx, 2), round(cz, 2)],
        "radius_m": radius,
        "pave_h_cm": round(pave * CM, 1),
        "credit": pompey.get("credit", "Map data (c) OpenStreetMap contributors, ODbL"),
    }
    if box:     # the box around the origin, in cm: [x0, x1, y0, y1]; and the mesh cell size
        out["box_cm"] = [round((box[0] - cx) * CM, 1), round((box[1] - cx) * CM, 1),
                         round((box[2] - cz) * CM, 1), round((box[3] - cz) * CM, 1)]
        out["cell_cm"] = preset.get("cell_m", 50.0) * CM
        out["view_road"] = preset.get("view_road", "")
        out["starts"] = []
        for name, key in STARTS.items():
            pl = pompey["plots"][key]
            (dx, dz), (nx, nz) = pl["door"], pl["door_n"]
            if near(dx, dz):
                out["starts"].append({"name": name, "pos": ue(dx + nx * 0.9, dz + nz * 0.9, pl.get("door_y", pave) + 1.0),
                                      "yaw": yaw(nx, nz)})

    # Buildings: in if any corner is inside the circle, so terraces aren't cut in half.
    parades = 0
    if box:
        streets = unary_union([LineString(list(zip(r["p"][::2], r["p"][1::2]))) for r in pompey["roads"]
                               if r.get("n") in SHOP_STREETS and len(r["p"]) >= 4])
        shops = [Point(p["x"], p["z"]) for p in pompey["pois"]]
        cut = []
        for b in buildings:
            pieces = parade(b, streets, shops) if any(near(x, z) for x, z in b["ring"]) else None
            parades += bool(pieces)
            cut += pieces or [b]
        buildings = cut
        print(f"{parades} blocks on the shopping streets cut into parades")
    bl = []
    for b in buildings:
        if not any(near(x, z) for x, z in b["ring"]):
            continue
        rec = {k: v for k, v in b.items() if k not in ("ring", "h")}
        rec["ring"] = [ue(x, z)[:2] for x, z in b["ring"]]
        rec["h_cm"] = round(b["h"] * CM, 1)
        if b.get("made_up") and garages(b["ring"]):
            rec.update(kind="garages", style="garages", levels=1, h_cm=240.0)
        bl.append(rec)
    out["buildings"] = bl

    # Roads: whole polylines if any point is in (pompey.json stores them flat: x0, z0, x1, z1...).
    roads = []
    for r in pompey["roads"]:
        p = r["p"]
        pts = [(p[i], p[i + 1]) for i in range(0, len(p) - 1, 2)]
        if not any(near(x, z, r.get("w", 0.0)) for x, z in pts):
            continue
        rec = {"type": r["t"], "name": r.get("n", ""), "width_cm": round(r["w"] * CM, 1),
               "points": [ue(x, z)[:2] for x, z in pts]}
        rec.update(road_tags(LineString(pts), rec["name"]))
        roads.append(rec)
    if "box_cm" in out:      # a big area (Walmer Road's stay as they were): see join_roads
        join_roads(roads)
    out["roads"] = roads

    # Street lamps: [x, z, toward_x, toward_z, deck height or null, 1 if a seafront lamp].
    out["lamps"] = [{"pos": ue(l[0], l[1], l[4] if len(l) > 4 and l[4] is not None else pave),
                     "yaw": yaw(l[2], l[3]), "seafront": bool(len(l) > 5 and l[5] == 1)}
                    for l in pompey["lamps"] if near(l[0], l[1])]

    # Parked cars: [x, z, rot, variant, model?]. Godot's rot faces (sin rot, cos rot).
    out["parked"] = [{"pos": ue(c[0], c[1]), "yaw": yaw(math.sin(c[2]), math.cos(c[2])), "variant": c[3],
                      **({"model": c[4]} if len(c) > 4 else {})}
                     for c in pompey["parked"] if near(c[0], c[1])]
    if "box_cm" in out:
        out["parked"] += [{"pos": ue(x, z), "yaw": yaw(tx, tz), "variant": v}
                          for x, z, tx, tz, v in shop_parking(pompey["roads"]) if near(x, z)]

    # Trees: [x, z, scale].
    out["trees"] = [{"pos": ue(t[0], t[1]), "scale": t[2]} for t in pompey["trees"] if near(t[0], t[1])]

    # Front garden walls and hedges: [x, z, angle, length, hedge]. The angle is atan2(ux, uz)
    # of the wall's own direction.
    out["garden_walls"] = [{"pos": ue(g[0], g[1]), "yaw": yaw(math.sin(g[2]), math.cos(g[2])),
                            "length_cm": round(g[3] * CM, 1), "hedge": bool(g[4])}
                           for g in pompey["garden_walls"] if near(g[0], g[1]) and not garages([g[:2]])]

    # Street furniture: [kind, x, z, angle]: bins, benches, bollards, post boxes...
    out["furniture"] = [{"kind": f[0], "pos": ue(f[1], f[2]), "yaw": yaw(math.sin(f[3]), math.cos(f[3]))}
                        for f in pompey["furniture"] if near(f[1], f[2])]

    # Named places (shops, pubs, cafes), for signage.
    out["pois"] = [{"name": p["n"], "kind": p["k"], "pos": ue(p["x"], p["z"])}
                   for p in pompey["pois"] if near(p["x"], p["z"])]

    path = a.out or os.path.join(ROOT, "unreal", "Data", f"{a.area}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(out, f, separators=(",", ":"))
    counts = ", ".join(f"{len(out[k])} {k}" for k in
                       ("buildings", "roads", "lamps", "parked", "trees", "garden_walls", "furniture", "pois"))
    print(f"{path}: {counts} ({os.path.getsize(path) // 1024} KB)")


if __name__ == "__main__":
    main()
