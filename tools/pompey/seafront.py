"""Southsea seafront, Clarence Pier to Eastney, as it really is (data/seafront.json).

build_map.py fills street frontage that OSM leaves empty with made-up terraces. On the
seafront that put rows of houses on Southsea Common, along the prom and round Canoe
Lake. This keeps them off, and dresses the open land the way Street View shows it:

- the Common, the gardens, Canoe Lake, Lumps Fort and the pitch and putt: grass
  (whatever OSM hasn't already called park) right up to the back of the pavement;
- seaward of Clarence Esplanade and the Esplanade: the promenade. Pale concrete from
  Clarence Pier to South Parade Pier, red and buff panels east of it, where the prom is
  a 6 m strip along the road with shingle beyond;
- the sea wall's parapet, the prom railings, the stone balustrades along Clarence
  Parade and South Parade, the railings and wire fences further east;
- beach huts and shelters (OSM's, and a row it hasn't got);
- real heights for the big seafront blocks and hotels.

Everything here is in the map's metres (build_map.proj).
"""
import json
import math
import os

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import linemerge, nearest_points, unary_union

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "seafront.json")

# The road along the sea, west to east: whatever's on the far side of these is the prom.
SEA_ROADS = ("Clarence Esplanade", "South Parade", "Esplanade")
GLACIS_PROM = 7.0    # sea-wall walk along the top of the castle bank
BANK_H = 3.5         # the castle bank: how high the sea-wall walk on top is (m)
BANK_SLOPE = 16.0    # ...the grass slope down from the walk to the field
BANK_TAPER = 40.0    # ...and how far it takes to come down to the ground at each end
PROM_EAST_W = 4.5        # red prom beyond the pavement, east of the pier (m)
EDGE_REACH = 1.6         # how far behind the pavement an edge line can sit


def _polys(g):
    if g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    return [p for p in getattr(g, "geoms", []) if p.geom_type == "Polygon"]


def _lines(g):
    if g.is_empty:
        return []
    if g.geom_type == "LineString":
        return [g]
    if g.geom_type == "MultiLineString":
        m = linemerge(g)
        return [m] if m.geom_type == "LineString" else list(m.geoms)
    return [x for p in getattr(g, "geoms", []) for x in _lines(p)]


def _flat(line, tol=0.3):
    return [round(v, 2) for xy in line.simplify(tol).coords for v in xy]


class Seafront:
    def __init__(self, proj, proj_all, to_poly):
        self.cfg = json.load(open(PATH))
        self.proj = proj
        self.open = to_poly(proj_all(self.cfg["open"])).buffer(0)
        self.open_prep = shapely.prepared.prep(self.open)
        self.bank_area = Polygon()
        self.red_x = self.x_of(self.cfg["red_prom_east_of"])
        self.prom = Polygon()
        self.grass = Polygon()
        self.shingle = Polygon()
        self.seaward = Polygon()

    def x_of(self, lon):
        return self.proj(lon, 50.79)[0]

    def in_x(self, x, rng):
        return self.x_of(rng[0]) <= x <= self.x_of(rng[1])

    def x_band(self, key):
        """The lon ranges under key as one tall box per range."""
        boxes = [Polygon([(a, -1e5), (b, -1e5), (b, 1e5), (a, 1e5)])
                 for a, b in (sorted((self.x_of(r[0]), self.x_of(r[1]))) for r in self.cfg.get(key, []))]
        return unary_union(boxes) if boxes else Polygon()

    # ------------------------------------------------------------ the castle bank
    def bank_h(self, xs, zs):
        """Height of the castle bank at points (numpy arrays): the sea-wall walk on top,
        a grass slope down to the field, tapering to the ground at each end."""
        xs, zs = np.asarray(xs, float), np.asarray(zs, float)
        if self.bank_area.is_empty:
            return np.zeros_like(xs)
        d = shapely.distance(shapely.points(xs, zs), self._coast)
        k = np.clip((GLACIS_PROM + BANK_SLOPE - d) / BANK_SLOPE, 0.0, 1.0)
        k = k * k * (3.0 - 2.0 * k)
        t = np.zeros_like(xs)
        for r in self.cfg.get("glacis", []):
            x0, x1 = sorted((self.x_of(r[0]), self.x_of(r[1])))
            e = np.clip(np.minimum(xs - x0, x1 - xs) / BANK_TAPER, 0.0, 1.0)
            t = np.maximum(t, e * e * (3.0 - 2.0 * e))
        return BANK_H * k * t

    def bank_at(self, x, z):
        """Bank height at one point, 0 off the bank."""
        if self.bank_area.is_empty or not self._bank_prep.contains(Point(x, z)):
            return 0.0
        return float(self.bank_h([x], [z])[0])

    def bank_walk(self):
        """The walk along the top as [width, x, z, y, ...] decks, for PompeyMap.ground_y."""
        if self.bank_area.is_empty:
            return []
        out = []
        for ln in _lines(self._coast.intersection(self.bank_area.buffer(2.0))):
            if ln.length < 10.0:
                continue
            n = max(2, int(ln.length / 3.0) + 1)
            pts = [ln.interpolate(i / (n - 1), normalized=True) for i in range(n)]
            # The walk's middle, a few metres in from the sea wall.
            core = self.bank_area.buffer(-GLACIS_PROM * 0.5)
            core = self.bank_area if core.is_empty else core
            mids = []
            for q in pts:
                inner = nearest_points(core, q)[0]
                v = (inner.x - q.x, inner.y - q.y)
                L = math.hypot(*v) or 1.0
                mids.append((q.x + v[0] / L * GLACIS_PROM * 0.5, q.y + v[1] / L * GLACIS_PROM * 0.5))
            hs = self.bank_h([m[0] for m in mids], [m[1] for m in mids])
            flat = []
            for (x, z), h in zip(mids, hs):
                flat += [round(x, 2), round(z, 2), round(float(h), 2)]
            out.append([GLACIS_PROM + 1.0] + flat)
        return out

    def in_any(self, x, key):
        return any(self.in_x(x, r) for r in self.cfg.get(key, []))

    # ------------------------------------------------------------ made-up houses
    def no_fill(self):
        """Polygons build_map must never fill with made-up terraces."""
        return [self.open]

    # ------------------------------------------------------------ the ground
    def ground(self, land, roads, road_surface, corridor, blocks, coast, green, water, osm_beach, bpolys):
        """Grass, promenade and extra shingle inside the open land."""
        sea_lines = unary_union([r["line"] for r in roads if r["n"] in SEA_ROADS])
        osm_b = unary_union(bpolys) if bpolys else Polygon()
        greenish = green.union(water)
        seaward, grass, prom, shingle = [], [], [], []
        for blk in _polys(blocks.intersection(self.open)):
            if blk.area < 4.0:
                continue
            rp = blk.representative_point()
            cp = nearest_points(coast, rp)[0]
            to_sea = LineString([rp, cp])
            if not to_sea.intersects(sea_lines) and rp.distance(coast) < 400.0:
                seaward.append(blk)
                continue
            # Landward: the Common and the gardens. Grass if it's mostly park already,
            # or a leftover strip between the road and the park.
            g = blk.intersection(greenish).area / blk.area
            thin = blk.area / max(blk.length, 1.0) < 4.0
            if g > 0.2 or thin or self.in_any(rp.x, "lawns"):
                grass.append(blk)
        seaward = unary_union(seaward) if seaward else Polygon()
        # The pavement on the sea side of the road goes with the prom.
        sea_side = seaward.buffer(2.4).intersection(land).difference(road_surface)
        sea_side = sea_side.difference(green).difference(water).difference(osm_beach).difference(osm_b)
        glacis = self.x_band("glacis")
        if not glacis.is_empty:
            g = sea_side.intersection(glacis)
            walk = coast.buffer(GLACIS_PROM).union(corridor.buffer(1.0))
            prom.append(g.intersection(walk))      # the castle's grass bank, prom along its top
            grass.append(g.difference(walk))
            sea_side = sea_side.difference(glacis)
            self.bank_area = g.buffer(0)
            self._coast = coast
            self._bank_prep = shapely.prepared.prep(self.bank_area)
        for p in _polys(sea_side):
            x = p.centroid.x
            if x < self.red_x:
                prom.append(p)                     # Clarence Esplanade: prom right to the sea wall
            elif self.in_any(x, "parapet"):
                kerb = corridor.buffer(0.6)        # by the pitch and putt the sea wall's at the kerb
                prom.append(p.intersection(kerb))
                shingle.append(p.difference(kerb))
            else:
                strip = p.intersection(corridor.buffer(PROM_EAST_W))
                prom.append(strip)
                shingle.append(p.difference(strip))
        self.seaward = seaward
        self.prom = unary_union(prom).buffer(0) if prom else Polygon()
        self.shingle = unary_union(shingle).buffer(0) if shingle else Polygon()
        self.grass = unary_union(grass).difference(osm_b).difference(water).buffer(0) if grass else Polygon()
        return self.grass, self.prom, self.shingle

    # ------------------------------------------------------------ edges
    def edges(self, roads, walks, coast, beach, beach_land, green):
        """Parapets, railings, balustrades and fences as [kind, flat x,z list]."""
        out = []
        sea_edge = unary_union([coast.buffer(1.2), beach.buffer(1.2), beach_land.buffer(1.2)])
        gaps = unary_union([w["line"].buffer(w["w"] / 2 + 1.0) for w in walks if "line" in w])
        if not self.prom.is_empty:
            edge = self.prom.boundary.intersection(sea_edge)
            for ln in _lines(edge):
                if ln.length < 3.0:
                    continue
                for kind, key in (("parapet", "parapet"), ("prom_rail", "prom_railings")):
                    for rng in self.cfg.get(key, []):
                        x0, x1 = self.x_of(rng[0]), self.x_of(rng[1])
                        part = ln.intersection(Polygon([(x0, -1e5), (x1, -1e5), (x1, 1e5), (x0, 1e5)]))
                        for q in _lines(part):
                            if q.length > 3.0:
                                out.append([kind, _flat(q)])
        open_grass = green.intersection(self.open).union(self.grass).buffer(0)
        gb = open_grass.boundary
        for spec in self.cfg.get("edges", []):
            for r in roads:
                if r["n"] != spec["road"]:
                    continue
                band = r["line"].buffer(r["w"] / 2 + 1.8 + EDGE_REACH)
                part = gb.intersection(band).difference(gaps)
                for q in _lines(part):
                    if q.length < 2.5:
                        continue
                    if "lon" in spec:
                        x0, x1 = self.x_of(spec["lon"][0]), self.x_of(spec["lon"][1])
                        q2 = q.intersection(Polygon([(x0, -1e5), (x1, -1e5), (x1, 1e5), (x0, 1e5)]))
                        qs = [z for z in _lines(q2) if z.length > 2.5]
                    else:
                        qs = [q]
                    for z in qs:
                        out.append([spec["kind"], _flat(z)])
        return out

    # ------------------------------------------------------------ huts, shelters, heights
    @staticmethod
    def is_hut(t):
        return t.get("building") == "beach_hut" or (t.get("building") == "hut" and "beach hut" in
                                                   (t.get("note", "") + t.get("name", "")).lower())

    def is_hut_row(self, t):
        """OSM buildings that are really a row of huts drawn as one box (listed by UPRN)."""
        return t.get("ref:GB:uprn") in self.cfg.get("hut_uprns", [])

    @staticmethod
    def is_shelter(t):
        return t.get("amenity") == "shelter" and t.get("shelter_type") not in ("public_transport",)

    def hand_huts(self):
        """Hut rows OSM hasn't got: [x0, z0, x1, z1]."""
        out = []
        for h in self.cfg.get("huts", []):
            a, b = self.proj(*h["from"]), self.proj(*h["to"])
            out.append([round(a[0], 2), round(a[1], 2), round(b[0], 2), round(b[1], 2)])
        return out

    def building(self, name):
        return self.cfg.get("buildings", {}).get(name)

    def lamp_kind(self, x, z):
        """1: the seafront's Victorian double lamps."""
        return 1 if self.open_prep.contains(Point(x, z)) else 0
