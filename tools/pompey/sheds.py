"""Industrial estates: the sheds, and the clutter in their yards.

The map builder hands every "industrial" building (zones.py) that isn't an office or
flats to build(). Instead of brick and house windows it gets what Burrfields Road and
Hilsea really look like:

  - walls in profiled steel cladding over a blockwork or brick plinth (shaders/shed.gdshader),
    in the usual colours: goosewing grey, olive, juniper green, navy, old asbestos-cement grey,
  - roller shutter doors, a steel side door, a two-storey office or a glazed shop front at
    one end of the wall that faces the road, a sign board, floodlights over the doors,
  - a shallow portal-frame roof (several spans side by side on the big ones) with rooflight
    strips (shaders/shed_roof.gdshader), or a flat roof behind a capped parapet,
  - out front: yellow bollards either side of each shutter, white vans backed up to them
    (you can nick those), lorry trailers, pallets, skips and shipping containers,
  - round the yards: green or galvanised steel palisade fencing, from OSM's fences.

The wall shader works out where the doors go from the numbers packed into each wall's
vertex colour, using the same sums as shutters() below, so the 3D clutter lines up.

    COLOR = (seed, role / 8, shutters / 8, office or shop length / 32)
    role: 0 side wall, 1 front (sign), 2 front with an office, 3 front with a shop,
          4 gable, 8 trim (parapet coping, verges, gutters)
"""
import math

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

NOT_SHEDS = {"office", "apartments", "flats", "residential", "house", "terrace", "hotel", "school", "college",
             "university", "hospital", "church", "chapel", "civic", "public", "dormitory", "semidetached_house",
             "detached", "train_station"}
RETAIL = {"supermarket", "retail", "commercial"}

ROLE_SIDE, ROLE_FRONT, ROLE_OFFICE, ROLE_SHOP, ROLE_GABLE, ROLE_TRIM = 0, 1, 2, 3, 4, 8

# Yard clutter types (scripts/props.gd: _yard).
BOLLARD, PALLETS, SKIP, CONTAINER, TRAILER = 0, 1, 2, 3, 4


def h01(*parts):
    import hashlib
    d = hashlib.md5(("|".join(str(p) for p in parts)).encode()).digest()
    return int.from_bytes(d[:4], "little") / 2**32


def is_shed(st, kind, levels, p):
    if st != "industrial" or kind in NOT_SHEDS:
        return False
    if levels is not None and levels >= 4:
        return False
    return p.area >= 90.0


def shutter_size(hgt):
    """Width and height of a roller shutter on a shed this tall (shed.gdshader: the same)."""
    big = hgt > 6.5
    return (4.2 if big else 3.2), min(hgt - 1.2, 5.0 if big else 3.6)


def shutters(L, off, n, hgt):
    """Centres of the shutters along a wall (metres from its start); shed.gdshader: the same."""
    sw, _ = shutter_size(hgt)
    return [off + (L - off) * (i + 0.5) / n for i in range(n)] if n > 0 else []


class Builder:
    def __init__(self, add_wall_strip, add_flat, fix_winding, road_prep, btree, bpolys, land_prep):
        self.wall = add_wall_strip
        self.flat = add_flat
        self.fix = fix_winding
        self.road = road_prep
        self.btree = btree
        self.bpolys = bpolys
        self.land = land_prep
        self.yard = []          # [type, x, z, rot, variant]
        self.vans = []          # parked list entries: [x, z, rot, paint, "van"]
        self._placed = {}       # 20 m cell -> footprints already used
        self.n = 0
        self.n_doors = 0

    # ------------------------------------------------------------ space checks

    def _free(self, fp, me):
        """Is this footprint clear of roads, other buildings and other clutter, and on land?"""
        if self.road.intersects(fp):
            return False
        if not self.land.contains(fp.centroid):
            return False
        for j in self.btree.query(fp, predicate="intersects"):
            return False
        minx, minz, maxx, maxz = fp.bounds
        for cx in range(int(minx // 20) - 1, int(maxx // 20) + 2):
            for cz in range(int(minz // 20) - 1, int(maxz // 20) + 2):
                for q in self._placed.get((cx, cz), ()):
                    if q.intersects(fp):
                        return False
        return True

    def _take(self, fp):
        c = fp.centroid
        self._placed.setdefault((int(c.x // 20), int(c.y // 20)), []).append(fp)

    @staticmethod
    def _rect(cx, cz, along, half_l, half_w):
        """Footprint of something half_l long (along `along`) and half_w wide, centred on (cx, cz)."""
        ax, az = along
        bx, bz = -az, ax
        return Polygon([(cx + ax * sl + bx * sw, cz + az * sl + bz * sw)
                        for sl, sw in ((-half_l, -half_w), (half_l, -half_w), (half_l, half_w), (-half_l, half_w))])

    def _open_in_front(self, a, b, n, depth):
        """Clear ground (no buildings) in front of the middle of this wall, `depth` metres out."""
        L = math.dist(a, b)
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        m0, m1 = 0.2 * L, 0.8 * L
        pts = [(a[0] + u[0] * s + n[0] * d, a[1] + u[1] * s + n[1] * d)
               for s, d in ((m0, 0.6), (m1, 0.6), (m1, depth), (m0, depth))]
        q = Polygon(pts)
        return not any(True for _ in self.btree.query(q, predicate="intersects")) and self.land.contains(q.centroid)

    # ------------------------------------------------------------ the shed

    def eaves(self, p, src, kind):
        """How tall a shed is to its eaves, going by how big it is: lock-up units 5 m, big warehouses 9-10."""
        h = 4.6 + 4.6 * min(1.0, math.sqrt(p.area) / 75.0) + (h01("eh", src) - 0.5) * 1.2
        if kind in RETAIL:
            h = max(h, 6.8)
        return round(h, 2)

    def build(self, wm, rm, t, p, src, bi, hgt, ground, facing_road, party_wall):
        kind = t.get("building", "yes")
        seed = h01("b", src)
        p = shapely.geometry.polygon.orient(p, 1.0)
        retail = kind in RETAIL or "shop" in t
        trim_col = [seed, ROLE_TRIM / 8.0, 0.0, 0.0]
        self.n += 1
        # ---- walls
        sw, sh = shutter_size(hgt)
        any_doors = False
        ring = list(p.exterior.coords)
        for i in range(len(ring) - 1):
            a, b = ring[i], ring[i + 1]
            dx, dz = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dz)
            if L < 0.05:
                continue
            n = (dz / L, -dx / L)
            u = (dx / L, dz / L)
            party = L > 0.3 and party_wall(a, b, n, bi)
            role, ndoor, off = ROLE_SIDE, 0, 0.0
            if not party and L >= 4.0:
                road = facing_road(a, b, n) if L > 2.0 else None
                k = h01("wall", src, i)
                if road is not None:
                    role = ROLE_FRONT
                    if retail and L >= 10.0:
                        role, off = ROLE_SHOP, round(min(max(L * 0.4, 8.0), 30.0), 1)
                    elif L >= 14.0 and k < 0.55:
                        role, off = ROLE_OFFICE, round(min(max(L * 0.28, 6.0), 14.0), 1)
                slot = sw + 4.6
                nmax = int((L - off - 1.0) // slot)
                if nmax > 0 and self._open_in_front(a, b, n, 9.0):
                    keep = 0.95 if road is not None else 0.75
                    if h01("shut", src, i) < keep:
                        lo = max(1, math.ceil(nmax / 2))
                        ndoor = min(6, lo + int(h01("ns", src, i) * (nmax - lo + 1)))
            col = [seed, role / 8.0, ndoor / 8.0, off / 32.0]
            self.wall(wm, "shed", a, b, 0.0, hgt, n, uv1=[L, hgt], col=col)
            if ndoor:
                any_doors = True
                self.n_doors += ndoor
                self._door_clutter(a, u, n, L, off, ndoor, hgt, src, i)
        if not any_doors and h01("skip", src) < 0.25:
            self._side_clutter(p, src)
        # ---- roof
        self._roof(wm, rm, p, hgt, seed, src, trim_col)

    # ------------------------------------------------------------ roofs

    def _roof(self, wm, rm, p, hgt, seed, src, trim_col):
        rect = p.minimum_rotated_rectangle
        fill = p.area / max(rect.area, 1e-6)
        rc = list(rect.exterior.coords)[:4] if isinstance(rect, Polygon) else None
        if rc is not None and fill > 0.93:
            e1 = (rc[1][0] - rc[0][0], rc[1][1] - rc[0][1])
            e2 = (rc[2][0] - rc[1][0], rc[2][1] - rc[1][1])
            l1, l2 = math.hypot(*e1), math.hypot(*e2)
            if min(l1, l2) >= 5.0 and max(l1, l2) < 320.0:
                along_e1 = l1 >= l2
                ua = (e1[0] / l1, e1[1] / l1) if along_e1 else (e2[0] / l2, e2[1] / l2)
                ub = (e2[0] / l2, e2[1] / l2) if along_e1 else (e1[0] / l1, e1[1] / l1)
                ha, hb = max(l1, l2) / 2, min(l1, l2) / 2
                c = rect.centroid
                self._pitched(wm, rm, c.x, c.y, ua, ub, ha, hb, hgt, seed, src, trim_col)
                return
        # Flat roof behind a parapet with a coping.
        col = [seed, 0.0, 0.0, 0.0]
        self._flat_roof(rm, p, hgt + 0.05, col)
        for a, b in zip(list(p.exterior.coords)[:-1], list(p.exterior.coords)[1:]):
            L = math.dist(a, b)
            if L < 0.05:
                continue
            n = ((b[1] - a[1]) / L, -(b[0] - a[0]) / L)
            self.wall(rm, "shed", a, b, hgt, hgt + 0.7, n, uv1=[L, -1.0], col=trim_col)
            self.wall(rm, "shed", b, a, hgt, hgt + 0.7, (-n[0], -n[1]), uv1=[L, -1.0], col=trim_col)
        # Coping along the top.
        self._flat_roof(rm, p.exterior.buffer(0.12, cap_style=2, join_style=2), hgt + 0.7, trim_col, mat="shed")

    def _flat_roof(self, rm, poly, y, col, mat="shed_roof"):
        import mapbox_earcut as earcut
        for q in ([poly] if isinstance(poly, Polygon) else list(getattr(poly, "geoms", []))):
            q = shapely.geometry.polygon.orient(q, 1.0)
            rings = [np.asarray(q.exterior.coords[:-1], np.float64)]
            rings += [np.asarray(r.coords[:-1], np.float64) for r in q.interiors]
            rings = [r for r in rings if len(r) >= 3]
            if not rings:
                continue
            verts = np.concatenate(rings)
            ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
            idx = earcut.triangulate_float64(verts, ends).astype(np.int64)
            if len(idx) == 0:
                continue
            pos = np.column_stack([verts[:, 0], np.full(len(verts), y), verts[:, 1]])
            nrm = np.tile([0.0, 1.0, 0.0], (len(verts), 1))
            idx = self.fix(pos, idx, nrm)
            rm.add(mat, pos, nrm, verts, idx, uv1=np.tile([0.0, -1.0], (len(verts), 1)),
                   col=np.tile(col, (len(verts), 1)))

    def _pitched(self, wm, rm, cx, cz, ua, ub, ha, hb, hgt, seed, src, trim_col):
        """Shallow portal-frame roof, ridges along the building, one span per 32 m across it."""
        nspan = max(1, math.ceil(2 * hb / 32.0))
        w = 2 * hb / nspan
        pitch = math.radians(6.0 + 6.0 * h01("pitch", src) + (6.0 if w < 14.0 else 0.0))
        rise = max(0.4, (w / 2) * math.tan(pitch))
        col = [seed, 0.0, 0.0, 0.0]

        def P(sa, sb, y):
            return [cx + ua[0] * sa + ub[0] * sb, y, cz + ua[1] * sa + ub[1] * sb]

        over = 0.25
        for k in range(nspan):
            b0 = -hb + k * w
            b1 = b0 + w
            bm = (b0 + b1) / 2
            for lo, hi, outer in ((b0, bm, k == 0), (b1, bm, k == nspan - 1)):          # eave/valley -> ridge
                ext = over if outer else 0.0
                lo_x = lo - ext if lo < hi else lo + ext
                y_lo = hgt - ext * rise / (w / 2)
                quad = np.array([P(-ha - 0.15, lo_x, y_lo), P(ha + 0.15, lo_x, y_lo),
                                 P(ha + 0.15, hi, hgt + rise), P(-ha - 0.15, hi, hgt + rise)])
                e_a = quad[1] - quad[0]
                e_b = quad[3] - quad[0]
                nn = np.cross(e_a, e_b)
                if nn[1] < 0:
                    nn = -nn
                nn = nn / np.linalg.norm(nn)
                slope = math.hypot(abs(hi - lo_x), rise + (hgt - y_lo))
                uv = np.array([[0.0, 0.0], [2 * ha + 0.3, 0.0], [2 * ha + 0.3, slope], [0.0, slope]])
                normals = np.tile(nn, (4, 1))
                rm.add("shed_roof", quad, normals, uv, self.fix(quad, np.array([0, 1, 2, 0, 2, 3]), normals),
                       uv1=np.tile([slope, float(k)], (4, 1)), col=np.tile(col, (4, 1)))
                # Underside, so the overhang isn't see-through from below.
                rm.add("shed_roof", quad, -normals, uv, self.fix(quad, np.array([0, 2, 1, 0, 3, 2]), -normals),
                       uv1=np.tile([slope, float(k)], (4, 1)), col=np.tile(col, (4, 1)))
            # Gable ends: a triangle per span at each end of the building.
            for side in (-1.0, 1.0):
                tri = np.array([P(side * ha, b0, hgt), P(side * ha, b1, hgt), P(side * ha, bm, hgt + rise)])
                gn = np.tile([ua[0] * side, 0.0, ua[1] * side], (3, 1))
                guv = np.array([[b0 + hb, hgt], [b1 + hb, hgt], [bm + hb, hgt + rise]])
                wm.add("shed", tri, gn, guv, self.fix(tri, np.array([0, 1, 2]), gn),
                       uv1=np.tile([2 * hb, hgt + rise], (3, 1)), col=np.tile([seed, ROLE_GABLE / 8.0, 0.0, 0.0], (3, 1)))
                # Verge flashings along the two sloping edges.
                for e0, e1 in (((b0, hgt), (bm, hgt + rise)), ((bm, hgt + rise), (b1, hgt))):
                    if k == 0 and e0[0] == b0:
                        e0 = (e0[0] - over, hgt - over * rise / (w / 2))
                    if k == nspan - 1 and e1[0] == b1:
                        e1 = (e1[0] + over, hgt - over * rise / (w / 2))
                    q0 = P(side * (ha + 0.16), e0[0], e0[1] + 0.06)
                    q1 = P(side * (ha + 0.16), e1[0], e1[1] + 0.06)
                    quad = np.array([q0, q1, [q1[0], q1[1] - 0.3, q1[2]], [q0[0], q0[1] - 0.3, q0[2]]])
                    vl = math.dist(e0, e1)
                    uv = np.array([[0.0, 0.3], [vl, 0.3], [vl, 0.0], [0.0, 0.0]])
                    rm.add("shed", quad, gn[:1].repeat(4, 0), uv, self.fix(quad, np.array([0, 1, 2, 0, 2, 3]), gn[:1].repeat(4, 0)),
                           uv1=np.tile([vl, -1.0], (4, 1)), col=np.tile(trim_col, (4, 1)))
        # Gutters along the two outer eaves.
        for side in (-1.0, 1.0):
            sb = side * (hb + over)
            y = hgt - over * rise / (w / 2)
            e0, e1 = P(-ha - 0.15, sb, 0.0), P(ha + 0.15, sb, 0.0)
            out = (ub[0] * side, ub[1] * side)
            a2, b2 = (e0[0], e0[2]), (e1[0], e1[2])
            if side < 0:
                a2, b2 = b2, a2
            self.wall(rm, "shed", a2, b2, y - 0.18, y + 0.04, out, uv1=[2 * ha + 0.3, -1.0], col=trim_col)

    # ------------------------------------------------------------ yard clutter

    def _door_clutter(self, a, u, n, L, off, ndoor, hgt, src, wi):
        sw, sh = shutter_size(hgt)
        rot_out = math.atan2(n[0], n[1])
        for k, s in enumerate(shutters(L, off, ndoor, hgt)):
            cx, cz = a[0] + u[0] * s, a[1] + u[1] * s
            if h01("boll", src, wi, k) < 0.8:
                for sd in (-1.0, 1.0):
                    bx = cx + u[0] * sd * (sw / 2 + 0.35) + n[0] * 0.45
                    bz = cz + u[1] * sd * (sw / 2 + 0.35) + n[1] * 0.45
                    fp = Point(bx, bz).buffer(0.2, 4)
                    if self._free(fp, src):
                        self._take(fp)
                        self.yard.append([BOLLARD, round(bx, 2), round(bz, 2), 0.0, 0])
            r = h01("door_thing", src, wi, k)
            if r < 0.3:
                # A van backed up to the door (nickable: it goes in with the parked cars).
                d = 0.9 + 2.75
                vx, vz = cx + n[0] * d, cz + n[1] * d
                fp = self._rect(vx, vz, n, 2.9, 1.15)
                if self._free(fp, src):
                    self._take(fp)
                    paint = 2 if h01("vanp", src, wi, k) < 0.7 else int(h01("vanq", src, wi, k) * 8)
                    self.vans.append([round(vx, 2), round(vz, 2), round(rot_out + math.pi, 3), paint, "van"])
            elif r < 0.42 and hgt > 6.5:
                # A lorry trailer reversed onto the door, landing legs down.
                d = 0.6 + 6.9
                tx, tz = cx + n[0] * d, cz + n[1] * d
                fp = self._rect(tx, tz, n, 6.95, 1.35)
                if self._free(fp, src):
                    self._take(fp)
                    self.yard.append([TRAILER, round(tx, 2), round(tz, 2), round(rot_out, 3),
                                      int(h01("trl", src, wi, k) * 4)])
            elif r < 0.7:
                # Pallets stacked beside the door.
                sd = 1.0 if h01("pals", src, wi, k) < 0.5 else -1.0
                for j in range(1 + int(h01("pn", src, wi, k) * 3)):
                    px = cx + u[0] * sd * (sw / 2 + 1.4 + j * 1.35) + n[0] * 1.0
                    pz = cz + u[1] * sd * (sw / 2 + 1.4 + j * 1.35) + n[1] * 1.0
                    fp = self._rect(px, pz, u, 0.62, 0.52)
                    if self._free(fp, src):
                        self._take(fp)
                        self.yard.append([PALLETS, round(px, 2), round(pz, 2), round(rot_out, 3),
                                          1 + int(h01("ph", src, wi, k, j) * 8)])
        if h01("skipd", src, wi) < 0.3:
            # A skip at the far end of the wall.
            s = L - 2.5
            if s > off + 3.0:
                kx, kz = a[0] + u[0] * s + n[0] * 1.6, a[1] + u[1] * s + n[1] * 1.6
                fp = self._rect(kx, kz, u, 1.9, 0.95)
                if self._free(fp, src):
                    self._take(fp)
                    self.yard.append([SKIP, round(kx, 2), round(kz, 2), round(math.atan2(u[0], u[1]), 3),
                                      int(h01("skc", src, wi) * 4)])
        if h01("cont", src, wi) < 0.18 and L > 14.0:
            # A shipping container used as a store, against the wall.
            s = off + 4.0 if off > 0 else 4.0
            kx, kz = a[0] + u[0] * (s + 3.1) + n[0] * 1.5, a[1] + u[1] * (s + 3.1) + n[1] * 1.5
            fp = self._rect(kx, kz, u, 3.1, 1.25)
            # Not over a door.
            clear = all(abs((s + 3.1) - c) > 3.1 + sw / 2 + 0.5 for c in shutters(L, off, ndoor, hgt))
            if clear and self._free(fp, src):
                self._take(fp)
                self.yard.append([CONTAINER, round(kx, 2), round(kz, 2), round(math.atan2(u[0], u[1]), 3),
                                  int(h01("cc", src, wi) * 6)])

    def _side_clutter(self, p, src):
        """A skip or a container against a blank shed."""
        ring = list(p.exterior.coords)
        best = max(range(len(ring) - 1), key=lambda i: math.dist(ring[i], ring[i + 1]))
        a, b = ring[best], ring[best + 1]
        L = math.dist(a, b)
        if L < 8.0:
            return
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        n = (u[1], -u[0])
        s = L * (0.25 + 0.5 * h01("sc", src))
        kind = CONTAINER if h01("sck", src) < 0.4 else SKIP
        half = (3.1, 1.25) if kind == CONTAINER else (1.9, 0.95)
        kx, kz = a[0] + u[0] * s + n[0] * (half[1] + 0.3), a[1] + u[1] * s + n[1] * (half[1] + 0.3)
        fp = self._rect(kx, kz, u, *half)
        if self._free(fp, src):
            self._take(fp)
            self.yard.append([kind, round(kx, 2), round(kz, 2), round(math.atan2(u[0], u[1]), 3),
                              int(h01("scc", src) * 6)])


# ---------------------------------------------------------------- fences

def palisade(ways, proj_all, industrial_land, road_surface, building_union, bounds):
    """Steel palisade round the yards: OSM's fences inside industrial land.
    Returns [x1, z1, x2, z2, colour] runs (colour 0 galvanised, 1 green)."""
    land_prep = shapely.prepared.prep(industrial_land)
    keep_out = unary_union([road_surface.buffer(0.6), building_union.buffer(0.4)])
    near = industrial_land.buffer(5.0)
    out = []
    for k, w in enumerate(ways):
        t = w["tags"]
        if t.get("barrier") not in ("fence", "wall") or len(w["coords"]) < 2:
            continue
        if t.get("barrier") == "wall" and t.get("wall") not in (None, "no"):
            continue
        ln = LineString(proj_all(w["coords"]))
        if not land_prep.intersects(ln):
            continue
        ft = t.get("fence_type", "")
        if ft and ft not in ("palisade", "metal", "metal_bars", "railing", "bars", "mesh", "chain_link"):
            continue
        ln = ln.intersection(near).difference(keep_out)
        green = 1 if h01("fc", k) < 0.45 else 0
        for g in getattr(ln, "geoms", [ln]):
            if g.is_empty or g.geom_type != "LineString" or g.length < 1.5:
                continue
            c = list(g.coords)
            for a, b in zip(c[:-1], c[1:]):
                if math.dist(a, b) > 0.3 and bounds.contains(Point(a)):
                    out.append([round(a[0], 2), round(a[1], 2), round(b[0], 2), round(b[1], 2), green])
    return out
