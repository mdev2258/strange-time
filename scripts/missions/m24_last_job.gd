extends "res://scripts/missions/mission.gd"
## 24. Last Job (both). Tully's big one: load a van at the lock-ups and torch the
## place. He calls you "Danny" by mistake. Then the tug of war: control flips every
## 20 to 30 seconds. When Kane's driving, the waypoint is Tully's drop at the ferry
## terminal. When Neil's driving, it's the nick. Whoever's at the wheel when you
## arrive decides whether Tully gets arrested or gets paid.

var van = null
var _loaded := 0
var _carrying := false
var _flip_in := 25.0
var _result := ""
var _burn := 0.0


func _init() -> void:
    title = "Last Job"
    who = "either"
    letter = "T"


func start_pos() -> Vector3:
    return locs["garages"]


func run() -> void:
    play_as(neil)
    var xf: Transform3D = locs["garages_xf"]
    var tully = spawn_tully(xf * Vector3(3.0, 0.3, 6.5))
    tully.face_towards(neil.global_position)
    van = spawn_car("van", Color(0.92, 0.92, 0.9), locs["garages_parking"], locs["garages_rot"] + PI, "TU11 YVN")
    await line("Tully: \"Right, Danny. Load the van, then we torch the lot. Insurance.\"", 4.5)
    await line("Tully: \"...Neil. I meant Neil.\"", 3.0)
    await line("He called you Danny.", 2.5)
    var stack = spawn_item(xf * Vector3(-6.6, 0.4, 6.8), Vector3(0.9, 0.8, 0.7), Color(0.55, 0.42, 0.25),
            func(_w): _pick())
    stack.once = false
    var back = spawn_item(van.global_position - van.global_transform.basis.z * 3.0 + Vector3(0, -0.3, 0), Vector3(0.4, 0.05, 0.4),
            Color(0.9, 0.8, 0.2), func(_w): _drop())
    back.once = false
    _loaded = 0
    await until(func():
            obj_text = ("Take it to the back of the van." if _carrying else "Grab a box.") + "  (%d / 4)  [E]" % _loaded
            obj_target = back if _carrying else stack
            return _loaded >= 4,
        "Load the van.", null, null, func():
            _loaded = 4)
    stack.queue_free()
    back.queue_free()
    var torch: Vector3 = xf * Vector3(0, 0.3, 6.0)
    _burn = 0.0
    await until(func():
            if _dist(sm.get_active(), torch) < 2.5:
                _burn += get_process_delta_time()
            return _burn > 2.0,
        "Torch the lock-ups. Stand by the doors.", null, torch, func(): _burn = 3.0)
    for i in range(4):
        spawn_fire(xf * Vector3(-11.0 + i * 6.6, 0.2, 8.6), 1.3)
    r.wanted.set_heat(1)
    await line("Tully: \"Ferry terminal. My lad'll meet you. Go.\"", 3.0)
    await until(func(): return sm.get_active().vehicle == van, "Get in the van.", null, van,
            func(): seat(sm.get_active(), van))
    tully.visible = false
    _flip_in = _rng.randf_range(12.0, 18.0)
    var ferry := Places.ferry_terminal()
    var nick: Vector3 = locs["police_car_spawn"]
    await until(func(): return _tug(get_process_delta_time(), ferry, nick), "", null, null, func():
            var a = sm.get_active()
            if a.vehicle != van:
                seat(a, van)
            park(van, nick if a == neil else ferry, van.rotation.y))
    if _result == "arrested":
        await line("You pull the van up outside the nick and leave the keys on the desk.", 4.0)
        await line("Sergeant: \"Evening, Mr Kane. What've you brought us?\"", 3.5)
        await line("Tully gets lifted at four in the morning. Nobody tells him who grassed.", 4.5)
    else:
        await line("Tully's lad takes the van. Tully's lad hands over an envelope.", 4.0)
        await line("Kane grins. Neil wants to be sick.", 3.0)
        story.add_money(500)


func _tug(dt: float, ferry: Vector3, nick: Vector3) -> bool:
    var a = sm.get_active()
    var kane_wheel: bool = a == kane
    obj_text = "Kane: Tully's drop. The ferry terminal." if kane_wheel else "Neil: the police station. End this."
    obj_target = ferry if kane_wheel else nick
    obj_who = null
    if a.vehicle == van:
        if _dist(a, ferry) < 18.0 and kane_wheel:
            _result = "paid"
            return true
        if _dist(a, nick) < 18.0 and not kane_wheel:
            _result = "arrested"
            return true
    _flip_in -= dt
    if _flip_in <= 0.0 and not sm.busy:
        _flip_in = _rng.randf_range(20.0, 30.0)
        sm.glitch_switch(sm.index_of(neil if kane_wheel else kane))
    return false


func _pick() -> void:
    if not _carrying:
        _carrying = true
        say("Heavy. Whatever it is, it clinks.", 2.0)


func _drop() -> void:
    if _carrying:
        _carrying = false
        _loaded += 1


func outcome() -> void:
    if _result == "":
        _result = "arrested"
    story.set_flag("tully", _result)
