extends "res://scripts/missions/mission.gd"
## 4. Sparring (both, repeatable). Kane trains Neil behind the Orchard Road lock-ups.
## Tully's lads lean on the shutters and laugh. You assume it's because Neil's getting
## battered. Each session, Neil's punch gets a little better.

const LAUGHS := [
    "Tully's lad: \"Go on, son! Get him!\"",
    "Tully's lads are crying with laughter.",
    "Tully's lad: \"Best thing on telly, this.\"",
    "Tully's lad: \"Ref! REF!\" (they can barely stand up)",
    "Tully's lad films it on his phone.",
]

var _laugh_timer := 4.0
var _laugh_i := 0


func _init() -> void:
    title = "Sparring"
    who = "neil"
    chain = true
    letter = "K"


func start_pos() -> Vector3:
    return locs["garages"]


func _spot() -> Vector3:
    return locs["garages_xf"] * Vector3(0.0, 0.3, 4.0)


func run() -> void:
    await _get_there()
    var xf: Transform3D = locs["garages_xf"]
    var lad1 = spawn_ped("Tully's lad", xf * Vector3(-4.4, 0.3, 7.3), false, Color(0.15, 0.15, 0.17))
    var lad2 = spawn_ped("Tully's other lad", xf * Vector3(-3.4, 0.3, 7.4), false, Color(0.3, 0.3, 0.1))
    for l in [lad1, lad2]:
        l.face_towards(_spot())
    await go(neil, _spot(), 2.5, "Round the back of the lock-ups.", true)
    place(kane, _spot() + (xf.basis * Vector3(0, 0, 1.6)))
    kane.leader = null
    kane.spar_with = neil
    kane.spar_hits = 0
    neil.min_health = 30.0
    await line("Kane: \"Hands up. Elbows in. Now hit me.\"", 3.0)
    _laugh_timer = 4.0
    await until(func():
            obj_text = "Land eight punches on Kane.  (%d / 8)" % mini(kane.spar_hits, 8)
            _laugh(get_process_delta_time())
            return kane.spar_hits >= 8,
        "Land eight punches on Kane.", neil, kane, func(): kane.spar_hits = 8)
    kane.spar_with = null
    sm._apply_roles()
    story.neil_punch = minf(story.neil_punch + 3.0, 24.0)
    neil.punch_damage = story.neil_punch
    await line("Kane: \"Better. You're getting it.\"", 3.0)
    say("Neil's punch is getting stronger.", 3.5)
    await wait(1.0)
    await line("Tully's lads are in bits. Must be because Neil's getting battered.", 4.0)


func _get_there() -> void:
    sm.set_mode(sm.Mode.BUDDY)
    neil.set_present(true)
    kane.set_present(true)
    play_as(neil)
    sm._apply_roles()
    if neil.vehicle == car:
        await drive(neil, locs["garages"], 12.0, "Drive to the lock-ups on Orchard Road.", car)
        await get_out(neil, "Get out.  [E]")
    elif _dist(neil, locs["garages"]) > 30.0:
        place(neil, locs["garages"], locs["garages_rot"] + PI)
        place(kane, locs["garages"] + Vector3(1.4, 0, 0), locs["garages_rot"] + PI)


func _laugh(dt: float) -> void:
    _laugh_timer -= dt
    if _laugh_timer <= 0.0:
        _laugh_timer = _rng.randf_range(6.0, 9.0)
        say(LAUGHS[_laugh_i % LAUGHS.size()], 3.5)
        _laugh_i += 1
