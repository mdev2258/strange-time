extends "res://scripts/missions/mission.gd"
## 15. The Till (Kane). ...and you're Kane, in the same shop, holding a balaclava.
## Empty the till and get away with heat 3.


func _init() -> void:
    title = "The Till"
    who = "kane"
    chain = true
    letter = "K"


func start_pos() -> Vector3:
    return locs["shop"]


func run() -> void:
    sm.set_mode(sm.Mode.SKY)
    kane.set_present(true)
    kane.teleport(locs["shop_customer"], locs["shop_yaw"] + PI)
    if neil.vehicle != null:
        neil.leave_vehicle_quietly()
    neil.teleport(locs["kane_spawn"])
    if sm.get_active() != kane:
        await sm.blackout(sm.index_of(kane), 2)
    await line("Kane. In Hollis Local. Holding a balaclava.", 3.5)
    await line("There's nobody behind the till. There's never anybody behind the till.", 4.0)
    var till = spawn_item(locs["shop_till"] + (locs["shop_customer"] - locs["shop_till"]).normalized() * 0.7 + Vector3.UP * 0.85,
            Vector3(0.3, 0.1, 0.3), Color(0.1, 0.1, 0.1))
    await inspect(till, "Empty the till.  [E]", kane)
    story.add_money(200)
    r.wanted.set_heat(3)
    say("The alarm goes. Of course it does.", 3.0)
    await until(func(): return r.wanted.heat == 0, "Get away. Lose the police.", kane, null, func(): r.wanted.clear())
    await line("Kane counts it. £200. Neil's wages for a fortnight.", 4.0)


func outcome() -> void:
    story.set_flag("robbed_hollis")
