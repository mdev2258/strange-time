extends RefCounted
## Story places that come from the map rather than the story plots: the seafront
## road past the Castle, the takeaway near The Anchor, Fratton Park, Gunwharf, the
## ferry terminal. Worked out once from data/pompey.json.

const PompeyMap := preload("res://scripts/pompey_map.gd")
const Gps := preload("res://scripts/gps.gd")

static var _cache := {}


## Every bit of road with this name, as polylines (world x/z).
static func road(road_name: String) -> Array:
    var key := "road:" + road_name
    if _cache.has(key):
        return _cache[key]
    var out := []
    for r in PompeyMap.load_data()["roads"]:
        if r.get("n", "") == road_name:
            var flat: Array = r["p"]
            var pts := PackedVector2Array()
            for i in range(0, flat.size(), 2):
                pts.append(Vector2(flat[i], flat[i + 1]))
            out.append(pts)
    _cache[key] = out
    return out


## The point on a named road nearest p.
static func on_road(road_name: String, p: Vector2) -> Vector2:
    var best := p
    var best_d := INF
    for pts in road(road_name):
        for i in range(pts.size() - 1):
            var q := Geometry2D.get_closest_point_to_segment(p, pts[i], pts[i + 1])
            var d := q.distance_squared_to(p)
            if d < best_d:
                best_d = d
                best = q
    return best


static func v3(p: Vector2, y := 0.3) -> Vector3:
    return Vector3(p.x, y, p.y)


static func landmark(key: String) -> Vector2:
    return PompeyMap.v2(PompeyMap.load_data()["landmarks"][key])


static func poi(kind: String, near: Vector2 = Vector2.ZERO, name_has := "") -> Vector2:
    var best := near
    var best_d := INF
    for p in PompeyMap.load_data().get("pois", []):
        if p["k"] != kind or (name_has != "" and not String(p["n"]).contains(name_has)):
            continue
        var q := Vector2(p["x"], p["z"])
        var d := q.distance_squared_to(near)
        if d < best_d:
            best_d = d
            best = q
    return best


static func plot_pos(key: String) -> Vector2:
    var p := PompeyMap.plot(key)
    return Vector2(p["x"], p["z"])


# ---------------------------------------------------------------- the seafront

static func esplanade_east() -> Vector3:
    return v3(on_road("Clarence Esplanade", Vector2(342.0, 1342.0)))


## The corner by the Castle. Kane always brakes here and won't say why.
static func castle_corner() -> Vector3:
    return v3(on_road("Clarence Esplanade", landmark("southsea_castle")))


static func esplanade_west() -> Vector3:
    return v3(on_road("Clarence Esplanade", Vector2(-1000.0, 733.0)))


## East to west along Clarence Esplanade, past the Castle.
static func seafront_route() -> PackedVector2Array:
    if _cache.has("seafront"):
        return _cache["seafront"]
    var a := esplanade_east()
    var b := castle_corner()
    var c := esplanade_west()
    var r := Gps.route(Vector2(a.x, a.z), Vector2(b.x, b.z))
    r.append_array(Gps.route(Vector2(b.x, b.z), Vector2(c.x, c.z)))
    _cache["seafront"] = r
    return r


## A point `metres` along a route from its start.
static func along(route: PackedVector2Array, metres: float) -> Vector3:
    var run := 0.0
    for i in range(route.size() - 1):
        var l := route[i].distance_to(route[i + 1])
        if run + l >= metres:
            return v3(route[i].lerp(route[i + 1], (metres - run) / maxf(l, 0.001)))
        run += l
    return v3(route[route.size() - 1])


## How far along a route the point nearest p is.
static func distance_along(route: PackedVector2Array, p: Vector3) -> float:
    var here := Vector2(p.x, p.z)
    var best_d := INF
    var best := 0.0
    var run := 0.0
    for i in range(route.size() - 1):
        var q := Geometry2D.get_closest_point_to_segment(here, route[i], route[i + 1])
        var d := q.distance_squared_to(here)
        if d < best_d:
            best_d = d
            best = run + route[i].distance_to(q)
        run += route[i].distance_to(route[i + 1])
    return best


static func route_length(route: PackedVector2Array) -> float:
    var l := 0.0
    for i in range(route.size() - 1):
        l += route[i].distance_to(route[i + 1])
    return l


# ---------------------------------------------------------------- round town

## Kerb outside a road position, nudged to the left of the road (for parking).
static func road_spot(p: Vector2) -> Vector3:
    return v3(PompeyMap.nearest_road_point(p))


## The takeaway on Albert Road, a few doors down from The Anchor.
static func takeaway() -> Vector3:
    return road_spot(poi("fast_food", plot_pos("pub")))


static func takeaway_name() -> String:
    var near := plot_pos("pub")
    var best := "the chippy"
    var best_d := INF
    for p in PompeyMap.load_data().get("pois", []):
        if p["k"] == "fast_food":
            var d := Vector2(p["x"], p["z"]).distance_squared_to(near)
            if d < best_d:
                best_d = d
                best = p["n"]
    return best


static func fratton_park() -> Vector3:
    return road_spot(landmark("fratton_park"))


static func gunwharf() -> Vector3:
    return v3(on_road("Gunwharf Road", Vector2(-1400.0, -233.0)))


static func ferry_terminal() -> Vector3:
    return road_spot(poi("ferry_terminal"))


## Where Lou finishes her shift: the health centre by Fratton station.
static func lou_work() -> Vector3:
    return road_spot(landmark("fratton_station") + Vector2(0.0, 40.0))


## Somewhere on a road roughly `min_d`..`max_d` from p (for deliveries and debtors).
static func random_spot(p: Vector3, min_d: float, max_d: float, rng: RandomNumberGenerator) -> Vector3:
    var s := PompeyMap.random_road_spot(Vector2(p.x, p.z), min_d, max_d, rng, true)
    if s.is_empty():
        return road_spot(Vector2(p.x, p.z) + Vector2(min_d, 0.0))
    return v3(s[0])


## Pavement beside a road point: `side` metres off the centreline.
static func pavement(p: Vector3, side := 5.0) -> Vector3:
    var here := Vector2(p.x, p.z)
    var best_dir := Vector2.RIGHT
    var best_d := INF
    for idx in PompeyMap.edges_near(here, 40.0):
        var pts: PackedVector2Array = PompeyMap.edges[idx][4]
        for i in range(pts.size() - 1):
            var q := Geometry2D.get_closest_point_to_segment(here, pts[i], pts[i + 1])
            var d := q.distance_squared_to(here)
            if d < best_d:
                best_d = d
                best_dir = (pts[i + 1] - pts[i]).normalized()
    var right := Vector2(-best_dir.y, best_dir.x)
    return v3(here + right * side)
