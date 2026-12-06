extends "res://scripts/missions/mission.gd"
## 17. Gunwharf (Kane). Tully's job: torch a debt collector's car near Gunwharf.
## Petrol can, lighter, and a getaway with heat 3.

var _pour := 0.0


func _init() -> void:
    title = "Gunwharf"
    who = "kane"
    letter = "T"
    reward = 150


func start_pos() -> Vector3:
    return locs["garages"]


func run() -> void:
    play_as(kane)
    var xf: Transform3D = locs["garages_xf"]
    var tully = spawn_tully(xf * Vector3(3.0, 0.3, 6.5))
    tully.face_towards(kane.global_position)
    await line("Tully: \"Bloke called Rourke. Collects debts. Collects MY debts.\"", 4.0)
    await line("Tully: \"His motor's parked down Gunwharf. I want it gone.\"", 3.5)
    var can = spawn_item(xf * Vector3(7.5, 0.3, 4.0), Vector3(0.25, 0.35, 0.15), Color(0.8, 0.1, 0.08),
            func(_w): say("Petrol can. Full. There's a lighter in your pocket already.", 3.5))
    await inspect(can, "Grab the petrol can.  [E]", kane)
    spawn_car("saloon", Color(0.12, 0.12, 0.14), locs["garages_parking"], locs["garages_rot"])
    var spot := Places.pavement(Places.gunwharf(), 2.6)
    var target = spawn_car("suv", Color(0.08, 0.08, 0.1), spot, 0.0, "R0 URKE")
    target.set_meta("locked", true)
    await until(func(): return _dist(kane, target) < 14.0, "Find Rourke's black 4x4 at Gunwharf.", kane, target,
            func(): kane.teleport(target.global_position + Vector3(6, 0.3, 0)))
    await get_out(kane)
    _pour = 0.0
    await until(func():
            if _dist(kane, target) < 3.0 and kane.vehicle == null:
                _pour += get_process_delta_time()
            hud.set_status("Pouring  %d%%" % int(clampf(_pour / 3.0, 0.0, 1.0) * 100.0))
            return _pour >= 3.0,
        "Pour the petrol over it. Stand by the car.", kane, target, func(): _pour = 3.0)
    hud.set_status("")
    await line("Click.", 1.0)
    spawn_fire(target.global_position + Vector3(0, -0.3, 0), 1.2)
    r.wanted.set_heat(3)
    say("WHOOMPH.", 2.0)
    story.set_flag("cctv_spot", [spot.x, spot.y, spot.z])
    await until(func(): return r.wanted.heat == 0, "Get away. Lose the police.", kane, null, func(): r.wanted.clear())
    await line("Tully pays cash. Tully always pays cash.", 3.0)


func outcome() -> void:
    story.set_flag("torched")
