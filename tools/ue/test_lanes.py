"""Checks for build_lanes.py: a made-up junction, then the committed lane files.

    python tools/ue/test_lanes.py
"""
import math

from build_lanes import AREAS, check, lanes, load

AREA = {"offset_m": [0, 0], "radius_m": 500, "buildings": []}
# A T: a main road west-east along y = 0 and a side road coming up to it from the south.
GRAPH = {"edges": [[0, 1, 8.0, "primary", [-100, 0, 0, 0]], [1, 2, 8.0, "primary", [0, 0, 100, 0]],
                   [1, 3, 8.0, "residential", [0, 0, 0, 100]]]}

road, cut = lanes(AREA, GRAPH)
assert not cut and not any(check(AREA, road).values())
straight = [l for l in road if "turn" not in l]
assert len(straight) == 6, "a lane each way on each arm"
# Driving on the left: heading east is the north side (y south, so negative), heading west the south.
for l in straight:
    (x0, y0), (x1, y1) = l["points"][0], l["points"][-1]
    if abs(y1 - y0) < 1:
        assert (y0 < 0) == (x1 > x0), "wrong side of the road"
    else:
        assert (x0 < 0) == (y1 < y0), "wrong side of the side road"
# Only the side road gives way, and it can turn left (west) or right.
assert [l for l in straight if l.get("give_way")] == [l for l in straight if l["points"][0][1] > l["points"][-1][1]]
side = next(l for l in straight if l.get("give_way"))
assert sorted(road[j]["turn"] for j in side["next"]) == ["left", "right"]
# A dead end turns back.
assert sum(l.get("turn") == "u" for l in road) == 3

# A one-way loop through the same junction is a roundabout: everyone else gives way to it.
ring = [[0, 0], [20, -20], [0, -40], [-20, -20], [0, 0]]
graph = {"edges": [[1, 4, 8.0, "residential", [0, 0, 20, -20, 0, -40]], [4, 1, 8.0, "residential", [0, -40, -20, -20, 0, 0]],
                   [1, 3, 8.0, "residential", [0, 0, 0, 100]]]}
road, cut = lanes(AREA, graph, junctions={"roundabouts": [ring[::-1]], "signs": []})
assert not cut and not any(check(AREA, road).values())
assert sum(bool(l.get("roundabout")) for l in road) == 2, "one way round"
assert [bool(l.get("give_way")) for l in road if "turn" not in l and not l.get("roundabout")].count(True) == 1

# The files the game reads.
for name in AREAS:
    area, data = load("unreal", "Data", f"{name}.json"), load("unreal", "Data", f"{name}.lanes.json")["lanes"]
    faults = check(area, data)
    tight = faults.pop("into a parked car")
    assert not any(faults.values()), (name, faults)
    assert len(tight) <= 3, (name, "lanes into parked cars", tight)      # cars parked across a sharp corner
    print(f"{name}: {len(data)} lanes, {len(tight)} tight, ok")
