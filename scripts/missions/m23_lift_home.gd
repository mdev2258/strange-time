extends "res://scripts/missions/mission.gd"
## 23. Lift Home (Neil, then Kane). Pick Lou up after her shift. She tells him about
## Danny as you drive, but not who was driving. On Clarence Esplanade, a forced
## blackout: you're Kane, at the wheel, Lou beside you, no limiter. "Not again.
## Please, not again." It only ends if you slow down and stop.

const LOU_LINES := [
    "Lou: \"You know what day it is next week? Two years.\"",
    "Lou: \"He'd have hated you being like this. He'd have taken the mick out of you for a week.\"",
    "Lou: \"Mum still sets his place at Christmas.\"",
    "Lou: \"He made everyone go faster. Everything. Always faster.\"",
    "Lou: \"I'm not going to tell you who was driving, Neil. You know.\"",
]

var lou = null
var _talk := 0.0
var _said := 0
var _still_for := 0.0


func _init() -> void:
    title = "Lift Home"
    who = "either"
    letter = "L"


func start_pos() -> Vector3:
    return locs["napier_parking"]


func run() -> void:
    play_as(neil)
    if _dist(car, neil) > 30.0:
        park(car, locs["napier_parking"], locs["napier_parking_rot"])
    await get_in(neil, car, "Get in the car.")
    var work := Places.lou_work()
    lou = spawn_lou(Places.pavement(work, 4.5))
    await drive(neil, work, 12.0, "Pick Lou up from work. The health centre by Fratton station.", car)
    lou.follow(func(): return sm.get_active())
    await until(func(): return car.passenger == lou, "Wait for Lou.", null, null, func(): lou.enter_vehicle(car))
    await line("Lou: \"Seafront way, yeah? I like the seafront.\"", 3.0)
    var corner := Places.castle_corner()
    var east := Places.esplanade_east()
    _talk = 6.0
    await until(func():
            _chat(get_process_delta_time())
            return _dist(neil, east) < 30.0,
        "Take Lou home along the seafront. Clarence Esplanade.", neil, east, func(): park(car, east, car.rotation.y))
    var route := Places.seafront_route()
    var corner_d := Places.distance_along(route, corner)
    await until(func():
            _chat(get_process_delta_time())
            return Places.distance_along(route, car.global_position) > corner_d - 220.0,
        "Along the seafront, past the Castle.", neil, corner,
        func(): park(car, Places.along(route, corner_d - 210.0), car.rotation.y))
    # Kane. At the wheel. Doing seventy.
    await sm.blackout(sm.index_of(kane), 0)
    car.linear_velocity = car.global_transform.basis.z * 26.0
    await line("Lou: \"Not again. Please, not again.\"", 3.5)
    _still_for = 0.0
    await until(func():
            _still_for = _still_for + get_process_delta_time() if speed_of(car) < 0.6 else 0.0
            return _still_for > 1.5 and kane.vehicle == car,
        "Slow down. Stop the car.", kane, null, func(): stop_car(car))
    await line("Lou's crying. Kane's hands are shaking on the wheel, and he doesn't know why.", 5.0)
    await sm.blackout(sm.index_of(neil), 0)
    await line("Lou: \"Take me home, Neil. Slowly.\"", 3.5)


func _chat(dt: float) -> void:
    _talk -= dt
    if _talk <= 0.0 and _said < LOU_LINES.size() and car.passenger == lou:
        _talk = 9.0
        say(LOU_LINES[_said], 6.0)
        _said += 1
