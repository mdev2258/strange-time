"""Traffic lanes for an area, from pompey.json's road graph: unreal/Data/<area>.lanes.json.

    python tools/ue/build_lanes.py [--area fratton_southsea] [--plot lanes.png]

Driving on the left. A lane per direction along each stretch of road, placed in what the parked
cars leave, and a short lane for each way through a junction. Follow "next" to drive. The format
is in unreal/Data/README.md. Check: python tools/ue/test_lanes.py
"""
import argparse
import json
import math
import os
from collections import Counter, defaultdict

import shapely
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import substring

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
AREAS = ("walmer_road", "albert_road", "fratton_southsea")     # the seafront waits for M5
RANK = {"motorway": 7, "trunk": 6, "primary": 5, "secondary": 4, "tertiary": 3, "unclassified": 2,
        "residential": 1, "living_street": 0}
CAR_W, CAR_L = 190.0, 440.0      # cm
MATCH = 150.0                    # cm: a tagged way or roundabout this near all along is this stretch


def unit(a, b):
    d = math.dist(a, b) or 1.0
    return (b[0] - a[0]) / d, (b[1] - a[1]) / d


def left(u):
    """The unit vector to the left of heading u (X east, Y south)."""
    return u[1], -u[0]


def offset(pts, d):
    """The polyline pts moved d cm to the left of its direction."""
    out = []
    for i, p in enumerate(pts):
        a = unit(pts[i - 1], p) if i else unit(p, pts[1])
        b = unit(p, pts[i + 1]) if i + 1 < len(pts) else a
        n, m = left(a), left(b)
        k = max(1.0 + n[0] * m[0] + n[1] * m[1], 0.5)        # the mitre, held back on hairpins
        out.append((p[0] + (n[0] + m[0]) * d / k, p[1] + (n[1] + m[1]) * d / k))
    return out


def bezier(p0, u0, p1, u1):
    """From p0 heading u0 to p1 heading u1."""
    d = math.dist(p0, p1)
    k = max(d * 0.7, 250.0) if u0[0] * u1[0] + u0[1] * u1[1] < -0.5 else d * 0.4     # U-turns bulge out
    c0, c1 = (p0[0] + u0[0] * k, p0[1] + u0[1] * k), (p1[0] - u1[0] * k, p1[1] - u1[1] * k)
    n = max(2, min(12, int(d / 100.0) + 1))
    return [tuple((1 - t) ** 3 * p0[i] + 3 * (1 - t) ** 2 * t * c0[i] + 3 * (1 - t) * t * t * c1[i] + t ** 3 * p1[i]
                  for i in (0, 1)) for t in (j / n for j in range(n + 1))]


def footprint(car):
    x, y = car["pos"][:2]
    u = (math.cos(math.radians(car["yaw"])), math.sin(math.radians(car["yaw"])))
    return LineString([(x - u[0] * CAR_L / 2, y - u[1] * CAR_L / 2), (x + u[0] * CAR_L / 2, y + u[1] * CAR_L / 2)]) \
        .buffer(CAR_W / 2, cap_style="flat")


def dodge(pts, cars):
    """pts bent sideways round any footprint in cars it would clip: on a bend, parked cars stick out."""
    line = LineString(pts)
    near = [c for c in cars if line.distance(c) < CAR_W / 2 - 5.0]
    if not near:
        return pts
    pts = list(shapely.segmentize(line, 100.0).coords)
    normals = [left(unit(pts[max(i - 1, 0)], pts[min(i + 1, len(pts) - 1)])) for i in range(len(pts))]
    shift = [0.0] * len(pts)                                      # left positive
    for car in near:                                              # one side per car, or it zigzags
        i = min(range(len(pts)), key=lambda i: car.centroid.distance(Point(pts[i])))
        n = normals[i]
        away = -1.0 if (car.centroid.x - pts[i][0]) * n[0] + (car.centroid.y - pts[i][1]) * n[1] > 0 else 1.0
        for i, (p, n) in enumerate(zip(pts, normals)):
            d = 0.0
            while d < 300.0 and car.distance(Point(p[0] + n[0] * away * d, p[1] + n[1] * away * d)) < CAR_W / 2:
                d += 10.0
            shift[i] = max(shift[i], d * away, key=abs)
    ramp = [max((math.copysign(max(abs(s) - 30.0 * abs(i - j), 0.0), s) for j, s in enumerate(shift)), key=abs)
            for i in range(len(pts))]                             # eased in and out, 30 cm a metre
    return [(p[0] + n[0] * d, p[1] + n[1] * d) for p, n, d in zip(pts, normals, ramp)]


def drivable(nexts):
    """The lanes with a way in and a way out, once every lane without is gone. Separate loops all stay:
    an area's edge can split its streets into pieces that only meet outside it."""
    back = defaultdict(set)
    for v, ws in enumerate(nexts):
        for w in ws:
            back[w].add(v)
    keep = set(range(len(nexts)))
    while bad := {v for v in keep if keep.isdisjoint(nexts[v]) or keep.isdisjoint(back[v])}:
        keep -= bad
    return keep


def lanes(area, graph, tags=(), junctions=None):
    """The lanes of area (its <area>.json) from pompey.json's graph, road_tags.json's ways and
    junctions.json: a list of {"points", "next", "mph", "room_cm", ...}, and how many were cut off."""
    cx, cz = area["offset_m"]
    cm = lambda x, z: ((x - cx) * 100.0, (z - cz) * 100.0)
    junctions = junctions or {"roundabouts": [], "signs": []}

    if "box_cm" in area:
        x0, x1, y0, y1 = area["box_cm"]
        zone = box(x0, y0, x1, y1)
    else:
        zone = Point(0.0, 0.0).buffer(area["radius_m"] * 100.0)

    edges = []
    for k, e in enumerate(graph["edges"]):
        pts = [cm(e[4][i], e[4][i + 1]) for i in range(0, len(e[4]) - 1, 2)]
        if e[3] == "pedestrian" or e[0] == e[1]:                       # ponytail: no loop-on-itself closes
            continue
        # Cut at the area's edge, or cars drive off into nothing: a cut end is a dead end of its own.
        part = LineString(pts).intersection(zone)
        for n, piece in enumerate(getattr(part, "geoms", [part])):
            if piece.geom_type != "LineString" or piece.is_empty:
                continue
            q = list(piece.coords)
            a = e[0] if math.dist(q[0], pts[0]) < 1.0 else ("cut", k, n, 0)
            b = e[1] if math.dist(q[-1], pts[-1]) < 1.0 else ("cut", k, n, 1)
            if (a, b) != (e[0], e[1]) and piece.length < 500.0:          # a stub the cut left
                continue
            edges.append({"a": a, "b": b, "w": e[2] * 100.0, "t": e[3].replace("_link", ""), "pts": q,
                          "line": piece, "parked": []})

    # One-way, speed limit and roundabout: the OSM way lying along the stretch.
    def along(ways):
        lines = [LineString([cm(*p) for p in w]) for w in ways]
        tree = shapely.STRtree(lines)

        def match(ls):
            samples = [ls.interpolate(f, normalized=True) for f in (0.25, 0.5, 0.75)]
            hits = [(max(lines[i].distance(s) for s in samples), int(i)) for i in tree.query(samples[1].buffer(MATCH))]
            d, i = min(hits, default=(MATCH, None))
            if d >= MATCH:
                return None, 0
            mid = lines[i].project(samples[1])
            u = unit(lines[i].interpolate(max(mid - 50.0, 0.0)).coords[0], lines[i].interpolate(mid + 50.0).coords[0])
            v = unit(samples[0].coords[0], samples[2].coords[0])
            return i, 1 if u[0] * v[0] + u[1] * v[1] >= 0 else -1
        return match

    tags = [w for w in tags if len(w["points"]) > 1]
    tagged, ring = along([w["points"] for w in tags]), along(junctions["roundabouts"])
    for e in edges:
        i, d = tagged(e["line"])
        r, rd = ring(e["line"])
        e["ring"] = r is not None
        e["one"] = rd if e["ring"] else d * tags[i]["oneway"] if i is not None else 0
        e["mph"] = i is not None and tags[i]["mph"] or (20 if RANK.get(e["t"], 1) <= 1 else 30)

    prints = [footprint(c) for c in area.get("parked", [])]
    ptree = shapely.STRtree(prints)

    def clear(pts):
        return dodge(pts, [prints[i] for i in ptree.query(LineString(pts), predicate="dwithin", distance=CAR_W / 2)])

    # The parked cars: which side of which stretch, and how far out from the middle.
    tree = shapely.STRtree([e["line"] for e in edges])
    for car in area.get("parked", []):
        p = Point(car["pos"][:2])
        u = (math.cos(math.radians(car["yaw"])), math.sin(math.radians(car["yaw"])))
        for i in tree.query(p.buffer(600.0)):
            e = edges[i]
            best = None                                    # the segment it's parked beside, not just the nearest
            for q, r in zip(e["pts"], e["pts"][1:]):
                v = unit(q, r)
                n = left(v)
                t = (p.x - q[0]) * v[0] + (p.y - q[1]) * v[1]
                side = (p.x - q[0]) * n[0] + (p.y - q[1]) * n[1]
                if abs(u[0] * v[0] + u[1] * v[1]) > 0.8 and abs(side) <= e["w"] / 2.0:
                    hit = max(-t, t - math.dist(q, r), 0.0), abs(side), side
                    best = min(best or hit, hit)
            if best and best[0] <= CAR_L / 2:
                e["parked"].append(best[2])

    arms = defaultdict(list)                 # node -> [(edge index, unit vector away from the node)]
    for i, e in enumerate(edges):
        arms[e["a"]].append((i, unit(e["pts"][0], e["line"].interpolate(min(800.0, e["line"].length)).coords[0])))
        arms[e["b"]].append((i, unit(e["pts"][-1], e["line"].interpolate(max(e["line"].length - 800.0, 0.0)).coords[0])))

    def trim(node, i):
        """How far short of the node a lane on edge i stops, to leave room to turn."""
        others = [edges[j]["w"] / 2.0 for j, _ in arms[node] if j != i]
        t = 300.0 if not others else 100.0 if len(arms[node]) == 2 else max(others) + 100.0
        return min(t, edges[i]["line"].length * 0.45)

    out = []
    for i, e in enumerate(edges):
        half = e["w"] / 2.0
        hi = min([half] + [o - CAR_W / 2 for o in e["parked"] if o > 0])       # the free width, left positive
        lo = max([-half] + [o + CAR_W / 2 for o in e["parked"] if o <= 0])
        mid, free = (lo + hi) / 2.0, hi - lo
        piece = list(substring(e["line"], trim(e["a"], i), e["line"].length - trim(e["b"], i)).coords)
        two = not e["one"] and not e["ring"]
        single = two and free < 395.0                       # no room to pass: both ways down the middle
        for way in (1, -1):
            if e["one"] and way != e["one"]:
                continue
            d = mid + (way * free / 4.0 if two and not single else 0.0)
            pts = clear(offset(piece, d))
            lane = {"points": pts if way == 1 else pts[::-1], "edge": i, "from": e["a"] if way == 1 else e["b"],
                    "to": e["b"] if way == 1 else e["a"], "mph": e["mph"],
                    "room_cm": max(0.0, free / 4.0 if two and not single else free / 2.0)}
            if single:
                lane["single"] = True
            if e["ring"]:
                lane["roundabout"] = True
            out.append(lane)

    # Who gives way. At a junction the two straightest of the most important roads have priority;
    # on to a roundabout everyone gives way to the ring.
    minis = [cm(x, z) for kind, x, z in junctions["signs"] if kind == "mini_roundabout"]
    node_at = {}
    for i, e in enumerate(edges):
        node_at[e["a"]], node_at[e["b"]] = e["pts"][0], e["pts"][-1]
    yields = set()                                          # (node, edge index)
    for node, here in arms.items():
        if len(here) < 3:
            continue
        if any(edges[i]["ring"] for i, _ in here):
            yields |= {(node, i) for i, _ in here if not edges[i]["ring"]}
        elif any(math.dist(node_at[node], m) < 300.0 for m in minis):
            yields |= {(node, i) for i, _ in here}
        else:
            key = lambda arm: (RANK.get(edges[arm[0]]["t"], 1), edges[arm[0]]["w"])
            best = max(map(key, here))
            top = [a for a in here if key(a) == best]
            pairs = [(a, b) for a in top for b in (top if len(top) > 1 else here) if a[0] != b[0]]
            a, b = min(pairs, key=lambda ab: ab[0][1][0] * ab[1][1][0] + ab[0][1][1] * ab[1][1][1])
            yields |= {(node, i) for i, _ in here if i not in (a[0], b[0])}
    for lane in out:
        if (lane["to"], lane["edge"]) in yields:
            lane["give_way"] = True

    # Signs on the ground win: the lane ending nearest each give-way or stop line.
    if out:
        ltree = shapely.STRtree([LineString(l["points"]) for l in out])
        for kind, x, z in junctions["signs"]:
            p = cm(x, z)
            near = [(math.dist(out[i]["points"][-1], p), int(i)) for i in ltree.query(Point(p).buffer(500.0), predicate="intersects")]
            if kind != "mini_roundabout" and near and min(near)[0] < 2000.0:
                out[min(near)[1]]["give_way" if kind == "give_way" else "stop"] = True

    # Ways through each node.
    leaving = defaultdict(list)
    for j, lane in enumerate(out):
        leaving[lane["from"]].append(j)
    for lane in out:
        lane["next"] = []
    for lane in out[:]:
        u0 = unit(*lane["points"][-2:])
        turns = []
        for j in leaving[lane["to"]]:
            u1 = unit(*out[j]["points"][:2])
            turns.append((j, u1, math.degrees(math.atan2(u0[0] * u1[1] - u0[1] * u1[0], u0[0] * u1[0] + u0[1] * u1[1]))))
        onward = [t for t in turns if out[t[0]]["edge"] != lane["edge"] and abs(t[2]) < 160.0]
        for j, u1, a in onward or turns:                    # turning back only when there's nowhere else
            curve = bezier(lane["points"][-1], u0, out[j]["points"][0], u1)
            link = {"points": [curve[0]] + clear(curve)[1:-1] + [curve[-1]], "next": [j],
                    "mph": min(lane["mph"], out[j]["mph"]), "room_cm": min(lane["room_cm"], out[j]["room_cm"]),
                    "turn": "straight" if abs(a) < 35 else "u" if abs(a) > 150 else "right" if a > 0 else "left"}
            lane["next"].append(len(out))
            out.append(link)

    # Only lanes a car can get to and get away from (one-way streets that leave the area go).
    keep = sorted(drivable([l["next"] for l in out]))
    new = {old: k for k, old in enumerate(keep)}
    cut = len(out) - len(keep)
    kept = []
    for old in keep:
        lane = {k: v for k, v in out[old].items() if k not in ("edge", "from", "to")}
        lane["next"] = [new[j] for j in lane["next"] if j in new]
        lane["points"] = [[round(x), round(y)] for x, y in lane["points"]]
        line = LineString(lane["points"])                        # honest where it still has to squeeze past
        lane["room_cm"] = round(min([lane["room_cm"]] + [prints[i].distance(line) for i in
                                    ptree.query(line, predicate="dwithin", distance=lane["room_cm"])]))
        kept.append(lane)
    return kept, cut


def check(area, result):
    """Faults by kind: {name: [lane indices]}. Empty lists all round are what's wanted."""
    lines = [LineString(l["points"]) for l in result]
    built = shapely.STRtree([Polygon(b["ring"]) for b in area["buildings"] if len(b["ring"]) >= 3])
    cars = shapely.STRtree([footprint(c) for c in area.get("parked", [])])
    return {
        "no way out": [i for i, l in enumerate(result) if not l["next"]],
        "no way in": sorted(set(range(len(result))) - {j for l in result for j in l["next"]}),
        "gap to next": [i for i, l in enumerate(result) for j in l["next"]
                        if math.dist(l["points"][-1], result[j]["points"][0]) > 2.0],
        "through a building": sorted({int(i) for i in built.query(lines, predicate="intersects")[0]}),
        # a car on the lane may brush a parked one by no more than 15 cm
        "into a parked car": sorted({int(i) for i in cars.query(lines, predicate="dwithin", distance=CAR_W / 2 - 15.0)[0]}),
    }


def plot(area, result, path, size=4000):
    from PIL import Image, ImageDraw
    xs = [p[0] for l in result for p in l["points"]]
    ys = [p[1] for l in result for p in l["points"]]
    s = size / max(max(xs) - min(xs), max(ys) - min(ys))
    at = lambda p: ((p[0] - min(xs)) * s + 10, (p[1] - min(ys)) * s + 10)
    im = Image.new("RGB", (int((max(xs) - min(xs)) * s) + 20, int((max(ys) - min(ys)) * s) + 20), "white")
    d = ImageDraw.Draw(im)
    for b in area["buildings"]:
        d.polygon([at(p) for p in b["ring"]], fill=(225, 215, 205))
    for c in area.get("parked", []):
        d.polygon([at(p) for p in footprint(c).exterior.coords], fill=(150, 150, 150))
    for l in result:
        colour = (0, 150, 0) if "turn" in l else (220, 0, 200) if l.get("roundabout") else \
            (230, 130, 0) if l.get("single") else (30, 60, 220)
        pts = [at(p) for p in l["points"]]
        d.line(pts, fill=colour, width=1 if "turn" in l else 2)
        if "turn" not in l:
            u = unit(pts[-2], pts[-1])
            tip, n = pts[-1], left(u)
            d.polygon([tip, (tip[0] - 9 * u[0] + 4 * n[0], tip[1] - 9 * u[1] + 4 * n[1]),
                       (tip[0] - 9 * u[0] - 4 * n[0], tip[1] - 9 * u[1] - 4 * n[1])],
                      fill=(220, 0, 0) if l.get("give_way") or l.get("stop") else colour)
    im.save(path)


def load(*path):
    with open(os.path.join(ROOT, *path), encoding="utf-8") as f:
        return json.load(f)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--area", choices=AREAS, help="one area (default: all of them)")
    ap.add_argument("--plot", help="also draw the lanes to this .png")
    a = ap.parse_args()
    graph = load("data", "pompey.json")["graph"]
    tags, junctions = load("data", "ue", "road_tags.json")["ways"], load("data", "ue", "junctions.json")
    for name in [a.area] if a.area else AREAS:
        area = load("unreal", "Data", f"{name}.json")
        result, cut = lanes(area, graph, tags, junctions)
        path = os.path.join(ROOT, "unreal", "Data", f"{name}.lanes.json")
        with open(path, "w", newline="\n") as f:
            json.dump({"version": 1, "area": name, "units": area["units"], "credit": area["credit"], "lanes": result},
                      f, separators=(",", ":"))
        road = [l for l in result if "turn" not in l]
        flags = Counter(k for l in result for k in ("give_way", "stop", "roundabout", "single") if l.get(k))
        print(f"{name}: {len(road)} lanes ({sum(LineString(l['points']).length for l in road) / 1e5:.1f} km), "
              f"{len(result) - len(road)} junction links, {cut} cut off; {dict(flags)}; "
              f"faults {({k: len(v) for k, v in check(area, result).items()})}; {os.path.getsize(path) // 1024} KB")
        if a.plot:
            plot(area, result, a.plot)


if __name__ == "__main__":
    main()
