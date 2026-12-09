extends SceneTree
## Ride a train in the real game: wait on Fratton's southbound platform, get on
## when one pulls in, watch it leave (orbit and window views), skip to the next
## stop, get off. Then stand Kane on the line and see the next train knock him
## down. Screenshots of each step, and a PASS/FAIL line per check.
##
##   godot --path . --script res://tools/test/train_ride.gd -- OUT_DIR

var main: Node
var out := "user://train_ride"
var fails := 0


func _initialize() -> void:
    main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
    root.add_child(main)
    _run.call_deferred()


func check(ok: bool, what: String) -> void:
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        fails += 1


func shot(name: String) -> void:
    for i in range(6):
        await process_frame
    main.get_viewport().get_texture().get_image().save_png("%s/%s.png" % [out, name])
    print("shot ", name)


## Game time, not wall time: under a virtual display the frame rate's low and
## physics can't keep up with the clock on the wall.
func physics_secs(secs: float) -> int:
    return int(secs * Engine.physics_ticks_per_second)


func _run() -> void:
    var args := OS.get_cmdline_user_args()
    if args.size() > 0:
        out = args[0]
    DirAccess.make_dir_recursive_absolute(out)
    main.sky.set_weather("clear", true)
    main.sky.apply()
    main.hud.clock_minutes = 13.0 * 60.0
    for i in range(10):
        await process_frame
    var ts = main.trains
    var neil = main.neil
    check(ts != null and ts.runs.size() > 0, "trains running (%d)" % (ts.runs.size() if ts else 0))
    # Stand Neil on the southbound side at Fratton and wait for a train to Harbour.
    Engine.time_scale = 6.0
    var r = null
    var n := 0
    while r == null and n < physics_secs(900.0):
        await physics_frame
        n += 1
        for x in ts.runs:
            var c: Dictionary = x.at_call()
            if x.inbound and x.doors and not c.is_empty() and c["station"] == "fratton" and x.pat["term"] == "harbour":
                r = x
    Engine.time_scale = 1.0
    check(r != null, "a train calls at Fratton")
    if r == null:
        quit(1)
        return
    var car: Node3D = r.node.get_child(1)
    var floor_y: float = car.get_meta("floor")
    var door_z: float = float(car.get_meta("doors")[0][0]) * (-1.0 if car.get_meta("reversed", false) else 1.0)
    var spot: Vector3 = car.global_transform * Vector3(r.side * 2.3, 0.0, door_z)
    spot = ts._ground(spot, spot.y + floor_y)
    neil.teleport(spot)
    # Kane tagging along (Act 1 style), stood next to him.
    var kane = main.kane
    kane.set_present(true)
    main.switcher.set_mode(main.switcher.Mode.BUDDY)
    kane.teleport(spot + car.global_transform.basis.z * 2.0)
    for i in range(30):
        await physics_frame
    # A departure board on this platform.
    for b in preload("res://scripts/stations.gd").boards:
        if b["station"] == "fratton" and b["platform"] != "" and is_instance_valid(b["label"]):
            var l: Label3D = b["label"]
            var cam: Camera3D = main.rig.camera
            main.rig.set_physics_process(false)
            cam.global_position = l.global_position + l.global_basis.z * 2.2
            cam.look_at(l.global_position)
            await shot("0_board")
            print("board: ", l.text.replace("\n", " | "))
            main.rig.set_physics_process(true)
            break
    main.rig.yaw = atan2(-car.global_transform.basis.x.x * r.side, -car.global_transform.basis.x.z * r.side) + PI
    main.rig.snap()
    await shot("1_platform")
    neil._interact()
    for i in range(10):
        await physics_frame
    check(neil.riding == r, "Neil boards with E")
    for i in range(10):
        await process_frame
    check(kane.riding == r, "Kane, tagging along, sits down too")
    await shot("2_seated")
    # Wait for it to leave and get going.
    n = 0
    while (r.dwelling or r.v < 8.0) and n < physics_secs(120.0):
        await physics_frame
        n += 1
    check(r.v > 5.0, "the train leaves (%.1f m/s)" % r.v)
    await shot("3_orbit_moving")
    main.rig.window_view = true
    var side: Vector3 = neil.ride_body.global_transform.basis.x * signf(neil.ride_seat.origin.x)
    main.rig.yaw = atan2(-side.x, -side.z)
    main.rig.pitch = -0.05
    await shot("4_window")
    main.rig.window_view = false
    # Skip to the next stop.
    var target: String = r.calls[r.next]["station"]
    await ts.skip(r)
    for i in range(20):
        await process_frame
    var here: Dictionary = r.at_call()
    check(r.dwelling and not here.is_empty() and here["station"] == target, "skip arrives at %s" % target)
    check(neil.riding == r, "still aboard after the skip")
    await shot("5_after_skip")
    # Wait for the doors, then off.
    n = 0
    while not r.doors and n < physics_secs(10.0):
        await physics_frame
        n += 1
    neil._interact()
    for i in range(30):
        await physics_frame
    check(neil.riding == null, "Neil gets off with E")
    for i in range(10):
        await process_frame
    check(kane.riding == null, "and Kane gets off with him")
    check(absf(neil.global_position.y - (r.pos().y + 0.16 + 1.07)) < 1.2, "on the platform (y %.2f)" % neil.global_position.y)
    main.rig.snap()
    await shot("6_off")
    # Kane on the line in front of a train that's moving.
    main.switcher.set_mode(main.switcher.Mode.SKY)
    var victim = null
    for x in ts.runs:
        if not x.dwelling and x.v > 8.0 and x.node.visible:
            victim = x
            break
    if victim == null:
        for x in ts.runs:
            if not x.dwelling and x.v > 8.0:
                victim = x
                break
    kane.set_present(true)
    kane.leader = null
    check(victim != null, "a train on the move to stand in front of")
    if victim != null:
        var ahead: Vector3 = preload("res://scripts/trains.gd")._at(victim.route["pts"], victim.route["cum"], victim.s + victim.v * 2.0 + 5.0)
        var hits := [0]
        kane.knocked_out.connect(func(_w): hits[0] += 1)
        kane.teleport(ahead + Vector3.UP * 0.3)
        n = 0
        while hits[0] == 0 and n < physics_secs(10.0):
            await physics_frame
            n += 1
        check(hits[0] > 0, "a train knocks Kane out")
    print("DONE: %d failures" % fails)
    quit(fails)
