extends "res://scripts/missions/mission.gd"
## 18. Custody (Neil). Neil gets nicked on Winston Churchill Avenue. The sergeant
## doesn't bother asking about anyone else. On the monitor behind the desk: a CCTV
## still. Neil, in the red jacket, holding the petrol can. Alone. "Sign here, Mr Kane."

var _nicked := false


func _init() -> void:
    title = "Custody"
    who = "neil"
    letter = "N"
    allow_bust = true


func start_pos() -> Vector3:
    return locs["napier_out"] * Vector3(-2.5, 0.3, -1.8)


func run() -> void:
    if sm.get_active() != neil:
        play_as(neil)
    var police: Vector3 = locs["station_spawn"]
    var street := Places.pavement(Places.v3(Places.on_road("Winston Churchill Avenue", Vector2(police.x + 140.0, police.z))), 5.0)
    await fade_out()
    if neil.vehicle != null:
        neil.leave_vehicle_quietly()
    place(neil, street, 0.0)
    hud.advance_clock(260)
    await fade_in()
    await line("Winston Churchill Avenue. 4 am. You don't remember walking here.", 4.5)
    await line("You smell of petrol.", 2.5)
    r.wanted.set_heat(2)
    _nicked = false
    await until(func(): return _nicked, "...", neil, null, func(): _nicked = true)
    await fade_out(0.6)
    r.wanted.clear()
    place(neil, police, locs["police_car_rot"])
    hud.advance_clock(90)
    await fade_in(0.5)
    await line("Custody Sergeant: \"Name?\"", 2.5)
    await line("Neil: \"Neil. Look, it wasn't me. It was Kane. My mate. He—\"", 4.0)
    await line("Sergeant: \"Course it was.\" He doesn't write anything down.", 4.0)
    var still = await _still()
    hud.show_picture(still, "CAM 04   GUNWHARF RD   02:13")
    await line("On the monitor behind the desk: a CCTV still.", 3.5)
    await line("Neil. In a red jacket. Holding a petrol can. Alone.", 5.0)
    hud.show_picture(null)
    await line("Sergeant: \"Sign here, Mr Kane.\"", 4.0)
    weather("rain")
    await line("Released pending enquiries. It's raining.", 3.5)


func on_bust() -> void:
    _nicked = true


## Stage it at Gunwharf: Neil's body in Kane's jacket, the can, Rourke's 4x4.
func _still() -> Texture2D:
    var s = story.flag("cctv_spot", null)
    var at: Vector3 = Places.pavement(Places.gunwharf(), 2.6) if s == null else Vector3(s[0], s[1], s[2])
    var double = spawn_double(false, at + Vector3(1.8, 0.3, 0.0), r.Personalities.KANE["jacket_color"])
    double.face_towards(at)
    spawn_item(at + Vector3(1.4, 0.4, 0.3), Vector3(0.25, 0.35, 0.15), Color(0.8, 0.1, 0.08))
    spawn_car("suv", Color(0.08, 0.08, 0.1), at, 0.0, "R0 URKE")
    await wait(0.3)
    return await cctv_still(at + Vector3(7.0, 5.5, 6.0), at + Vector3(1.2, 0.8, 0.0))
