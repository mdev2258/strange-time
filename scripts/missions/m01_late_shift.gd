extends "res://scripts/missions/mission.gd"
## 1. Late Shift (Neil). Clock off at Hollis Local, drive down to Albert Road for a
## takeaway with the 30 mph limiter on. Teaches walking and driving.


func _init() -> void:
    title = "Late Shift"
    who = "neil"
    chain = true
    reward = 35
    letter = "N"


func start_pos() -> Vector3:
    return locs["shop"]


func run() -> void:
    sm.set_mode(sm.Mode.SOLO)
    kane.set_present(false)
    play_as(neil)
    place(neil, locs["shop_till"], locs["shop_yaw"])
    # Open on his face across the counter, not the back of his head against the fags.
    sm.rig.yaw = locs["shop_yaw"] + PI
    sm.rig.pitch = -0.2
    sm.rig.snap()
    park(car, locs["shop_parking"], locs["shop_parking_rot"])
    hud.clock_minutes = 22.0 * 60.0 + 58.0
    hud.show_who(5.0)
    await line("Hollis Local, Fratton Road. Two minutes left of another shift.", 4.5)
    await go(neil, locs["shop"], 2.5, "Clock off and head out to the car.")
    await get_in(neil, car, "Get in your car.  [E]")
    say("Neil never goes over 30. Never.", 7.0, "W / S to drive, A / D to steer, Space for the handbrake.")
    await drive(neil, locs["pub_parking"], 10.0, "Drive down to Albert Road for a takeaway. Park outside The Anchor.", car)
    await get_out(neil, "Park up and get out.  [E]")
    await go(neil, locs["chippy"], 2.5, "Grab your takeaway from %s." % Places.takeaway_name())
    await line("Chips, curry sauce. You eat them out of the paper, standing up.", 4.0)
