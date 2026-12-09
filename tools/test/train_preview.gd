extends SceneTree
## Look at the train models on their own: each class as a short consist on a
## bit of track, sun and sky, no map. For checking the Blender output.
##
##   godot --path . --script res://tools/test/train_preview.gd -- OUT_DIR [look=NAME:x,y,z,tx,ty,tz[,fov]]...
##
## Without look=..., takes a standard set: three-quarter front of each class,
## the side, and inside a car.

const Trains := preload("res://scripts/trains.gd")


func _initialize() -> void:
    _run.call_deferred()


func _run() -> void:
    var args := OS.get_cmdline_user_args()
    var out := args[0] if args.size() > 0 else "user://train_preview"
    DirAccess.make_dir_recursive_absolute(out)
    var world := Node3D.new()
    root.add_child(world)
    var env := WorldEnvironment.new()
    var e := Environment.new()
    var sky := Sky.new()
    sky.sky_material = ProceduralSkyMaterial.new()
    e.background_mode = Environment.BG_SKY
    e.sky = sky
    e.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
    e.tonemap_mode = Environment.TONE_MAPPER_FILMIC
    e.ssao_enabled = true
    env.environment = e
    world.add_child(env)
    var sun := DirectionalLight3D.new()
    sun.rotation_degrees = Vector3(-38, -35, 0)
    sun.shadow_enabled = true
    sun.light_energy = 1.2
    world.add_child(sun)
    var ground := MeshInstance3D.new()
    var pm := PlaneMesh.new()
    pm.size = Vector2(400, 400)
    ground.mesh = pm
    var gm := StandardMaterial3D.new()
    gm.albedo_color = Color(0.42, 0.4, 0.37)
    ground.material_override = gm
    ground.position.y = -0.2
    world.add_child(ground)
    # Three lines of track 6 m apart along z, one class on each.
    var lines := {"450": -6.0, "444": 0.0, "377": 6.0}
    for cls in lines:
        var x: float = lines[cls]
        for s: float in [-0.7175, 0.7175]:
            var r := MeshInstance3D.new()
            var bm := BoxMesh.new()
            bm.size = Vector3(0.07, 0.16, 140)
            r.mesh = bm
            r.position = Vector3(x + s, -0.08, 0)
            world.add_child(r)
        var t := Trains.consist(cls, 0)
        if t == null:
            push_error("no consist for " + cls)
            continue
        world.add_child(t)
        # Straight line: lay each car along -z from the front at z = 40.
        Trains.lay_straight(t, Vector3(x, 0, 40.0), Vector3(0, 0, 1))
    var cam := Camera3D.new()
    world.add_child(cam)
    cam.current = true
    var shots := []
    for a in args:
        if a.begins_with("look="):
            var nv := a.substr(5).split(":")
            var v := nv[1].split(",")
            shots.append([nv[0], Vector3(float(v[0]), float(v[1]), float(v[2])), Vector3(float(v[3]), float(v[4]), float(v[5])), float(v[6]) if v.size() > 6 else 50.0])
    if shots.is_empty():
        shots = [
            ["front_450", Vector3(-1.5, 2.6, 52.0), Vector3(-6.0, 2.0, 36.0), 45.0],
            ["front_444", Vector3(4.5, 2.6, 52.0), Vector3(0.0, 2.0, 36.0), 45.0],
            ["front_377", Vector3(10.5, 2.6, 52.0), Vector3(6.0, 2.0, 36.0), 45.0],
            ["side", Vector3(28.0, 3.0, 10.0), Vector3(0.0, 2.0, 10.0), 60.0],
            ["air", Vector3(30.0, 30.0, 70.0), Vector3(0.0, 0.0, 20.0), 45.0],
            ["inside_450", Vector3(-6.4, 2.75, 12.0), Vector3(-6.0, 2.4, 22.0), 75.0],
            ["inside_377", Vector3(5.6, 2.75, 12.0), Vector3(6.0, 2.4, 22.0), 75.0],
            ["low_bogie", Vector3(-2.0, 0.6, 28.0), Vector3(-6.0, 0.6, 31.0), 55.0],
        ]
    for i in range(5):
        await process_frame
    for s in shots:
        cam.global_position = s[1]
        cam.look_at(s[2])
        cam.fov = s[3]
        for i in range(8):
            await process_frame
        var img := root.get_viewport().get_texture().get_image()
        img.save_png("%s/%s.png" % [out, s[0]])
        print("shot ", s[0])
    quit()
