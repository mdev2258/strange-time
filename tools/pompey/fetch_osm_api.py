"""Download raw OSM for a lat/lon box from the main OSM API (/api/0.6/map), in tiles.

    python fetch_osm_api.py OUT_DIR [south west north east]

Used when Overpass and Geofabrik are unreachable. Tiles that hit the API's node
limit are split in four. Writes one .osm XML file per tile; build scripts read them all.
Map data (c) OpenStreetMap contributors, ODbL.
"""
import os
import sys
import time
import urllib.error
import urllib.request

ISLAND = (50.774, -1.118, 50.850, -1.020)   # Portsea Island and the bridges off it
STEP = 0.01
UA = "strange-time-map-builder/1.0"


def fetch(box, out_dir, depth=0):
    s, w, n, e = box
    path = os.path.join(out_dir, f"t_{s:.5f}_{w:.5f}.osm")
    if os.path.exists(path) and os.path.getsize(path) > 200:
        return
    url = f"https://api.openstreetmap.org/api/0.6/map?bbox={w:.5f},{s:.5f},{e:.5f},{n:.5f}"
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            data = urllib.request.urlopen(req, timeout=120).read()
            open(path, "wb").write(data)
            print(f"{'  ' * depth}{path} {len(data) // 1024} KB", flush=True)
            time.sleep(1.0)
            return
        except urllib.error.HTTPError as err:
            if err.code == 400 and depth < 3:   # too many nodes: split
                ms, mw = (s + n) / 2, (w + e) / 2
                for b in ((s, w, ms, mw), (s, mw, ms, e), (ms, w, n, mw), (ms, mw, n, e)):
                    fetch(b, out_dir, depth + 1)
                return
            print("HTTP", err.code, url, flush=True)
        except Exception as err:  # noqa: BLE001
            print("retry", attempt, err, flush=True)
        time.sleep(2 ** attempt * 3)
    raise SystemExit("gave up on " + url)


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    s, w, n, e = map(float, sys.argv[2:6]) if len(sys.argv) >= 6 else ISLAND
    lat = s
    while lat < n - 1e-9:
        lon = w
        while lon < e - 1e-9:
            fetch((lat, lon, min(lat + STEP, n), min(lon + STEP, e)), out)
            lon += STEP
        lat += STEP


if __name__ == "__main__":
    main()
