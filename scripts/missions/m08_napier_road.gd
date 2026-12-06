extends "res://scripts/missions/mission.gd"
## 8. Napier Road (both). Kane takes Neil to his "squat": Flat 2B, Napier Road, the
## same layout as Neil's old flat but damp and trashed. The second bedroom's locked.
## "Leave that one." A letter on the mat for "Mr Kane". The electric's paid by
## standing order, from Neil's account. Then Kane stops hanging around.

var _items: Array = []


func _init() -> void:
    title = "Napier Road"
    who = "neil"
    letter = "K"


func start_pos() -> Vector3:
    return locs["walmer_xf"] * Vector3(-2.5, 0.3, -1.6)


func run() -> void:
    var walmer: Transform3D = locs["walmer_xf"]
    var napier: Transform3D = locs["napier_xf"]
    play_as(neil)
    sm.set_mode(sm.Mode.BUDDY)
    kane.set_present(true)
    place(kane, walmer * Vector3(4.0, 0.3, -4.0))
    kane.leader = null
    kane.goal = neil.global_position + Vector3(1.0, 0, 0.5)
    await wait(2.5)
    sm._apply_roles()
    await line("Kane: \"Evicted? Ha! Come on. You can crash at mine.\"", 4.0)
    if _dist(car, neil) > 40.0:
        park(car, locs["home_parking"], locs["car_rot"])
    await get_in(neil, car, "Get in the car.")
    await until(func(): return car.passenger == kane, "Wait for Kane.", neil, null, func(): seat(kane, car, "passenger"))
    await drive(neil, locs["napier_parking"], 10.0, "Drive to Kane's place. Napier Road.", car)
    await get_out(neil)
    await go(neil, napier * Vector3(-1.5, 0.3, 2.0), 1.6, "Go in. Flat 2B.")
    await line("Flat 2B. The same layout as yours. Same stain on the floor. Damp, though.", 5.0)

    var letter_item = spawn_item(napier * Vector3(-2.3, 0.13, 0.7), Vector3(0.24, 0.02, 0.16), Color(0.95, 0.93, 0.85),
            func(_w): say("A letter on the mat. Addressed to \"Mr Kane\".\nKane's post, then.", 5.0))
    var bill = spawn_item(napier * Vector3(3.0, 1.03, 0.75), Vector3(0.21, 0.01, 0.3), Color(0.9, 0.9, 0.95),
            func(_w): say("The electric bill. Paid by standing order...\n...from your account? Must be a mistake.", 5.5))
    var door = spawn_item(napier * Vector3(-2.8, 1.0, 3.62), Vector3(0.1, 0.1, 0.05), Color(0.7, 0.65, 0.4),
            func(_w): _door())
    _items = [letter_item, bill, door]
    await until(func():
            var left := 0
            for it in _items:
                if not it.get_meta("seen", false):
                    left += 1
            obj_target = _next_item()
            return left == 0,
        "Have a look round.  (E to look at things)", neil, null,
        func():
            var it = _next_item()
            if it != null:
                it.inspect(neil))
    await line("Kane: \"Make yourself at home. I've got errands.\"", 3.5)
    kane.leader = null
    kane.goal = napier * Vector3(-2.5, 0.3, -6.0)
    await wait(3.0)
    sm.set_mode(sm.Mode.SKY)
    kane.goal = null
    kane.teleport(locs["garages"] + Vector3(0, 0.3, 0))
    await line("From now on Kane's off doing his own thing.\nPress Tab to check in on him.", 6.0)


func _next_item():
    for it in _items:
        if not it.get_meta("seen", false):
            return it
    return null


func _door() -> void:
    say("The second bedroom. Locked.", 2.5)
    await wait(2.0)
    say("Kane: \"Leave that one.\"", 3.0)


func outcome() -> void:
    story.set_flag("moved_in")
