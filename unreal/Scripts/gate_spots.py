"""The M2 gate's spots: where to stand in the game and in Google Street View for a side-by-side.
    python Scripts/gate_spots.py [--area walmer_road]
Prints one line per spot: name|x,y,z,pitch,yaw (for bench.ps1 -View)|Street View link. The camera
stands where Google's car does (mid-road, as parked cars fill the lanes; 2.5 m up), not right
behind a parked car, and looks along the street; both frames are 90 degrees across.
"""
import argparse
import json
import math
import os

# tools/pompey/build_map.py's projection (SQUASH 1).
LAT0, LON0 = 50.791, -1.084
COS0 = math.cos(math.radians(LAT0))
SPOTS = [("Walmer Road", 0.2), ("Walmer Road", 0.5), ("Walmer Road", 0.8),
         ("Renny Road", 0.5), ("Liverpool Road", 0.5), ("Byerley Road", 0.5)]   # street, how far along

ap = argparse.ArgumentParser()
ap.add_argument("--area", default="walmer_road")
a = ap.parse_args()
with open(os.path.join(os.path.dirname(__file__), "..", "Data", f"{a.area}.json")) as f:
    data = json.load(f)
ox, oz = data["offset_m"]
for n, (street, t) in enumerate(SPOTS):
    road = max((r for r in data["roads"] if r.get("name") == street), key=lambda r: len(r["points"]))
    pts = road["points"]
    if n % 2:
        pts = pts[::-1]                        # look both ways along the streets
    seg = [math.dist(p, q) for p, q in zip(pts, pts[1:])]

    def at(d):
        i = 0
        while d > seg[i] and i < len(seg) - 1:
            d -= seg[i]
            i += 1
        p, q = pts[i], pts[i + 1]
        u = ((q[0] - p[0]) / seg[i], (q[1] - p[1]) / seg[i])
        return p[0] + u[0] * d, p[1] + u[1] * d, u

    def blocked(x, y, u):
        """A parked car just ahead, close enough to fill a corner of the frame (Google's car
        is never right up behind one)."""
        for c in data["parked"]:
            dx, dy = c["pos"][0] - x, c["pos"][1] - y
            if -300.0 < dx * u[0] + dy * u[1] < 500.0 and abs(dx * u[1] - dy * u[0]) < 300.0:
                return True
        return False

    d = t * sum(seg)
    for k in range(20):                        # slide along, either way, till the view is clear
        x, y, u = at(d + (k + 1) // 2 * 300.0 * (1 if k % 2 else -1))
        if not blocked(x, y, u):
            break
    yaw = math.degrees(math.atan2(u[1], u[0]))
    lat = LAT0 - (oz + y / 100) / 110574.0
    lon = LON0 + (ox + x / 100) / (COS0 * 111320.0)
    url = (f"https://www.google.com/maps/@?api=1&map_action=pano&viewpoint={lat:.6f},{lon:.6f}"
           f"&heading={(yaw + 90) % 360:.0f}&pitch=0&fov=90")
    print(f"{street} {t:.0%}|{x:.0f},{y:.0f},250,0,{yaw:.1f}|{url}")
