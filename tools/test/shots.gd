extends SceneTree
## Screenshots of the streamed island from street level, for eyeballing the map.
##
##   godot --path . --script res://tools/test/shots.gd -- OUT_DIR [day] [only=NAME,NAME]
##
## Each shot: [name, lat, lon, heading in degrees (0 = north), camera height].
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
    ["kit_stucco_villas", 50.7845, -1.0870, 30.0, 1.7],
    ["kit_roofline_air", 50.7900, -1.0680, 30.0, 25.0],
    ["kit_napier_n", 50.7852, -1.0799, 0.0, 1.7],
    ["kit_napier_e", 50.7852, -1.0799, 90.0, 1.7],
    ["kit_napier_s", 50.7852, -1.0799, 180.0, 1.7],
    ["kit_napier_w", 50.7852, -1.0799, 270.0, 1.7],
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
    for a in args:
        if a.begins_with("only="):
            only = a.substr(5).split(",")
    if "day" in args:
        _daylight()
    for i in range(10):
        await process_frame
    var streamer = main.locs["streamer"]
    var cam: Camera3D = main.get_viewport().get_camera_3d()
    main.rig.set_process(false)
    main.rig.set_physics_process(false)
    main.hud.visible = false
    for s in SHOTS:
        if not only.is_empty() and not s[0] in only:
            continue
        var p := _ll(s[1], s[2])
        # Stand in the road nearest the spot, unless we're up in the air.
        if s[4] < 10.0:
            var q: Vector2 = main.PompeyMap.nearest_road_point(Vector2(p.x, p.z))
            p = Vector3(q.x, 0.0, q.y)
        cam.global_position = p + Vector3(0, s[4], 0)
        var yaw := deg_to_rad(-float(s[3]))
        var pitch := -0.06 if s[4] < 10.0 else -0.55
        cam.global_basis = Basis.from_euler(Vector3(pitch, yaw, 0.0))
        if streamer.kit != null:
            streamer.kit.build_around(cam.global_position)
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


## A flat grey English day instead of the game's dusk.
func _daylight() -> void:
    for n in main.find_children("*", "DirectionalLight3D", true, false):
        var sun := n as DirectionalLight3D
        sun.rotation_degrees = Vector3(-38.0, 35.0, 0.0)
        sun.light_energy = 1.3
        sun.light_color = Color(1.0, 0.96, 0.9)
    for n in main.find_children("*", "WorldEnvironment", true, false):
        var env: Environment = (n as WorldEnvironment).environment
        var sky := env.sky.sky_material as ProceduralSkyMaterial
        if sky != null:
            sky.sky_top_color = Color(0.45, 0.5, 0.58)
            sky.sky_horizon_color = Color(0.7, 0.72, 0.75)
            sky.ground_horizon_color = Color(0.5, 0.5, 0.5)
        env.ambient_light_energy = 1.0
        env.volumetric_fog_enabled = false
