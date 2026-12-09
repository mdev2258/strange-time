extends SceneTree
## Screenshots along the railway: the track, the viaduct, the bridges and the stations.
##
##   godot --path . --script res://tools/test/rail_shots.gd -- OUT_DIR [only=NAME,NAME] [time=HH:MM]
##       [at=NAME:x,y,z,heading,pitch[,fov]]... [look=NAME:x,y,z,tx,ty,tz[,fov]]... [clear]
##
## Positions are map metres (x east, z south, y up); heading in degrees, 0 = north.
## Without at=..., it takes the SHOTS below.

const SHOTS := [
    # name, x, y, z, heading, pitch (degrees), fov
    ["harbour_air", -1560.0, 60.0, -560.0, 250.0, -35.0, 70.0],
    ["harbour_concourse", -1600.0, 7.0, -660.0, 270.0, -5.0, 75.0],
    ["harbour_platform", -1700.0, 7.2, -660.0, 280.0, -4.0, 75.0],
    ["the_hard_arch", -1330.0, 1.7, -540.0, 330.0, 4.0, 70.0],
    ["viaduct_anglesea", -800.0, 1.7, -690.0, 300.0, 6.0, 70.0],
    ["viaduct_air", -900.0, 45.0, -560.0, 210.0, -28.0, 70.0],
    ["pns_air", -380.0, 70.0, -700.0, 240.0, -40.0, 70.0],
    ["pns_front", -440.0, 1.7, -880.0, 330.0, 3.0, 70.0],
    ["pns_concourse", -455.0, 1.7, -812.0, 300.0, 0.0, 75.0],
    ["pns_low_level", -400.0, 2.7, -790.0, 280.0, -3.0, 75.0],
    ["pns_high_level", -430.0, 7.2, -790.0, 280.0, -3.0, 75.0],
    ["fratton_bridge", 470.0, 6.5, -600.0, 75.0, -6.0, 70.0],
    ["fratton_air", 620.0, 60.0, -500.0, 200.0, -40.0, 70.0],
    ["fratton_platform", 640.0, 2.7, -615.0, 70.0, -3.0, 75.0],
    ["fratton_footbridge", 700.0, 7.5, -600.0, 250.0, -10.0, 75.0],
    ["fratton_depot", 900.0, 30.0, -620.0, 60.0, -25.0, 70.0],
    ["copnor_bridge", 1400.0, 3.0, -1880.0, 190.0, 0.0, 70.0],
    ["line_north", 1500.0, 2.5, -2300.0, 170.0, -2.0, 70.0],
    ["hilsea_air", 1700.0, 45.0, -4050.0, 20.0, -35.0, 70.0],
    ["hilsea_platform", 1770.0, 2.7, -4040.0, 0.0, -3.0, 75.0],
]

var main: Node


func _initialize() -> void:
    main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
    root.add_child(main)
    _run.call_deferred()


func _run() -> void:
    var out := "user://rail_shots"
    var args := OS.get_cmdline_user_args()
    if args.size() > 0 and not "=" in args[0]:
        out = args[0]
    DirAccess.make_dir_recursive_absolute(out)
    var only := []
    var when := "11:00"
    var shots: Array = []
    for a in args:
        if a.begins_with("only="):
            only = a.substr(5).split(",")
        elif a.begins_with("time="):
            when = a.substr(5)
        elif a.begins_with("look="):
            var nv := a.substr(5).split(":")
            var v := nv[1].split(",")
            var from := Vector3(float(v[0]), float(v[1]), float(v[2]))
            var to := Vector3(float(v[3]), float(v[4]), float(v[5]))
            var dir := (to - from).normalized()
            var heading := rad_to_deg(atan2(dir.x, -dir.z))
            var pitch := rad_to_deg(asin(dir.y))
            shots.append([nv[0], from.x, from.y, from.z, heading, pitch, float(v[6]) if v.size() > 6 else 70.0])
        elif a.begins_with("at="):
            var nv := a.substr(3).split(":")
            var v := nv[1].split(",")
            var s := [nv[0]]
            for x in v:
                s.append(float(x))
            if s.size() < 7:
                s.append(70.0)
            shots.append(s)
    if shots.is_empty():
        shots = SHOTS
    main.hud.set_process(false)
    var hm := when.split(":")
    main.hud.clock_minutes = float(hm[0]) * 60.0 + float(hm[1])
    main.sky.set_weather("clear" if "clear" in args else "overcast", true)
    main.sky.apply()
    if "clear" in args:
        main.sky.set_process(false)
        var env: Environment = main.locs["environment"]
        env.fog_enabled = false
        env.volumetric_fog_enabled = false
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
        var p := Vector3(s[1], s[2], s[3])
        cam.global_position = p
        cam.global_basis = Basis.from_euler(Vector3(deg_to_rad(s[5]), deg_to_rad(-s[4]), 0.0))
        cam.fov = s[6]
        if streamer.kit != null:
            streamer.kit.build_around(p)
        var t0 := Time.get_ticks_msec()
        while Time.get_ticks_msec() - t0 < 60000:
            await process_frame
            var kit_busy: bool = streamer.kit != null and not streamer.kit.idle()
            if streamer.is_loaded_at(Vector3(p.x, 0, p.z)) and Time.get_ticks_msec() - t0 > 6000 and not kit_busy:
                break
        for i in range(20):
            await process_frame
        var img := main.get_viewport().get_texture().get_image()
        img.save_png("%s/%s.png" % [out, s[0]])
        print("shot ", s[0])
    quit()
