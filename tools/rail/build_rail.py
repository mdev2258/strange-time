"""Build data/rail.json: the railway on Portsea Island, from OpenStreetMap.

    python3 tools/rail/build_rail.py OUT_DIR path/to/osm/*.osm

Reads the same raw OSM as tools/pompey/build_map.py (fetch_osm_api.py; the rail
corridor is enough), and writes OUT_DIR/data/rail.json for scripts/railway.gd and
scripts/stations.gd. The map tiles aren't touched, so this runs in seconds.

What's in it (map metres, x east, z south, like pompey.json):
  tracks     every running line, siding and crossover, densified, with a height at
             each point (top of the sleepers). The Harbour to Portsmouth & Southsea
             stretch is up on its viaduct; everything else is at ground level.
  nodes      where tracks meet (for routing trains later).
  platforms  outlines, top height and the edges that face a track.
  stations   names, positions, entrances, footbridges and building outlines.
  bridges    roads that cross over the line, with their ramps (the map is flat, so
             the road is lifted over the track rather than the track sunk under it).
  footbridges standalone footbridges over the line.
  spans      roads that pass under the viaduct (arches there).
  fences     the palisade along the ground-level line.
  crossings  level crossings (Cosham).

Map data (c) OpenStreetMap contributors, ODbL.
"""
import json
import math
import os
import sys

from shapely.geometry import LineString, MultiLineString, Point, Polygon, box
from shapely.ops import unary_union, linemerge

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pompey"))
from osm_load import load  # noqa: E402

BOX = (50.7745, -1.1165, 50.8480, -1.0215)
LAT0, LON0 = 50.791, -1.084
COS0 = math.cos(math.radians(LAT0))

GROUND_H = 0.30        # top of the sleepers on ordinary ballast (rail head +0.16)
VIADUCT_H = 5.80       # the same up on the Harbour viaduct: about 4.6 m clear under the deck
SMALL_BRIDGE_H = 1.30  # short bridges elsewhere (Portcreek, culverts)
GRADE = 1.0 / 30.0     # the climb up to the viaduct
STEP = 4.0             # densify tracks to this spacing
RAIL_HEAD = 0.16
PLATFORM_ABOVE_RAIL = 0.915
DECK_TOP = 5.55        # road bridges: top of the road over the line
RAMP_GRADE = 0.085
FENCE_OFF = 3.4        # fence this far out from the outermost track centreline

ROAD_W = {
    "motorway": 10.0, "trunk": 9.0, "primary": 8.5, "secondary": 7.5, "tertiary": 7.0,
    "motorway_link": 6.0, "trunk_link": 6.0, "primary_link": 6.0, "secondary_link": 6.0, "tertiary_link": 6.0,
    "unclassified": 6.0, "residential": 6.0, "living_street": 5.0, "service": 4.0, "road": 6.0,
}
PATHS = {"footway", "cycleway", "path", "steps", "pedestrian", "bridleway", "track"}

STATIONS = {   # the stations trains stop at, plus Cosham (scenery: the map reaches it)
    "Portsmouth Harbour": {"key": "harbour", "kind": "terminus"},
    "Portsmouth and Southsea": {"key": "pns", "kind": "split"},
    "Fratton": {"key": "fratton", "kind": "through"},
    "Hilsea": {"key": "hilsea", "kind": "halt"},
    "Cosham": {"key": "cosham", "kind": "halt"},
}


def proj(lon, lat):
    return ((lon - LON0) * COS0 * 111320.0, -(lat - LAT0) * 110574.0)


def proj_all(coords):
    return [proj(lon, lat) for lon, lat in coords]


def key(p):
    return (round(p[0], 2), round(p[1], 2))


def r2(v):
    return round(v, 2)


def flat(pts):
    return [r2(v) for p in pts for v in p]


def densify(pts, step):
    out = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        d = math.dist(a, b)
        n = max(1, int(math.ceil(d / step)))
        for i in range(1, n + 1):
            t = i / n
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def layer(t):
    try:
        return int(t.get("layer", "0"))
    except ValueError:
        return 0


def main():
    out_dir = sys.argv[1]
    ways, areas, nodes = load(sys.argv[2:], BOX)
    pompey = json.load(open(os.path.join(out_dir, "data", "pompey.json")))
    tiles = pompey["tiles"]
    tsz, tx0, tz0 = tiles["size"], tiles["x0"], tiles["z0"]
    have = {tuple(t) for t in tiles["list"]}

    def on_map(p):
        return (math.floor((p[0] - tx0) / tsz), math.floor((p[1] - tz0) / tsz)) in have

    # ------------------------------------------------------------ stations
    stations = {}
    for n in nodes:
        t = n["tags"]
        if t.get("railway") == "station" and t.get("name") in STATIONS:
            s = STATIONS[t["name"]]
            x, z = proj(n["lon"], n["lat"])
            stations[s["key"]] = {"name": t["name"].replace(" and ", " & "), "kind": s["kind"],
                                  "pos": [r2(x), r2(z)], "platforms": [], "entrances": [],
                                  "buildings": [], "footbridges": []}

    def nearest_station(p, within=400.0):
        best, bd = None, within
        for k, s in stations.items():
            d = math.dist(p, s["pos"])
            if d < bd:
                best, bd = k, d
        return best

    # ------------------------------------------------------------ tracks
    raw = []
    for w in ways:
        t = w["tags"]
        if t.get("railway") != "rail" or t.get("usage") == "tourism":
            continue
        pts = proj_all(w["coords"])
        if len(pts) < 2:
            continue
        svc = t.get("service", "")
        elevated_tag = layer(t) >= 1 and (t.get("bridge") == "yes" or t.get("embankment") == "yes")
        raw.append({"pts": pts, "service": svc, "elev": elevated_tag, "bridge": t.get("bridge") == "yes",
                    "name": t.get("name", ""), "ref": t.get("railway:track_ref", "")})
    # De-duplicate ways that came in twice (overlapping download tiles).
    seen, uniq = set(), []
    for r in raw:
        k = (key(r["pts"][0]), key(r["pts"][-1]), len(r["pts"]))
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    raw = uniq

    # Platform outlines first: the high-level platforms at PNS hold the viaduct up.
    platforms = []
    for w in ways:
        t = w["tags"]
        if t.get("railway") != "platform" and not (t.get("public_transport") == "platform" and "railway" in t):
            continue
        if not w["closed"]:
            continue
        poly = Polygon(proj_all(w["coords"]))
        if not poly.is_valid:
            poly = poly.buffer(0)
        if poly.area < 50.0:
            continue
        platforms.append({"poly": poly, "ref": t.get("ref", ""), "layer": layer(t),
                          "shelter": t.get("shelter") == "yes"})
    seen_p = set()
    platforms = [p for p in platforms if not (key(p["poly"].centroid.coords[0]) in seen_p
                                              or seen_p.add(key(p["poly"].centroid.coords[0])))]
    high_platforms = unary_union([p["poly"].buffer(4.0) for p in platforms if p["layer"] >= 1])

    # Densify into a vertex graph keyed by position.
    tracks = []
    for r in raw:
        pts = densify(r["pts"], STEP)
        tracks.append({**r, "pts": pts, "h": [0.0] * len(pts)})

    # Target heights: up on the viaduct between Harbour and PNS (x < -380: west of the
    # low-level platforms), a little lift over short bridges elsewhere.
    road_lines = unary_union([LineString(proj_all(w["coords"])) for w in ways
                              if w["tags"].get("highway") in ROAD_W and w["tags"].get("bridge") != "yes"
                              and len(w["coords"]) > 1])
    for tr in tracks:
        tr["over_road"] = tr["elev"] and tr["bridge"] and LineString(tr["pts"]).intersects(road_lines)
    for tr in tracks:
        for i, p in enumerate(tr["pts"]):
            if tr["elev"] and (p[0] < -380.0 or tr["over_road"]):
                tr["h"][i] = VIADUCT_H
            elif tr["elev"] and tr["bridge"]:
                tr["h"][i] = SMALL_BRIDGE_H
            elif high_platforms.contains(Point(p)) and tr["service"] == "":
                tr["h"][i] = VIADUCT_H
            else:
                tr["h"][i] = GROUND_H

    # Smooth the main lines into ramps (max-plus relaxation along running lines only:
    # a siding mustn't drag a ramp off sideways).
    vid = {}
    verts = []      # [height]
    adj = {}
    for ti, tr in enumerate(tracks):
        tr["vid"] = []
        for i, p in enumerate(tr["pts"]):
            k = key(p)
            if k not in vid:
                vid[k] = len(verts)
                verts.append(tr["h"][i])
            else:
                verts[vid[k]] = max(verts[vid[k]], tr["h"][i])
            tr["vid"].append(vid[k])
        if tr["service"] == "":
            for a, b, pa, pb in zip(tr["vid"], tr["vid"][1:], tr["pts"], tr["pts"][1:]):
                d = math.dist(pa, pb)
                adj.setdefault(a, []).append((b, d))
                adj.setdefault(b, []).append((a, d))
    changed = True
    while changed:
        changed = False
        for a, lst in adj.items():
            for b, d in lst:
                v = verts[a] - d * GRADE
                if v > verts[b] + 1e-6:
                    verts[b] = v
                    changed = True
    for tr in tracks:
        tr["h"] = [verts[v] for v in tr["vid"]]
        if tr["service"] != "":
            # Sidings and crossovers: straight between their ends.
            h0, h1 = tr["h"][0], tr["h"][-1]
            L = LineString(tr["pts"]).length
            acc = 0.0
            hs = [h0]
            for a, b in zip(tr["pts"], tr["pts"][1:]):
                acc += math.dist(a, b)
                hs.append(h0 + (h1 - h0) * acc / max(L, 0.01))
            tr["h"] = [max(h, GROUND_H) for h in hs]
    # A crossover between a line on the ramp and one on the ground can't be built.
    tracks = [tr for tr in tracks if not (tr["service"] in ("crossover", "siding", "spur")
                                          and abs(tr["h"][0] - tr["h"][-1]) > 0.4)]

    # Clip to the map.
    clipped = []
    for tr in tracks:
        run = []
        for p, h, v in zip(tr["pts"], tr["h"], tr["vid"]):
            if on_map(p):
                run.append((p, h, v))
            else:
                if len(run) > 1:
                    clipped.append({**tr, "run": run})
                run = []
        if len(run) > 1:
            clipped.append({**tr, "run": run})

    # Per-vertex flags, worked out here because shapely makes it easy:
    #   1 / 2   nothing alongside on the left / right within 5 m (viaduct parapets go there)
    #   4 / 8   the conductor rail is on the left / right (0 for neither: junctions, sidings)
    #   16      a road or path passes under here (viaduct span, not solid wall)
    plat_union_all = unary_union([pl["poly"] for pl in platforms])
    runs_geo = [LineString([p for p, h, v in tr["run"]]) for tr in clipped]
    for ti, tr in enumerate(clipped):
        others = unary_union([g for j, g in enumerate(runs_geo) if j != ti]) if len(runs_geo) > 1 else Polygon()
        flags = []
        pts = [p for p, h, v in tr["run"]]
        for i, p in enumerate(pts):
            a = pts[max(0, i - 1)]
            b = pts[min(len(pts) - 1, i + 1)]
            dx, dz = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dz) or 1.0
            # Right of travel = (-dz, dx) in x/z with z south (matches railway.gd).
            rx, rz = -dz / L, dx / L
            f = 0
            hl = Point(p[0] - rx * 3.5, p[1] - rz * 3.5)
            hr = Point(p[0] + rx * 3.5, p[1] + rz * 3.5)
            if others.distance(hl) > 1.8:
                f |= 1
            if others.distance(hr) > 1.8:
                f |= 2
            if tr["service"] == "":
                cl = Point(p[0] - rx * 1.15, p[1] - rz * 1.15)
                cr = Point(p[0] + rx * 1.15, p[1] + rz * 1.15)
                dl = min(others.distance(cl), plat_union_all.distance(cl) + 0.3)
                dr = min(others.distance(cr), plat_union_all.distance(cr) + 0.3)
                if max(dl, dr) > 0.9:
                    f |= 4 if dl > dr else 8
            flags.append(f)
        # Keep the conductor rail on one side for a while: no flip-flopping.
        side = [(4 if f & 4 else 8 if f & 8 else 0) for f in flags]
        smooth = []
        for i in range(len(side)):
            win = side[max(0, i - 6):i + 7]
            l, r = win.count(4), win.count(8)
            smooth.append(0 if side[i] == 0 else (4 if l >= r else 8))
        tr["flags"] = [(f & ~12) | s for f, s in zip(flags, smooth)]

    node_count = {}
    for tr in clipped:
        for v in (tr["run"][0][2], tr["run"][-1][2]):
            node_count[v] = node_count.get(v, 0) + 1
    out_tracks = []
    for i, tr in enumerate(clipped):
        pts = [p for p, h, v in tr["run"]]
        hs = [h for p, h, v in tr["run"]]
        out_tracks.append({
            "id": i,
            "kind": tr["service"] or "main",
            "name": tr["name"],
            "ref": tr["ref"],
            "p": [r2(c) for p, h in zip(pts, hs) for c in (p[0], h, p[1])],
            "a": tr["run"][0][2], "b": tr["run"][-1][2],
            "f": tr["flags"],
        })
    print(f"{len(out_tracks)} tracks, {sum(LineString([(t['p'][i], t['p'][i + 2]) for i in range(0, len(t['p']), 3)]).length for t in out_tracks) / 1000:.1f} km")

    def track_lines(maxh=99.0, minh=-1.0, kinds=None):
        out = []
        for t in out_tracks:
            if kinds and t["kind"] not in kinds:
                continue
            seg = []
            for i in range(0, len(t["p"]), 3):
                x, h, z = t["p"][i:i + 3]
                if minh <= h <= maxh:
                    seg.append((x, z))
                else:
                    if len(seg) > 1:
                        out.append(LineString(seg))
                    seg = []
            if len(seg) > 1:
                out.append(LineString(seg))
        return out

    all_lines = unary_union(track_lines())
    ground_lines = unary_union(track_lines(maxh=1.0))
    high_lines = unary_union(track_lines(minh=2.5))

    def track_height_at(p):
        best, bd = GROUND_H, 1e9
        for t in out_tracks:
            for i in range(0, len(t["p"]), 3):
                d = (t["p"][i] - p[0]) ** 2 + (t["p"][i + 2] - p[1]) ** 2
                if d < bd:
                    bd, best = d, t["p"][i + 1]
        return best

    # ------------------------------------------------------------ platforms
    for pl in platforms:
        poly = pl["poly"]
        c = poly.centroid
        if not on_map((c.x, c.y)):
            continue
        st = nearest_station((c.x, c.y))
        top = track_height_at((c.x, c.y)) + RAIL_HEAD + PLATFORM_ABOVE_RAIL
        ring = list(poly.exterior.coords)
        if poly.exterior.is_ccw:
            ring = ring[::-1]
        edges = []
        cur = []
        for a, b in zip(ring, ring[1:]):
            for q in densify([a, b], 2.0)[:-1]:
                faces = all_lines.distance(Point(q)) < 2.6
                if faces:
                    cur.append(q)
                elif cur:
                    if len(cur) > 1:
                        edges.append(cur)
                    cur = []
        if len(cur) > 1:
            edges.append(cur)
        mrr = poly.minimum_rotated_rectangle
        mc = list(mrr.exterior.coords)
        e1 = (mc[1][0] - mc[0][0], mc[1][1] - mc[0][1])
        e2 = (mc[2][0] - mc[1][0], mc[2][1] - mc[1][1])
        lv = e1 if math.hypot(*e1) >= math.hypot(*e2) else e2
        entry = {"ref": pl["ref"], "station": st, "top": r2(top),
                 "poly": flat(ring[:-1]), "edges": [flat(e) for e in edges if LineString(e).length > 3.0],
                 "axis": [r2(c.x), r2(c.y), r2(math.atan2(lv[0], lv[1])), r2(max(math.hypot(*e1), math.hypot(*e2))),
                          r2(min(math.hypot(*e1), math.hypot(*e2)))],
                 "shelter": pl["shelter"]}
        if st:
            stations[st]["platforms"].append(len([1 for s in stations.values() for _ in s["platforms"]]))
        entry["id"] = sum(len(s["platforms"]) for s in stations.values()) - 1 if st else -1
        pl["entry"] = entry
    out_platforms = [pl["entry"] for pl in platforms if "entry" in pl]
    for i, p in enumerate(out_platforms):
        p["id"] = i
    for s in stations.values():
        s["platforms"] = [p["id"] for p in out_platforms if stations.get(p["station"]) is s]
    platform_union = unary_union([pl["poly"] for pl in platforms])

    # ------------------------------------------------------------ station extras
    for n in nodes:
        t = n["tags"]
        p = proj(n["lon"], n["lat"])
        if t.get("railway") == "train_station_entrance" or (t.get("public_transport") == "entrance"):
            st = nearest_station(p, 250.0)
            if st:
                stations[st]["entrances"].append([r2(p[0]), r2(p[1])])
    for w in ways:
        t = w["tags"]
        if t.get("building") in ("train_station", "roof", "transportation") or t.get("railway") == "station":
            if not w["closed"]:
                continue
            poly = Polygon(proj_all(w["coords"]))
            if not poly.is_valid or poly.area < 20.0:
                continue
            st = nearest_station((poly.centroid.x, poly.centroid.y), 220.0)
            if st:
                b = {"kind": t.get("building", "station"), "poly": flat(list(poly.exterior.coords)[:-1]),
                     "layer": layer(t), "levels": t.get("building:levels", "")}
                if b not in stations[st]["buildings"]:
                    stations[st]["buildings"].append(b)

    # ------------------------------------------------------------ bridges over the line
    hw_ways = []
    for w in ways:
        t = w["tags"]
        if "highway" in t and len(w["coords"]) > 1:
            hw_ways.append({"t": t, "pts": proj_all(w["coords"])})
    ends = {}
    for i, w in enumerate(hw_ways):
        for e in (0, -1):
            ends.setdefault(key(w["pts"][e]), []).append(i)

    def follow(from_pt, away_dir, length, skip):
        """Walk along the road network from from_pt for length metres, heading
        roughly away_dir. Returns the points walked (from_pt first)."""
        path = [from_pt]
        cur = from_pt
        d = away_dir
        used = set(skip)
        left = length
        while left > 0.5:
            best, bscore, bpts = None, 0.3, None
            for wi in ends.get(key(cur), []):
                if wi in used:
                    continue
                pts = hw_ways[wi]["pts"]
                if hw_ways[wi]["t"].get("highway") in PATHS:
                    continue
                seq = pts if key(pts[0]) == key(cur) else pts[::-1]
                v = (seq[1][0] - seq[0][0], seq[1][1] - seq[0][1])
                L = math.hypot(*v)
                if L < 1e-6:
                    continue
                score = (v[0] * d[0] + v[1] * d[1]) / L
                if score > bscore:
                    best, bscore, bpts = wi, score, seq
            if best is None:
                # Off the end of the network: carry straight on.
                path.append((cur[0] + d[0] * left, cur[1] + d[1] * left))
                break
            used.add(best)
            for a, b in zip(bpts, bpts[1:]):
                seg = math.dist(a, b)
                if seg >= left:
                    t = left / seg
                    path.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
                    left = 0.0
                    break
                path.append(b)
                left -= seg
                d = ((b[0] - a[0]) / seg, (b[1] - a[1]) / seg)
            cur = path[-1]
            if key(cur) != key(bpts[-1]):
                break
        return path

    bridges, footbridges = [], []
    road_decks = []
    for i, w in enumerate(hw_ways):
        t = w["t"]
        if t.get("bridge") != "yes" or layer(t) < 1:
            continue
        line = LineString(w["pts"])
        if not line.intersects(ground_lines) or not on_map(line.centroid.coords[0]):
            continue
        hw = t["highway"]
        if hw in ROAD_W:
            road_decks.append((i, line))
    for i, line in road_decks:
        w = hw_ways[i]
        t = w["t"]
        pts = w["pts"]
        L = line.length
        ramp = DECK_TOP / RAMP_GRADE
        d0 = (pts[0][0] - pts[1][0], pts[0][1] - pts[1][1])
        d0 = (d0[0] / math.hypot(*d0), d0[1] / math.hypot(*d0))
        d1 = (pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1])
        d1 = (d1[0] / math.hypot(*d1), d1[1] / math.hypot(*d1))
        back = follow(pts[0], d0, ramp + 6.0, {i})[::-1]
        fwd = follow(pts[-1], d1, ramp + 6.0, {i})
        path = back[:-1] + pts + fwd[1:]
        path = densify(path, 2.0)
        # Heights: flat deck over the bridge, ramps down either side (eased at the ends).
        acc = [0.0]
        for a, b in zip(path, path[1:]):
            acc.append(acc[-1] + math.dist(a, b))
        s0 = LineString(back).length
        s1 = s0 + L
        hs = []
        for s in acc:
            if s < s0:
                u = max(0.0, 1.0 - (s0 - s) / ramp)
            elif s > s1:
                u = max(0.0, 1.0 - (s - s1) / ramp)
            else:
                u = 1.0
            hs.append(DECK_TOP * (u * u * (3 - 2 * u)) if u < 1.0 else DECK_TOP)
        width = ROAD_W.get(t["highway"], 6.0) + 2 * 2.0
        bridges.append({"name": t.get("name", ""), "kind": t["highway"], "width": width,
                        "p": [r2(c) for p, h in zip(path, hs) for c in (p[0], h, p[1])],
                        "span": [r2(s0), r2(s1)], "len": r2(acc[-1])})
    road_bridge_zone = unary_union([LineString(hw_ways[i]["pts"]).buffer(14.0) for i, _ in road_decks]) if road_decks else Polygon()
    for i, w in enumerate(hw_ways):
        t = w["t"]
        if t.get("bridge") != "yes" or t["highway"] not in PATHS:
            continue
        line = LineString(w["pts"])
        if not line.intersects(ground_lines) or not on_map(line.centroid.coords[0]):
            continue
        if road_bridge_zone.contains(line.centroid):
            continue     # the pavement of a road bridge
        st = nearest_station(line.centroid.coords[0], 120.0)
        fb = {"name": t.get("name", ""), "p": flat(w["pts"]), "station": st, "top": DECK_TOP}
        footbridges.append(fb)
        if st:
            stations[st]["footbridges"].append(len(footbridges) - 1)

    # ------------------------------------------------------------ roads under the viaduct
    spans = []
    for w in hw_ways:
        t = w["t"]
        if t.get("bridge") == "yes":
            continue
        line = LineString(w["pts"])
        x = line.intersection(high_lines)
        if x.is_empty:
            continue
        for g in getattr(x, "geoms", [x]):
            if g.geom_type != "Point":
                continue
            # Road direction at the crossing.
            pr = line.project(g)
            a = line.interpolate(max(0.0, pr - 2.0))
            b = line.interpolate(min(line.length, pr + 2.0))
            ang = math.atan2(b.x - a.x, b.y - a.y)
            wdt = ROAD_W.get(t["highway"], 2.5) + (4.0 if t["highway"] in ROAD_W else 0.5)
            if any(math.dist((g.x, g.y), (s["pos"][0], s["pos"][1])) < 3.0 for s in spans):
                continue
            spans.append({"pos": [r2(g.x), r2(g.y)], "dir": r2(ang), "width": r2(wdt), "name": t.get("name", ""),
                          "kind": t["highway"]})

    for t in out_tracks:
        for k in range(len(t["f"])):
            x, z = t["p"][k * 3], t["p"][k * 3 + 2]
            for sp in spans:
                dx, dz = x - sp["pos"][0], z - sp["pos"][1]
                if dx * dx + dz * dz > 900.0:
                    continue
                # Distance across the road (perpendicular to its direction).
                ux, uz = math.sin(sp["dir"]), math.cos(sp["dir"])
                across = abs(dx * uz - dz * ux)
                if across < sp["width"] * 0.5 + 0.8:
                    t["f"][k] |= 16

    crossings = []
    for n in nodes:
        if n["tags"].get("railway") == "level_crossing":
            p = proj(n["lon"], n["lat"])
            if on_map(p) and not any(math.dist(p, c) < 4.0 for c in crossings):
                crossings.append([r2(p[0]), r2(p[1])])

    # ------------------------------------------------------------ fences
    corridor = unary_union([l.buffer(FENCE_OFF, cap_style="flat") for l in track_lines(maxh=3.0)])
    corridor = corridor.buffer(1.0).buffer(-1.0)          # close slivers between tracks
    keep_out = [platform_union.buffer(1.5), road_bridge_zone]
    for s in stations.values():
        for b in s["buildings"]:
            pts = list(zip(b["poly"][0::2], b["poly"][1::2]))
            if len(pts) > 2:
                keep_out.append(Polygon(pts).buffer(1.0))
    keep_out.append(unary_union(track_lines()).buffer(2.4))   # never across a track
    for fb in footbridges:
        keep_out.append(LineString(list(zip(fb["p"][0::2], fb["p"][1::2]))).buffer(3.0))
    for c in crossings:
        keep_out.append(Point(c).buffer(14.0))
    ko = unary_union(keep_out)
    fence_lines = []
    boundary = corridor.boundary
    for g in getattr(boundary, "geoms", [boundary]):
        g = g.simplify(0.4)
        cut = g.difference(ko)
        for seg in getattr(cut, "geoms", [cut]):
            if seg.length < 4.0 or seg.geom_type != "LineString":
                continue
            pts = [p for p in seg.coords]
            if not all(on_map(p) for p in (pts[0], pts[-1])):
                continue
            fence_lines.append(flat(pts))
    print(f"{len(fence_lines)} fence runs, {sum(LineString(list(zip(f[0::2], f[1::2]))).length for f in fence_lines) / 1000:.1f} km")

    out = {
        "credit": "Railway (c) OpenStreetMap contributors, ODbL.",
        "ground_h": GROUND_H, "viaduct_h": VIADUCT_H, "rail_head": RAIL_HEAD,
        "tracks": out_tracks,
        "platforms": out_platforms,
        "stations": stations,
        "bridges": bridges,
        "footbridges": footbridges,
        "spans": spans,
        "fences": fence_lines,
        "crossings": crossings,
    }
    path = os.path.join(out_dir, "data", "rail.json")
    json.dump(out, open(path, "w"), separators=(",", ":"))
    print(f"wrote {path}: {os.path.getsize(path) // 1024} KB; {len(out_platforms)} platforms, "
          f"{len(bridges)} road bridges, {len(footbridges)} footbridges, {len(spans)} spans under the viaduct, "
          f"{len(crossings)} level crossings; stations {sorted(stations)}")
    for b in bridges:
        print("  bridge", b["name"] or b["kind"], b["len"], "m")
    for f in footbridges:
        print("  footbridge", f["name"] or "-", f["station"])
    for s in spans:
        print("  span", s["name"] or s["kind"], s["pos"])


if __name__ == "__main__":
    main()
