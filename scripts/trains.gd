extends RefCounted
## Trains: the 450, 444 and 377 made by tools/trains/make_trains.py, put
## together in their real formations and laid along the track.
##
## A train is a Node3D (kept at the identity: cars are placed in its parent's
## space) with one child per car, front car first. Each car keeps
## its numbers as meta (length, bogie offsets, doors) so the movement code can
## put its bogies on the rails. Car origin: centre of the car at rail-top height;
## the car's front is its +Z.

const META_PATH := "res://assets/trains/gen/trains.json"
const RAIL_HEAD := 0.16          # rail top above the track centre-line points in rail.json

static var meta: Dictionary = {}
static var _scenes: Dictionary = {}


static func load_meta() -> bool:
    if not meta.is_empty():
        return true
    var f := FileAccess.open(META_PATH, FileAccess.READ)
    if f == null:
        push_warning("No %s: run tools/trains/make_trains.py" % META_PATH)
        return false
    meta = JSON.parse_string(f.get_as_text())
    return meta != null and not meta.is_empty()


static func _scene(path: String) -> PackedScene:
    if not _scenes.has(path):
        _scenes[path] = load(path)
    return _scenes[path]


## A train of `units` units of class cls ("450", "444", "377"). units 0 means
## the class's shortest formation.
static func consist(cls: String, units := 1) -> Node3D:
    if not load_meta() or not meta["classes"].has(cls):
        return null
    var c: Dictionary = meta["classes"][cls]
    var train := Node3D.new()
    train.name = "Train%s" % cls
    train.set_meta("class", cls)
    train.set_meta("gap", float(meta["gap"]))
    var n := 0
    for u in range(maxi(1, units)):
        for kind: String in c["formation"]:
            var key := "cab" if kind.begins_with("cab") else "mid"
            var cm: Dictionary = c["cars"][key]
            var car := Node3D.new()
            car.name = "Car%d" % n
            var body: Node3D = _scene(cm["path"]).instantiate()
            # The rear cab of each unit faces backwards.
            if kind == "cab_r":
                body.rotation.y = PI
            _detail_ranges(body)
            car.add_child(body)
            car.set_meta("length", float(cm["length"]))
            car.set_meta("bogies", cm["bogies"])
            car.set_meta("doors", cm["doors"])
            car.set_meta("floor", float(cm["floor"]))
            car.set_meta("seats", cm.get("seats", []))
            car.set_meta("reversed", kind == "cab_r")
            car.set_meta("cab", kind.begins_with("cab"))
            train.add_child(car)
            n += 1
    lights(train, true)
    return train


## Headlights on at the leading cab, tail lights at the back (or the other way).
static func lights(train: Node3D, forwards: bool) -> void:
    var cars := train.get_children()
    for i in cars.size():
        var car: Node3D = cars[i]
        if not car.get_meta("cab", false):
            continue
        var body := car.get_child(0)
        var leading: bool = (i == 0) if forwards else (i == cars.size() - 1)
        var h := body.find_child("HeadLights", true, false)
        var t := body.find_child("TailLights", true, false)
        if h:
            h.visible = leading
        if t:
            t.visible = not leading


## Car centres back from the front of the train: [centre distance, half length].
static func _offsets(train: Node3D) -> Array:
    var out := []
    var d := 0.0
    var gap: float = train.get_meta("gap", 0.62)
    for car in train.get_children():
        var L: float = car.get_meta("length")
        out.append([d + L * 0.5, L * 0.5])
        d += L + gap
    return out


static func length_of(train: Node3D) -> float:
    var o := _offsets(train)
    if o.is_empty():
        return 0.0
    return o[-1][0] + o[-1][1]


## Lay the train in a straight line, its front at `front`, facing `dir`.
static func lay_straight(train: Node3D, front: Vector3, dir: Vector3) -> void:
    dir = dir.normalized()
    var offs := _offsets(train)
    var cars := train.get_children()
    for i in cars.size():
        var car: Node3D = cars[i]
        car.position = front - dir * float(offs[i][0])
        car.basis = Basis.looking_at(-dir, Vector3.UP)


## Lay the train along a polyline (track centre-line points, as in rail.json),
## its front `s_front` metres along it, heading towards increasing distance if
## forward is true. Each car sits with its two bogie centres on the line.
static func lay_on_path(train: Node3D, pts: PackedVector3Array, s_front: float, forward := true) -> void:
    lay_cum(train, pts, cumulative(pts), s_front, forward)


## Running distance at each point of a polyline.
static func cumulative(pts: PackedVector3Array) -> PackedFloat32Array:
    var cum := PackedFloat32Array([0.0])
    for i in range(1, pts.size()):
        cum.append(cum[i - 1] + pts[i].distance_to(pts[i - 1]))
    return cum


## lay_on_path with the distances worked out already (the timetable keeps them).
static func lay_cum(train: Node3D, pts: PackedVector3Array, cum: PackedFloat32Array, s_front: float, forward := true) -> void:
    var offs := _offsets(train)
    var cars := train.get_children()
    var sg := 1.0 if forward else -1.0
    for i in cars.size():
        var car: Node3D = cars[i]
        var bog: Array = car.get_meta("bogies")
        var sc := s_front - sg * float(offs[i][0])
        # Front bogie is at +bog[1] along the car, rear at bog[0] (negative).
        var pf := _at(pts, cum, sc + sg * absf(float(bog[1]))) + Vector3.UP * RAIL_HEAD
        var pr := _at(pts, cum, sc - sg * absf(float(bog[0]))) + Vector3.UP * RAIL_HEAD
        var fwd := (pf - pr).normalized()
        car.position = (pf + pr) * 0.5
        car.basis = Basis.looking_at(-fwd, Vector3.UP)


static func _at(pts: PackedVector3Array, cum: PackedFloat32Array, s: float) -> Vector3:
    if pts.size() < 2:
        return pts[0] if pts.size() == 1 else Vector3.ZERO
    if s <= 0.0:
        return pts[0] + (pts[1] - pts[0]).normalized() * s
    var last := pts.size() - 1
    if s >= cum[last]:
        return pts[last] + (pts[last] - pts[last - 1]).normalized() * (s - cum[last])
    var lo := 0
    var hi := last
    while hi - lo > 1:
        var m := (lo + hi) >> 1
        if cum[m] <= s:
            lo = m
        else:
            hi = m
    var t := (s - cum[lo]) / maxf(cum[hi] - cum[lo], 1e-6)
    return pts[lo].lerp(pts[hi], t)


## Small things drop out with distance: seats and the inside first, then
## bogies and the underframe. The shell stays.
const DETAIL_RANGE := {"Seats": 70.0, "Interior": 120.0, "Bogie0": 250.0, "Bogie1": 250.0,
        "Underframe": 250.0, "Roof_Details": 300.0, "FrontDetails": 300.0}


static func _detail_ranges(n: Node) -> void:
    for c in n.get_children():
        if c is GeometryInstance3D and DETAIL_RANGE.has(String(c.name)):
            (c as GeometryInstance3D).visibility_range_end = DETAIL_RANGE[String(c.name)]
        _detail_ranges(c)
