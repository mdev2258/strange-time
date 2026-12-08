extends "res://scripts/missions/mission.gd"
## 7. Flood (Neil). The first blackout. Neil wakes up to the bath overflowing and
## the ceiling down in Kev's flat below. He doesn't remember running it. The
## landlord evicts him on the spot.


func _init() -> void:
    title = "Flood"
    who = "neil"
    reward = 0
    letter = "N"


func start_pos() -> Vector3:
    return locs["walmer_out"] * Vector3(-2.5, 0.3, -1.6)


func run() -> void:
    var flat: Transform3D = locs["walmer_xf"]
    sm.set_mode(sm.Mode.SOLO)
    kane.set_present(false)
    play_as(neil)
    await go(neil, flat * Vector3(-2.8, 0.3, 4.4), 1.3, "Long day. Go to bed.")
    await fade_out(0.8)
    hud.set_glitch(true)
    await wait(1.4)
    hud.set_glitch(false)
    hud.advance_clock(311)
    # Water everywhere, and a bath you don't remember running.
    var water := MeshInstance3D.new()
    var bm := BoxMesh.new()
    bm.size = Vector3(8.4, 0.04, 6.4)
    water.mesh = bm
    var wm := StandardMaterial3D.new()
    wm.albedo_color = Color(0.25, 0.35, 0.45, 0.55)
    wm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
    wm.roughness = 0.05
    wm.metallic = 0.3
    water.material_override = wm
    water.transform = Transform3D(flat.basis, flat * Vector3(0.0, 0.14, 3.5))
    r.main.add_child(water)
    keep(water)
    var bath = spawn_item(flat * Vector3(-1.55, 0.32, 5.2), Vector3(0.7, 0.55, 1.4), Color(0.92, 0.92, 0.9))
    place(neil, flat * Vector3(-2.2, 0.3, 4.3), flat.basis.get_euler().y)
    await fade_in(1.0)
    await line("Water. Everywhere. The bath's overflowing.", 3.5)
    await inspect(bath, "Turn the bath off.  [E]", neil)
    await line("You don't remember running it.", 3.5)
    var kev = spawn_ped("Kev", locs["walmer_out"] * Vector3(-2.5, 0.3, -1.6), false, Color(0.5, 0.45, 0.3))
    await line("Someone's hammering on the door.", 2.5)
    await go(neil, kev, 2.5, "Answer the door.")
    kev.face_towards(neil.global_position)
    await line("Kev: \"My ceiling's come down! It's in my kitchen, Neil! In my KITCHEN!\"", 4.5)
    var landlord = spawn_ped("Landlord", locs["walmer_out"] * Vector3(3.0, 0.3, -4.0), false, Color(0.2, 0.2, 0.3))
    landlord.walk_to(locs["walmer_out"] * Vector3(-1.0, 0.3, -1.8))
    await wait(2.0)
    landlord.face_towards(neil.global_position)
    await line("Landlord: \"That's it. I've had it with you. You're out. Tonight.\"", 4.5)
    await line("Kev: \"And keep the shouting down at night. Talking to yourself at all hours...\"", 4.5)
    await line("Neil's evicted. Everything he owns fits in the boot.", 4.0)


func outcome() -> void:
    story.set_flag("evicted")
