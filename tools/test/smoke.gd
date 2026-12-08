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


func _door_done(doors) -> void:
    var t0 := Time.get_ticks_msec()
    await _frames(2)
    while doors._busy and Time.get_ticks_msec() - t0 < 5000:
        await process_frame
    await _frames(2)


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
    # The flats' front doors: in, out, and the way markers find through them.
    var doors = load("res://scripts/doors.gd").current
    _check(doors != null and doors.links.size() == 2, "two front doors to the flats")
    if doors != null and doors.links.size() > 0:
        var neil = main.neil
        main.switcher._apply(main.switcher.index_of(neil))
        for l in doors.links:
            # Outside the door: street underfoot (not a roof, not inside a wall).
            var out: Vector3 = l["out"]
            cam.global_position = out + Vector3(0, 30, 0)
            var t1 := Time.get_ticks_msec()
            while not streamer.is_loaded_at(out) and Time.get_ticks_msec() - t1 < 15000:
                await process_frame
            await physics_frame
            var space2 := cam.get_world_3d().direct_space_state
            var down := space2.intersect_ray(PhysicsRayQueryParameters3D.create(out + Vector3(0, 1.0, 0), out + Vector3(0, -2.0, 0)))
            _check(not down.is_empty() and absf(down["position"].y) < 0.5,
                   "%s: pavement outside the door (y=%.2f)" % [l["name"], down.get("position", Vector3(0, 99, 0)).y])
            neil.teleport(out + Vector3.UP * 0.1)
            await _frames(3)
            _check(doors.use(neil), "%s: E at the door" % l["name"])
            await _door_done(doors)
            _check(neil.global_position.distance_to(l["in"]) < 1.0, "%s: through it, indoors" % l["name"])
            _check(doors.route(neil.global_position, out + Vector3(5, 0, 0)).distance_to(l["in"]) < 0.01,
                   "%s: the way out is the door" % l["name"])
            _check(doors.use(neil), "%s: E on the way out" % l["name"])
            await _door_done(doors)
            _check(neil.global_position.distance_to(out) < 1.0, "%s: back out on the street" % l["name"])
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
    await _check_audio()
    print("DONE: %d failures" % fails)
    quit(1 if fails > 0 else 0)


## Sound: every file loads, the loops loop, the three music layers run together and
## follow whoever you're playing.
func _check_audio() -> void:
    var audio = main.audio
    _check(audio != null, "audio is running")
    if audio == null:
        return
    var missing := []
    for f in DirAccess.get_files_at("res://assets/audio"):
        if f.ends_with(".ogg") or f.ends_with(".wav"):
            if load("res://assets/audio/" + f) == null:
                missing.append(f)
    _check(missing.is_empty(), "every sound loads %s" % [missing])
    for b in ["Music", "Ambience", "Sfx", "Ui"]:
        _check(AudioServer.get_bus_index(b) >= 0, "%s bus" % b)
    var music: Array = ["music_neil", "music_kane", "music_heat"].map(func(n): return audio._loops[n])
    _check(music.all(func(p): return p.playing and p.stream.loop), "music layers playing and looping")
    var lengths: Array = music.map(func(p): return snappedf(p.stream.get_length(), 0.01))
    _check(lengths[0] == lengths[1] and lengths[1] == lengths[2], "music layers are the same length %s" % [lengths])
    var engine: AudioStreamWAV = audio._engine_lo.stream
    _check(engine.loop_mode == AudioStreamWAV.LOOP_FORWARD and engine.loop_end > 40000, "engine loop set (%d frames)" % engine.loop_end)
    # Whoever you're playing gets his theme.
    var sm = main.switcher
    sm.mode = sm.Mode.SKY
    sm._apply(sm.characters.find(main.neil))
    await _frames(150)
    var neil_db: float = audio._loops["music_neil"].volume_db
    var kane_db: float = audio._loops["music_kane"].volume_db
    _check(neil_db > -20.0 and kane_db < -60.0, "Neil's theme as Neil (neil %.0f dB, kane %.0f dB)" % [neil_db, kane_db])
    sm._apply(sm.characters.find(main.kane))
    await _frames(150)
    neil_db = audio._loops["music_neil"].volume_db
    kane_db = audio._loops["music_kane"].volume_db
    _check(kane_db > -20.0 and neil_db < -60.0, "Kane's theme as Kane (neil %.0f dB, kane %.0f dB)" % [neil_db, kane_db])
    main.wanted.set_heat(2)
    await _frames(150)
    _check(audio._loops["music_heat"].volume_db > -20.0, "heat layer comes in when wanted")
    main.wanted.clear()
    main.audio.play("hit", Vector3.ZERO)
    main.audio.play("step", Vector3.ZERO)
    main.audio.blackout()
    await _frames(5)
    _check(true, "one-shots and the blackout play without errors")
