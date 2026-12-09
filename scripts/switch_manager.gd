extends Node
## Character switching. How Tab works changes as the story goes on:
##  - BUDDY (Act 1): the two of them stand side by side; Tab is a quick whip-pan
##    across. In a car you swap seats.
##  - SKY (Acts 2-3): GTA's sky cam. Pull up, pan across town, drop down on the
##    other one, wherever he is.
##  - MERGED (Act 4): one body. Tab does nothing; the other one only comes back in a
##    blackout, and he comes back exactly where you were standing.
##  - SOLO: Tab does nothing and there's nobody to black out into.
## Blackouts (involuntary): cut to black, lose some hours, wake up as the other one.
## They get more frequent every time one happens.

signal switched(character, how)
signal ko(character)

enum Mode { BUDDY, SKY, MERGED, SOLO }

var characters: Array = []
var active_index := 0
var rig = null
var hud = null
var busy := false
var mode := Mode.SKY
var can_switch := true            # missions turn Tab off for a bit
var tab_override := false         # a mission's using Tab for something else
var blackouts_enabled := false
var blackout_count := 0
var blackout_scale := 1.0         # Act 4: they come quicker

const SKY_HEIGHT := 80.0
const Audio := preload("res://scripts/audio.gd")
const TrainService := preload("res://scripts/train_service.gd")

var _blackout_timer := 0.0
var _sky_cam: Camera3D
var _tab_nag := 0.0


func start(chars: Array, camera_rig, the_hud, first_index := 0) -> void:
    characters = chars
    rig = camera_rig
    hud = the_hud
    _sky_cam = Camera3D.new()
    _sky_cam.fov = 70.0
    _sky_cam.far = 4500.0
    add_child(_sky_cam)
    for c in characters:
        c.camera_rig = rig
        c.knocked_out.connect(func(who): ko.emit(who))
    _apply(first_index)
    rig.snap()
    _reset_blackout_timer()


func get_active():
    return characters[active_index]


func get_other():
    return characters[(active_index + 1) % characters.size()]


func index_of(c) -> int:
    return characters.find(c)


func set_mode(m: int) -> void:
    mode = m
    _apply_roles()


func _process(delta: float) -> void:
    _tab_nag = maxf(_tab_nag - delta, 0.0)
    if busy:
        return
    if Input.is_action_just_pressed("switch_character") and not tab_override:
        if not can_switch:
            if _tab_nag <= 0.0:
                _tab_nag = 3.0
                hud.show_message("Not now.", 1.5)
        elif mode == Mode.BUDDY:
            whip_switch()
        elif mode == Mode.SKY:
            sky_switch()
        elif _tab_nag <= 0.0:
            _tab_nag = 4.0
            hud.show_message("There's nobody else.", 2.0)
        return
    if blackouts_enabled and mode != Mode.SOLO:
        _blackout_timer -= delta
        if _blackout_timer <= 0.0:
            blackout()


## Act 1: they're stood together, so just swing the camera across.
func whip_switch(to_index := -1) -> void:
    if busy or characters.size() < 2:
        return
    var idx := to_index if to_index >= 0 else (active_index + 1) % characters.size()
    var other = characters[idx]
    if not other.present:
        return
    busy = true
    var old = get_active()
    # In the same car: swap seats rather than climbing about.
    if old.vehicle != null and old.vehicle == other.vehicle:
        old.swap_seats()
        hud.switch_flash()
        _apply(idx)
        _wake_passenger(old)
        rig.snap()
        busy = false
        switched.emit(get_active(), "whip")
        return
    _sky_cam.global_transform = rig.camera.global_transform
    _sky_cam.make_current()
    var from: Transform3D = rig.camera.global_transform
    _apply(idx)
    rig.yaw = other.facing()
    rig.snap()
    await get_tree().physics_frame
    await get_tree().physics_frame
    var landing: Transform3D = rig.camera.global_transform
    hud.switch_flash()
    var tw := create_tween()
    tw.set_trans(Tween.TRANS_EXPO)
    tw.set_ease(Tween.EASE_IN_OUT)
    tw.tween_method(_set_sky_cam.bind(from, landing), 0.0, 1.0, 0.32)
    await tw.finished
    rig.camera.make_current()
    busy = false
    switched.emit(get_active(), "whip")


## Voluntary switch with the sky camera.
func sky_switch(to_index := -1) -> void:
    if busy or characters.size() < 2:
        return
    var idx := to_index if to_index >= 0 else (active_index + 1) % characters.size()
    if not characters[idx].present:
        return
    busy = true
    _set_controls(false)
    var from_pos := _follow_pos(characters[active_index])
    var to_pos := _follow_pos(characters[idx])

    _sky_cam.global_transform = rig.camera.global_transform
    _sky_cam.make_current()
    hud.switch_flash()

    await _tween_cam(_sky_cam.global_transform, _aerial(from_pos), 0.45)
    var pan_time := 0.55 + clampf(from_pos.distance_to(to_pos) / 300.0, 0.0, 0.6)
    await _tween_cam(_aerial(from_pos), _aerial(to_pos), pan_time)

    _apply(idx)
    rig.snap()
    # Let the spring arm settle so we know where the real camera ends up.
    await get_tree().physics_frame
    await get_tree().physics_frame
    var landing: Transform3D = rig.camera.global_transform
    await _tween_cam(_aerial(to_pos), landing, 0.45)

    rig.camera.make_current()
    _set_controls(true)
    busy = false
    switched.emit(get_active(), "manual")


## Sky cam up from you, across to `look_from` looking at `look_at`, hold, and back.
## Act 3's walk home uses it to show you what really happened.
func show_scene(look_from: Vector3, look_at: Vector3, hold: float, caption := "") -> void:
    while busy:
        await get_tree().process_frame
    busy = true
    _set_controls(false)
    var here := _follow_pos(get_active())
    _sky_cam.global_transform = rig.camera.global_transform
    _sky_cam.make_current()
    hud.switch_flash()
    await _tween_cam(_sky_cam.global_transform, _aerial(here), 0.4)
    await _tween_cam(_aerial(here), _aerial(look_at), 0.5 + clampf(here.distance_to(look_at) / 300.0, 0.0, 0.6))
    var view := Transform3D(Basis.looking_at(look_at - look_from, Vector3.UP), look_from)
    await _tween_cam(_aerial(look_at), view, 0.5)
    if caption != "":
        hud.show_message(caption, hold)
    await get_tree().create_timer(hold).timeout
    await _tween_cam(view, _aerial(look_at), 0.4)
    await _tween_cam(_aerial(look_at), _aerial(here), 0.5)
    await _tween_cam(_aerial(here), rig.camera.global_transform, 0.4)
    rig.camera.make_current()
    _set_controls(true)
    busy = false


## Involuntary switch. Pass a character index to force who you wake up as.
func blackout(target_index := -1, lose_minutes := -1) -> void:
    while busy:
        await get_tree().process_frame
    busy = true
    _set_controls(false)

    Audio.blackout()
    await hud.fade_to_black(0.35)
    hud.set_glitch(true)
    var idx := target_index
    if idx < 0:
        idx = (active_index + 1) % characters.size()
    if mode == Mode.MERGED:
        _take_over(characters[idx], get_active())
    _apply(idx)
    rig.snap()
    rig.camera.make_current()

    var lost := randi_range(47, 197) if lose_minutes < 0 else lose_minutes
    if lost > 0:
        hud.advance_clock(lost)
    blackout_count += 1
    await get_tree().create_timer(1.3).timeout
    hud.set_glitch(false)
    await hud.fade_from_black(0.9)
    if lost > 0:
        hud.show_message("You lost %dh %02dm." % [lost / 60, lost % 60], 3.5)

    _reset_blackout_timer()
    _set_controls(true)
    busy = false
    switched.emit(get_active(), "blackout")


## A snap with no fade, for the Act 3/4 tug of war: one frame you're one, then the other.
func glitch_switch(to_index := -1) -> void:
    while busy:
        await get_tree().process_frame
    busy = true
    var idx := to_index if to_index >= 0 else (active_index + 1) % characters.size()
    Audio.play("glitch", null, -4.0)
    hud.set_glitch(true)
    hud.switch_flash()
    if mode == Mode.MERGED:
        _take_over(characters[idx], get_active())
    _apply(idx)
    rig.snap()
    rig.camera.make_current()
    await get_tree().create_timer(0.25).timeout
    hud.set_glitch(false)
    busy = false
    switched.emit(get_active(), "glitch")


## Same body: the new one appears exactly where the old one was, in his seat if he
## was driving, and the old one goes.
func _take_over(new_c, old_c) -> void:
    if new_c == old_c:
        return
    new_c.set_present(true)
    if old_c.riding != null and TrainService.me != null:
        TrainService.me.hand_seat(old_c, new_c)
    elif old_c.vehicle != null:
        var car = old_c.vehicle
        var s: String = old_c.seat
        old_c.leave_vehicle_quietly()
        new_c.teleport(car.global_position)
        new_c.enter_vehicle(car, s)
    else:
        new_c.teleport(old_c.global_position, old_c.facing())
    new_c.health = old_c.health
    old_c.set_present(false)


func _apply(i: int) -> void:
    active_index = i
    for j in range(characters.size()):
        characters[j].is_active = (j == i)
    rig.character = characters[i]
    hud.set_character(characters[i])
    _apply_roles()


## In the buddy phase the other one tags along.
func _apply_roles() -> void:
    for j in range(characters.size()):
        var c = characters[j]
        if j == active_index:
            c.leader = null
            c.asleep = false
        else:
            c.leader = get_active() if mode == Mode.BUDDY and c.present else null


## Neil "wakes up" when you switch back to him from Kane's driving.
func _wake_passenger(c) -> void:
    c.asleep = false


func _set_controls(on: bool) -> void:
    for c in characters:
        c.controls_enabled = on


func _reset_blackout_timer() -> void:
    var base := maxf(150.0 - blackout_count * 15.0, 45.0) * blackout_scale
    _blackout_timer = randf_range(base * 0.7, base * 1.2)


func _follow_pos(c) -> Vector3:
    if c.vehicle != null:
        return c.vehicle.global_position
    return c.global_position


func _aerial(p: Vector3) -> Transform3D:
    var down := Basis.looking_at(Vector3.DOWN, Vector3.FORWARD)
    return Transform3D(down, p + Vector3.UP * SKY_HEIGHT)


func _tween_cam(a: Transform3D, b: Transform3D, duration: float) -> void:
    var tw := create_tween()
    tw.set_trans(Tween.TRANS_SINE)
    tw.set_ease(Tween.EASE_IN_OUT)
    tw.tween_method(_set_sky_cam.bind(a, b), 0.0, 1.0, duration)
    await tw.finished


func _set_sky_cam(t: float, a: Transform3D, b: Transform3D) -> void:
    _sky_cam.global_transform = a.interpolate_with(b, t)
