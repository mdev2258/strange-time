extends "res://scripts/missions/mission.gd"
## 11. Matchday (Neil). Lou turns up with two tickets to Fratton Park. The ticket at
## the turnstile reads D. KANE. Afterwards, one of Dave's mates squares up to Neil in
## the pub. Neil's better than he was, but not enough. Get knocked out and you
## black out...

var lou = null
var _down := false


func _init() -> void:
    title = "Matchday"
    who = "neil"
    letter = "L"
    ko_fails = false


func start_pos() -> Vector3:
    return locs["napier_xf"] * Vector3(-2.5, 0.3, -1.8)


func run() -> void:
    play_as(neil)
    var napier: Transform3D = locs["napier_xf"]
    lou = spawn_lou(napier * Vector3(2.0, 0.3, -3.5))
    lou.face_towards(neil.global_position)
    await line("Lou: \"Neil! Look what I've got. Two for Fratton Park. Like old times.\"", 4.5)
    await line("Lou: \"You look awful. Are you sleeping?\"", 3.0)
    lou.follow(func(): return neil)
    if _dist(car, neil) > 40.0:
        park(car, locs["napier_parking"], locs["napier_parking_rot"])
    await get_in(neil, car, "Get in the car.")
    await until(func(): return car.passenger == lou, "Wait for Lou.", neil, null, func(): lou.enter_vehicle(car))
    var ground := Places.fratton_park()
    await drive(neil, ground, 16.0, "Drive to Fratton Park.", car)
    await get_out(neil)
    var gate := Places.pavement(ground, 5.0)
    await go(neil, gate, 3.0, "Through the turnstiles.", true)
    await line("The steward scans the ticket Lou gave you. It says D. KANE.", 4.5)
    await line("Lou: \"Don't. It's fine. They never check.\"", 3.5)
    await fade_out()
    hud.advance_clock(140)
    lou.set_mode(Npc.Mode.IDLE)
    lou.visible = false
    await line("Pompey 2, Plymouth 1. Lou cries at the second goal. You don't know why.", 5.0)
    place(neil, locs["pub_door"] + Vector3(0, 0, 0), locs["pub_yaw"])
    await line("Afterwards, The Anchor. Lou's gone home.", 3.0)
    await fade_in()
    var craig = spawn_thug("Craig", locs["pub_door"] + Vector3(2.5, 0, 1.5), Color(0.25, 0.25, 0.28),
            {"max_health": 400.0, "punch_damage": 14.0})
    craig.face_towards(neil.global_position)
    await line("Craig: \"You're him, aren't you? From outside here. Come on then.\"", 4.0)
    craig.fight()
    await until(func(): return _down,
        "Fight Craig.", neil, craig, func(): neil.take_hit(999.0, Vector3.FORWARD))


func on_ko(c) -> void:
    if c == neil:
        _down = true
