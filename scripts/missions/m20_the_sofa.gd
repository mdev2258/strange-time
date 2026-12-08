extends "res://scripts/missions/mission.gd"
## 20. The Sofa (both). Kane's on the sofa in Flat 2B, smoking. Walk at him. Every
## time you try to grab or hit him, control snaps between the two of you, faster
## and faster, until the two of them are one. Neil is alone in the flat, and blue
## lights are flashing on the street below. Get out with heat 3.

var _flips := 0
var _next_flip := -1.0
var _merged := false
var _flipping := false


func _init() -> void:
    title = "The Sofa"
    who = "neil"
    chain = true
    letter = "K"


func start_pos() -> Vector3:
    return locs["napier_out"] * Vector3(-2.5, 0.3, -1.8)


func run() -> void:
    var napier: Transform3D = locs["napier_xf"]
    sm.set_mode(sm.Mode.SKY)
    sm.can_switch = false
    kane.set_present(true)
    play_as(neil)
    if _dist(neil, start_pos()) > 15.0:
        place(neil, start_pos(), napier.basis.get_euler().y + PI)
    # Kane, on the sofa, facing the telly.
    kane.teleport(napier * Vector3(2.0, 0.3, 5.5))
    # Feet on the floor in front of the cushion; the pose puts his backside on it.
    var sofa_local: Transform3D = locs.get("sofa_xf_napier", Transform3D(Basis(), Vector3(2.0, 0.35, 6.15)))
    var sofa := napier * sofa_local * Transform3D(Basis(), Vector3(0.0, -0.3, -0.17))
    kane.sit_down(sofa)
    await go(neil, napier * Vector3(-1.5, 0.3, 2.0), 1.6, "Go in.")
    await line("Kane's on the sofa. Smoking. Like he owns the place.", 3.5)
    await line("Kane: \"All right, Neily? Been somewhere nice?\"", 3.5)
    await line("Neil: \"They had you on camera. Except it wasn't you. It was me.\"", 4.5)
    await line("Kane: \"Sit down, mate.\"", 2.5)
    _flips = 0
    _next_flip = -1.0
    await until(_struggle, "Get him. Make him tell you.", neil, kane, func():
            _flips = 12
            _next_flip = 0.0)
    # One of them. Neil, in the red jacket, on his own.
    await _merge()
    r.wanted.set_heat(3)
    await line("Blue lights on the ceiling. Someone heard the shouting. Someone always hears the shouting.", 4.5)
    await until(func(): return r.wanted.heat == 0, "Get out. Lose the police.", neil, null, func(): r.wanted.clear())
    await line("Nobody's on the sofa when you get back. There's nobody anywhere.", 4.0)


## Get close and it snaps. Then it snaps on its own, quicker and quicker.
func _struggle() -> bool:
    if _flipping:
        return false
    var a = sm.get_active()
    var b = sm.get_other()
    if _next_flip < 0.0:
        if Vector2(a.global_position.x - b.global_position.x, a.global_position.z - b.global_position.z).length() < 1.7:
            _next_flip = 0.0
            kane.sit_down(null)
        return false
    _next_flip -= get_process_delta_time()
    if _next_flip > 0.0:
        return false
    if _flips >= 12:
        return true
    _flip()
    return false


func _flip() -> void:
    _flipping = true
    _flips += 1
    var b = sm.get_other()
    var a = sm.get_active()
    # The other one lunges at you, every time.
    b.face_towards(a.global_position)
    a.face_towards(b.global_position)
    await sm.glitch_switch()
    sm.get_active().controls_enabled = true
    _next_flip = maxf(1.4 - _flips * 0.12, 0.12)
    _flipping = false


func _merge() -> void:
    for i in range(4):
        hud.switch_flash()
        await wait(0.12)
    await fade_out(0.15)
    play_as(neil)
    kane.set_present(false)
    sm.set_mode(sm.Mode.MERGED)
    r.wear_the_jacket()
    await wait(0.6)
    await fade_in(0.4)
    await line("Neil is alone in the flat. He's wearing a red jacket.", 4.0)


func outcome() -> void:
    story.set_flag("merged")
