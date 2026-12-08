extends SceneTree
## Screenshots of the streamed island from street level, for eyeballing the map.
##
##   godot --path . --script res://tools/test/shots.gd -- OUT_DIR
##
## Each shot: [name, lat, lon, heading in degrees (0 = north), camera height].

const SHOTS := [
    ["walmer_road", 50.7982, -1.0688, 90.0, 1.7],
    ["albert_road", 50.7857, -1.0735, 100.0, 1.7],
    ["high_street_old_pompey", 50.7898, -1.1040, 300.0, 1.7],
    ["owens_southsea", 50.7855, -1.0880, 0.0, 1.7],
    ["fratton_terraces_air", 50.7990, -1.0700, 45.0, 60.0],
    ["southsea_from_above", 50.7830, -1.0800, 20.0, 160.0],
    ["north_end", 50.8170, -1.0770, 0.0, 1.7],
    ["baffins_semis", 50.8100, -1.0560, 90.0, 1.7],
]

var main: Node


func _initialize() -> void:
    main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
    root.add_child(main)
    _run.call_deferred()


func _ll(lat: float, lon: float) -> Vector3:
    var o: Array = main.locs.get("origin_ll", [50.791, -1.084])
    return Vector3((lon - float(o[1])) * cos(deg_to_rad(float(o[0]))) * 111320.0, 0.0, -(lat - float(o[0])) * 110574.0)


func _run() -> void:
    var out := "user://shots"
    var args := OS.get_cmdline_user_args()
    if args.size() > 0:
        out = args[0]
    DirAccess.make_dir_recursive_absolute(out)
    for i in range(10):
        await process_frame
    var streamer = main.locs["streamer"]
    var cam: Camera3D = main.get_viewport().get_camera_3d()
    main.rig.set_process(false)
    main.rig.set_physics_process(false)
    main.hud.visible = false
    for s in SHOTS:
        var p := _ll(s[1], s[2])
        # Stand in the road nearest the spot, unless we're up in the air.
        if s[4] < 10.0:
            var q: Vector2 = main.PompeyMap.nearest_road_point(Vector2(p.x, p.z))
            p = Vector3(q.x, 0.0, q.y)
        cam.global_position = p + Vector3(0, s[4], 0)
        var yaw := deg_to_rad(-float(s[3]))
        var pitch := -0.06 if s[4] < 10.0 else -0.55
        cam.global_basis = Basis.from_euler(Vector3(pitch, yaw, 0.0))
        var t0 := Time.get_ticks_msec()
        while Time.get_ticks_msec() - t0 < 25000:
            await process_frame
            if streamer.is_loaded_at(p) and Time.get_ticks_msec() - t0 > 8000:
                break
        for i in range(30):
            await process_frame
        var img := main.get_viewport().get_texture().get_image()
        img.save_png("%s/%s.png" % [out, s[0]])
        print("shot ", s[0])
    quit()
