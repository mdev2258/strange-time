"""Check build_area.fill_lamps on a made-up street: python tools/ue/test_lamps.py"""
import math

from build_area import LAMP_GAP, fill_lamps

# A 200 m narrow street with a side road off its middle, one mapped lamp at its west end.
area = {"pave_h_cm": 6.0, "radius_m": 500.0, "buildings": [],
        "roads": [{"type": "residential", "name": "A Road", "width_cm": 500.0, "points": [[0, 0], [20000, 0]]},
                  {"type": "residential", "name": "B Road", "width_cm": 500.0, "points": [[10000, 0], [10000, 9000]]}],
        "lamps": [{"pos": [500.0, 285.0, 6.0], "yaw": -90.0, "seafront": False}]}
lamps = fill_lamps(area, [])
new = [l for l in lamps if l.get("gen")]
assert lamps[0] == area["lamps"][0] and new, "mapped lamps stay, gaps get filled"
assert lamps == fill_lamps(area, []), "same input, same lamps"
for i, a in enumerate(lamps):
    assert all(math.dist(a["pos"][:2], b["pos"][:2]) >= LAMP_GAP - 1 for b in lamps[i + 1:]), "too close"
assert all(math.dist(l["pos"][:2], (10000, 0)) >= 1000 for l in new), "clear of the junction"
for x in range(0, 20001, 500):
    assert min(math.dist((x, 0), l["pos"][:2]) for l in lamps) <= LAMP_GAP, f"dark at {x}"
print(f"ok: {len(new)} lamps added")
