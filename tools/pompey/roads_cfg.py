"""data/roads.json: what the roads are really like, where OpenStreetMap doesn't say.

Read by build_map.py, heights.py and tools/rail/build_rail.py, so the map, the bridges
and the railway agree. The numbers in it come from looking at the real roads on Street
View (road_survey.py); see the "_about" notes in the file.

  defaults       per highway type: pavements (sidewalk), verge width, crash barriers,
                 hard strips, lane width
  overrides      the same, for particular stretches: {"match": {"ref"|"name": ...},
                 "near": [lat, lon], "radius": m, "set": {...}}
  rail_cuttings  where the railway runs below the streets: a flat-bottomed stretch
                 from -> to, `depth` m down, easing back up at the railway's gradient
  bridges        a bridge's deck height, where the rule of thumb is wrong
"""
import json
import math
import os

PATH = os.path.join(os.path.dirname(__file__), "..", "..", "data", "roads.json")
RAIL_GRADE = 1.0 / 30.0     # how steeply the railway eases into a cutting (as build_rail's GRADE)
RAIL_GROUND = 0.30          # top of the sleepers on the ground (build_rail's GROUND_H)
RAIL_DECK = 5.55            # road surface over a railway on the ground (build_rail's DECK_TOP)

LAT0, LON0 = 50.791, -1.084
COS0 = math.cos(math.radians(LAT0))


def proj(lon, lat):
    return ((lon - LON0) * COS0 * 111320.0, -(lat - LAT0) * 110574.0)


def _smooth(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * (3.0 - 2.0 * u)


class Roads:
    def __init__(self, path=PATH):
        self.cfg = json.load(open(path)) if os.path.exists(path) else {}
        self.defaults = self.cfg.get("defaults", {})
        self.overrides = []
        for o in self.cfg.get("overrides", []):
            c = proj(o["near"][1], o["near"][0]) if "near" in o else None
            self.overrides.append((o.get("match", {}), c, o.get("radius", 1e9), o.get("set", {})))
        self.cuttings = []
        for c in self.cfg.get("rail_cuttings", []):
            a = proj(c["from"][1], c["from"][0])
            b = proj(c["to"][1], c["to"][0])
            self.cuttings.append((a, b, float(c["depth"]), float(c.get("half_width", 30.0))))
        self.bridges = [(proj(b["near"][1], b["near"][0]), b.get("radius", 40.0), b) for b in self.cfg.get("bridges", [])]

    # ---- roads
    def spec(self, hw, tags, line):
        """Everything known about one road: its type's defaults, then any override whose
        match fits its tags and whose `near` point is within `radius` of it."""
        out = dict(self.defaults.get(hw, {}))
        for match, c, radius, st in self.overrides:
            if any(tags.get(k) != v for k, v in match.items()):
                continue
            if c is not None and line is not None:
                from shapely.geometry import Point
                if line.distance(Point(c)) > radius:
                    continue
            out.update(st)
        return out

    # ---- railway
    def rail_depth(self, p):
        """How far below the ground the railway runs at map point p (0 if it doesn't)."""
        best = 0.0
        for a, b, depth, hw in self.cuttings:
            dx, dz = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dz)
            ux, uz = dx / L, dz / L
            s = (p[0] - a[0]) * ux + (p[1] - a[1]) * uz
            off = abs(-(p[0] - a[0]) * uz + (p[1] - a[1]) * ux)
            if off > hw:
                continue
            ramp = depth / RAIL_GRADE
            if s < 0.0:
                u = 1.0 + s / ramp
            elif s > L:
                u = 1.0 - (s - L) / ramp
            else:
                u = 1.0
            best = max(best, depth * _smooth(u))
        return best

    def rail_top(self, p):
        """Top of the sleepers at p, if the railway's on the ground (or in a cutting) here."""
        return RAIL_GROUND - self.rail_depth(p)

    # ---- bridges
    def bridge(self, p):
        """The data/roads.json entry for a bridge at p, or None."""
        for c, r, b in self.bridges:
            if math.dist(c, p) <= r:
                return b
        return None


def parse_width(v):
    """OSM width: "7", "7.3 m", "7,3"; feet ("24'") converted. None if unreadable."""
    if v is None:
        return None
    s = str(v).strip().lower().replace(",", ".")
    try:
        if s.endswith("'") or s.endswith("ft"):
            return float(s.rstrip("'ft ").strip()) * 0.3048
        return float(s.replace("m", "").strip())
    except ValueError:
        return None
