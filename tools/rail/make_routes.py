"""Work out the routes the trains run, from data/rail.json, into data/routes.json.

    python3 tools/rail/make_routes.py .

A route is one train's path from where it appears to where it stops for good:
in from the edge of the map (east, the line to Havant; west, through Cosham
towards Fareham) to a terminus (one of Portsmouth Harbour's four platform roads,
or one of Portsmouth & Southsea's two low-level ones), or the other way.

Paths are found over the running lines (crossovers included, sidings and spurs
not) with Dijkstra, never reversing at a junction, and with British left-hand
running: a stretch of line that has a parallel line on its left (so we'd be on
the right-hand track) costs four times as much, which keeps trains on the
proper line and only crossing over where they must.

Each route lists its stops: every platform the path runs alongside, with how
far along the path the platform starts and ends and which side of the train
it's on, so the game can pull up, open the right doors and let you off.

Writes {routes: {name: {from, to, p: [x,y,z...], length, stops: [{station,
name, platform, s0, s1, side}]}}}. side +1 is the train's left.
"""
import heapq
import json
import math
import os
import sys

from shapely.geometry import LineString, Point

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
STEP = 4.0              # resample paths every 4 m
WRONG_SIDE = 4.0        # cost factor for running on the right-hand line
SNAP = 0.6

with open(os.path.join(ROOT, "data/rail.json")) as f:
    D = json.load(f)


def pts_of(t):
    p = t["p"]
    return [(p[i], p[i + 1], p[i + 2]) for i in range(0, len(p), 3)]


def d2(a, b):
    return math.hypot(a[0] - b[0], a[2] - b[2])


def length(P):
    return sum(d2(P[i], P[i + 1]) for i in range(len(P) - 1))


def tangent(a, b):
    dx, dz = b[0] - a[0], b[2] - a[2]
    L = math.hypot(dx, dz) or 1.0
    return (dx / L, dz / L)


TR = {t["id"]: pts_of(t) for t in D["tracks"] if t["kind"] in ("main", "crossover")}
KIND = {t["id"]: t["kind"] for t in D["tracks"]}

# Nodes: track ends that meet.
nodes = []


def node_of(p):
    for i, q in enumerate(nodes):
        if d2(p, q) < SNAP:
            return i
    nodes.append(p)
    return len(nodes) - 1


ENDS = {tid: (node_of(P[0]), node_of(P[-1])) for tid, P in TR.items()}
AT = {}
for tid, (a, b) in ENDS.items():
    AT.setdefault(a, []).append(tid)
    AT.setdefault(b, []).append(tid)

# Points of the running lines with their tangents, for the left-hand check.
GRID = {}
for tid, P in TR.items():
    if KIND[tid] != "main":
        continue
    for i in range(len(P) - 1):
        m = ((P[i][0] + P[i + 1][0]) / 2, (P[i][2] + P[i + 1][2]) / 2)
        GRID.setdefault((int(m[0] // 10), int(m[1] // 10)), []).append((tid, m, tangent(P[i], P[i + 1])))


def wrong_side(tid, forward):
    """True if, travelling this way, there's a parallel line on our left."""
    P = TR[tid] if forward else TR[tid][::-1]
    hits = total = 0
    for i in range(0, len(P) - 1, 2):
        a, b = P[i], P[i + 1]
        tx, tz = tangent(a, b)
        lx, lz = tz, -tx                     # left of the direction of travel
        m = ((a[0] + b[0]) / 2, (a[2] + b[2]) / 2)
        total += 1
        gx, gz = int(m[0] // 10), int(m[1] // 10)
        found = False
        for cx in (gx - 1, gx, gx + 1):
            for cz in (gz - 1, gz, gz + 1):
                for (oid, q, ot) in GRID.get((cx, cz), []):
                    if oid == tid or abs(ot[0] * tx + ot[1] * tz) < 0.95:
                        continue
                    vx, vz = q[0] - m[0], q[1] - m[1]
                    lat = vx * lx + vz * lz
                    lon = vx * tx + vz * tz
                    if 2.5 < lat < 6.5 and abs(lon) < 6.0:
                        found = True
        hits += found
    return total > 0 and hits > total * 0.4


COST = {}
for tid in TR:
    for fw in (True, False):
        c = length(TR[tid])
        if KIND[tid] == "main" and wrong_side(tid, fw):
            c *= WRONG_SIDE
        COST[(tid, fw)] = c


def ends_of(tid, fw):
    a, b = ENDS[tid]
    return (a, b) if fw else (b, a)


def dir_at_end(tid, fw):
    P = TR[tid] if fw else TR[tid][::-1]
    return tangent(P[-2], P[-1])


def dir_at_start(tid, fw):
    P = TR[tid] if fw else TR[tid][::-1]
    return tangent(P[0], P[1])


def route(start_node, goal_node):
    """Cheapest way from a dead end to another, never turning back."""
    pq = []
    best = {}
    for tid in AT.get(start_node, []):
        fw = ENDS[tid][0] == start_node
        s = (tid, fw)
        best[s] = COST[s]
        heapq.heappush(pq, (COST[s], tid, fw, None))
    prev = {}
    while pq:
        c, tid, fw, _ = heapq.heappop(pq)
        if c > best.get((tid, fw), 1e18):
            continue
        end = ends_of(tid, fw)[1]
        if end == goal_node:
            out = [(tid, fw)]
            while out[-1] in prev:
                out.append(prev[out[-1]])
            return out[::-1]
        t0 = dir_at_end(tid, fw)
        for nid in AT.get(end, []):
            if nid == tid:
                continue
            nfw = ENDS[nid][0] == end
            t1 = dir_at_start(nid, nfw)
            if t0[0] * t1[0] + t0[1] * t1[1] < 0.75:
                continue
            nc = c + COST[(nid, nfw)]
            if nc < best.get((nid, nfw), 1e18):
                best[(nid, nfw)] = nc
                prev[(nid, nfw)] = (tid, fw)
                heapq.heappush(pq, (nc, nid, nfw, None))
    return None


def stitch(legs):
    out = []
    for tid, fw in legs:
        P = TR[tid] if fw else TR[tid][::-1]
        if out and d2(out[-1], P[0]) < SNAP:
            P = P[1:]
        out += P
    # Resample evenly.
    cum = [0.0]
    for i in range(1, len(out)):
        cum.append(cum[-1] + d2(out[i - 1], out[i]))
    total = cum[-1]
    res = []
    s, j = 0.0, 0
    while s < total:
        while j < len(out) - 2 and cum[j + 1] < s:
            j += 1
        seg = cum[j + 1] - cum[j] or 1.0
        t = (s - cum[j]) / seg
        a, b = out[j], out[j + 1]
        res.append(tuple(round(a[k] + (b[k] - a[k]) * t, 2) for k in range(3)))
        s += STEP
    res.append(tuple(round(v, 2) for v in out[-1]))
    return res


def stops(P):
    """Platforms the path runs beside: s range and which side."""
    out = []
    cum = [0.0]
    for i in range(1, len(P)):
        cum.append(cum[-1] + d2(P[i - 1], P[i]))
    for plat in D["platforms"]:
        lines = []
        for e in plat["edges"]:
            lines.append(LineString([(e[i], e[i + 1]) for i in range(0, len(e), 2)]))
        rail_top = plat["top"] - 0.915 - 0.16
        run = []
        for i, p in enumerate(P):
            if abs(p[1] - rail_top) > 0.8:
                continue
            q = Point(p[0], p[2])
            for ln in lines:
                dd = ln.distance(q)
                if 0.9 < dd < 2.4:
                    near = ln.interpolate(ln.project(q))
                    a, b = P[max(0, i - 1)], P[min(len(P) - 1, i + 1)]
                    tx, tz = tangent(a, b)
                    side = 1 if (near.x - p[0]) * tz - (near.y - p[2]) * tx > 0 else -1
                    run.append((cum[i], side))
                    break
        if not run:
            continue
        # Longest contiguous stretch.
        groups, cur = [], [run[0]]
        for r in run[1:]:
            if r[0] - cur[-1][0] <= STEP * 3:
                cur.append(r)
            else:
                groups.append(cur)
                cur = [r]
        groups.append(cur)
        g = max(groups, key=lambda g: g[-1][0] - g[0][0])
        if g[-1][0] - g[0][0] < 40.0:
            continue
        sides = [x[1] for x in g]
        st = D["stations"][plat["station"]]
        out.append({"station": plat["station"], "name": st["name"], "platform": plat["ref"],
                    "s0": round(g[0][0], 1), "s1": round(g[-1][0], 1),
                    "side": 1 if sides.count(1) >= sides.count(-1) else -1})
    out.sort(key=lambda s: s["s0"])
    return out


def dead_end(x, z):
    best = min(range(len(nodes)), key=lambda i: math.hypot(nodes[i][0] - x, nodes[i][2] - z))
    assert len(AT[best]) == 1, (x, z, AT[best])
    return best


TERMINI = {
    "harbour_a": dead_end(-1744, -617), "harbour_b": dead_end(-1746, -628),
    "harbour_c": dead_end(-1746, -633), "harbour_d": dead_end(-1749, -645),
    "pns_low_a": dead_end(-437, -823), "pns_low_b": dead_end(-438, -815),
}
EXITS = {
    "east_a": dead_end(3216, -5423), "east_b": dead_end(3219, -5420),
    "west_a": dead_end(-1060, -6303), "west_b": dead_end(-1115, -6303),
}


def main():
    out = {}
    for tname, tn in TERMINI.items():
        for ename, en in EXITS.items():
            if tname.startswith("pns") and ename.startswith("west"):
                continue
            for frm, to, fn, tn2 in ((ename, tname, en, tn), (tname, ename, tn, en)):
                legs = route(fn, tn2)
                if legs is None:
                    continue
                P = stitch(legs)
                cost = sum(COST[l] for l in legs)
                L = length(P)
                st = stops(P)
                name = "%s>%s" % (frm, to)
                out[name] = {"from": frm, "to": to, "length": round(L, 1), "wrong": round(cost / L, 2),
                             "p": [v for p in P for v in p], "stops": st}
    # For each pair of areas keep only the cleanest exit line per terminus road
    # (the other is the opposite direction's track).
    keep = {}
    for name, r in out.items():
        key = (r["from"].rstrip("_abcd"), r["to"]) if r["from"].startswith(("east", "west")) else (r["from"], r["to"].rstrip("_abcd"))
        if key not in keep or r["wrong"] < out[keep[key]]["wrong"]:
            keep[key] = name
    routes = {}
    for key, name in sorted(keep.items()):
        r = out[name]
        nice = "%s>%s" % (key[0], key[1])
        routes[nice] = r
        print("%-24s %6.0f m  x%.2f  %s" % (nice, r["length"], r["wrong"],
              ", ".join("%s %s(%s)%+d" % (s["station"], s["platform"], int(s["s1"] - s["s0"]), s["side"]) for s in r["stops"])))
    with open(os.path.join(ROOT, "data/routes.json"), "w") as f:
        json.dump({"credit": D["credit"], "routes": routes}, f, separators=(",", ":"))


main()
