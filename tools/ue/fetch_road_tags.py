"""Fetch the road tags the Unreal build needs but pompey.json doesn't carry (one-way, speed
limit) for the whole island from OpenStreetMap's Overpass API, as data/ue/road_tags.json:
each tagged way's name, oneway (1 along its points, -1 against), maxspeed in mph, and its
points in game metres (x east, z south, as pompey.json). export_area.py matches them to roads.

    python tools/ue/fetch_road_tags.py

Uses curl (on Windows since 10), whose certificates stay current where Python's may not.
"""
import json
import math
import os
import subprocess
import tempfile

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
LAT0, LON0 = 50.791, -1.084                      # as tools/pompey/build_map.py
COS0 = math.cos(math.radians(LAT0))


def main():
    with open(os.path.join(ROOT, "data", "pompey.json")) as f:
        x0, z0, x1, z1 = json.load(f)["bounds"]
    lat = lambda z: LAT0 - z / 110574.0
    lon = lambda x: LON0 + x / (COS0 * 111320.0)
    bbox = f"{lat(z1)},{lon(x0)},{lat(z0)},{lon(x1)}"
    q = (f'[out:json][timeout:120];(way["highway"]["oneway"]({bbox});'
         f'way["highway"]["maxspeed"]({bbox}););out tags geom;')
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write(q)
    try:
        raw = subprocess.run(["curl", "-sS", "--fail-with-body", "--retry", "3", "--retry-delay", "20",
                              "-A", "strange-time-map-tools", "--data-urlencode", f"data@{f.name}",
                              "https://overpass-api.de/api/interpreter"], capture_output=True, check=True).stdout
    finally:
        os.unlink(f.name)
    ways = []
    for el in json.loads(raw)["elements"]:
        t = el.get("tags", {})
        ow = {"yes": 1, "1": 1, "true": 1, "-1": -1}.get(t.get("oneway", ""), 0)
        mph = t.get("maxspeed", "").split()
        ways.append({"name": t.get("name", ""), "oneway": ow,
                     "mph": int(mph[0]) if mph and mph[0].isdigit() else None,
                     "points": [[round((g["lon"] - LON0) * COS0 * 111320.0, 2), round(-(g["lat"] - LAT0) * 110574.0, 2)]
                                for g in el["geometry"]]})
    path = os.path.join(ROOT, "data", "ue", "road_tags.json")
    with open(path, "w") as f:
        json.dump({"version": 1, "credit": "Map data (c) OpenStreetMap contributors, ODbL.",
                   "units": "m, x east, z south (as pompey.json)", "ways": ways}, f, separators=(",", ":"))
    print(f"{path}: {len(ways)} ways, {sum(1 for w in ways if w['oneway'])} one-way "
          f"({os.path.getsize(path) // 1024} KB)")


if __name__ == "__main__":
    main()
