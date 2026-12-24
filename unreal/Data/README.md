# Map data for PCG

One JSON file per area, cut from the island by `tools/ue/export_area.py` out of
`data/pompey.json` and `data/ue/buildings.json.gz` (both written by `tools/pompey/build_map.py`).
Map data (c) OpenStreetMap contributors, ODbL.

**Units and axes:** centimetres; X east, Y south, Z up (Unreal's own, left-handed). The area's
centre is the origin; `offset_m` is where that is on the island in the game's metres
(x east, z south), so areas can be put back together. **Yaw** is in degrees, Unreal-style:
0 faces east (+X), 90 faces south (+Y).

```jsonc
{
  "version": 1,
  "area": "walmer_road",
  "offset_m": [965.05, -836.59],      // the centre, in game metres
  "radius_m": 300,
  "pave_h_cm": 6,                     // pavement and kerb height
  "credit": "...",

  "buildings": [{
    "id": 12345,                      // stable: OSM-based, or >= 1,000,000 for made-up terraces
    "ring": [[x, y], ...],            // footprint, not closed (last point joins the first)
    "walls": ["residential", "p", "", ...],
                                      // one per edge ring[i] -> ring[i+1]: the type of road it
                                      // fronts, "p" for a party wall (a house right behind it,
                                      // so no windows), "" for a side or back wall
    "h_cm": 860,                      // eaves height above the ground
    "levels": 2,                      // storeys, when known or given by the style
    "style": "bay_terrace",           // housing style, data/housing_zones.json
    "kind": "house",                  // OSM building=*
    "brick": 1.0,                     // 1 brick, 0 render
    "seed": 173,                      // 0-255, for picking variations the same way every time
    "made_up": true,                  // filled in where OSM has no outline (or "kind": "garages",
                                      // export_area.py's GARAGES: lock-ups OSM is missing)
    "osm_height": true,               // height or levels came from OSM, not the style
    "shed": true, "gunwharf": true,   // built differently: industrial shed, Gunwharf glass
    "name": "...", "shop": "...", "amenity": "...", "street": "...", "housenumber": "..."
  }],

  "roads":        [{"type": "residential", "name": "Walmer Road", "width_cm": 600,
                    "points": [[x, y], ...],
                    "oneway": 1, "mph": 20}],   // if OSM says (data/ue/road_tags.json): 1 one-way
                                                // along the points, -1 against; the speed limit
  "lamps":        [{"pos": [x, y, z], "yaw": 90.0, "seafront": false}],   // yaw: the way the head reaches
  "parked":       [{"pos": [x, y, z], "yaw": 0.0, "variant": 3, "model": "van"}],
  "trees":        [{"pos": [x, y, z], "scale": 1.1}],
  "garden_walls": [{"pos": [x, y, z], "yaw": 0.0, "length_cm": 480, "hedge": false}],
  "furniture":    [{"kind": "bin", "pos": [x, y, z], "yaw": 0.0}],
  "pois":         [{"name": "...", "kind": "pub", "pos": [x, y, z]}]
}
```

The footprint's winding is counter-clockwise in the game's x/z, which comes out clockwise
seen from above in Unreal (the axes are mirrored). Check a wall's outward side against
`walls` before trusting either.

The yaws of parked cars, garden walls and furniture come straight from the Godot version's
angles; which way a model's own forward points is a per-asset question for M2.

## Traffic lanes: `<area>.lanes.json`

Written by `tools/ue/build_lanes.py` from `data/pompey.json`'s road graph, `data/ue/road_tags.json`
and `data/ue/junctions.json` (roundabouts and give-way signs, from
`tools/ue/fetch_road_tags.py junctions`). Check them with `python tools/ue/test_lanes.py`. Re-run it
when an area's JSON or the graph changes; no level rebuild needed. Same units and axes as above. C++ reads it with `UI/LaneData.h`.

```jsonc
{
  "version": 1, "area": "walmer_road", "units": "...", "credit": "...",
  "lanes": [{                         // a lane's id is its place in this list
    "points": [[x, y], ...],          // the middle of the lane, in the direction of travel
    "next": [4, 9],                   // the lanes you can carry on into; never empty
    "mph": 20,
    "room_cm": 100,                   // clear either side of the lane's middle, to kerb, other lane or parked car
    "turn": "left",                   // only on the short links through a junction: straight, left, right, u
    "give_way": true, "stop": true,   // at the lane's end
    "roundabout": true,
    "single": true                    // no room to pass: the lane the other way lies on top of this one
  }]
}
```

Left-hand driving. A two-way road has a lane each way in the space the parked cars leave; lanes bend
round cars that stick out at corners. Every lane has a way in and a way out. A dead end turns back.
An area's edge can leave separate loops that only meet outside it, so not every lane reaches every other.
