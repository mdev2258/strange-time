extends "res://scripts/missions/mission.gd"
## 16. The Overlap (Neil). Neil wakes up in Flat 2B with split knuckles, and his car's
## gone. (The old slice's car-theft mission, moved here.) Kev rings: he saw Neil
## "screaming at thin air outside The Anchor".


func _init() -> void:
    title = "The Overlap"
    who = "neil"
    letter = "N"


func start_pos() -> Vector3:
    return locs["napier_out"] * Vector3(-2.5, 0.3, -1.8)


func run() -> void:
    var napier: Transform3D = locs["napier_xf"]
    if car.driver != null:
        car.driver.leave_vehicle_quietly()
    if car.passenger != null:
        car.passenger.leave_vehicle_quietly()
    park(car, locs["garages_parking"], locs["garages_rot"])
    if sm.get_active() != neil:
        play_as(neil)
    await fade_out(0.5)
    place(neil, napier * Vector3(1.6, 0.3, 5.3), napier.basis.get_euler().y)
    hud.advance_clock(400)
    await fade_in(1.0)
    await line("Flat 2B. Morning. Your knuckles are split and bleeding.", 4.0)
    await line("You don't remember hitting anything.", 3.0)
    await go(neil, locs["napier_parking"], 4.0, "Go out to the car.")
    await line("The car's gone.", 2.5)
    await line("Phone. Kev: \"Saw you last night outside The Anchor. Screaming at thin air, you were.\"", 5.5)
    await line("Kev: \"Oh, and your motor's round the lock-ups on Orchard Road. Thought you'd want to know.\"", 5.0)
    await go(neil, car, 5.0, "Find your car. The lock-ups on Orchard Road.")
    await get_in(neil, car, "Get in.")
    await line("Kane's lighter's on the dashboard. Kane's smell is in the seats.", 4.0)
    await drive(neil, locs["napier_parking"], 9.0, "Drive it home. Carefully.", car)
