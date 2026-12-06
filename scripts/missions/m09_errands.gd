extends "res://scripts/missions/mission.gd"
## 9. Errands (Kane). Tully gives Kane a list of people who owe money round Albert
## Road. One runs, one has mates, and one pays straight away, white as a sheet:
## "I thought you were... sorry. Sorry." The wallet goes up, then Kane spends half
## of it in The Anchor.


func _init() -> void:
    title = "Errands"
    who = "kane"
    letter = "T"


func start_pos() -> Vector3:
    return locs["garages"]


func run() -> void:
    play_as(kane)
    _rng.seed = 909
    var xf: Transform3D = locs["garages_xf"]
    var tully = spawn_tully(xf * Vector3(3.0, 0.3, 6.5))
    tully.face_towards(kane.global_position)
    await line("Tully: \"Kane. Got a little list for you. Three names, round Albert Road.\"", 4.5)
    await line("Tully: \"They owe. Bring it back. Keep a bit for yourself, eh?\"", 4.0)
    var pub: Vector3 = locs["pub"]

    # Gary runs.
    var gary = spawn_ped("Gary", Places.pavement(Places.random_spot(pub, 70.0, 140.0, _rng), 4.5), false, Color(0.5, 0.2, 0.2),
            {"flee_speed": 6.2})
    gary.caught.connect(func(_g): gary.set_meta("caught", true))
    await go(kane, gary, 9.0, "Collect from Gary.  (1 / 3)")
    gary.flee()
    say("Gary legs it!", 2.0)
    await until(func(): return gary.get_meta("caught", false) or gary.is_ko, "Catch Gary.", kane, gary,
            func(): gary.set_meta("caught", true))
    gary.set_mode(Npc.Mode.IDLE)
    await line("Gary: \"All right! ALL RIGHT. Here. Take it.\"", 3.0)
    story.add_money(40)

    # Lee has mates.
    var lee_at := Places.pavement(Places.random_spot(pub, 60.0, 140.0, _rng), 4.5)
    var lee = spawn_thug("Lee", lee_at, Color(0.3, 0.3, 0.12))
    var crew := [lee, spawn_thug("Lee's mate", lee_at + Vector3(1.4, 0, 0.6)), spawn_thug("Lee's brother", lee_at + Vector3(-1.2, 0, 1.0), Color(0.2, 0.2, 0.2))]
    await go(kane, lee, 9.0, "Collect from Lee.  (2 / 3)")
    await line("Lee: \"Tully's errand boy, is it? Lads.\"", 2.5)
    for c in crew:
        c.fight()
    await beat(crew, "Sort them out.", kane)
    await line("Lee's wallet's in his back pocket. He's not using it.", 3.0)
    story.add_money(60)

    # Mick pays. Mick looks like he's seen a ghost.
    var mick = spawn_ped("Mick", Places.pavement(Places.random_spot(pub, 50.0, 120.0, _rng), 4.5), false, Color(0.3, 0.35, 0.4))
    await go(kane, mick, 3.5, "Collect from Mick.  (3 / 3)")
    mick.face_towards(kane.global_position)
    await line("Mick goes white as a sheet.", 2.5)
    await line("Mick: \"I thought you were... sorry. Sorry. Here. It's all there.\"", 4.5)
    story.add_money(50)
    mick.walk_to(mick.global_position + (mick.global_position - kane.global_position).normalized() * 25.0, true)

    await go(kane, locs["pub_door"], 3.0, "Thirsty work. The Anchor.")
    await line("Kane gets a round in. And another. And one for the barman.", 4.0)
    story.add_money(-75)


func outcome() -> void:
    story.set_flag("debtors", ["Gary", "Lee", "Mick"])
