extends "res://scripts/missions/mission.gd"
## Odd job: Kev's favours (Neil). Kev's lost his cat again. Kev keeps asking who you
## were talking to. He never sees anyone else.

const ASKS := [
    "Kev: \"Who was that with you the other night? Tall lad. Red jacket. Oh, wait. That was you.\"",
    "Kev: \"You were on the phone again last night. Through the wall. Didn't sound like a phone.\"",
    "Kev: \"Your mate not with you? The one you're always talking to?\"",
    "Kev: \"You should get some sleep, Neil. You were up till four, laughing.\"",
]


func _init() -> void:
    title = "Kev's cat"
    who = "neil"
    is_job = true
    letter = "£"
    reward = 10


func start_pos() -> Vector3:
    return locs["walmer_out"] * Vector3(-4.0, 0.3, -1.6)


func run() -> void:
    play_as(neil)
    _rng.randomize()
    var kev = spawn_ped("Kev", start_pos(), false, Color(0.5, 0.45, 0.3))
    kev.face_towards(neil.global_position)
    await line("Kev: \"Neil! Have you seen Tiddles? She's got out again.\"", 3.5)
    var spot := Places.pavement(Places.random_spot(start_pos(), 40.0, 110.0, _rng), 5.5)
    var cat = spawn_item(spot + Vector3.UP * 0.15, Vector3(0.22, 0.22, 0.45), Color(0.12, 0.1, 0.09),
            func(_w): say("Tiddles. Unimpressed.", 2.0))
    await inspect(cat, "Find Tiddles. Black cat, somewhere round the block.  [E]", neil)
    cat.visible = false
    await go(neil, kev, 2.8, "Take her back to Kev.")
    await line("Kev: \"Oh, you star. Here, have a tenner.\"", 3.0)
    var n: int = int(story.jobs_done.get(title, 0))
    await line(ASKS[n % ASKS.size()], 5.0)
