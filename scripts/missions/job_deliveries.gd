extends "res://scripts/missions/m10_delivery_boy.gd"
## Odd job: a Hollis Local delivery round (Neil). Three random drops; doors get
## slammed by people Kane's hurt.


func _init() -> void:
    super._init()
    title = "Hollis deliveries"
    is_job = true
    letter = "H"


func _plan() -> void:
    _rng.randomize()
    var pool := ["Mrs Doyle", "Number 41", "Flat 6", "Mr Okafor", "The Hendersons", "Bernie", "Flat 3A"]
    pool.append_array(story.grudges)
    var names := []
    for i in range(3):
        var n: String = pool[_rng.randi() % pool.size()]
        if names.has(n):
            n = pool[i]
        names.append(n)
    for n in names:
        drops.append([Places.random_spot(locs["shop"], 120.0, 400.0, _rng), n])
    var customers: Array = story.flag("customers", [])
    for n in names:
        if not customers.has(n):
            customers.append(n)
    story.set_flag("customers", customers)
    pay = 20


func _slams(customer: String) -> bool:
    return story.holds_grudge(customer)
