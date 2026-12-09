extends SceneTree
## Headless test for the flyovers (decks.tile, tools/pompey/heights.py).
##
##   godot --headless --path . --script res://tools/test/decks.gd
##
## Stands Neil on the Rudmore Flyover and under it, asks PompeyMap for heights up
## there, then drives the car down the M275 southbound over the flyover on
## autopilot and checks it went up and over rather than through. Then the streets'
## and the water's bridges: over Copnor Bridge (humped over the railway), Fratton
## Bridge (low: the line's in a cutting there), and the Eastern Road across the
## mouth of Langstone Harbour, which used to be a gap in the road.

const PompeyMap := preload("res://scripts/pompey_map.gd")
const Gps := preload("res://scripts/gps.gd")

const FLYOVER := Vector2(-158.0, -2505.0)        # the middle of the Rudmore Flyover
const ROUNDABOUT := Vector2(-110.0, -2500.0)     # Rudmore roundabout's ring, beside it
const COPNOR_BRIDGE := Vector2(1443.3, -1919.6)
const FRATTON_BRIDGE := Vector2(497.5, -584.9)
const EASTERN_BRIDGE := Vector2(2797.2, -4539.1)  # the Eastern Road over the harbour mouth

var main: Node
var fails := 0


func _initialize() -> void:
    main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
    root.add_child(main)
    _run.call_deferred()


func _check(ok: bool, what: String) -> void:
    print(("PASS  " if ok else "FAIL  ") + what)
    if not ok:
        fails += 1


func _frames(n: int) -> void:
    for i in range(n):
        await physics_frame


func _run() -> void:
    await _frames(10)
    PompeyMap.load_data()
    _check(PompeyMap.decks.size() > 20, "decks loaded from pompey.json (%d)" % PompeyMap.decks.size())
    _check(main.get_node_or_null("World/Pompey/Decks") != null or _find("Decks") != null, "decks.tile is in the scene")

    var top := PompeyMap.ground_y(FLYOVER, 10.0)
    _check(top > 6.0, "flyover deck height from PompeyMap: %.2f" % top)
    _check(PompeyMap.ground_y(FLYOVER, 0.0) == 0.0, "under the flyover, nearest the ground: the ground")
    _check(PompeyMap.ground_y(Vector2(965.0, -836.0)) == 0.0, "Walmer Road is on the ground")

    # Stand on it, and under it.
    var neil = main.neil
    main.locs["streamer"].load_around(Vector3(FLYOVER.x, 0.0, FLYOVER.y))
    neil.teleport(Vector3(FLYOVER.x, top + 1.0, FLYOVER.y))
    await _frames(120)
    _check(absf(neil.global_position.y - top) < 0.6, "Neil stands on the flyover (y=%.2f)" % neil.global_position.y)
    neil.teleport(Vector3(ROUNDABOUT.x, 1.0, ROUNDABOUT.y))
    await _frames(120)
    _check(neil.global_position.y < 1.0 and neil.global_position.y > -0.5, "Neil stands on the roundabout below (y=%.2f)" % neil.global_position.y)

    # Drive the M275 southbound, over the flyover.
    var car = main.car
    var start := Vector2(-525.0, -3090.0)
    var finish := Vector2(-172.0, -2070.0)
    var route := Gps.route(start, finish)
    _check(route.size() > 4, "a route down the M275 (%d points)" % route.size())
    var through_flyover := false
    for p in route:
        if p.distance_to(FLYOVER) < 12.0:
            through_flyover = true
    _check(through_flyover, "the route goes over the flyover, not round the roundabout")
    var dir := (route[1] - route[0]).normalized()
    car.linear_velocity = Vector3.ZERO
    car.angular_velocity = Vector3.ZERO
    car.global_transform = Transform3D(Basis(Vector3.UP, atan2(dir.x, dir.y)), Vector3(route[0].x, PompeyMap.ground_y(route[0]) + 1.0, route[0].y))
    car.drive_route(route, 22.0)
    var max_y := -100.0
    var min_y := 100.0
    var at_flyover := -100.0
    var t := 0.0
    while t < 90.0 and not car.autopilot_done:
        await physics_frame
        t += 1.0 / 60.0
        var cp: Vector3 = car.global_position
        main.locs["streamer"]._focus = cp
        max_y = maxf(max_y, cp.y)
        min_y = minf(min_y, cp.y)
        if Vector2(cp.x, cp.z).distance_to(FLYOVER) < 10.0:
            at_flyover = maxf(at_flyover, cp.y)
    var end: Vector3 = car.global_position
    print("  drove %.0f s, y %.2f..%.2f, at the flyover %.2f, ended %.0f m from the finish" % [t, min_y, max_y, at_flyover, Vector2(end.x, end.z).distance_to(finish)])
    _check(at_flyover > top - 0.5, "the car went over the flyover (y=%.2f there)" % at_flyover)
    _check(min_y > -1.0, "and never fell through anything")
    _check(Vector2(end.x, end.z).distance_to(finish) < 40.0, "and got to the far end")

    # The streets' bridges, and the bridge over the water.
    var copnor := PompeyMap.ground_y(COPNOR_BRIDGE, 10.0)
    _check(copnor > 4.5, "Copnor Bridge humps right over the railway (%.2f)" % copnor)
    var fratton := PompeyMap.ground_y(FRATTON_BRIDGE, 10.0)
    _check(fratton > 1.5 and fratton < 3.5, "Fratton Bridge is low, over the cutting (%.2f)" % fratton)
    _check(PompeyMap.ground_y(EASTERN_BRIDGE, 10.0) > 1.5, "the Eastern Road bridge is there (%.2f)" % PompeyMap.ground_y(EASTERN_BRIDGE, 10.0))
    await _drive(Vector2(1407.4, -1658.6), Vector2(1491.9, -2211.5), COPNOR_BRIDGE, copnor, "Copnor Road")
    await _drive(Vector2(2744.5, -4201.8), Vector2(2843.0, -4887.4), EASTERN_BRIDGE, 1.5, "the Eastern Road")

    print("DONE: %d failures" % fails)
    quit(1 if fails > 0 else 0)


func _find(n: String) -> Node:
    return root.find_child(n, true, false)


## Drive from start to finish on autopilot and check the car went over `bridge`
## (at least `top` up there), never fell through anything, and got there.
func _drive(start: Vector2, finish: Vector2, bridge: Vector2, top: float, what: String) -> void:
    var car = main.car
    var route := Gps.route(start, finish)
    _check(route.size() > 2, "a route along %s (%d points)" % [what, route.size()])
    if route.size() < 2:
        return
    var dir := (route[1] - route[0]).normalized()
    main.locs["streamer"].load_around(Vector3(route[0].x, 0.0, route[0].y))
    await _frames(30)
    car.linear_velocity = Vector3.ZERO
    car.angular_velocity = Vector3.ZERO
    car.global_transform = Transform3D(Basis(Vector3.UP, atan2(dir.x, dir.y)), Vector3(route[0].x, PompeyMap.ground_y(route[0]) + 1.0, route[0].y))
    car.drive_route(route, 14.0)
    var min_y := 100.0
    var at := -100.0
    var t := 0.0
    while t < 90.0 and not car.autopilot_done:
        await physics_frame
        t += 1.0 / 60.0
        var cp: Vector3 = car.global_position
        main.locs["streamer"]._focus = cp
        min_y = minf(min_y, cp.y)
        if Vector2(cp.x, cp.z).distance_to(bridge) < 10.0:
            at = maxf(at, cp.y)
    var end: Vector3 = car.global_position
    print("  %s: drove %.0f s, lowest %.2f, at the bridge %.2f, ended %.0f m from the finish" % [what, t, min_y, at, Vector2(end.x, end.z).distance_to(finish)])
    _check(at > top - 0.6, "the car went over the bridge on %s (y=%.2f there)" % [what, at])
    _check(min_y > -1.0, "and never fell through anything on %s" % what)
    _check(Vector2(end.x, end.z).distance_to(finish) < 40.0, "and got to the far end of %s" % what)
