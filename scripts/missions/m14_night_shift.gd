extends "res://scripts/missions/mission.gd"
## 14. Night Shift (Neil). Work the till at Hollis Local. You get a forced blackout
## mid-shift...

var waiting = null
var served := 0


func _init() -> void:
    title = "Night Shift"
    who = "neil"
    letter = "H"
    reward = 0


func start_pos() -> Vector3:
    return locs["shop"]


func run() -> void:
    play_as(neil)
    hud.clock_minutes = 23.0 * 60.0 + 10.0
    await go(neil, locs["shop_till"], 1.0, "Get behind the till.")
    neil.face(locs["shop_yaw"])
    var till = spawn_item(locs["shop_till"] + (locs["shop_customer"] - locs["shop_till"]).normalized() * 0.7 + Vector3.UP * 0.85,
            Vector3(0.3, 0.1, 0.3), Color(0.1, 0.1, 0.1), func(_w): _serve())
    till.once = false
    var customers := ["Bloke with a pint of milk", "Woman buying scratchcards", "Lad with energy drinks"]
    for i in range(customers.size()):
        var c = spawn_ped(customers[i], locs["shop_inside"], i == 1, Color(0.3 + i * 0.15, 0.3, 0.35))
        c.walk_to(locs["shop_customer"])
        waiting = null
        await until(func(): return c.mode == Npc.Mode.IDLE, "Customer coming.", neil, null,
                func():
                    c.global_position = locs["shop_customer"]
                    c.goal = null
                    c.mode = Npc.Mode.IDLE)
        c.face_towards(neil.global_position)
        waiting = c
        var before := served
        await until(func(): return served > before, "Serve them.  [E at the till]", neil, till, func(): _serve())
        await line(["\"Just the milk, mate.\"", "\"And a lucky dip. Feeling lucky.\"", "\"You look knackered, mate.\""][i], 2.5)
        c.walk_to(locs["shop_inside"] + (locs["shop"] - locs["shop_inside"]) * 1.5)
        await wait(1.5)
        if i == 1:
            say("The clock over the door says 23:58. Then it says 23:58 again.", 4.0)
    await line("The strip light buzzes. The buzz gets louder.", 3.0)


func _serve() -> void:
    if waiting != null:
        waiting = null
        served += 1
        story.add_money(3, true)
