extends "res://scripts/missions/mission.gd"
## 25. Clarence Esplanade (Neil and Kane). The finale. One last drive along the
## seafront, at night, in the rain, past the Castle. Same car, same route. No
## switching. The jacket's half red, half beige.
##  - Top speed creeps from Neil's 30 towards Kane's 76 on its own. Throttle is Kane.
##    The handbrake (Space) is Neil.
##  - Near the corner the flashback plays: you're in the passenger seat two years ago,
##    and the driver turns to look at you. It's Neil.
##  - Ending A, "Let him go": stop before the corner. Kane gets out of the passenger
##    side and walks the other way. One name: NEIL KANE.
##  - Ending B, "Keep him": take the corner flat out, and make it this time.
## No ending where he crashes.

var route := PackedVector2Array()
var corner_d := 0.0
var _flashed := false


func _init() -> void:
    title = "Clarence Esplanade"
    who = "either"
    letter = "?"
    no_police = true


func start_pos() -> Vector3:
    return Places.esplanade_east()


func run() -> void:
    route = Places.seafront_route()
    corner_d = Places.distance_along(route, Places.castle_corner())
    play_as(neil)
    sm.blackouts_enabled = false
    sm.can_switch = false
    neil.set_outfit(Color(0.62, 0.36, 0.28), r.Personalities.NEIL["trouser_color"])
    var start := Places.along(route, 4.0)
    var dir := Places.along(route, 12.0) - start
    park(car, start, atan2(dir.x, dir.z))
    hud.clock_minutes = 2.0 * 60.0 + 9.0
    weather("rain")
    await get_in(neil, car, "Get in the car.")
    await line("Clarence Esplanade. 2:13 am. Raining. It's always raining.", 4.0)
    say("Throttle is Kane. The handbrake is Neil.", 5.0)
    await until(func():
            var d := Places.distance_along(route, car.global_position)
            var t := clampf(d / maxf(corner_d - 150.0, 50.0), 0.0, 1.0)
            neil.top_speed = lerpf(13.4, 34.0, t)
            neil.drive_power = lerpf(0.6, 1.0, t)
            return d > corner_d - 150.0,
        "Drive. Past the Castle.", neil, Places.castle_corner(),
        func(): park(car, Places.along(route, corner_d - 145.0), car.rotation.y))
    await _flashback()
    await until(func():
            var d := Places.distance_along(route, car.global_position)
            if speed_of(car) < 0.6 and d < corner_d + 3.0:
                story.ending = "A"
                return true
            if d > corner_d + 35.0:
                story.ending = "B"
                return true
            return false,
        "Stop before the corner.  Or don't.", neil, Places.castle_corner(),
        func(): stop_car(car))
    if story.ending == "A":
        await _let_him_go()
    else:
        await _keep_him()


## Two years ago. Passenger seat. The driver turns to look at you.
func _flashback() -> void:
    var keep_v: Vector3 = car.linear_velocity
    var keep_xf: Transform3D = car.global_transform
    await fade_out(0.4)
    car.freeze = true
    var then = spawn_car("a02city", Color(0.15, 0.2, 0.35), Places.along(route, corner_d - 140.0), car.rotation.y, "DK17 NNY")
    var driver = spawn_double(false, then.global_position, r.Personalities.NEIL["jacket_color"])
    driver.enter_vehicle(then, "driver")
    then.set_meta("locked", true)
    then.drive_route(_route_from(corner_d - 140.0), 22.0)
    then.linear_velocity = then.global_transform.basis.z * 20.0
    var cam := Camera3D.new()
    cam.fov = 75.0
    then.add_child(cam)
    var seat_xf: Transform3D = then.seat_transform("passenger")
    cam.position = seat_xf.origin + Vector3(0, 0.75, 0.05)
    cam.rotation = Vector3(0, PI, 0)      # cameras look down -Z; the car faces +Z
    cam.make_current()
    hud.set_glitch(true)
    await wait(0.3)
    hud.set_glitch(false)
    await fade_in(0.5)
    await line("Two years ago. Same road. Same rain. You're in the passenger seat.", 3.5)
    await line("Danny: \"Go on. Faster.\"", 2.5)
    var tw := create_tween()
    tw.tween_property(cam, "rotation:y", PI + 1.2, 1.2)
    await wait(1.4)
    await line("The driver turns to look at you.", 2.5)
    await line("It's Neil.", 3.5)
    await fade_out(0.3)
    sm.rig.camera.make_current()
    then.stop_autopilot()
    driver.vehicle = null
    then.queue_free()
    car.freeze = false
    car.global_transform = keep_xf
    car.linear_velocity = keep_v
    await fade_in(0.5)


func _route_from(metres: float) -> PackedVector2Array:
    var out := PackedVector2Array()
    var run := 0.0
    var p0 := Places.along(route, metres)
    out.append(Vector2(p0.x, p0.z))
    for i in range(route.size() - 1):
        run += route[i].distance_to(route[i + 1])
        if run > metres:
            out.append(route[i + 1])
    return out


func _let_him_go() -> void:
    await line("Neil stops the car.", 2.5)
    neil.exit_vehicle()
    kane.set_present(true)
    kane.teleport(car.global_position + car.global_transform.basis.x * 2.0 + Vector3.UP * 0.3)
    kane.leader = null
    kane.goal = Places.along(route, maxf(Places.distance_along(route, car.global_position) - 120.0, 0.0))
    sm.can_switch = false
    await line("Kane gets out of the passenger side.", 3.0)
    await line("He doesn't look back. He walks off down the prom, the way you came.", 4.5)
    await wait(3.0)
    await line("Neil walks to the sea wall and watches the Isle of Wight lights for a long time.", 5.0)
    kane.set_present(false)
    hud.name_override = "NEIL KANE"
    hud.set_character(neil)
    hud.show_title("NEIL KANE", "Let him go.", 7.0, Color(0.95, 0.95, 0.95))
    await wait(6.0)


func _keep_him() -> void:
    await line("You take the corner flat out. You make it. This time.", 4.0)
    await line("Kane: \"Told you, mate.\"", 3.0)
    hud.show_title("KANE", "Keep him.", 7.0, Color(0.85, 0.2, 0.18))
    await wait(6.0)


func outcome() -> void:
    if story.ending == "":
        story.ending = "A"
    neil.set_outfit(r.Personalities.NEIL["jacket_color"], r.Personalities.NEIL["trouser_color"])
    car.freeze = false
