extends Node
## Character switching.
##  - Voluntary (Tab): GTA-style sky cam. Pull up, pan across town, drop down.
##  - Involuntary (blackout): cut to black, lose some hours, wake up as the other one.
##    Blackouts get more frequent every time one happens.

signal switched(character, how)

var characters: Array = []
var active_index := 0
var rig = null
var hud = null
var busy := false
var blackouts_enabled := false
var blackout_count := 0

const SKY_HEIGHT := 80.0

var _blackout_timer := 0.0
var _sky_cam: Camera3D


func start(chars: Array, camera_rig, the_hud, first_index := 0) -> void:
    characters = chars
    rig = camera_rig
    hud = the_hud
    _sky_cam = Camera3D.new()
    _sky_cam.fov = 70.0
    _sky_cam.far = 600.0
    add_child(_sky_cam)
    for c in characters:
        c.camera_rig = rig
        c.knocked_out.connect(_on_knocked_out)
    _apply(first_index)
    rig.snap()
    _reset_blackout_timer()


func get_active():
    return characters[active_index]


func index_of(c) -> int:
    return characters.find(c)


func _process(delta: float) -> void:
    if busy:
        return
    if Input.is_action_just_pressed("switch_character"):
        sky_switch()
        return
    if blackouts_enabled:
        _blackout_timer -= delta
        if _blackout_timer <= 0.0:
            blackout()


## Voluntary switch with the sky camera.
func sky_switch() -> void:
    if busy or characters.size() < 2:
        return
    busy = true
    _set_controls(false)
    var to_index := (active_index + 1) % characters.size()
    var from_pos := _follow_pos(characters[active_index])
    var to_pos := _follow_pos(characters[to_index])

    _sky_cam.global_transform = rig.camera.global_transform
    _sky_cam.make_current()
    hud.switch_flash()

    await _tween_cam(_sky_cam.global_transform, _aerial(from_pos), 0.45)
    var pan_time := 0.55 + clampf(from_pos.distance_to(to_pos) / 300.0, 0.0, 0.6)
    await _tween_cam(_aerial(from_pos), _aerial(to_pos), pan_time)

    _apply(to_index)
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


## Involuntary switch. Pass a character index to force who you wake up as.
func blackout(target_index := -1) -> void:
    while busy:
        await get_tree().process_frame
    busy = true
    _set_controls(false)

    await hud.fade_to_black(0.35)
    hud.set_glitch(true)
    var idx := target_index
    if idx < 0:
        idx = (active_index + 1) % characters.size()
    _apply(idx)
    rig.snap()
    rig.camera.make_current()

    var lost := randi_range(47, 197)
    hud.advance_clock(lost)
    blackout_count += 1
    await get_tree().create_timer(1.3).timeout
    hud.set_glitch(false)
    await hud.fade_from_black(0.9)
    hud.show_message("You lost %dh %02dm." % [lost / 60, lost % 60], 3.5)

    _reset_blackout_timer()
    _set_controls(true)
    busy = false
    switched.emit(get_active(), "blackout")


func _apply(i: int) -> void:
    active_index = i
    for j in range(characters.size()):
        characters[j].is_active = (j == i)
    rig.character = characters[i]
    hud.set_character(characters[i])


func _set_controls(on: bool) -> void:
    for c in characters:
        c.controls_enabled = on


func _reset_blackout_timer() -> void:
    var base := maxf(150.0 - blackout_count * 15.0, 45.0)
    _blackout_timer = randf_range(base * 0.7, base * 1.2)


func _on_knocked_out(who) -> void:
    # Getting sparked out as one of them = waking up as the other.
    if who == get_active() and not busy:
        blackout()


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
