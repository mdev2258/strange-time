extends "res://scripts/missions/mission.gd"
## 22. Dave Talks (Neil). Dave panics and runs, so chase him down Albert Road. Catch
## him and he cracks. If you were nasty to Dave in free roam, he's harder to catch and
## won't say as much.


func _init() -> void:
    title = "Dave Talks"
    who = "either"
    letter = "D"


func start_pos() -> Vector3:
    return locs["pub"]


func run() -> void:
    play_as(neil)
    var dave = r.dave
    var nasty: bool = int(story.flag("dave_nasty", 0)) > 0
    dave.flee_speed = 6.6 if nasty else 5.8
    dave.stay_down = true
    dave.set_meta("caught", false)
    dave.caught.connect(func(_d): dave.set_meta("caught", true))
    await go(neil, dave, 10.0, "Find Dodgy Dave. The Anchor.")
    dave.face_towards(neil.global_position)
    await line("Dave sees the jacket and goes white.", 2.5)
    dave.get_target = func(): return neil
    dave.flee()
    await until(func(): return dave.get_meta("caught", false) or dave.is_ko, "Catch Dave.", neil, dave,
            func(): dave.set_meta("caught", true))
    if not dave.is_ko:
        dave.set_mode(Npc.Mode.IDLE)
    dave.face_towards(neil.global_position)
    if nasty:
        await line("Dave: \"Get off me! You're Danny's brother, all right? That's all I'm saying!\"", 4.5)
        await line("Dave: \"After what you did to me? Ask someone else.\"", 3.5)
    else:
        await line("Dave: \"All right! All right. You want to know? You're Danny's brother.\"", 4.5)
        await line("Dave: \"Danny Kane. Everyone just called him Kane.\"", 3.5)
        await line("Dave: \"You've been walking round in his jacket for two years, mate.\"", 4.0)
        await line("Dave: \"And Tully's been selling tickets to watch.\"", 4.0)
    dave.get_target = Callable()
    dave.flee_speed = 5.6
