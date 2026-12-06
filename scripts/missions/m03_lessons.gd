extends "res://scripts/missions/mission.gd"
## 3. Lessons (both). Kane takes Neil out on the seafront. "Go on. Faster." Neil's
## capped at 30, so switch to Kane to drive. Look across: the passenger seat's
## empty, or Neil's asleep against the window. Kane drives like a lunatic but always
## brakes for one corner by the Castle, and won't say why. His driving brings the
## police; switch back to Neil to cruise past them.

var _braked_said := false
var _calm := 0.0


func _init() -> void:
    title = "Lessons"
    who = "neil"
    chain = true
    letter = "K"


func start_pos() -> Vector3:
    return locs["pub"]


func run() -> void:
    sm.set_mode(sm.Mode.BUDDY)
    neil.set_present(true)
    kane.set_present(true)
    play_as(neil)
    if neil.vehicle != car:
        park(car, locs["pub_parking"], locs["pub_parking_rot"])
        place(neil, locs["pub_door"], locs["pub_yaw"])
        place(kane, locs["pub_door"] + Vector3(1.3, 0, 0), locs["pub_yaw"])
    sm._apply_roles()
    hud.clock_minutes = 23.0 * 60.0 + 41.0
    await line("Kane: \"Fancy a drive? Seafront. Come on, you're driving.\"", 4.0)
    await get_in(neil, car, "Get in the car. Kane'll hop in.")
    await until(func(): return car.passenger == kane, "Wait for Kane.", neil, null, func(): seat(kane, car, "passenger"))

    var east := Places.esplanade_east()
    await drive(neil, east, 16.0, "Drive down to the seafront: Clarence Esplanade.", car)
    await line("Kane: \"Go on. Faster.\"", 2.5)
    await line("Neil: \"It's a thirty.\"", 2.2)
    await line("Kane: \"Shove over, then.\"", 2.5)
    await until(func(): return _active_is(kane) and kane.vehicle == car and kane.seat == "driver",
            "Switch to Kane and let him drive.  [Tab]", kane, null, func(): sm.whip_switch(sm.index_of(kane)))
    # Look across. Nobody there. (Second time, he's asleep against the window.)
    neil._visual.visible = false

    var west := Places.esplanade_west()
    var corner := Places.castle_corner()
    await until(func():
            _kane_drives(corner)
            return _dist(kane, west) < 25.0,
        "Floor it along the seafront, past the Castle, to Clarence Pier.", kane, west,
        func(): park(car, west, car.rotation.y))
    car.speed_cap = INF
    r.wanted.set_heat(2)
    await line("Sirens. Kane: \"Your turn, Neily. Nice and slow.\"", 3.5)
    neil._visual.visible = true
    neil.asleep = false
    await until(func(): return _active_is(neil) and neil.vehicle == car and neil.seat == "driver",
            "Switch back to Neil.  [Tab]", neil, null, func(): sm.whip_switch(sm.index_of(neil)))
    await line("Neil jolts awake at the wheel. When did he fall asleep?", 3.5)
    kane.asleep = false
    _calm = 0.0
    await until(func():
            var dt := get_process_delta_time()
            if neil.vehicle == car and speed_of(car) > 2.0 and car.forward_speed < neil.top_speed + 0.5:
                _calm += dt
            if _calm > 7.0 and r.wanted.heat > 0:
                _calm = 0.0
                r.wanted.set_heat(r.wanted.heat - 1)
            return r.wanted.heat == 0,
        "Cruise past the police. Nice and legal, under 30.", neil, null,
        func(): r.wanted.clear())
    await line("They don't even look twice at Neil. Nobody ever does.", 3.5)
    await line("Kane: \"Lock-ups. Orchard Road. I'll show you how to throw a punch.\"", 4.0)


## Kane's foot's flat to the floor everywhere except one corner.
func _kane_drives(corner: Vector3) -> void:
    if kane.vehicle != car:
        return
    var d := _dist(car, corner)
    if d < 55.0:
        car.speed_cap = 8.0
        if not _braked_said and car.forward_speed > 6.0:
            _braked_said = true
            say("Kane brakes hard for the corner by the Castle.\nHe doesn't say why.", 5.0)
    else:
        car.speed_cap = INF
    if car.forward_speed > 22.0 and r.wanted.heat == 0:
        r.wanted.set_heat(1)
