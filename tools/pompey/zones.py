"""Housing-style zones: classify every OSM building on Portsea Island and draw the
colour-coded check map.

    python zones.py TILE_DIR OUT.png [OUT_classes.json]

Reads data/housing_zones.json (the styles and the hand-drawn zone polygons). Each
building gets one style:

  1. Non-housing buildings by OSM tag (churches, schools, sheds, big shops) -> civic / industrial.
  2. Tall buildings (7+ storeys or 20 m+) -> tower, wherever they are.
  3. Small buildings with a shop, pub or cafe in them -> shopfront, unless the zone says otherwise.
  4. Everything else takes the style of the last zone polygon its centre falls in.

The build pipeline uses the same rules, so the map is what gets built.
"""
import glob
import json
import math
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import LineCollection, PolyCollection  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
import shapely  # noqa: E402
from shapely.geometry import Point, Polygon  # noqa: E402
from shapely.strtree import STRtree  # noqa: E402

sys.path.insert(0, os.path.dirname(__file__))
from osm_load import load  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ZONES = os.path.join(ROOT, "data", "housing_zones.json")
ISLAND = (50.774, -1.118, 50.850, -1.020)
LAT0, LON0 = 50.791, -1.084
KX = math.cos(math.radians(LAT0)) * 111320.0
KY = 110574.0

CIVIC = {"church", "chapel", "cathedral", "school", "college", "university", "hospital", "civic", "public",
         "government", "train_station", "transportation", "stadium", "sports_centre", "museum", "library",
         "fire_station", "police", "mosque", "synagogue", "temple", "kindergarten", "grandstand", "pavilion",
         "sports_hall", "religious", "community_centre", "townhall", "theatre", "cinema"}
INDUSTRIAL = {"industrial", "warehouse", "manufacture", "factory", "storage_tank", "hangar", "service",
              "supermarket", "retail", "commercial", "office", "garages", "garage", "carport", "shed",
              "parking", "boathouse", "hut", "roof", "container", "greenhouse", "farm_auxiliary", "power",
              "substation", "transformer_tower", "bunker", "kiosk", "toilets"}
SHOP_KEYS = ("shop", "amenity", "craft", "office")
SHOP_AMENITY = {"pub", "bar", "cafe", "restaurant", "fast_food", "bank", "pharmacy", "post_office",
                "bureau_de_change", "betting", "ice_cream", "nightclub", "dentist", "doctors", "veterinary",
                "takeaway", "money_transfer", "gambling", "estate_agent"}
# Zones where a pub or shop on the ground floor doesn't change the building's style.
KEEP_ZONE_STYLE = {"old_town", "city_centre", "gunwharf", "naval", "industrial", "seafront"}
GARDEN_SHED = 30.0   # m2: smaller than this is a shed or garage, drawn but not a house


def xy(lon, lat):
    return ((lon - LON0) * KX, (lat - LAT0) * KY)


def poly_xy(ring):
    p = Polygon([xy(*c) for c in ring])
    return p if p.is_valid else p.buffer(0)


def depth(p):
    """Roughly how deep the building is front to back, in metres: 2A/P is the width of a long
    thin strip (a terrace row, straight, curved or L-shaped) and half the side of a square shed."""
    return 2.0 * p.area / max(p.length, 1e-6)


def levels(t):
    for k in ("building:levels",):
        try:
            return float(t[k].split(";")[0])
        except (KeyError, ValueError):
            pass
    try:
        return float(t["height"].replace("m", "").strip()) / 3.0
    except (KeyError, ValueError):
        return None


def zone_shapes(cfg, ways):
    """(zone, shapely polygon in metres) for every zone; street bands are buffered named roads."""
    out = []
    for z in cfg["zones"]:
        if "polygon" in z:
            out.append((z, poly_xy(z["polygon"])))
        else:
            names = set(z["streets"])
            lines = [shapely.LineString([xy(*c) for c in wy["coords"]]) for wy in ways
                     if wy["tags"].get("highway") and wy["tags"].get("name") in names]
            g = shapely.union_all([ln.buffer(z["within"]) for ln in lines])
            if "clip" in z:
                g = g.intersection(poly_xy(z["clip"]))
            out.append((z, g))
    return out


def lonlat_rings(g):
    """Exterior rings of a metre-space (multi)polygon back in lon/lat, for drawing."""
    rings = []
    for p in getattr(g, "geoms", [g]):
        if p.is_empty:
            continue
        rings.append([(x / KX + LON0, y / KY + LAT0) for x, y in p.exterior.coords])
    return rings


STREET_TYPES = {"primary", "secondary", "tertiary", "residential", "unclassified", "living_street",
                "pedestrian", "service", "trunk"}


def nearest_street(c, streets, tree, reach=45.0):
    """Name of the named road nearest the building centre (the street it fronts, near enough)."""
    best, name = reach, None
    for i in tree.query(c.buffer(reach)):
        d = streets[i][1].distance(c)
        if d < best and streets[i][1].geom_type == "LineString":
            best, name = d, streets[i][0]
    return name


def zone_style(zone, street, cfg):
    """A zone's style for one street. Mixed zones pick per street, so a whole street matches,
    the way real terraces were built a street at a time; street_styles pins named streets."""
    if zone is None:
        zone = {"name": "default", "style": cfg["default_style"], "mix": cfg.get("default_mix"),
                "street_styles": cfg.get("default_street_styles", {})}
    if street and street in zone.get("street_styles", {}):
        return zone["street_styles"][street]
    mix = zone.get("mix")
    if not mix:
        return zone["style"]
    r = h01(zone["name"], street or "?")
    run = 0.0
    total = sum(mix.values())
    for sid, w in mix.items():
        run += w / total
        if r < run:
            return sid
    return list(mix)[-1]


def h01(*parts):
    import hashlib
    d = hashlib.md5("|".join(str(x) for x in parts).encode()).digest()
    return int.from_bytes(d[:4], "little") / 2**32


def classify(tiles):
    ways, areas, nodes = load(tiles, ISLAND)
    return classify_loaded(ways, areas, nodes)


def classify_loaded(ways, areas, nodes):
    """Style every OSM building. Each result keeps its OSM ring (the same list object
    the loader made), so the map builder can look a building's style up by id(ring)."""
    cfg = json.load(open(ZONES))
    zones = zone_shapes(cfg, ways)
    blds = []
    for wy in ways:
        if "building" in wy["tags"] and wy["closed"]:
            blds.append((wy["tags"], wy["coords"]))
    for a in areas:
        if "building" in a["tags"]:
            for r in a["rings"]:
                blds.append((a["tags"], r))
    shops = [Point(xy(nd["lon"], nd["lat"])) for nd in nodes
             if "shop" in nd["tags"] or nd["tags"].get("amenity") in SHOP_AMENITY]
    shop_tree = STRtree(shops)
    # Big non-housing land: everything inside is industrial/civic whatever the zone says.
    land = []
    for wy in ways:
        t = wy["tags"]
        if wy["closed"] and (t.get("landuse") in ("industrial", "retail", "commercial", "railway", "port")):
            land.append(poly_xy(wy["coords"]))
    land_tree = STRtree(land)
    streets = [(wy["tags"]["name"], shapely.LineString([xy(*c) for c in wy["coords"]])) for wy in ways
               if wy["tags"].get("highway") in STREET_TYPES and wy["tags"].get("name")]
    street_tree = STRtree([g for _, g in streets])
    overrides = [(Point(xy(*o["at"])), o) for o in cfg.get("buildings", [])]
    out = []
    for t, ring in blds:
        if len(ring) < 4:
            continue
        p = poly_xy(ring)
        if p.is_empty:
            continue
        c = p.representative_point()
        zone = None
        for z, zp in zones:
            if zp.contains(c):
                zone = z
        street = nearest_street(c, streets, street_tree)
        zstyle = zone_style(zone, street, cfg)
        b = t.get("building", "yes")
        lv = levels(t)
        hit = next((o for pt, o in overrides if pt.distance(c) < 60 and p.buffer(2.0).contains(pt)), None)
        if hit:
            out.append({"style": hit["style"], "zone": zone["name"] if zone else None, "ring": ring,
                        "levels": hit.get("levels", lv), "osm": b, "street": street})
            continue
        deep = depth(p)    # a whole terrace row is one long thin polygon: judge sheds on depth, not area
        if p.area < GARDEN_SHED or b in ("garage", "garages", "shed", "hut", "carport", "roof"):
            style = "outbuilding"
        elif lv is not None and lv >= 7:
            style = "tower"
        elif zstyle in ("naval", "gunwharf", "industrial") and b not in ("house", "terrace", "residential"):
            style = zstyle
        elif b in CIVIC or t.get("amenity") in ("place_of_worship", "school", "hospital", "college",
                                                 "university", "library", "community_centre", "theatre"):
            style = "civic"
        elif (zstyle == "shopfront" or b in ("retail", "commercial", "office")) and deep < 12 and \
                zstyle not in KEEP_ZONE_STYLE:
            style = "shopfront"
        elif b in INDUSTRIAL and deep > 8 and (p.area > 250 or b in ("industrial", "warehouse", "supermarket")):
            style = "city_centre" if zstyle == "city_centre" else "industrial"
        elif p.area > 2500 and deep > 16 and zstyle not in ("city_centre", "naval", "old_town", "gunwharf"):
            style = "industrial" if b not in ("apartments", "residential", "flats") else "council"
        elif deep > 7 and land and any(land[i].contains(c) for i in land_tree.query(c)) and \
                b not in ("house", "terrace", "residential", "apartments", "semidetached_house", "detached"):
            style = "industrial"
        elif zstyle not in KEEP_ZONE_STYLE and p.area < 600 and len(shop_tree.query(p.buffer(3.0))) and \
                any(shops[i].distance(p) < 3.0 for i in shop_tree.query(p.buffer(3.0))):
            style = "shopfront"
        else:
            style = zstyle
        out.append({"style": style, "zone": zone["name"] if zone else None, "ring": ring,
                    "levels": lv, "osm": b, "street": street})
    infill_from_neighbours(cfg, out)
    return cfg, out, ways, zones


HOUSE = {"flat_terrace", "bay_terrace", "interwar", "owen_villa", "large_villa", "council", "modern"}


def infill_from_neighbours(cfg, out, reach=160.0, k=12):
    """Houses on a street nobody has checked copy the most common style among the nearest
    houses on checked streets in the same zone: Pompey's styles come in patches, so a
    neighbour is a far better guess than the zone's coin flip."""
    pinned = set(cfg.get("default_street_styles", {}))
    for z in cfg["zones"]:
        pinned |= set(z.get("street_styles", {}))
    known, unknown = [], []
    for b in out:
        if b["style"] not in HOUSE:
            continue
        c = poly_xy(b["ring"]).centroid
        (known if b["street"] in pinned else unknown).append((b, c))
    tree = STRtree([c for _, c in known])
    for b, c in unknown:
        near = [known[i] for i in tree.query(c.buffer(reach)) if known[i][0]["zone"] == b["zone"]]
        if len(near) < 3:
            continue
        near.sort(key=lambda kc: kc[1].distance(c))
        votes = {}
        for nb, nc in near[:k]:
            votes[nb["style"]] = votes.get(nb["style"], 0) + 1.0 / (20.0 + nc.distance(c))
        b["style"] = max(votes, key=votes.get)
        b["guessed"] = True


def render(cfg, blds, ways, zones, path):
    s, w, n, e = cfg.get("view", ISLAND)
    k = math.cos(math.radians((s + n) / 2))
    width = 7000
    aspect = (n - s) / ((e - w) * k)
    fig = plt.figure(figsize=(width / 200, width / 200 * aspect), dpi=200)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(w, e)
    ax.set_ylim(s, n)
    ax.set_aspect(1 / k)
    ax.set_facecolor("#eef2f5")
    styles = cfg["styles"]
    for wy in ways:
        t = wy["tags"]
        if wy["closed"] and (t.get("leisure") in ("park", "pitch", "common", "garden", "recreation_ground",
                                                  "golf_course") or
                             t.get("landuse") in ("grass", "recreation_ground", "cemetery", "allotments")):
            ax.add_patch(plt.Polygon(wy["coords"], facecolor="#e3efd9", edgecolor="none", zorder=1))
    rd = [wy["coords"] for wy in ways if wy["tags"].get("highway") in
          ("motorway", "trunk", "primary", "secondary", "tertiary", "residential", "unclassified",
           "living_street", "motorway_link", "trunk_link", "primary_link")]
    ax.add_collection(LineCollection(rd, colors="#ffffff", linewidths=1.6, zorder=2))
    coast = [wy["coords"] for wy in ways if wy["tags"].get("natural") == "coastline"]
    ax.add_collection(LineCollection(coast, colors="#3a6f99", linewidths=1.2, zorder=2))
    by = {}
    for b in blds:
        by.setdefault(b["style"], []).append(b["ring"])
    for sid, rings in by.items():
        col = styles[sid]["colour"]
        ax.add_collection(PolyCollection(rings, facecolors=col, edgecolors="#00000055", linewidths=0.12,
                                         zorder=4))
    for z, g in zones:
        col = styles[z["style"]]["colour"]
        rings = lonlat_rings(g)
        ax.add_collection(PolyCollection(rings, facecolors=col + "40", edgecolors=col, linewidths=1.6,
                                         linestyles=(0, (4, 2)), zorder=3))
        if "polygon" in z:
            cx, cy = lonlat_rings(g.representative_point().buffer(1))[0][0]
            ax.text(cx, cy, z["name"], fontsize=13, ha="center", va="center", zorder=7, color="#111",
                    bbox=dict(facecolor="white", alpha=0.8, edgecolor=col, pad=2.5, linewidth=2))
    order = [sid for sid in styles if sid in by]
    handles = [Patch(facecolor=styles[sid]["colour"], edgecolor="#333",
                     label=f"{styles[sid]['label']}  ({len(by[sid])})") for sid in order]
    leg = ax.legend(handles=handles, loc="upper right", fontsize=11, title="Housing styles (buildings)",
                    title_fontsize=13, framealpha=0.95)
    leg.set_zorder(20)
    ax.text(w + 0.002, n - 0.002, "Portsea Island: housing styles\nDashed lines = zones. "
            "Tell me what's wrong by street or area.", fontsize=14, va="top", zorder=20,
            bbox=dict(facecolor="white", alpha=0.9, edgecolor="#333"))
    fig.savefig(path)


def main():
    tiles = sorted(glob.glob(os.path.join(sys.argv[1], "*.osm")))
    cfg, blds, ways, zones = classify(tiles)
    render(cfg, blds, ways, zones, sys.argv[2])
    counts = {}
    for b in blds:
        counts[b["style"]] = counts.get(b["style"], 0) + 1
    print(json.dumps(counts, indent=1))
    if len(sys.argv) > 3:
        json.dump([{k: b[k] for k in ("style", "zone", "ring", "levels", "osm", "street")} for b in blds],
                  open(sys.argv[3], "w"))


if __name__ == "__main__":
    main()
