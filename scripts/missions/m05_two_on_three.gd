extends "res://scripts/missions/mission.gd"
## 5. Two on Three (both). Dave's back with mates. A proper street brawl with both of
## you, snapping between them. Watch closely: nobody ever swings at whoever you're
## not playing. Win, and Kane says: "Told you, mate."

var gang: Array = []
var _downs := 0


func _init() -> void:
    title = "Two on Three"
    who = "neil"
    chain = true
    letter = "K"
    ko_fails = false


func start_pos() -> Vector3:
    return locs["garages"]


func run() -> void:
    sm.set_mode(sm.Mode.BUDDY)
    neil.set_present(true)
    kane.set_present(true)
    play_as(neil)
    sm._apply_roles()
    var xf: Transform3D = locs["garages_xf"]
    if _dist(neil, locs["garages"]) > 25.0:
        place(neil, xf * Vector3(0, 0.3, 4.0), locs["garages_rot"] + PI)
        place(kane, xf * Vector3(1.3, 0.3, 4.0), locs["garages_rot"] + PI)
    var road: Vector3 = xf * Vector3(0, 0.3, -12.0)
    var dave = r.dave
    dave.global_position = road + Vector3(0, 0.3, 0)
    dave.stay_down = true
    gang = [dave,
        spawn_thug("Dave's mate", road + Vector3(1.5, 0, 1.0), Color(0.25, 0.25, 0.28), {"max_health": 70.0}),
        spawn_thug("Dave's cousin", road + Vector3(-1.5, 0, 1.0), Color(0.12, 0.3, 0.15), {"max_health": 70.0})]
    dave.max_health = 90.0
    dave.revive()
    await line("Engines. Car doors. Dave's back, and he's brought family.", 3.5)
    await line("Dave: \"Not so brave without your little mate, are y... oh.\"", 3.5)
    for g in gang:
        g.fight()
    say("Two on three.", 5.0, "Tab to switch between them mid-fight.")
    await beat(gang, "Have it.", null)
    dave.max_health = 60.0
    await line("Kane: \"Told you, mate.\"", 3.0)
    await line("Neil's knuckles are bleeding. He doesn't remember landing that many.", 4.0)


func on_ko(c) -> void:
    if c != sm.get_active():
        return
    _downs += 1
    if _downs >= 4:
        fail("You both got battered.")
        return
    hint("%s's down. Tab!" % c.display_name, 2.5)
    c.health = c.max_health * 0.5
    sm.whip_switch()
