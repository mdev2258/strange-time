extends "res://scripts/missions/mission.gd"
## Odd job: seafront runs (Kane). Street race against the clock along Clarence
## Esplanade: the finale's road. Kane always brakes for one corner and doesn't know why.

var _t := 0.0
var _said := false


func _init() -> void:
    title = "Seafront run"
    who = "kane"
    is_job = true
    letter = "R"
    reward = 60


func start_pos() -> Vector3:
    return Places.esplanade_east()


func run() -> void:
    play_as(kane)
    var route := Places.seafront_route()
    var length := Places.route_length(route)
    var ride = kane.vehicle
    if ride == null:
        var start := Places.along(route, 4.0)
        var dir := Places.along(route, 12.0) - start
        ride = spawn_car("saloon", Color(0.55, 0.05, 0.05), start + Vector3(0, 0, 0), atan2(dir.x, dir.z))
        await get_in(kane, ride, "Get in.")
    var corner := Places.castle_corner()
    var gates := []
    var step := 90.0
    var d := step
    while d < length - 10.0:
        gates.append(Places.along(route, d))
        d += step
    gates.append(Places.along(route, length - 2.0))
    _t = 15.0 + length / 22.0
    await line("Three, two, one...", 2.0)
    for i in range(gates.size()):
        var g: Vector3 = gates[i]
        await until(func():
                _t -= get_process_delta_time()
                hud.set_status("Time  %.1f" % maxf(_t, 0.0))
                if _t <= 0.0:
                    fail("Too slow.")
                _corner(ride, corner)
                return kane.vehicle != null and _dist(kane, g) < 14.0,
            "Checkpoint %d / %d" % [i + 1, gates.size()], kane, g,
            func(): park(kane.vehicle if kane.vehicle != null else ride, g, ride.rotation.y))
    hud.set_status("")
    ride.speed_cap = INF
    await line("Made it with %.1f seconds spare." % _t, 3.0)


func _corner(ride, corner: Vector3) -> void:
    if kane.vehicle == null:
        return
    var v = kane.vehicle
    if _dist(v, corner) < 45.0:
        v.speed_cap = 8.0
        if not _said:
            _said = true
            say("Kane brakes for the corner by the Castle. Every time. He doesn't know why.", 5.0)
    else:
        v.speed_cap = INF
