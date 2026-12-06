extends "res://scripts/missions/mission.gd"
## 12. Afters (Kane). ...and wake up as Kane outside the same pub, mid-fight. Win it,
## then lose the police.

var gang: Array = []


func _init() -> void:
    title = "Afters"
    who = "kane"
    chain = true
    letter = "K"
    reward = 0


func start_pos() -> Vector3:
    return locs["pub"]


func run() -> void:
    sm.set_mode(sm.Mode.SKY)
    kane.set_present(true)
    kane.teleport(locs["pub_door"] + Vector3(1.5, 0.1, 0.5))
    neil.teleport(locs["kane_spawn"])
    var at: Vector3 = locs["pub_door"]
    gang = [spawn_thug("Craig", at + Vector3(3.0, 0, 1.0), Color(0.25, 0.25, 0.28), {"max_health": 90.0}),
        spawn_thug("Craig's mate", at + Vector3(-2.0, 0, 2.0), Color(0.4, 0.3, 0.2)),
        spawn_thug("Another one", at + Vector3(0.5, 0, 3.0), Color(0.15, 0.2, 0.35))]
    if sm.get_active() != kane:
        await sm.blackout(sm.index_of(kane), 3)
    for g in gang:
        g.fight()
    say("Kane. Mid-fight. Knuckles already split.", 3.5)
    await beat(gang, "Finish it.", kane)
    r.wanted.set_heat(2)
    await line("Kane: \"Who's next?\"  Sirens. Someone's called the police.", 3.5)
    await until(func(): return r.wanted.heat == 0, "Lose the police.", kane, null, func(): r.wanted.clear())
