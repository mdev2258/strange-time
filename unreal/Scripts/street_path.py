"""Prints a named street from an area's data as a bench path, for bench.ps1 -Path:
    python Scripts/street_path.py "Walmer Road" [--area walmer_road] [--side 0] [--z 130]
--side moves it off the centre line, in cm to the left of the way it goes (a pavement is
about width/2 + 100); --z is eye height above the road (130 driving, 165 on foot).
"""
import argparse
import json
import math
import os

ap = argparse.ArgumentParser()
ap.add_argument("street")
ap.add_argument("--area", default="walmer_road")
ap.add_argument("--side", type=float, default=0.0)
ap.add_argument("--z", type=float, default=130.0)
a = ap.parse_args()
with open(os.path.join(os.path.dirname(__file__), "..", "Data", f"{a.area}.json")) as f:
    roads = [r for r in json.load(f)["roads"] if r.get("name") == a.street]
if not roads:
    raise SystemExit(f"no street called {a.street!r}")
pts = max(roads, key=lambda r: len(r["points"]))["points"]     # ponytail: the longest piece only
out = []
for i, p in enumerate(pts):
    q, r = pts[max(i - 1, 0)], pts[min(i + 1, len(pts) - 1)]
    L = math.dist(q, r)
    left = ((r[1] - q[1]) / L, -(r[0] - q[0]) / L)      # Unreal: Y is south, so left of (dx, dy) is (dy, -dx)
    out.append(f"{p[0] + left[0] * a.side:.0f},{p[1] + left[1] * a.side:.0f},{a.z:.0f}")
print(";".join(out))
