extends "res://scripts/missions/mission.gd"
## 19. Walk Home (Neil). Walk back to Napier Road in the rain. Every press of Tab now
## snaps the sky-cam to a scene from earlier, replayed without Kane in it:
##  - outside The Anchor: Neil decking Dave on his own.
##  - in the car: Neil driving like a maniac, talking to an empty passenger seat.
##  - at the lock-ups: Neil shadowboxing alone while Tully's lads wet themselves laughing.
## Staged on the real locations, not a replay system.

var scenes: Array = []   # [camera from, look at, caption]
var _shown := 0
var _showing := false


func _init() -> void:
    title = "Walk Home"
    who = "neil"
    chain = true
    letter = "N"


func start_pos() -> Vector3:
    return locs["station_spawn"]


func run() -> void:
    weather("rain")
    if sm.get_active() != neil:
        play_as(neil)
    if _dist(neil, locs["station_spawn"]) > 20.0:
        place(neil, locs["station_spawn"], locs["police_car_rot"])
    sm.set_mode(sm.Mode.SKY)
    sm.tab_override = true
    _stage()
    var home: Vector3 = locs["napier_out"] * Vector3(-2.5, 0.3, -1.8)
    hint("Press Tab.", 3.0)
    await until(func():
            if Input.is_action_just_pressed("switch_character"):
                _next_scene()
            return _dist(neil, home) < 4.0 and not _showing,
        "Walk home to Napier Road.", neil, home, func():
            if _shown < scenes.size():
                _next_scene()
            else:
                neil.teleport(home))
    while _shown < scenes.size():
        await _next_scene()
    await line("Home. The flat's dark. The sofa's not empty.", 3.5)


func _next_scene() -> void:
    if _showing or _shown >= scenes.size():
        return
    _showing = true
    var s: Array = scenes[_shown]
    _shown += 1
    await sm.show_scene(_pos(s[0]), _pos(s[1]), 5.5, s[2])
    _showing = false


func _stage() -> void:
    var red: Color = r.Personalities.KANE["jacket_color"]
    # The Anchor: Neil, alone, flooring Dave.
    var door: Vector3 = locs["pub_door"] + Vector3(2.0, 0, 1.5)
    var n1 = spawn_double(false, door, red)
    var d1 = spawn_thug("_dave", door + Vector3(0.0, 0, 1.2), Color(0.18, 0.28, 0.6))
    n1.face_towards(d1.global_position)
    n1.set_mode(Npc.Mode.SHADOWBOX)
    d1.knock_down_now()
    scenes.append([door + Vector3(6.0, 3.0, 6.0), door + Vector3(0, 1.0, 0.6),
            "Outside The Anchor. Neil, decking Dave. On his own."])
    # The car: Neil at the wheel, nobody next to him.
    var start := Places.esplanade_east()
    var route := Places.seafront_route()
    var c = spawn_car("a02city", Color(0.66, 0.68, 0.7), start, 0.0, "KN19 NEL")
    if route.size() > 1:
        c.rotation.y = atan2(route[1].x - route[0].x, route[1].y - route[0].y)
    var n2 = spawn_double(false, start, red)
    n2.enter_vehicle(c, "driver")
    c.set_meta("locked", true)
    c.drive_route(route, 20.0)
    scenes.append([func(): return c.global_position + c.global_transform.basis.x * 3.5 + Vector3(0, 1.6, 0),
            c, "The seafront. Neil, driving like a maniac. Talking and laughing at the empty seat next to him."])
    # The lock-ups: shadowboxing, and Tully's lads in stitches.
    var xf: Transform3D = locs["garages_xf"]
    var spot: Vector3 = xf * Vector3(0, 0.3, 4.0)
    var n3 = spawn_double(false, spot, Color(0.36, 0.4, 0.46))
    n3.face(locs["garages_rot"])
    n3.set_mode(Npc.Mode.SHADOWBOX)
    for i in range(2):
        var lad = spawn_ped("_lad%d" % i, xf * Vector3(-4.4 + i, 0.3, 7.3), false, Color(0.15, 0.15, 0.17))
        lad.face_towards(spot)
    scenes.append([xf * Vector3(6.0, 3.0, -2.0), spot + Vector3(0, 1.0, 0),
            "The lock-ups. Neil, shadowboxing thin air. THAT's what they were laughing at."])
