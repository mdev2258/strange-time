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
from shapely.geometry import LineString, Point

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
