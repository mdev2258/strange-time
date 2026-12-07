"""Render a big labelled reference map of Portsea Island from OSM tiles, with a lat/lon grid.

    python reference_map.py TILE_DIR OUT.png [south west north east] [width_px]

Used to author and check the housing-zone polygons in data/housing_zones.json.
"""
import glob
import math
import os
import sys
from collections import defaultdict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import LineCollection, PolyCollection  # noqa: E402

sys.path.insert(0, os.path.dirname(__file__))
from osm_load import load  # noqa: E402

ISLAND = (50.774, -1.118, 50.850, -1.020)
MAJOR = {"motorway": 3.0, "trunk": 2.6, "primary": 2.2, "secondary": 1.8, "tertiary": 1.4,
         "motorway_link": 1.4, "trunk_link": 1.4, "primary_link": 1.2}
MINOR = {"residential": 0.6, "unclassified": 0.6, "living_street": 0.5, "service": 0.25, "pedestrian": 0.6}


def main():
    tiles = sorted(glob.glob(os.path.join(sys.argv[1], "*.osm")))
    out = sys.argv[2]
    box = tuple(map(float, sys.argv[3:7])) if len(sys.argv) >= 7 else ISLAND
    width = int(sys.argv[7]) if len(sys.argv) >= 8 else 6000
    ways, areas, nodes = load(tiles, ISLAND)
    s, w, n, e = box
    k = math.cos(math.radians((s + n) / 2))
    aspect = (n - s) / ((e - w) * k)
    fig = plt.figure(figsize=(width / 200, width / 200 * aspect), dpi=200)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(w, e)
    ax.set_ylim(s, n)
    ax.set_aspect(1 / k)
    ax.set_facecolor("#cfe3f0")
    land = [c for c in ways if c["tags"].get("natural") == "coastline"]
    ax.add_collection(LineCollection([c["coords"] for c in land], colors="#3a6f99", linewidths=1.5))
    green, bld, water = [], [], []
    for wy in ways:
        t = wy["tags"]
        if not wy["closed"]:
            continue
        if "building" in t:
            bld.append(wy["coords"])
        elif t.get("leisure") in ("park", "pitch", "common", "garden", "recreation_ground", "golf_course") \
                or t.get("landuse") in ("grass", "recreation_ground", "cemetery", "allotments", "meadow"):
            green.append(wy["coords"])
        elif t.get("natural") == "water" or t.get("water"):
            water.append(wy["coords"])
    for a in areas:
        if "building" in a["tags"]:
            bld += a["rings"]
    ax.add_collection(PolyCollection(green, facecolors="#cfe8c0", edgecolors="none"))
    ax.add_collection(PolyCollection(water, facecolors="#a9cde6", edgecolors="none"))
    ax.add_collection(PolyCollection(bld, facecolors="#b9aea5", edgecolors="#8a8078", linewidths=0.15))
    by_name = defaultdict(list)
    for wy in ways:
        hw = wy["tags"].get("highway")
        lw = MAJOR.get(hw) or MINOR.get(hw)
        if not lw:
            continue
        col = "#e8a33a" if hw in MAJOR else "#ffffff"
        ax.add_collection(LineCollection([wy["coords"]], colors=col, linewidths=lw * 1.6, zorder=3))
        if wy["tags"].get("name"):
            by_name[(wy["tags"]["name"], hw in MAJOR)].append(wy["coords"])
    for rw in ways:
        if rw["tags"].get("railway") == "rail":
            ax.add_collection(LineCollection([rw["coords"]], colors="#444", linewidths=1.2, zorder=3,
                                             linestyles="dashed"))
    for (name, major), segs in by_name.items():
        seg = max(segs, key=lambda c: _len(c, k))
        if _len(seg, k) < 0.0012:
            continue
        mid = seg[len(seg) // 2]
        a, b = seg[max(0, len(seg) // 2 - 1)], seg[min(len(seg) - 1, len(seg) // 2 + 1)]
        ang = math.degrees(math.atan2((b[1] - a[1]), (b[0] - a[0]) * k))
        if ang > 90:
            ang -= 180
        if ang < -90:
            ang += 180
        ax.text(mid[0], mid[1], name, fontsize=5.5 if major else 3.6, rotation=ang, ha="center", va="center",
                color="#5a3000" if major else "#333", zorder=6, rotation_mode="anchor",
                fontweight="bold" if major else "normal")
    for nd in nodes:
        t = nd["tags"]
        if t.get("place") in ("suburb", "neighbourhood", "quarter", "village", "hamlet", "locality") and "name" in t:
            ax.text(nd["lon"], nd["lat"], t["name"].upper(), fontsize=9, color="#7a0a3a", ha="center",
                    fontweight="bold", zorder=7,
                    bbox=dict(facecolor="white", alpha=0.6, edgecolor="none", pad=1))
    step = 0.005
    lat = math.ceil(s / step) * step
    while lat < n:
        ax.axhline(lat, color="#d02090", linewidth=0.5, alpha=0.6, zorder=8)
        for x in (w + 0.001, (w + e) / 2, e - 0.008):
            ax.text(x, lat + 0.0002, f"{lat:.3f}", fontsize=6, color="#d02090", zorder=8)
        lat += step
    lon = math.ceil(w / step) * step
    while lon < e:
        ax.axvline(lon, color="#d02090", linewidth=0.5, alpha=0.6, zorder=8)
        for y in (s + 0.0006, (s + n) / 2, n - 0.002):
            ax.text(lon + 0.0002, y, f"{lon:.3f}", fontsize=6, color="#d02090", zorder=8, rotation=90)
        lon += step
    fig.savefig(out)
    print("wrote", out)


def _len(c, k):
    return sum(math.hypot((c[i + 1][0] - c[i][0]) * k, c[i + 1][1] - c[i][1]) for i in range(len(c) - 1))


if __name__ == "__main__":
    main()
