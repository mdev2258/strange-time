extends Node3D
## The trains running: timetable, signalling, stops, and riding them.
##
## Routes come from data/routes.json (tools/rail/make_routes.py): real paths
## from the edge of the map to a terminus road at Portsmouth Harbour or
## Portsmouth & Southsea low level, or back out again, on the left-hand line.
## A train appears at the edge on its pattern's headway (real seconds: the clock
## runs at 60x, the trains at real speed), runs in calling at its stations,
## turns round at the terminus and goes back out the way its pattern goes, then
## vanishes into the fog at the edge. Nothing runs from 00:30 till 05:00.
##
## Signalling is a look-ahead: each train checks the line in front of it out to
## its braking distance against where every other train is, and where it's
## about to be, and pulls up 30 m short. Speed limits and stops are met with a
## braking curve, so trains slow properly rather than stopping dead.
##
## Riding: press E by an open door and you sit down (characters keep the seat in
## ride_body/ride_seat). E at a stop gets you off onto the platform. Hold Space
## to skip to the next stop. V swaps the camera between orbiting the train and
## the view out of the window (camera_rig.gd). Being on the line when a train
## comes through knocks you out.

const Trains := preload("res://scripts/trains.gd")
const Stations := preload("res://scripts/stations.gd")
const Audio := preload("res://scripts/audio.gd")
const ROUTES := "res://data/routes.json"

static var me = null

const ACC := 0.75             # m/s/s
const DEC := 0.8              # service braking
const SLOW := 12.0            # Portsea: the viaduct, the curves, Fratton
const FAST := 28.0            # north of Fratton, about 60 mph
const SLOW_EAST_OF := 620.0   # x: the slow stretch ends just east of Fratton
const DWELL := 30.0
const TURNAROUND := 150.0
const DOORS_AFTER := 2.0      # stopped this long before the doors open
const DOORS_WARN := 4.0       # beeps and closing this long before leaving
const MARGIN := 30.0          # how far short of another train to stop
const STEP := 3.0             # spacing of the points the signalling checks
const CLEAR := 2.2            # closer than this to another train's path: same line
const SHOW_WITHIN := 1600.0   # trains further than this aren't laid out or drawn
const NO_SERVICE := [30.0, 300.0]   # minutes of the day with no trains (00:30-05:00)
const PREWARM := 700.0        # seconds of service to run at startup
const CLAIM_AT := 900.0       # metres short of the terminus: take a platform road

## Who runs what. calls: stations stopped at; to: the edge they head for after
## turning round; term: the terminus. every/offset in real seconds.
const PATTERNS := [
    {"cls": "444", "units": 1, "to": "east", "term": "harbour", "calls": ["harbour", "pns", "fratton"],
     "out": "London Waterloo", "every": 360.0, "offset": 20.0},
    {"cls": "450", "units": 1, "to": "east", "term": "harbour", "calls": ["harbour", "pns", "fratton", "hilsea"],
     "out": "London Waterloo", "every": 360.0, "offset": 140.0},
    {"cls": "377", "units": 1, "to": "east", "term": "harbour", "calls": ["harbour", "pns", "fratton", "hilsea"],
     "out": "Brighton", "every": 360.0, "offset": 260.0},
    {"cls": "450", "units": 1, "to": "west", "term": "harbour", "calls": ["harbour", "pns", "fratton", "hilsea", "cosham"],
     "out": "Southampton Central", "every": 720.0, "offset": 80.0},
    {"cls": "450", "units": 1, "to": "east", "term": "pns_low", "calls": ["pns", "fratton", "hilsea"],
     "out": "Havant", "every": 720.0, "offset": 440.0},
]
const ROADS := {"harbour": ["harbour_a", "harbour_b", "harbour_c", "harbour_d"], "pns_low": ["pns_low_a", "pns_low_b"]}
const IN_DEST := {"harbour": "Portsmouth Harbour", "pns_low": "Portsmouth & Southsea"}
const SHORT := {"London Waterloo": "London Waterloo", "Brighton": "Brighton", "Southampton Central": "Southampton C",
    "Havant": "Havant", "Portsmouth Harbour": "Portsmouth Hbr", "Portsmouth & Southsea": "Portsmouth & S"}


class Run:
    var id := 0
    var node: Node3D
    var cls := ""
    var pat: Dictionary
    var route: Dictionary
    var calls: Array = []        # [{station, name, platform, s, side}]
    var next := 0                # index of the next call
    var s := 0.0                 # front of the train along the route
    var v := 0.0
    var dwelling := false
    var t := 0.0                 # dwell time left
    var stopped_for := 0.0
    var doors := false
    var side := 0                # which side the doors are open on (+1 left of travel)
    var length := 0.0
    var inbound := true
    var road := ""
    var block := INF             # signalling: don't go past this
    var rids: Array[RID] = []
    var dest := ""
    var shown := true
    var beeped := false
    var riders: Array = []

    func pos() -> Vector3:
        return Trains._at(route["pts"], route["cum"], s)

    func at_call() -> Dictionary:
        return calls[next - 1] if dwelling and next > 0 else {}


var main = null
var routes: Dictionary = {}
var runs: Array = []
var _timers: Array = []
var _next_id := 1
var spawn_fails := 0
var fail_why := {}
var _signal_t := 0.0
var _board_t := 0.0
var _seats := {}             # body instance id -> {seat index: character}
var _skip_hold := 0.0
var _skipping := false
var _riding_ui := false
var _door_mat: StandardMaterial3D
var _rng := RandomNumberGenerator.new()


func _enter_tree() -> void:
    me = self


func _exit_tree() -> void:
    if me == self:
        me = null


func setup(the_main) -> void:
    main = the_main
    _rng.seed = 450444377
    _door_mat = StandardMaterial3D.new()
    _door_mat.albedo_color = Color(0.03, 0.03, 0.035)
    _door_mat.emission_enabled = true
    _door_mat.emission = Color(0.35, 0.34, 0.3)
    _door_mat.emission_energy_multiplier = 0.4
    if not _load_routes() or not Trains.load_meta():
        push_warning("No trains: data/routes.json or the models are missing")
        return
    for p in PATTERNS:
        _timers.append(float(p["offset"]))
    # Start with the line already busy.
    var t := 0.0
    while t < PREWARM:
        _tick(1.0, false)
        t += 1.0
    for r: Run in runs:
        _place(r)


func _load_routes() -> bool:
    var f := FileAccess.open(ROUTES, FileAccess.READ)
    if f == null:
        return false
    var d = JSON.parse_string(f.get_as_text())
    if d == null:
        return false
    for name in d["routes"]:
        var r: Dictionary = d["routes"][name]
        var pts := PackedVector3Array()
        var flat: Array = r["p"]
        for i in range(0, flat.size(), 3):
            pts.append(Vector3(flat[i], flat[i + 1], flat[i + 2]))
        var cum := Trains.cumulative(pts)
        # Highest speed at each point that can still slow for what's ahead.
        var cap := PackedFloat32Array()
        cap.resize(pts.size())
        for i in range(pts.size() - 1, -1, -1):
            var lim := SLOW if pts[i].x < SLOW_EAST_OF else FAST
            if i < pts.size() - 1:
                lim = minf(lim, sqrt(cap[i + 1] * cap[i + 1] + 2.0 * DEC * 0.8 * (cum[i + 1] - cum[i])))
            cap[i] = lim
        routes[name] = {"name": name, "pts": pts, "cum": cum, "cap": cap, "length": cum[cum.size() - 1],
            "stops": r["stops"], "from": r["from"], "to": r["to"]}
    return not routes.is_empty()


# ================================================================ running

func _physics_process(delta: float) -> void:
    if routes.is_empty() or _skipping:
        return
    _tick(delta, true)
    _strikes()


func _process(delta: float) -> void:
    if routes.is_empty():
        return
    _board_t -= delta
    if _board_t <= 0.0:
        _board_t = 1.0
        _update_boards()
    _sync_followers()
    _riding(delta)


func _tick(dt: float, place: bool) -> void:
    _signal_t -= dt
    if _signal_t <= 0.0:
        _signal_t = 0.3
        _signal()
    for i in PATTERNS.size():
        _timers[i] -= dt
        if _timers[i] <= 0.0:
            var ok := _spawn(PATTERNS[i])
            _timers[i] = PATTERNS[i]["every"] if ok or not _in_service() else 5.0
            spawn_fails += 0 if ok else 1
    var cam := _listener()
    for r: Run in runs.duplicate():
        _advance(r, dt)
        if r.node == null:
            continue
        if place:
            var near := r.pos().distance_to(cam) < SHOW_WITHIN or not r.riders.is_empty()
            if near != r.shown:
                r.shown = near
                r.node.visible = near
            if near:
                _place(r)


func _in_service() -> bool:
    var m := fmod(_clock(), 1440.0)
    return not (m >= NO_SERVICE[0] and m < NO_SERVICE[1])


func _clock() -> float:
    if main != null and main.hud != null:
        return main.hud.clock_minutes
    return 12.0 * 60.0


func _listener() -> Vector3:
    var cam := get_viewport().get_camera_3d() if is_inside_tree() else null
    return cam.global_position if cam != null else Vector3.ZERO


## A new train in from the edge, if the line's clear and there's a road for it.
func _spawn(p: Dictionary) -> bool:
    if not _in_service():
        return false
    # Which platform road it gets is decided on the approach (_claim_road).
    var key := "%s>%s" % [p["to"], ROADS[p["term"]][0]]
    if not routes.has(key):
        return false
    var route: Dictionary = routes[key]
    var train := Trains.consist(p["cls"], p["units"])
    if train == null:
        return false
    var L := Trains.length_of(train)
    # The line in from the edge must be clear.
    for r: Run in runs:
        if _blocks(r, route, 0.0, L + 400.0):
            fail_why["line"] = fail_why.get("line", 0) + 1
            train.free()
            return false
    var r := Run.new()
    r.id = _next_id
    _next_id += 1
    r.node = train
    r.cls = p["cls"]
    r.pat = p
    r.length = L
    r.road = ""
    r.dest = IN_DEST[p["term"]]
    add_child(train)
    _dress(r)
    _set_route(r, route, L + 2.0, true)
    r.v = minf(route["cap"][0], FAST * 0.8)
    runs.append(r)
    return true


## Collision boxes and door panels for each car.
func _dress(r: Run) -> void:
    for car: Node3D in r.node.get_children():
        var L: float = car.get_meta("length")
        var b := AnimatableBody3D.new()
        b.collision_layer = 1
        b.collision_mask = 0
        var cs := CollisionShape3D.new()
        var box := BoxShape3D.new()
        box.size = Vector3(2.8, 2.85, L)
        cs.shape = box
        cs.position = Vector3(0, 2.4, 0)
        b.add_child(cs)
        car.add_child(b)
        r.rids.append(b.get_rid())
        var body: Node3D = car.get_child(0)
        var panels := []
        for d in car.get_meta("doors"):
            for sx: float in [-1.0, 1.0]:
                var mi := MeshInstance3D.new()
                var bm := BoxMesh.new()
                bm.size = Vector3(0.03, 1.86, float(d[1]) - 0.06)
                mi.mesh = bm
                mi.material_override = _door_mat
                mi.position = Vector3(sx * 1.405, 2.06, float(d[0]))
                mi.visible = false
                mi.set_meta("side", sx)
                body.add_child(mi)
                panels.append(mi)
        car.set_meta("panels", panels)


func _set_route(r: Run, route: Dictionary, s: float, inbound: bool) -> void:
    r.route = route
    r.s = s
    r.inbound = inbound
    r.calls.clear()
    r.next = 0
    var L: float = route["length"]
    for st in route["stops"]:
        if not (st["station"] in r.pat["calls"]):
            continue
        var stop_s: float = minf(float(st["s1"]) - 6.0, L - 5.0)
        stop_s = maxf(stop_s, minf(float(st["s0"]) + r.length, L - 5.0))
        if stop_s < s + 15.0 or (not inbound and st["station"] == _term_station(r.pat)):
            continue          # the platform we're starting from
        r.calls.append({"station": st["station"], "name": st["name"], "platform": st["platform"],
            "s": stop_s, "side": int(st["side"])})
    if inbound:
        var term_station := _term_station(r.pat)
        if r.calls.is_empty() or r.calls[-1]["station"] != term_station:
            r.calls.append({"station": term_station, "name": "", "platform": "", "s": L - 5.0, "side": 1})
        else:
            r.calls[-1]["s"] = L - 5.0
        if r.calls[-1]["name"] == "":
            r.calls[-1]["name"] = IN_DEST[r.pat["term"]]


func _term_station(p: Dictionary) -> String:
    return "pns" if p["term"] == "pns_low" else String(p["term"])


func _advance(r: Run, dt: float) -> void:
    var L: float = r.route["length"]
    if r.dwelling:
        r.stopped_for += dt
        r.t -= dt
        if not r.doors and r.stopped_for >= DOORS_AFTER and r.t > DOORS_WARN:
            _open_doors(r, true)
        if r.doors and r.t <= DOORS_WARN:
            _open_doors(r, false)
            _last_stop_check(r)
        if r.t <= 0.0:
            _depart(r)
        return
    # Clear of the terminus road: someone else can have it.
    if not r.inbound and r.road != "" and r.s > r.length + 150.0:
        r.road = ""
    var stop_s := L + 1000.0
    if r.next < r.calls.size():
        stop_s = r.calls[r.next]["s"]
    var hold := INF
    if r.inbound and r.road == "" and r.s > L - CLAIM_AT:
        if not _claim_road(r):
            hold = L - CLAIM_AT           # signal at danger outside the station
        L = r.route["length"]
        if r.next < r.calls.size():
            stop_s = r.calls[r.next]["s"]
    var lim := minf(minf(stop_s, r.block), hold)
    var cap := _interp(r.route["cap"], r.route["cum"], r.s)
    var want := minf(cap, sqrt(maxf(0.0, 2.0 * DEC * (lim - r.s))))
    if want > r.v:
        r.v = minf(want, r.v + ACC * dt)
    else:
        r.v = maxf(want, r.v - DEC * 1.6 * dt)
    r.s = minf(r.s + r.v * dt, lim)
    if r.next < r.calls.size() and stop_s - r.s < 0.6 and r.v < 0.3:
        _arrive(r)
    elif r.next >= r.calls.size() and r.s >= L - 1.0:
        _finish(r)


## A free platform road at the terminus: switch to the route into it (the same
## line up to the points, so we stay where we are).
func _claim_road(r: Run) -> bool:
    var mine := String(r.route["name"]).split(">")
    var choice := []
    for road in ROADS[r.pat["term"]]:
        var taken := false
        for o: Run in runs:
            if o != r and o.road == road:
                taken = true
        if not taken and routes.has("%s>%s" % [mine[0], road]):
            choice.append(road)
    if choice.is_empty():
        return false
    var road: String = choice[_rng.randi() % choice.size()]
    r.road = road
    var key := "%s>%s" % [mine[0], road]
    if key != r.route["name"]:
        # Only calls still ahead are kept, so the terminus is next.
        _set_route(r, routes[key], r.s, true)
    return true


func _arrive(r: Run) -> void:
    var c: Dictionary = r.calls[r.next]
    r.next += 1
    r.v = 0.0
    r.s = c["s"]
    r.dwelling = true
    r.stopped_for = 0.0
    r.beeped = false
    r.side = c["side"]
    if r.shown:
        r.side = _platform_side(r)
    var terminus: bool = r.inbound and r.next >= r.calls.size()
    r.t = TURNAROUND if terminus else DWELL
    if not r.riders.is_empty() and r.riders.has(_active()):
        Audio.play("train_chime", null, -6.0)
        if terminus:
            _say("%s. This train terminates here." % c["name"])
        else:
            _say("This is %s." % c["name"])


func _depart(r: Run) -> void:
    r.dwelling = false
    r.t = 0.0
    if r.inbound and r.next >= r.calls.size():
        _turn_round(r)
        return
    if r.riders.has(_active()) and r.next < r.calls.size():
        _say("Next: %s." % r.calls[r.next]["name"], 3.0)


## Back out the way we came: the cars stay put, the train swaps ends.
func _turn_round(r: Run) -> void:
    var key := "%s>%s" % [r.road, r.pat["to"]]
    if not routes.has(key):
        _finish(r)
        return
    var old_len: float = r.route["length"]
    var cars := r.node.get_children()
    cars.reverse()
    for i in cars.size():
        var car: Node3D = cars[i]
        r.node.move_child(car, i)
        car.get_child(0).rotation.y += PI
        car.set_meta("reversed", not car.get_meta("reversed", false))
    r.dest = r.pat["out"]
    _set_route(r, routes[key], (old_len - r.s) + r.length, false)
    Trains.lights(r.node, true)
    r.v = 0.0
    if r.riders.has(_active()) and not r.calls.is_empty():
        _say("This is the train to %s." % r.dest, 3.0)


func _finish(r: Run) -> void:
    for c in r.riders.duplicate():
        _drop_off(c, r, true)
    runs.erase(r)
    if r.node != null:
        r.node.queue_free()
        r.node = null


func _place(r: Run) -> void:
    Trains.lay_cum(r.node, r.route["pts"], r.route["cum"], r.s)


func _interp(arr: PackedFloat32Array, cum: PackedFloat32Array, s: float) -> float:
    var n := cum.size()
    if s <= 0.0:
        return arr[0]
    if s >= cum[n - 1]:
        return arr[n - 1]
    var lo := 0
    var hi := n - 1
    while hi - lo > 1:
        var m := (lo + hi) >> 1
        if cum[m] <= s:
            lo = m
        else:
            hi = m
    return lerpf(arr[lo], arr[hi], (s - cum[lo]) / maxf(cum[hi] - cum[lo], 1e-6))


# ================================================================ signalling

## Each train's body and, if it's moving, the line it needs to stop in, as
## points in a hash. Then every train looks along its own path for them.
func _signal() -> void:
    var grid := {}
    for r: Run in runs:
        var claim := 0.0
        if not r.dwelling and r.v > 0.2:
            claim = r.v * r.v / (2.0 * DEC) + 10.0
        var s := r.s - r.length
        var stop_at := r.s + claim
        while s <= stop_at:
            var p: Vector3 = Trains._at(r.route["pts"], r.route["cum"], s)
            var key := Vector2i(floori(p.x / 8.0), floori(p.z / 8.0))
            if not grid.has(key):
                grid[key] = []
            grid[key].append([r, p, s > r.s])
            s += STEP
    for r: Run in runs:
        r.block = INF
        var reach := r.v * r.v / (2.0 * DEC) + 120.0
        var own_stop := r.v * r.v / (2.0 * DEC)
        var s := r.s + 2.0
        var L: float = r.route["length"]
        while s < minf(r.s + reach, L):
            var p: Vector3 = Trains._at(r.route["pts"], r.route["cum"], s)
            var kx := floori(p.x / 8.0)
            var kz := floori(p.z / 8.0)
            var hit := false
            for dx in [-1, 0, 1]:
                for dz in [-1, 0, 1]:
                    var cell = grid.get(Vector2i(kx + dx, kz + dz))
                    if cell == null:
                        continue
                    for e in cell:
                        var o: Run = e[0]
                        if o == r or absf(e[1].y - p.y) > 3.0 or (e[1] as Vector3).distance_to(p) > CLEAR:
                            continue
                        if e[2]:
                            # Only where they're about to be: whoever's got the
                            # right of way goes, unless we can't stop anyway.
                            if s - r.s < own_stop or o.v + 0.5 < r.v or (absf(o.v - r.v) <= 0.5 and o.id > r.id):
                                continue
                        hit = true
                        break
                    if hit:
                        break
                if hit:
                    break
            if hit:
                r.block = s - MARGIN
                break
            s += STEP


## Would run r's body or path sit on route's first `span` metres from `from`?
func _blocks(r: Run, route: Dictionary, from: float, span: float) -> bool:
    var s := r.s - r.length
    while s <= r.s:
        var p: Vector3 = Trains._at(r.route["pts"], r.route["cum"], s)
        var q := from
        while q < from + span:
            if Trains._at(route["pts"], route["cum"], q).distance_to(p) < CLEAR:
                return true
            q += 6.0
        s += 6.0
    return false


# ================================================================ doors and boarding

func _open_doors(r: Run, open: bool) -> void:
    r.doors = open
    var pos := r.pos()
    if open:
        Audio.play("train_doors_open", pos + Vector3.UP * 2.0, -2.0)
    else:
        Audio.play("train_doors_beep", pos + Vector3.UP * 2.0, 0.0)
    for car: Node3D in r.node.get_children():
        var flip := -1.0 if car.get_meta("reversed", false) else 1.0
        for mi: MeshInstance3D in car.get_meta("panels", []):
            mi.visible = open and int(signf(float(mi.get_meta("side")) * flip)) == r.side


## Which side the platform's on, by feeling for it beside a few cars (the
## route's guess stands if it can't tell).
func _platform_side(r: Run) -> int:
    if r.node == null or not is_inside_tree():
        return r.side
    var space := get_world_3d().direct_space_state
    var score := {1: 0, -1: 0}
    var cars := r.node.get_children()
    for car: Node3D in [cars[0], cars[cars.size() / 2], cars[cars.size() - 1]]:
        var fl: float = car.get_meta("floor")
        for sd: int in [1, -1]:
            for z: float in [-6.0, 0.0, 6.0]:
                var q := PhysicsRayQueryParameters3D.create(car.global_transform * Vector3(sd * 2.3, fl + 1.2, z),
                    car.global_transform * Vector3(sd * 2.3, fl - 0.6, z), 1)
                q.exclude = r.rids
                if not space.intersect_ray(q).is_empty():
                    score[sd] += 1
    if score[1] == score[-1]:
        return r.side
    return 1 if score[1] > score[-1] else -1


## The doors nearest point p in train r: [car, body-space door z, world point on the platform side].
func _door_near(r: Run, p: Vector3, reach: float) -> Array:
    var best := []
    var best_d := reach
    for car: Node3D in r.node.get_children():
        var flip := -1.0 if car.get_meta("reversed", false) else 1.0
        for d in car.get_meta("doors"):
            var zc := float(d[0]) * flip                    # car space (+Z = direction of travel)
            var outside: Vector3 = car.global_transform * Vector3(r.side * 2.1, 0.0, zc)
            var dd := Vector2(outside.x - p.x, outside.z - p.z).length()
            if dd < best_d and absf(p.y - (outside.y + float(car.get_meta("floor")))) < 2.2:
                best_d = dd
                best = [car, float(d[0]), outside]
    return best


func try_board(c) -> bool:
    for r: Run in runs:
        if not r.dwelling or not r.doors or r.node == null:
            continue
        if r.pos().distance_to(c.global_position) > r.length + 30.0:
            continue
        var d := _door_near(r, c.global_position, 2.6)
        if d.is_empty():
            continue
        if not r.inbound and r.next >= r.calls.size():
            if c == _active():
                _say("This one doesn't stop again on the island.", 2.0)
            return true
        return _seat(c, r, d[0], float(d[1]))
    return false


## Sit c down in car, in the free seat nearest body-space z.
func _seat(c, r: Run, car: Node3D, near_z: float) -> bool:
    var body: Node3D = car.get_child(0)
    var seats: Array = car.get_meta("seats", [])
    if seats.is_empty():
        return false
    var taken: Dictionary = _seats.get(body.get_instance_id(), {})
    var best := -1
    var best_d := INF
    for i in seats.size():
        if taken.has(i):
            continue
        var d := absf(float(seats[i][2]) - near_z) + absf(float(seats[i][0])) * 0.3
        if d < best_d:
            best_d = d
            best = i
    if best < 0:
        return false
    taken[best] = c
    _seats[body.get_instance_id()] = taken
    var st: Array = seats[best]
    var face := float(st[3])
    var xf := Transform3D(Basis(Vector3.UP, 0.0 if face > 0.0 else PI), Vector3(st[0], float(st[1]) - 0.5, float(st[2]) - face * 0.12))
    c.sit_on_train(r, body, xf)
    c.set_meta("train_seat", [body.get_instance_id(), best])
    r.riders.append(c)
    Audio.play("train_doors_open", c.global_position, -10.0, 1.3)
    if c == _active():
        var where: String = r.calls[r.next]["name"] if r.next < r.calls.size() else ""
        if r.inbound and r.next >= r.calls.size():
            where = ""
        _say("This is the train to %s." % r.dest, 3.0)
    return true


func _free_seat(c) -> void:
    var s = c.get_meta("train_seat", null)
    if s == null:
        return
    var taken: Dictionary = _seats.get(s[0], {})
    taken.erase(s[1])
    c.remove_meta("train_seat")


func try_alight(c) -> bool:
    var r: Run = c.riding
    if r == null:
        return false
    if not r.dwelling or not r.doors:
        if c == _active():
            _say("Wait for the doors.", 1.5)
        return true
    _drop_off(c, r, false)
    return true


## Off the train onto the platform, by the nearest door on the open side.
func _drop_off(c, r: Run, quiet: bool) -> void:
    _free_seat(c)
    r.riders.erase(c)
    var at: Vector3 = c.global_position
    var yaw := 0.0
    if r.node != null and is_instance_valid(c.ride_body):
        r.side = _platform_side(r)
        var d := _door_near(r, c.global_position, 400.0)
        if not d.is_empty():
            var car: Node3D = d[0]
            var flip := -1.0 if car.get_meta("reversed", false) else 1.0
            var out: Vector3 = car.global_transform * Vector3(r.side * 2.3, 0.0, float(d[1]) * flip)
            at = _ground(out, float(car.get_meta("floor")) + out.y)
            var away: Vector3 = car.global_transform.basis.x * float(r.side)
            yaw = atan2(-away.x, -away.z)
    c.off_train(at, yaw)
    if not quiet:
        Audio.play("train_doors_open", at + Vector3.UP, -8.0, 1.2)


## The platform under p (it's about level with the car floor).
func _ground(p: Vector3, floor_y: float) -> Vector3:
    var space := get_world_3d().direct_space_state
    var q := PhysicsRayQueryParameters3D.create(Vector3(p.x, floor_y + 1.5, p.z), Vector3(p.x, floor_y - 3.0, p.z), 1)
    var hit := space.intersect_ray(q)
    if not hit.is_empty():
        return hit["position"] + Vector3.UP * 0.05
    return Vector3(p.x, floor_y, p.z)


## Through trains leave the island after their last call: everyone off.
func _last_stop_check(r: Run) -> void:
    if r.inbound or r.next < r.calls.size():
        return
    for c in r.riders.duplicate():
        if c == _active():
            _say("This is as far as the island goes. You get off.", 3.0)
        _drop_off(c, r, true)


## Followers sit down with whoever they're following, and get off with them.
func _sync_followers() -> void:
    if main == null or main.switcher == null:
        return
    for c in main.switcher.characters:
        if c.is_active or not c.present or c.leader == null:
            continue
        var lead = c.leader
        if lead.riding != null and c.riding == null and c.vehicle == null:
            if c.global_position.distance_to(lead.global_position) < 60.0:
                var r: Run = lead.riding
                var car: Node3D = lead.ride_body.get_parent()
                _seat(c, r, car, lead.ride_seat.origin.z)
        elif c.riding != null and lead.riding != c.riding:
            var r2: Run = c.riding
            _free_seat(c)
            r2.riders.erase(c)
            c.off_train(lead.global_position + lead.global_transform.basis.x * 1.2, 0.0)


func leave_quietly(c) -> void:
    var r: Run = c.riding
    if r == null:
        return
    _free_seat(c)
    r.riders.erase(c)


## Take over someone's seat (one body, switching who's in it).
func hand_seat(from_c, to_c) -> void:
    var r: Run = from_c.riding
    if r == null:
        return
    var body: Node3D = from_c.ride_body
    var xf: Transform3D = from_c.ride_seat
    var s = from_c.get_meta("train_seat", null)
    leave_quietly(from_c)
    from_c.off_train(from_c.global_position, 0.0)
    to_c.sit_on_train(r, body, xf)
    if s != null:
        _seats.get(s[0], {})[s[1]] = to_c
        to_c.set_meta("train_seat", s)
    r.riders.append(to_c)


# ================================================================ on board

func _active():
    if main == null or main.switcher == null:
        return null
    return main.switcher.get_active()


func _say(text: String, dur := 4.0) -> void:
    if main != null and main.hud != null:
        main.hud.show_message(text, dur)


func _riding(delta: float) -> void:
    var c = _active()
    var r: Run = c.riding if c != null else null
    if r == null:
        if _riding_ui:
            _riding_ui = false
            main.hud.set_status("")
        _skip_hold = 0.0
        return
    _riding_ui = true
    var next_name := ""
    if r.dwelling and r.t > DOORS_WARN:
        next_name = ""
    if r.next < r.calls.size():
        next_name = r.calls[r.next]["name"]
    var lines := ["To %s" % SHORT.get(r.dest, r.dest)]
    if next_name != "":
        lines.append("Next: %s" % next_name)
        lines.append("Hold Space: skip")
    if r.dwelling and r.doors:
        lines.append("E: get off")
    lines.append("V: window")
    main.hud.set_status("\n".join(lines))
    if _skipping or next_name == "" or not c.controls_enabled:
        _skip_hold = 0.0
        return
    if Input.is_action_pressed("jump"):
        _skip_hold += delta
        if _skip_hold > 0.8:
            _skip_hold = 0.0
            skip(r)
    else:
        _skip_hold = 0.0


## Fade out, run the railway on until this train's at its next stop, fade in.
func skip(r: Run) -> void:
    if _skipping or r.next >= r.calls.size():
        return
    _skipping = true
    var target := r.next
    for ch in main.switcher.characters:
        ch.controls_enabled = false
    await main.hud.fade_to_black(0.5)
    var waited := 0.0
    while waited < 900.0 and runs.has(r) and not (r.dwelling and r.next > target):
        _tick(1.0, false)
        waited += 1.0
    if runs.has(r) and r.dwelling:
        r.t = minf(r.t, DWELL) if r.next < r.calls.size() else r.t
        r.stopped_for = DOORS_AFTER
        if not r.doors:
            _open_doors(r, true)
    for x: Run in runs:
        _place(x)
    if runs.has(r) and r.dwelling:
        await get_tree().physics_frame
        r.side = _platform_side(r)
        _open_doors(r, true)
    main.hud.advance_clock(waited)       # a real second is a game minute
    await get_tree().process_frame
    await get_tree().process_frame
    if main.rig != null:
        main.rig.snap()
    _skipping = false
    for ch in main.switcher.characters:
        ch.controls_enabled = true
    await main.hud.fade_from_black(0.6)


# ================================================================ under a train

func _strikes() -> void:
    if main == null or main.switcher == null:
        return
    for c in main.switcher.characters:
        if not c.present or c.riding != null or c.vehicle != null:
            continue
        var p: Vector3 = c.global_position
        for r: Run in runs:
            if r.v < 0.5 or r.node == null:
                continue
            if r.pos().distance_to(p) > r.length + 20.0:
                continue
            for car: Node3D in r.node.get_children():
                var l: Vector3 = car.global_transform.affine_inverse() * p
                var half: float = float(car.get_meta("length")) * 0.5 + 0.5
                if absf(l.x) < 1.75 and absf(l.z) < half and l.y > -0.6 and l.y < 4.0:
                    _hit(c, r, car)
                    return


func _hit(c, r: Run, car: Node3D) -> void:
    Audio.play("hit", c.global_position + Vector3.UP, 6.0, 0.7)
    Audio.play("train_horn", r.pos() + Vector3.UP * 3.0, 4.0)
    var side: Vector3 = car.global_transform.basis.x
    var l: Vector3 = car.global_transform.affine_inverse() * c.global_position
    var away := side * (1.0 if l.x >= 0.0 else -1.0)
    c.teleport(car.global_position + away * 4.5 + Vector3.UP * 0.3)
    if c.is_active and main.hud != null:
        main.hud.damage_flash()
    c.take_hit(c.max_health * 3.0, away)


# ================================================================ boards

## [seconds until run r leaves station st, platform, destination], or [-1].
func _eta(r: Run, st: String) -> Array:
    var at_end: bool = r.inbound and r.next >= r.calls.size()
    if r.dwelling:
        var here: Dictionary = r.at_call()
        if not here.is_empty() and here["station"] == st:
            return [maxf(r.t - DOORS_WARN, 0.0), here["platform"], r.pat["out"] if at_end else r.dest]
    var t := r.t if r.dwelling else 0.0
    var s := r.s
    for k in range(r.next, r.calls.size()):
        var c: Dictionary = r.calls[k]
        t += (float(c["s"]) - s) / 13.0
        s = float(c["s"])
        var last: bool = r.inbound and k == r.calls.size() - 1
        if c["station"] == st:
            return [t + (TURNAROUND - DOORS_WARN if last else 0.0), c["platform"], r.pat["out"] if last else r.dest]
        t += DWELL + 10.0
    if not r.inbound:
        return [-1.0]
    # Then back out again after turning round.
    if not (at_end and r.dwelling):
        t += TURNAROUND - DWELL - 10.0
    var key := "%s>%s" % [r.road, r.pat["to"]]
    if not routes.has(key):
        return [-1.0]
    s = r.length
    for c in routes[key]["stops"]:
        if not (c["station"] in r.pat["calls"]) or float(c["s1"]) < r.length + 15.0:
            continue
        t += (float(c["s1"]) - s) / 13.0
        s = float(c["s1"])
        if c["station"] == st:
            return [t, c["platform"], r.pat["out"]]
        t += DWELL + 10.0
    return [-1.0]


func departures(st: String) -> Array:
    var out := []
    for r: Run in runs:
        var e := _eta(r, st)
        if e[0] >= 0.0:
            out.append(e)
    out.sort_custom(func(a, b): return a[0] < b[0])
    return out


func _update_boards() -> void:
    var cam := _listener()
    var cache := {}
    var night := not _in_service()
    for b in Stations.boards:
        var l: Label3D = b["label"]
        if not is_instance_valid(l) or l.global_position.distance_to(cam) > 160.0:
            continue
        var st: String = b["station"]
        if not cache.has(st):
            cache[st] = departures(st)
        var plat: String = b["platform"]
        var lines := []
        for e in cache[st]:
            if plat != "" and String(e[1]).split(";")[0] != plat and not (plat in String(e[1]).split(";")):
                continue
            var when := "Due" if e[0] < 50.0 else "%d min" % ceili(e[0] / 60.0)
            var dest: String = SHORT.get(e[2], e[2])
            if plat == "":
                lines.append("%-14s P%-2s %s" % [dest, String(e[1]).split(";")[0], when])
            else:
                lines.append("%-15s %s" % [dest, when])
            if lines.size() >= (3 if plat == "" else 2):
                break
        var head := ("Platform %s" % plat) if plat != "" else "Departures"
        if lines.is_empty():
            lines.append("No trains" if not night else "No service")
        l.text = head + "\n" + "\n".join(lines)
