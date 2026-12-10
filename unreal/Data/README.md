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
