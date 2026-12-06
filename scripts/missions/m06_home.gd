extends "res://scripts/missions/mission.gd"
## 6. Home (Neil). Drive home. Kane gets out on Albert Road: "See you tomorrow,
## Neily." Kev's on the doorstep at Walmer Road: "Who were you shouting at out
## there?" End of the slice.


func _init() -> void:
    title = "Home"
    who = "neil"
    chain = true
    letter = "N"


func start_pos() -> Vector3:
    return locs["garages"]


func run() -> void:
    sm.set_mode(sm.Mode.BUDDY)
    neil.set_present(true)
    kane.set_present(true)
    play_as(neil)
    sm._apply_roles()
    if _dist(car, neil) > 40.0:
        park(car, locs["garages_parking"], locs["garages_rot"])
    await get_in(neil, car, "Back to the car.")
    await until(func(): return car.passenger == kane, "Wait for Kane.", neil, null, func(): seat(kane, car, "passenger"))
    await drive(neil, locs["pub_parking"], 12.0, "Drop Kane off on Albert Road.", car)
    await until(func(): return speed_of(car) < 1.0, "Pull over.", neil, null, func(): stop_car(car))
    kane.exit_vehicle()
    kane.leader = null
    await line("Kane: \"See you tomorrow, Neily.\"", 3.0)
    kane.goal = locs["pub_alley"] + (locs["pub_alley"] - locs["pub"]).normalized() * 6.0
    await wait(3.5)
    kane.set_present(false)
    sm.set_mode(sm.Mode.SOLO)

    var walmer: Transform3D = locs["walmer_xf"]
    var kev = spawn_ped("Kev", walmer * Vector3(-4.0, 0.3, -1.0), false, Color(0.5, 0.45, 0.3))
    kev.face_towards(locs["home_parking"])
    await drive(neil, locs["home_parking"], 9.0, "Drive home to Walmer Road.", car)
    await get_out(neil)
    await go(neil, kev, 2.8, "Kev from next door's on the step.")
    kev.face_towards(neil.global_position)
    await line("Kev: \"You all right, Neil? Who were you shouting at out there?\"", 4.5)
    await line("Neil: \"...What?\"", 2.5)
    await line("Kev: \"In the car. Shouting and laughing. On your own.\"", 4.0)
    hud.show_title("END OF ACT ONE", "The Meeting", 5.0)
    await wait(4.0)
