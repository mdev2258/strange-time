extends SceneTree
## Screenshots of the streamed island from street level, for eyeballing the map.
##
##   godot --path . --script res://tools/test/shots.gd -- OUT_DIR [day] [only=NAME,NAME] [file=SHOTS.json]
##
## Each shot: [name, lat, lon, heading in degrees (0 = north), camera height,
## optionally metres to step forward from the road and the camera pitch].
## "day" swaps the dusk light for a flat overcast day, to see the buildings properly.

const SHOTS := [
    ["walmer_road", 50.7982, -1.0688, 90.0, 1.7],
    ["albert_road", 50.7857, -1.0735, 100.0, 1.7],
    ["high_street_old_pompey", 50.7898, -1.1040, 300.0, 1.7],
    ["owens_southsea", 50.7855, -1.0880, 0.0, 1.7],
    ["fratton_terraces_air", 50.7990, -1.0700, 45.0, 60.0],
    ["southsea_from_above", 50.7830, -1.0800, 20.0, 160.0],
    ["north_end", 50.8170, -1.0770, 0.0, 1.7],
    ["baffins_semis", 50.8100, -1.0560, 90.0, 1.7],
    ["kit_bay_terrace", 50.7868, -1.0760, 60.0, 1.7],
    ["grime_fratton", 50.7978, -1.0712, 90.0, 1.7],
    ["grime_buckland", 50.8065, -1.0800, 0.0, 1.7],
    ["grime_somers", 50.7925, -1.0855, 0.0, 1.7],
    ["clean_craneswater", 50.7832, -1.0680, 90.0, 1.7],
    ["kit_stucco_villas", 50.7845, -1.0870, 30.0, 1.7],
    ["kit_roofline_air", 50.7900, -1.0680, 30.0, 25.0],
    ["kit_napier_n", 50.7852, -1.0799, 0.0, 1.7],
    ["kit_napier_e", 50.7852, -1.0799, 90.0, 1.7],
    ["kit_napier_s", 50.7852, -1.0799, 180.0, 1.7],
    ["kit_napier_w", 50.7852, -1.0799, 270.0, 1.7],
    # Close up: walk across the pavement to the houses (real window and door openings).
    ["close_walmer", 50.7982, -1.0688, 20.0, 1.7, 3.0, -0.02],
    ["close_walmer_door", 50.7982, -1.0688, 340.0, 1.6, 4.2, -0.1],
    ["close_bay_terrace", 50.7868, -1.0760, 330.0, 1.7, 3.0, 0.0],
    ["close_napier", 50.7852, -1.0799, 60.0, 1.7, 2.5, 0.05],
    ["close_somers", 50.7925, -1.0855, 300.0, 1.7, 3.0, 0.0],
    # Front gardens: hedges, low walls, bins out front.
    ["gardens_copnor", 50.80270, -1.06385, 273.6, 1.7, 0.0, -0.08, "free"],
    ["gardens_copnor_back", 50.80270, -1.06385, 93.6, 1.7, 0.0, -0.08, "free"],
    ["gardens_copnor_up", 50.80270, -1.06385, 273.6, 5.0, -6.0, -0.4, "free"],
    ["gardens_close", 50.80270, -1.06385, 75.0, 1.7, 24.0, -0.1, "free"],
    ["gardens_close2", 50.80270, -1.06385, 85.0, 1.7, 34.0, -0.15, "free"],
    # The motorway up on its decks: the Rudmore Flyover, Tipner, the M27 junction.
    ["flyover_rudmore_under", 50.81341, -1.08568, 312.4, 1.7, 0.0, 0.12, "free"],
    ["flyover_rudmore_on", 50.8146, -1.08684, 157.6, 8.4, 0.0, -0.02, "free"],
    ["flyover_rudmore_air", 50.81451, -1.08428, 235.8, 35, 0.0, -0.35, "free"],
    ["flyover_tipner_air", 50.8232, -1.09111, 315.0, 40, 0.0, -0.4, "free"],
    ["flyover_m27_air", 50.83938, -1.08286, 222.3, 50, 0.0, -0.45, "free"],
    ["flyover_m275_ramp", 50.81762, -1.09068, 142.3, 1.5, 0.0, 0.0, "free"],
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
    var only := []
    var shots: Array = SHOTS
    for a in args:
        if a.begins_with("only="):
            only = a.substr(5).split(",")
        elif a.begins_with("file="):
            # file=PATH.json: a JSON list of shots in the same form as SHOTS
            shots = JSON.parse_string(FileAccess.get_file_as_string(a.substr(5)))
    # time=HH:MM and weather=NAME (scripts/sky_cycle.gd); "day" is noon, overcast.
    var when := "12:00" if "day" in args else ""
    var weather := "overcast" if "day" in args else ""
    for a in args:
        if a.begins_with("time="):
            when = a.substr(5)
        elif a.begins_with("weather="):
            weather = a.substr(8)
    main.hud.set_process(false)   # stop the clock
    if when != "":
        var hm := when.split(":")
        main.hud.clock_minutes = float(hm[0]) * 60.0 + float(hm[1])
    if weather != "":
        main.sky.set_weather(weather, true)
    main.sky.apply()
    for i in range(10):
        await process_frame
    var streamer = main.locs["streamer"]
    var cam: Camera3D = main.get_viewport().get_camera_3d()
    main.rig.set_process(false)
    main.rig.set_physics_process(false)
    main.hud.visible = false
    for s in shots:
        if not only.is_empty() and not s[0] in only:
            continue
        var p := _ll(s[1], s[2])
        # Stand in the road nearest the spot, unless we're up in the air.
        if s[4] < 10.0 and not (s.size() > 7 and s[7] == "free"):
            var q: Vector2 = main.PompeyMap.nearest_road_point(Vector2(p.x, p.z))
            p = Vector3(q.x, 0.0, q.y)
        var yaw := deg_to_rad(-float(s[3]))
        if s.size() > 5:
            p += Basis.from_euler(Vector3(0.0, yaw, 0.0)) * Vector3(0, 0, -float(s[5]))
        # Low shots stand on whatever's underfoot: up on a bridge or a ramp if there is one.
        var foot := 0.0
        if s[4] < 10.0 and not (s.size() > 7 and s[7] == "free"):
            foot = main.PompeyMap.ground_y(Vector2(p.x, p.z), 50.0)
        cam.global_position = p + Vector3(0, s[4] + foot, 0)
        var pitch: float = (-0.06 if s[4] < 10.0 else -0.55) if s.size() < 7 else float(s[6])
        cam.global_basis = Basis.from_euler(Vector3(pitch, yaw, 0.0))
        if streamer.kit != null:
            streamer.kit.build_around(cam.global_position)
        var t0 := Time.get_ticks_msec()
        while Time.get_ticks_msec() - t0 < 60000:
            await process_frame
            var kit_busy: bool = streamer.kit != null and not streamer.kit.idle()
            if streamer.is_loaded_at(p) and Time.get_ticks_msec() - t0 > 8000 and not kit_busy:
                break
        for i in range(30):
            await process_frame
        var img := main.get_viewport().get_texture().get_image()
        img.save_png("%s/%s.png" % [out, s[0]])
        print("shot ", s[0])
    quit()
