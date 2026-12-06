extends "res://scripts/missions/m04_sparring.gd"
## Odd job: sparring with Kane behind the lock-ups, any time in Acts 2-3. Each
## session bumps Neil's punch up a notch (up to 24; Kane's is 30).


func _init() -> void:
    super._init()
    title = "Sparring"
    is_job = true
    chain = false
    letter = "S"


func _get_there() -> void:
    play_as(neil)
    # Kane's "waiting" for him. He's always waiting.
    kane.set_present(true)
    kane.teleport(locs["garages_xf"] * Vector3(1.5, 0.3, 3.0))
    if neil.vehicle != null:
        await get_out(neil, "Get out.  [E]")
