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
    var cum := PackedFloat32Array([0.0])
    for i in range(1, pts.size()):
        cum.append(cum[i - 1] + pts[i].distance_to(pts[i - 1]))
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
        var mid := (pf + pr) * 0.5
        car.position = mid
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


# ================================================================ on the map

## A continuous run of running line through track `ti` of rail.json, joined to
## the tracks whose ends meet it (straightest way on at each join), about
## `reach` metres each way.
static func run_through(data: Dictionary, ti: int, reach := 500.0) -> PackedVector3Array:
    var tracks: Array = data["tracks"]
    var pts := _track_pts(tracks[ti])
    var used := {ti: true}
    for dir in [1, -1]:
        var length := 0.0
        while length < reach:
            var end := pts[pts.size() - 1] if dir == 1 else pts[0]
            var prev := pts[pts.size() - 2] if dir == 1 else pts[1]
            var heading := (end - prev).normalized()
            var best := -1
            var best_dot := 0.9
            var best_pts := PackedVector3Array()
            for j in tracks.size():
                if used.has(j) or tracks[j]["kind"] != "main":
                    continue
                var q := _track_pts(tracks[j])
                if q.size() < 2:
                    continue
                for flip in [false, true]:
                    var qq := q.duplicate()
                    if flip:
                        qq.reverse()
                    if qq[0].distance_to(end) < 0.6:
                        var dd := (qq[1] - qq[0]).normalized().dot(heading)
                        if dd > best_dot:
                            best_dot = dd
                            best = j
                            best_pts = qq
            if best < 0:
                break
            used[best] = true
            for k in range(1, best_pts.size()):
                length += best_pts[k].distance_to(best_pts[k - 1])
            if dir == 1:
                for k in range(1, best_pts.size()):
                    pts.append(best_pts[k])
            else:
                best_pts.reverse()
                var joined := PackedVector3Array()
                for k in range(best_pts.size() - 1):
                    joined.append(best_pts[k])
                joined.append_array(pts)
                pts = joined
    return pts


static func _track_pts(t: Dictionary) -> PackedVector3Array:
    var p: Array = t["p"]
    var out := PackedVector3Array()
    for i in range(0, p.size() - 2, 3):
        out.append(Vector3(p[i], p[i + 1], p[i + 2]))
    return out


## The running line beside a platform's track-facing edge: [path, s at the
## platform's middle, platform length]. Empty if there isn't one.
static func beside_platform(data: Dictionary, plat: Dictionary, edge := 0) -> Array:
    var edges: Array = plat["edges"]
    if edges.size() <= edge:
        return []
    var e: Array = edges[edge]
    var mid := Vector2(0, 0)
    var n := 0
    for i in range(0, e.size() - 1, 2):
        mid += Vector2(e[i], e[i + 1])
        n += 1
    mid /= maxf(n, 1)
    var best := -1
    var best_d := 4.5
    var tracks: Array = data["tracks"]
    for j in tracks.size():
        if tracks[j]["kind"] != "main":
            continue
        var q := _track_pts(tracks[j])
        for k in range(q.size() - 1):
            var c := Geometry2D.get_closest_point_to_segment(mid, Vector2(q[k].x, q[k].z), Vector2(q[k + 1].x, q[k + 1].z))
            var d := c.distance_to(mid)
            if d < best_d:
                best_d = d
                best = j
    if best < 0:
        return []
    var path := run_through(data, best)
    var cum := 0.0
    var s_mid := 0.0
    var dmin := INF
    for k in range(path.size() - 1):
        var a := Vector2(path[k].x, path[k].z)
        var b := Vector2(path[k + 1].x, path[k + 1].z)
        var c := Geometry2D.get_closest_point_to_segment(mid, a, b)
        if c.distance_to(mid) < dmin:
            dmin = c.distance_to(mid)
            s_mid = cum + a.distance_to(c)
        cum += a.distance_to(b)
    return [path, s_mid, float(plat["axis"][3])]


## Trains standing at platforms until the timetable runs them: a 444 at
## Harbour, a 450 at Portsmouth & Southsea high level, a 377 at Fratton.
static func park_static(parent: Node, data: Dictionary) -> Array:
    var out := []
    if not load_meta():
        return out
    var plan := [["harbour", "2;3", "444", 1, true], ["pns", "1;2", "450", 1, false], ["fratton", "2;3", "377", 1, true]]
    for p in plan:
        var plat: Dictionary = {}
        for q in data["platforms"]:
            if q["station"] == p[0] and q["ref"] == p[1]:
                plat = q
        if plat.is_empty():
            continue
        var b: Array = []
        for e in range(plat["edges"].size()):
            b = beside_platform(data, plat, e)
            if not b.is_empty():
                break
        if b.is_empty():
            continue
        var t := consist(p[2], p[3])
        if t == null:
            continue
        parent.add_child(t)
        _distance_fade(t, 800.0)
        var fwd: bool = p[4]
        var half := length_of(t) * 0.5
        # Centred on the platform, but never past the buffer stops at a terminus.
        var path: PackedVector3Array = b[0]
        var total := 0.0
        for k in range(1, path.size()):
            total += path[k].distance_to(path[k - 1])
        var mid := clampf(float(b[1]), half + 3.0, total - half - 3.0)
        lay_on_path(t, path, mid + (half if fwd else -half), fwd)
        lights(t, true)
        out.append(t)
    return out


## Small things drop out with distance: seats and the inside first, then
## bogies and the underframe. The shell stays.
const DETAIL_RANGE := {"Seats": 70.0, "Interior": 120.0, "Bogie0": 250.0, "Bogie1": 250.0,
        "Underframe": 250.0, "Roof_Details": 300.0, "FrontDetails": 300.0}


static func _detail_ranges(n: Node) -> void:
    for c in n.get_children():
        if c is GeometryInstance3D and DETAIL_RANGE.has(String(c.name)):
            (c as GeometryInstance3D).visibility_range_end = DETAIL_RANGE[String(c.name)]
        _detail_ranges(c)


static func _distance_fade(n: Node, far: float) -> void:
    for c in n.get_children():
        if c is GeometryInstance3D:
            var g := c as GeometryInstance3D
            if g.visibility_range_end == 0.0 or g.visibility_range_end > far:
                g.visibility_range_end = far
        _distance_fade(c, far)
