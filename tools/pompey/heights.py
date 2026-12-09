"""Road heights: flyovers, bridges and the ramps up to them.

The rest of the map is flat. This lifts the motorway (the M275 and the bit of the M27
on the map) and anything that bridges over it onto decks, from OSM's tags alone:

* A bridge (bridge=yes, layer=1...) that is a motorway, or that crosses over one,
  gets a deck height from what it crosses: a road or railway needs real headroom,
  a footpath a bit less, water or nothing much less again. A bridge over another
  bridge goes up a level.
* Its approaches ramp down to the ground at a sensible gradient. Heights spread out
  along the road network from every deck (the highest wins), so slip roads that
  leave a ramp half way up leave at the right height, and a short dip between two
  close bridges gets filled in.
* Each elevated stretch becomes a deck in decks.tile: road surface, concrete
  parapets, retaining walls down to the ground on the ramps, and a slab on piers
  where it's a bridge. The game loads it whole, with collision, like the floor.

OSM has no heights for any of this, so the numbers are made up, but plausibly.
"""
import heapq
import math

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

MOTORWAY = {"motorway", "motorway_link"}
LIFT = MOTORWAY | {"trunk", "trunk_link", "primary", "primary_link"}
FOOT = {"footway", "path", "steps", "cycleway", "pedestrian", "bridleway"}
# Deck top above whatever's underneath: headroom plus the deck itself.
CLEAR_ROAD = 6.6       # 5.3 m headroom over a road or railway, 1.3 m of deck
CLEAR_FOOT = 4.2
CLEAR_LOW = 3.2        # over water, or over nothing in particular
# Steepest the ramps get, by what kind of way it is.
GRADE = {"motorway": 0.045, "motorway_link": 0.05, "trunk": 0.05, "primary": 0.055, "steps": 0.55}
GRADE_ROAD = 0.065
GRADE_FOOT = 0.083     # 1 in 12, as for a ramp
FILL = 140.0           # fill a dip between two decks closer than this
EPS = 0.02             # anything lower than this is on the ground

STEP = 3.0             # deck sample spacing (m)
SLAB = 1.3             # bridge deck depth
PARAPET_H = 0.95
PARAPET_W = 0.35
PIER_EVERY = 26.0


def _grade(t):
    if t in GRADE:
        return GRADE[t]
    return GRADE_FOOT if t in FOOT else GRADE_ROAD


def _layer(tags):
    try:
        return int(float(tags.get("layer", "1" if tags.get("bridge", "no") != "no" else "0")))
    except ValueError:
        return 1 if tags.get("bridge", "no") != "no" else 0


def _is_bridge(tags):
    return tags.get("bridge", "no") not in ("no", "") or tags.get("man_made") == "bridge"


class Profile:
    """Heights along one OSM way: arc length -> height, linear between its nodes."""

    def __init__(self, pts, hs):
        self.pts = pts
        self.line = LineString(pts)
        seg = np.hypot(*np.diff(np.asarray(pts), axis=0).T)
        self.d = np.concatenate([[0.0], np.cumsum(seg)])
        self.h = np.asarray(hs, dtype=float)

    def at(self, p):
        return float(np.interp(self.line.project(Point(p)), self.d, self.h))

    @property
    def top(self):
        return float(self.h.max()) if len(self.h) else 0.0


class Heights:
    """solve() fills these in. Everything is keyed by the way's tuple of node refs."""

    def __init__(self):
        self.node_h = {}         # OSM node ref -> height
        self.profiles = {}       # tuple(refs) -> Profile, only for ways that leave the ground
        self.decks = []          # [{"pts": [(x, z, h)], "w", "t", "bridge": [bool]}]
        self.footprint = Polygon()   # everything off the ground (h > EPS), as seen from above
        self.zone = None         # prepared: footprint plus a margin, keep street clutter out

    def profile(self, refs):
        return self.profiles.get(tuple(refs or ()))

    def h_on(self, refs, p):
        """Height of way `refs` at point p (0 for ways on the ground)."""
        pr = self.profile(refs)
        return 0.0 if pr is None else pr.at(p)

    def elevated(self, p):
        return self.zone is not None and self.zone.contains(Point(p))


def solve(net, proj_ref, rail_lines=(), log=print):
    """net: [{"refs", "t", "w", "tags"}] every road and path that isn't in a tunnel.
    proj_ref: OSM node ref -> (x, z). rail_lines: railways (LineStrings) a bridge might cross."""
    rails = shapely.STRtree(list(rail_lines)) if len(rail_lines) else None
    H = Heights()
    pos = {}
    adj = {}
    ways = []
    for w in net:
        refs = [r for r in (w.get("refs") or []) if proj_ref(r) is not None]
        if len(refs) < 2:
            continue
        pts = [proj_ref(r) for r in refs]
        for r, p in zip(refs, pts):
            pos[r] = p
        g = _grade(w["t"])
        for a, b in zip(refs, refs[1:]):
            L = math.dist(pos[a], pos[b])
            adj.setdefault(a, []).append((b, L, g))
            adj.setdefault(b, []).append((a, L, g))
        ways.append({**w, "refs": refs, "pts": pts, "line": LineString(pts), "layer": _layer(w["tags"]),
                     "bridge": _is_bridge(w["tags"])})
    tree = shapely.STRtree([w["line"] for w in ways])

    # Bridges in scope: motorway bridges, and bridges over the motorway.
    def crossed(b):
        out = []
        for j in tree.query(b["line"]):
            o = ways[int(j)]
            if o is b or o["layer"] >= b["layer"] or set(o["refs"]) & set(b["refs"]):
                continue
            if b["line"].crosses(o["line"]):
                out.append(o)
        return out

    seeds = []
    for b in ways:
        if not b["bridge"]:
            continue
        under = crossed(b)
        if b["t"] in MOTORWAY or any(o["t"] in MOTORWAY for o in under):
            seeds.append((b, under))
    log(f"heights: {len(seeds)} bridges on or over the motorway")

    # Which ways may leave the ground: the motorway and the main roads it runs into,
    # the bridges themselves, and the ways that run straight on from a bridge (its
    # approaches). Ordinary streets stay on the ground with their houses, so a node
    # any of them passes through is pinned there.
    seed_ids = {id(b) for b, _ in seeds}
    ends = {}
    for b, _ in seeds:
        if b["t"] not in MOTORWAY:
            for r in (b["refs"][0], b["refs"][-1]):
                ends[r] = True
    liftable = set()
    for w in ways:
        if w["t"] in LIFT or id(w) in seed_ids or (ends and (w["refs"][0] in ends or w["refs"][-1] in ends)):
            liftable.add(id(w))
    pinned = set()
    for w in ways:
        if id(w) not in liftable:
            pinned.update(w["refs"])
    for b, _ in seeds:
        pinned.difference_update(b["refs"])

    def under_h(o, p):
        # Height of the way underneath where the bridge crosses it (it may be on a ramp itself).
        hs = [H.node_h.get(r, 0.0) for r in o["refs"]]
        if max(hs) <= EPS:
            return 0.0
        return Profile(o["pts"], hs).at(p)

    def spread(start):
        """Every node as high as the highest deck allows: h - grade * distance, along the roads."""
        h = dict(start)
        heap = [(-v, r) for r, v in h.items()]
        heapq.heapify(heap)
        while heap:
            nv, r = heapq.heappop(heap)
            v = -nv
            if v < h.get(r, 0.0) - 1e-9:
                continue
            for nb, L, g in adj.get(r, ()):
                c = v - g * L
                if c > EPS and c > h.get(nb, 0.0) + 1e-6 and nb not in pinned:
                    h[nb] = c
                    heapq.heappush(heap, (-c, nb))
        return h

    def fill_dips(h):
        changed = False
        for w in ways:
            hs = np.array([h.get(r, 0.0) for r in w["refs"]])
            if hs.max() <= EPS:
                continue
            d = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(np.asarray(w["pts"]), axis=0).T))])
            for i in range(1, len(hs) - 1):
                left = hs[(d >= d[i] - FILL) & (d < d[i])]
                right = hs[(d <= d[i] + FILL) & (d > d[i])]
                if len(left) and len(right):
                    t = min(left.max(), right.max())
                    if t > hs[i] + 0.05 and w["refs"][i] not in pinned:
                        h[w["refs"][i]] = t
                        changed = True
        return changed

    deck_h = {}
    for it in range(3):
        start = {}
        for b, under in seeds:
            top = CLEAR_LOW
            for o in under:
                x = b["line"].intersection(o["line"])
                p = x.representative_point() if not x.is_empty else b["line"].interpolate(0.5, normalized=True)
                clear = CLEAR_FOOT if o["t"] in FOOT else CLEAR_ROAD
                top = max(top, under_h(o, (p.x, p.y)) + clear)
            for r in rails.query(b["line"]) if rails is not None else ():
                if b["line"].crosses(rail_lines[int(r)]):
                    top = max(top, CLEAR_ROAD)
            deck_h[id(b)] = top
            for r in b["refs"]:
                start[r] = max(start.get(r, 0.0), top)
        h = spread(start)
        if fill_dips(h):
            h = spread(h)
        H.node_h = h
    for w in ways:
        hs = [H.node_h.get(r, 0.0) for r in w["refs"]]
        if max(hs) > EPS:
            H.profiles[tuple(w["refs"])] = Profile(w["pts"], hs)
    log(f"heights: {len(H.profiles)} ways leave the ground, highest deck "
        f"{max(deck_h.values(), default=0.0):.1f} m")

    # Decks: each way's elevated runs, sampled every STEP metres.
    bridge_refs = {id(b) for b, _ in seeds}
    foot = []
    for w in ways:
        pr = H.profiles.get(tuple(w["refs"]))
        if pr is None:
            continue
        n = max(2, int(math.ceil(pr.d[-1] / STEP)) + 1)
        ds = np.unique(np.concatenate([np.linspace(0.0, pr.d[-1], n), pr.d]))
        hs = np.interp(ds, pr.d, pr.h)
        xs = np.interp(ds, pr.d, np.asarray(pr.pts)[:, 0])
        zs = np.interp(ds, pr.d, np.asarray(pr.pts)[:, 1])
        up = hs > EPS
        i = 0
        while i < len(ds):
            if not up[i]:
                i += 1
                continue
            j = i
            while j + 1 < len(ds) and up[j + 1]:
                j += 1
            a, b = max(i - 1, 0), min(j + 1, len(ds) - 1)      # down to the ground at each end
            run = [(float(xs[k]), float(zs[k]), float(hs[k])) for k in range(a, b + 1)]
            if len(run) >= 2:
                isb = id(w) in bridge_refs
                H.decks.append({"pts": run, "w": w["w"], "t": w["t"], "n": w.get("n", ""),
                                "bridge": [isb and p[2] > SLAB + 0.8 for p in run]})
                ln = LineString([(p[0], p[1]) for p in run])
                foot.append(ln.buffer(w["w"] / 2 + PARAPET_W, cap_style="flat"))
            i = j + 1
    H.footprint = unary_union(foot) if foot else Polygon()
    H.zone = shapely.prepared.prep(H.footprint.buffer(3.0)) if foot else None
    log(f"heights: {len(H.decks)} decks, {sum(LineString([(p[0], p[1]) for p in d['pts']]).length for d in H.decks):.0f} m of them")
    return H


# ---------------------------------------------------------------- the decks themselves

def _frames(pts):
    """Unit tangent and left normal (2D) at each sample, averaged across corners."""
    P = np.asarray([(p[0], p[1]) for p in pts], float)
    T = np.zeros_like(P)
    T[1:-1] = P[2:] - P[:-2]
    T[0] = P[1] - P[0]
    T[-1] = P[-1] - P[-2]
    T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-9)
    N = np.column_stack([-T[:, 1], T[:, 0]])
    return P, T, N


def _strip(mesh, mat, A, B, want, wall=False):
    """Quads between two rows of 3D points A[i], B[i], each triangle turned to face
    `want` (one 3-vector, or one per quad)."""
    A, B = np.asarray(A, float), np.asarray(B, float)
    n = len(A)
    if n < 2:
        return
    pos = np.concatenate([A, B])
    t = []
    for i in range(n - 1):
        t += [[i, i + 1, n + i + 1], [i, n + i + 1, n + i]]
    t = np.asarray(t, np.int64)
    want = np.asarray(want, float)
    want = np.repeat(want.reshape(-1, 3), 2, axis=0) if want.ndim == 2 else np.tile(want, (len(t), 1))
    fn = np.cross(pos[t[:, 1]] - pos[t[:, 0]], pos[t[:, 2]] - pos[t[:, 0]])
    flip = (fn * want).sum(axis=1) < 0
    t[flip] = t[flip][:, [0, 2, 1]]
    fn[flip] *= -1
    # Flat-ish shading: each vertex takes the normals of the faces round it.
    nrm = np.zeros_like(pos)
    for k in range(3):
        np.add.at(nrm, t[:, k], fn)
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
    if wall:
        along = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(A[:, [0, 2]], axis=0), axis=1))])
        uv = np.column_stack([np.concatenate([along, along]), pos[:, 1]])
    else:
        uv = pos[:, [0, 2]].copy()
    mesh.add(mat, pos, nrm, uv, t.reshape(-1))


def _runs(flags):
    """(first, last) index of each run of True."""
    out, i = [], 0
    flags = list(flags)
    while i < len(flags):
        if flags[i]:
            j = i
            while j + 1 < len(flags) and flags[j + 1]:
                j += 1
            out.append((i, j))
            i = j + 1
        else:
            i += 1
    return out


def build_decks(H, mesh, ground_roads=None, log=print):
    """Add every deck to `mesh` (a glb.Mesh): surface, parapets, walls, slabs, piers.
    ground_roads: prepared geometry of the roads on the ground, kept clear of piers."""
    # Where the decks are, to leave parapets out where two of them join.
    quads, quad_h = [], []
    for k, d in enumerate(H.decks):
        P, T, N = _frames(d["pts"])
        hw = d["w"] / 2
        for i in range(len(P) - 1):
            q = Polygon([P[i] + N[i] * hw, P[i + 1] + N[i + 1] * hw, P[i + 1] - N[i + 1] * hw, P[i] - N[i] * hw])
            if q.is_valid and q.area > 0.01:
                quads.append(q)
                quad_h.append((k, (d["pts"][i][2] + d["pts"][i + 1][2]) / 2))
    qtree = shapely.STRtree(quads) if quads else None

    def joined(k, p, h):
        """Another deck at about this height right here?"""
        if qtree is None:
            return False
        pt = Point(p)
        for j in qtree.query(pt):
            kk, hh = quad_h[int(j)]
            if kk != k and abs(hh - h) < 1.2 and quads[int(j)].contains(pt):
                return True
        return False

    UP, DOWN = (0.0, 1.0, 0.0), (0.0, -1.0, 0.0)
    n_piers = 0
    for k, d in enumerate(H.decks):
        P, T, N = _frames(d["pts"])
        h = np.array([p[2] for p in d["pts"]])
        hw = d["w"] / 2
        foot = d["t"] in FOOT
        ph = 1.15 if foot else PARAPET_H
        brg = np.array(d["bridge"], bool)
        base = np.where(brg, h - SLAB, -0.3)          # bottom of the side walls

        def row(off, y, a=0, b=None):
            b = len(P) if b is None else b
            y = np.broadcast_to(np.asarray(y, float), (len(P),))
            return [(P[i][0] + N[i][0] * off, y[i], P[i][1] + N[i][1] * off) for i in range(a, b)]

        # Road surface, a hair above the ground road it starts from.
        _strip(mesh, "pave" if foot else "road", row(hw, h + 0.005), row(-hw, h + 0.005), UP)

        for side in (1.0, -1.0):
            inner, outer = side * hw, side * (hw + PARAPET_W)
            # Where this side runs into another deck, no parapet or wall.
            keep = [not joined(k, P[i] + N[i] * side * (hw + 0.8), h[i]) for i in range(len(P))]
            seg = [keep[i] and keep[i + 1] for i in range(len(P) - 1)]
            for a, b in _runs(seg):
                b += 2                                   # quads a..b-1 -> points a..b
                out = [(N[i][0] * side, 0.0, N[i][1] * side) for i in range(a, b - 1)]
                inw = [(-x, 0.0, -z) for x, _, z in out]
                _strip(mesh, "concrete", row(inner, h, a, b), row(inner, h + ph, a, b), inw, wall=True)
                _strip(mesh, "concrete", row(inner, h + ph, a, b), row(outer, h + ph, a, b), UP)
                _strip(mesh, "concrete", row(outer, base, a, b), row(outer, h + ph, a, b), out, wall=True)
        # Under the spans: the slab's underside.
        for a, b in _runs(brg):
            if b > a:
                _strip(mesh, "concrete", row(-hw - PARAPET_W, base, a, b + 1), row(hw + PARAPET_W, base, a, b + 1), DOWN)
        # Abutments: where a span meets the solid ramp, close the end of the ramp off.
        for i in range(len(P) - 1):
            if brg[i] != brg[i + 1]:
                s, toward = (i, T[i]) if not brg[i] else (i + 1, -T[i + 1])
                y1 = h[s] - SLAB
                if y1 <= 0.0:
                    continue
                L, R = P[s] + N[s] * (hw + PARAPET_W), P[s] - N[s] * (hw + PARAPET_W)
                _strip(mesh, "concrete", [(L[0], -0.3, L[1]), (R[0], -0.3, R[1])],
                       [(L[0], y1, L[1]), (R[0], y1, R[1])], (toward[0], 0.0, toward[1]), wall=True)
        # Piers under the spans, kept off the roads underneath.
        line = LineString([tuple(p) for p in P])
        dist = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        for a, b in _runs(brg):
            s0, s1 = dist[a], dist[b]
            span = s1 - s0
            n = int(span // PIER_EVERY)
            for m in range(1, n + 1):
                for nudge in (0.0, 5.0, -5.0, 9.0, -9.0):
                    s = s0 + span * m / (n + 1) + nudge
                    if s <= s0 + 4 or s >= s1 - 4:
                        continue
                    c = line.interpolate(s)
                    i = min(max(int(np.searchsorted(dist, s)) - 1, 0), len(P) - 2)
                    t, nn = T[i], N[i]
                    yt = float(np.interp(s, dist, h)) - SLAB
                    if yt < 2.0:
                        break
                    hu, hv = 0.7, max(hw * 0.55, 0.8)
                    corners = [(c.x + t[0] * su * hu + nn[0] * sv * hv, c.y + t[1] * su * hu + nn[1] * sv * hv)
                               for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                    if ground_roads is not None and ground_roads.intersects(Polygon(corners).buffer(0.8)):
                        continue
                    _pier(mesh, corners, (c.x, c.y), -2.0, yt)
                    n_piers += 1
                    break
    log(f"decks: {n_piers} piers")


def _pier(mesh, corners, c, y0, y1):
    ring = corners + corners[:1]
    for a, b in zip(ring, ring[1:]):
        m = ((a[0] + b[0]) / 2 - c[0], (a[1] + b[1]) / 2 - c[1])
        _strip(mesh, "concrete", [(a[0], y0, a[1]), (b[0], y0, b[1])], [(a[0], y1, a[1]), (b[0], y1, b[1])],
               (m[0], 0.0, m[1]), wall=True)
