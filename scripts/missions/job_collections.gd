extends "res://scripts/missions/mission.gd"
## Odd job: collections for Tully (Kane). Pick a name off the list, then chase or
## fight. Some of the names are Neil's delivery customers.

func _init() -> void:
    title = "Collections"
    who = "kane"
    is_job = true
    letter = "C"
    reward = 0


func start_pos() -> Vector3:
    return locs["garages"]


func run() -> void:
    play_as(kane)
    _rng.randomize()
    var pool := ["Shane", "Big Col", "Debbie's fella", "Tony from the bookies"]
    pool.append_array(story.flag("customers", []))
    var debtor_name: String = pool[_rng.randi() % pool.size()]
    await line("Tully: \"%s. Owes me two hundred. Bring back what you can.\"" % debtor_name, 4.0)
    var at := Places.pavement(Places.random_spot(locs["pub"], 60.0, 220.0, _rng), 4.5)
    var runner := _rng.randf() < 0.5
    var d
    if runner:
        d = spawn_ped(debtor_name, at, false, Color(0.4, 0.3, 0.25), {"flee_speed": 6.0})
    else:
        d = spawn_thug(debtor_name, at, Color(0.3, 0.2, 0.2), {"max_health": 70.0})
    d.caught.connect(func(_x): d.set_meta("caught", true))
    await go(kane, d, 9.0, "Find %s." % debtor_name)
    if runner:
        d.flee()
        say("%s legs it." % debtor_name, 2.0)
        await until(func(): return d.get_meta("caught", false) or d.is_ko, "Catch them.", kane, d,
                func(): d.set_meta("caught", true))
        d.set_mode(Npc.Mode.IDLE)
    else:
        await line("%s: \"Tell Tully he can whistle.\"" % debtor_name, 2.5)
        d.fight()
        await beat([d], "Change their mind.", kane)
    var take := _rng.randi_range(40, 90)
    await line("%s hands it over. £%d." % [debtor_name, take], 3.0)
    story.add_money(take)
