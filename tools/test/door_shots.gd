extends SceneTree
## Screenshots of the flats: from the street (the player at the front door, the
## "[E]" tag up) and inside, for eyeballing the door teleports.
##
##   godot --path . --script res://tools/test/door_shots.gd -- OUT_DIR [time=HH:MM]

var main: Node


func _initialize() -> void:
    main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
    root.add_child(main)
    current_scene = main
    _run.call_deferred()


func _run() -> void:
    var args := OS.get_cmdline_user_args()
    var out: String = args[0] if args.size() > 0 else "user://door_shots"
    DirAccess.make_dir_recursive_absolute(out)
    main.hud.set_process(false)
    main.hud.clock_minutes = 15.0 * 60.0
    for a in args:
        if a.begins_with("time="):
            var hm := a.substr(5).split(":")
            main.hud.clock_minutes = float(hm[0]) * 60.0 + float(hm[1])
    main.sky.set_weather("clear", true)
    main.sky.apply()
    for i in range(10):
        await process_frame
    var streamer = main.locs["streamer"]
    var cam: Camera3D = main.get_viewport().get_camera_3d()
    main.rig.set_process(false)
    main.rig.set_physics_process(false)
    main.missions.set_process(false)
    main.hud.visible = false
    var neil = main.neil
    for key in ["walmer", "napier"]:
        var o: Transform3D = main.locs[key + "_out"]
        var inside: Transform3D = main.locs[key + "_xf"]
        # From across the street, Neil at the door.
        neil.teleport(o * Vector3(-2.5, 0.1, -0.9), o.basis.get_euler().y)
        await _shoot(cam, streamer, o * Vector3(1.5, 1.7, -7.5), o * Vector3(-2.5, 1.4, 0.0), "%s/%s_street.png" % [out, key])
        # Inside, looking back at the front door.
        neil.teleport(inside * Vector3(-2.5, 0.1, 0.9), inside.basis.get_euler().y + PI)
        await _shoot(cam, streamer, inside * Vector3(1.5, 1.7, 5.8), inside * Vector3(-1.5, 1.0, 0.0), "%s/%s_inside.png" % [out, key])
    quit()


func _shoot(cam: Camera3D, streamer, at: Vector3, look: Vector3, path: String) -> void:
    cam.global_position = at
    cam.look_at(look)
    if streamer.kit != null:
        streamer.kit.build_around(Vector3(at.x, 0.0, at.z))
    var t0 := Time.get_ticks_msec()
    while Time.get_ticks_msec() - t0 < 60000:
        await process_frame
        var busy: bool = streamer.kit != null and not streamer.kit.idle()
        if streamer.is_loaded_at(Vector3(at.x, 0.0, at.z)) and Time.get_ticks_msec() - t0 > 8000 and not busy:
            break
    for i in range(30):
        await process_frame
    main.get_viewport().get_texture().get_image().save_png(path)
    print("shot ", path)
