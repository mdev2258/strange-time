extends "res://scripts/missions/mission.gd"
## 21. The Locked Room (Neil). Kick the bedroom door in: you can now, because Neil's
## punch is as strong as Kane's (all that sparring). Inside, a room kept exactly as
## it was. Find four things.

var _hits := 0
var _items: Array = []


func _init() -> void:
    title = "The Locked Room"
    who = "either"
    letter = "N"


func start_pos() -> Vector3:
    return locs["napier_out"] * Vector3(-2.5, 0.3, -1.8)


func run() -> void:
    var napier: Transform3D = locs["napier_xf"]
    play_as(neil)
    r.set_door_open(false)
    await go(neil, napier * Vector3(-2.8, 0.3, 2.9), 1.3, "The bedroom door.")
    await line("Locked. It's always been locked. \"Leave that one.\"", 3.5)
    _hits = 0
    spawn_target(napier * Vector3(-2.8, 1.0, 3.75), func(dmg):
        if dmg >= 20.0:
            _hits += 1
            hud.damage_flash()
        else:
            say("It doesn't budge.", 1.5))
    await until(func(): return _hits >= 3, "Kick it in.  (Punch it)", neil, napier * Vector3(-2.8, 0.3, 3.4),
            func(): _hits = 3)
    r.set_door_open(true)
    story.set_flag("room_open")
    await line("It gives. Neil's as strong as Kane now. He always was.", 4.0)
    await line("Inside, a room kept exactly as it was.", 3.0)
    _items = [
        spawn_item(napier * Vector3(-4.1, 1.5, 5.0), Vector3(0.04, 0.3, 0.42), Color(0.85, 0.82, 0.7),
            func(_w): say("A photo. Two brothers at Fratton Park, scarves up.\nOne of them is you. The other one's in a red jacket.", 6.0)),
        spawn_item(napier * Vector3(-3.0, 0.62, 5.3), Vector3(0.15, 0.01, 0.1), Color(0.2, 0.3, 0.75),
            func(_w): say("A season ticket. DANNY KANE. Block G, Row 14.", 5.0)),
        spawn_item(napier * Vector3(-1.4, 0.75, 6.3), Vector3(0.3, 0.01, 0.4), Color(0.88, 0.86, 0.8),
            func(_w): say("A newspaper cutting: \"Southsea man, 27, dies in seafront crash.\"\nIt doesn't name the driver.", 6.0)),
        spawn_item(napier * Vector3(-1.15, 1.7, 4.2), Vector3(0.06, 0.12, 0.06), Color(0.55, 0.5, 0.4),
            func(_w): say("An empty coat hook.\nYou know exactly what used to hang there. You're wearing it.", 6.0)),
    ]
    await until(func():
            obj_target = _next_item()
            return obj_target == null,
        "Look round the room.  [E]", neil, null, func():
            var it = _next_item()
            if it != null:
                it.inspect(neil))
    await wait(2.0)
    await line("Danny.", 3.5)


func _next_item():
    for it in _items:
        if not it.get_meta("seen", false):
            return it
    return null


func outcome() -> void:
    story.set_flag("room_open")
