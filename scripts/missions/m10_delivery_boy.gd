extends "res://scripts/missions/mission.gd"
## 10. Delivery Boy (Neil). A Hollis Local delivery round: timed drops, and a meter
## for the eggs (they hate kerbs, crashes and handbrake turns). One customer is a man
## from Kane's errands. He slams the door on Neil. The wallet's short again.
## The odd job (job_deliveries.gd) is the same round with random drops.

var drops: Array = []          # [position, customer name]
var time_left := 0.0
var eggs := 0.0                # % broken
var pay := 0
var tips := 0


func _init() -> void:
    title = "Delivery Boy"
    who = "neil"
    letter = "H"


func start_pos() -> Vector3:
    return locs["shop"]


func _plan() -> void:
    _rng.seed = 1010
    var names := ["Mrs Doyle", "Number 41", "Mick", "Flat 6"]
    for n in names:
        drops.append([Places.random_spot(locs["shop"], 120.0, 380.0, _rng), n])
    pay = 30


func run() -> void:
    play_as(neil)
    _plan()
    park(car, locs["shop_parking"], locs["shop_parking_rot"])
    await go(neil, locs["shop_inside"], 2.5, "Pick up the deliveries at Hollis Local.")
    await line("Four bags. Eggs in every one. \"Don't break the eggs, Neil.\"", 4.0)
    await get_in(neil, car, "Get in the car.")
    time_left = 70.0 * drops.size()
    eggs = 0.0
    for i in range(drops.size()):
        var d: Array = drops[i]
        var at: Vector3 = d[0]
        await until(func():
                _tick(get_process_delta_time())
                return _active_is(neil) and _dist(neil, at) < 10.0 and speed_of(car) < 3.0 and neil.vehicle == car,
            "Deliver to %s.  (%d / %d)  Stop outside." % [d[1], i + 1, drops.size()], neil, at,
            func(): park(car, at, car.rotation.y))
        await _deliver(d[1])
    hud.set_status("")
    var total := pay + tips
    await line("Round done. £%d, eggs %d%% intact." % [total, int(100.0 - eggs)], 3.5)
    story.add_money(total)
    await wait(1.5)
    await line("It's still less than you had this morning. The wallet's always short.", 4.0)


func _deliver(customer: String) -> void:
    if _slams(customer):
        await line("%s opens the door, sees you, and slams it in your face." % customer, 4.0)
        await line("No tip. No payment either.", 2.5)
        pay -= 8
    else:
        var tip := 0 if eggs > 30.0 else 5
        tips += tip
        await line("%s: \"Ta, love.\"%s" % [customer, "  (+£%d tip)" % tip if tip > 0 else ""], 2.5)


## The man Kane shook down on Albert Road. The man whose tooth Kane's got.
func _slams(customer: String) -> bool:
    return customer == "Mick" or story.holds_grudge(customer)


func _tick(dt: float) -> void:
    time_left -= dt
    if car.jolt > 22.0 and neil.vehicle == car:
        eggs = minf(eggs + clampf((car.jolt - 22.0) / 18.0, 0.0, 25.0), 100.0)
    var bar := ""
    for k in range(10):
        bar += "■" if eggs < (k + 1) * 10.0 else "□"
    hud.set_status("Time  %d:%02d\nEggs  %s" % [maxi(int(time_left), 0) / 60, maxi(int(time_left), 0) % 60, bar])
    if time_left <= 0.0:
        fail("Too slow. The ice cream's melted.")
    elif eggs >= 100.0:
        fail("Every egg's broken.")
