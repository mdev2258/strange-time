extends "res://scripts/missions/mission.gd"
## 2. The Anchor (Neil, then Kane). Dave and two mates start on Neil over a scraped
## bumper. Neil can't win. Kane steps out of the alley: the first switch, a
## whip-pan. Dave stares at Kane like he's seen a ghost. Then a pint: "Just the
## one, yeah, Neil?"

var gang: Array = []


func _init() -> void:
    title = "The Anchor"
    who = "neil"
    chain = true
    letter = "N"
    ko_fails = false


func start_pos() -> Vector3:
    return locs["pub"]


func run() -> void:
    sm.set_mode(sm.Mode.SOLO)
    kane.set_present(false)
    play_as(neil)
    if _dist(neil, locs["chippy"]) > 8.0:
        place(neil, locs["chippy"], locs["pub_yaw"] + PI * 0.5)
        park(car, locs["pub_parking"], locs["pub_parking_rot"])
    var dave = r.dave
    dave.global_position = car.global_position + Vector3(0, 0.5, 0) + (locs["pub_door"] - car.global_position).normalized() * 2.5
    dave.stay_down = true
    var mate1 = spawn_thug("Dave's mate", dave.global_position + Vector3(1.5, 0, 0.8), Color(0.25, 0.25, 0.28))
    var mate2 = spawn_thug("Dave's other mate", dave.global_position + Vector3(-1.2, 0, 1.2), Color(0.45, 0.12, 0.12))
    gang = [dave, mate1, mate2]
    for g in gang:
        g.face_towards(neil.global_position)

    await go(neil, dave, 6.0, "Head back to the car.")
    await line("Dave: \"Oi! That your motor? You've scraped mine, you muppet.\"", 4.0)
    await line("Neil: \"I... I don't think I did?\"", 2.5)
    await line("Dave: \"You calling me a liar?\"", 2.5)
    neil.min_health = 22.0
    for g in gang:
        g.fight()
    await until(func(): return neil.health <= 25.0 or _all_down(gang), "Stand up for yourself.", neil, dave,
            func(): neil.health = 24.0)

    # He's on the floor. Then a red jacket comes out of the alley.
    for g in gang:
        if not g.is_ko:
            g.set_mode(Npc.Mode.IDLE)
    neil.controls_enabled = false
    await line("Neil goes down. Dave pulls his foot back...", 2.5)
    kane.set_present(true)
    place(kane, locs["pub_alley"])
    kane.goal = neil.global_position + (locs["pub_alley"] - neil.global_position).normalized() * 1.6
    kane.goal_run = true
    await line("...and someone steps out of the alley.", 2.5)
    sm.set_mode(sm.Mode.BUDDY)
    kane.leader = null
    await wait(1.2)
    kane.goal = null
    neil.controls_enabled = true
    await sm.whip_switch(sm.index_of(kane))
    neil.health = neil.max_health
    for g in gang:
        if g.is_ko:
            g.revive()
        g.fight()
    await beat(gang, "Deal with them.", kane)

    # Dave gets up and looks at Kane properly.
    dave.revive()
    dave.set_mode(Npc.Mode.IDLE)
    dave.face_towards(kane.global_position)
    await line("Dave gets up slowly. He stares at Kane like he's seen a ghost.", 4.5)
    dave.walk_to(dave.global_position + (dave.global_position - kane.global_position).normalized() * 30.0, true)
    await line("Kane: \"Come on, mate. Let's get a pint.\"", 3.5)
    await go(kane, locs["pub_door"], 2.5, "Into The Anchor.")

    await fade_out()
    hud.advance_clock(40)
    place(neil, locs["pub_door"] + Vector3(0, 0, 0), locs["pub_yaw"])
    place(kane, locs["pub_door"] + Vector3(1.2, 0, 0), locs["pub_yaw"])
    await line("Neil orders two pints.", 3.0)
    await line("Barman: \"Just the one, yeah, Neil?\"", 3.5)
    await line("Kane's already in the corner booth with a glass.", 3.5)
    play_as(neil)
    await fade_in()
