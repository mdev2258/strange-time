extends "res://scripts/missions/mission.gd"
## 13. Tail (Kane). Tully wants to know who's been asking about him. Follow a small
## blue car without being spotted. It parks outside Neil's old place on Walmer Road
## and a woman goes up to see Kev about the flood. Kane stops dead: "Lou?"

var blue = null
var lou = null
var _close := 0.0


func _init() -> void:
    title = "Tail"
    who = "kane"
    letter = "T"


func start_pos() -> Vector3:
    return locs["garages"]


func run() -> void:
    play_as(kane)
    var xf: Transform3D = locs["garages_xf"]
    var tully = spawn_tully(xf * Vector3(3.0, 0.3, 6.5))
    tully.face_towards(kane.global_position)
    await line("Tully: \"Someone's been asking round about me. Questions. I don't like questions.\"", 4.5)
    await line("Tully: \"Little blue car, Fratton Road. Follow it. Don't get seen.\"", 4.0)
    var ride = spawn_car("saloon", Color(0.12, 0.12, 0.14), locs["garages_parking"], locs["garages_rot"])
    var start := Places.v3(Places.on_road("Fratton Road", Vector2(300.0, -470.0)))
    var home: Vector3 = locs["home_parking"]
    var route := Places.Gps.route(Vector2(start.x, start.z), Vector2(home.x, home.z))
    var yaw := 0.0
    if route.size() > 1:
        var dir := route[1] - route[0]
        yaw = atan2(dir.x, dir.y)
    blue = spawn_car("supermini", Color(0.2, 0.38, 0.75), start, yaw, "LU12 NRS")
    blue.set_meta("locked", true)
    lou = spawn_lou(start)
    lou.enter_vehicle(blue, "driver")
    await until(func(): return _dist(kane, blue) < 70.0, "Find the little blue car on Fratton Road.", kane, blue,
            func():
                if kane.vehicle == null:
                    seat(kane, ride)
                park(kane.vehicle, blue.global_position - blue.global_transform.basis.z * 35.0, blue.rotation.y))
    say("There. Keep your distance.", 3.0)
    blue.drive_route(route, 11.0)
    _close = 0.0
    await until(func():
            var d := _dist(kane, blue)
            hud.set_status("Distance  %d m" % int(d))
            _close = _close + get_process_delta_time() if d < 14.0 else maxf(_close - get_process_delta_time(), 0.0)
            if _close > 3.0:
                fail("She spotted you.")
            elif d > 120.0:
                fail("You lost her.")
            return blue.autopilot_done,
        "Follow the blue car. Not too close.", kane, blue,
        func():
            park(blue, home, blue.rotation.y)
            blue.autopilot_done = true
            if kane.vehicle != null:
                park(kane.vehicle, home + Vector3(25, 0, 0), kane.vehicle.rotation.y))
    hud.set_status("")
    blue.stop_autopilot()
    lou.exit_vehicle()
    var walmer: Transform3D = locs["walmer_xf"]
    var kev = spawn_ped("Kev", walmer * Vector3(-4.0, 0.3, -1.0), false, Color(0.5, 0.45, 0.3))
    lou.walk_to(walmer * Vector3(-3.0, 0.3, -1.3))
    await until(func(): return _dist(kane, lou) < 30.0 and kane.vehicle == null, "Get out and get a look at her.", kane, lou,
            func(): kane.teleport(lou.global_position + Vector3(12, 0.3, 0)))
    await line("A woman. She goes up to Kev's door. Something about the flood.", 4.0)
    kev.face_towards(lou.global_position)
    await line("Kane stops dead.", 2.5)
    await line("Kane: \"...Lou?\"", 3.0)
    await line("He doesn't tell Tully.", 3.0)
