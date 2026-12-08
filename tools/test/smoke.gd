extends SceneTree
## Headless smoke test for the streamed island.
##
##   godot --headless --path . --script res://tools/test/smoke.gd
##
## Starts the game, then flies the camera to spots all over Portsea Island and checks
## that the tiles under it stream in, that there's ground under each spot, and that
## nothing errors. Prints PASS or FAIL lines and exits non-zero on failure.

const SPOTS := {
    "Neil's flat (Fratton)": "neil_spawn",
    "Kane's flat (Southsea)": "kane_spawn",
}
## Extra spots by lat/lon, turned into map metres the same way build_map.py does.
const PLACES := {
    "Round Tower": [50.7906, -1.1086],
    "South Parade Pier": [50.7814, -1.0673],
    "Fratton Park": [50.7964, -1.0639],
    "Commercial Road": [50.7985, -1.0905],
    "North End (London Rd)": [50.8170, -1.0770],
    "Hilsea": [50.8300, -1.0720],
    "Tipner": [50.8250, -1.0930],
    "Eastney": [50.7880, -1.0500],
    "Anchorage Park": [50.8280, -1.0500],
}

var main: Node
var fails := 0
var frames := 0


func _initialize() -> void:
    var scene: PackedScene = load("res://scenes/main.tscn")
    main = scene.instantiate()
    root.add_child(main)
    _run.call_deferred()


func _check(ok: bool, what: String) -> void:
    print(("PASS  " if ok else "FAIL  ") + what)
    if not ok:
        fails += 1


func _frames(n: int) -> void:
    for i in range(n):
        await process_frame


func _ll(lat: float, lon: float) -> Vector3:
    var origin: Array = main.locs.get("origin_ll", [50.791, -1.084])
    var x := (lon - float(origin[1])) * cos(deg_to_rad(float(origin[0]))) * 111320.0
    var z := -(lat - float(origin[0])) * 110574.0
    return Vector3(x, 1.0, z)


func _run() -> void:
    await _frames(5)
    var streamer = main.locs.get("streamer")
    _check(streamer != null, "streamer exists")
    if streamer == null:
        quit(1)
        return
    _check(streamer.loaded_count() > 0, "tiles loaded at start: %d" % streamer.loaded_count())
    _check(streamer.kit != null, "house kit loaded")
    if streamer.kit != null:
        _check(streamer.kit.built_count() > 0, "house kit cells built at the start: %d" % streamer.kit.built_count())
    var cam: Camera3D = main.get_viewport().get_camera_3d()
    _check(cam != null, "a camera")
    var spots := {}
    for k in SPOTS:
        spots[k] = main.locs[SPOTS[k]]
    for k in PLACES:
        spots[k] = _ll(PLACES[k][0], PLACES[k][1])
    var rig = main.rig
    rig.set_process(false)
    rig.set_physics_process(false)
    for k in spots:
        var p: Vector3 = spots[k]
        cam.global_position = p + Vector3(0, 30, 0)
        var t0 := Time.get_ticks_msec()
        while not streamer.is_loaded_at(p) and Time.get_ticks_msec() - t0 < 15000:
            await process_frame
        var ms := Time.get_ticks_msec() - t0
        _check(streamer.is_loaded_at(p), "%s streams in (%d ms, %d tiles live)" % [k, ms, streamer.loaded_count()])
        await physics_frame
        await physics_frame
        var space := cam.get_world_3d().direct_space_state
        var q := PhysicsRayQueryParameters3D.create(p + Vector3(0, 200, 0), p + Vector3(0, -20, 0))
        var hit := space.intersect_ray(q)
        _check(not hit.is_empty(), "%s has something solid under it (y=%.2f)" % [k, hit.get("position", Vector3.ZERO).y])
    _check(streamer.loaded_count() < 60, "far tiles get dropped (%d live)" % streamer.loaded_count())
    if streamer.kit != null:
        await _frames(30)
        _check(streamer.kit.built_count() > 0 and streamer.kit.built_count() < 200,
               "house kit follows the camera (%d cells built)" % streamer.kit.built_count())
    # Props stream too: building every parked car on the island crashed Vulkan.
    var props = main.Props.current if "Props" in main else null
    if props == null:
        props = load("res://scripts/props.gd").current
    if props != null:
        _check(props.built_count() > 0 and props.built_count() < 6000,
               "props stream around the camera (%d cells built)" % props.built_count())
    # Day and night: the December sun over Portsmouth, and rain that soaks the road.
    var sky = main.sky
    _check(sky != null, "sky cycle is running")
    if sky != null:
        main.hud.clock_minutes = 12.0 * 60.0
        sky.apply()
        var noon: float = sky.sun_elevation
        main.hud.clock_minutes = 23.0 * 60.0
        sky.apply()
        _check(noon > 12.0 and noon < 18.0 and sky.sun_elevation < -30.0,
               "sun: %.1f deg at noon, %.1f at 23:00" % [noon, sky.sun_elevation])
        sky.set_weather("downpour", true)
        await _frames(3)
        _check(sky.wetness > 0.99 and main.hud.weather_word == "Pouring", "downpour soaks the road")
        sky.set_weather("clear", true)
    print("DONE: %d failures" % fails)
    quit(1 if fails > 0 else 0)
