extends Node
## Wanted level ("heat"), 0-3. It belongs to the BODY, not the personality:
## Kane kicks off, you switch to Neil, and the police come for Neil.
## Police spawn around whoever's active, on the nearest road. Stay out of sight
## of them for long enough and the heat drops a level.

const Police := preload("res://scripts/police.gd")

const MAX_HEAT := 3
const LOSE_TIME := 12.0      # seconds unseen to drop one level
const SIGHT_RANGE := 35.0

var sm = null
var hud = null
var neil = null
var police_car = null
var locs: Dictionary = {}
var heat := 0

var _police: Array = []
var _unseen_time := 0.0
var _spawn_timer := 0.0
var _busy := false
var _police_car_flagged := false
var _neil_confused_shown := false
var _rng := RandomNumberGenerator.new()


func start(switcher, the_hud, the_neil, the_police_car, locations: Dictionary) -> void:
    add_to_group("wanted")
    sm = switcher
    hud = the_hud
    neil = the_neil
    police_car = the_police_car
    locs = locations
    _rng.randomize()
    sm.switched.connect(_on_switched)
    hud.set_heat(0)


func report_crime(severity: int, where: Vector3) -> void:
    if _busy:
        return
    var active = sm.get_active()
    var here: Vector3 = active.global_position
    if Vector2(here.x - where.x, here.z - where.z).length() > 30.0:
        return
    var before := heat
    heat = mini(heat + severity, MAX_HEAT)
    _unseen_time = 0.0
    if heat != before:
        hud.set_heat(heat)
        if before == 0:
            hud.show_message("Someone's called the police.", 3.0)


func _process(delta: float) -> void:
    if _busy or sm.busy:
        return
    var active = sm.get_active()

    # Nicking a police car is never a good look.
    if active.vehicle != null and active.vehicle == police_car:
        if not _police_car_flagged:
            _police_car_flagged = true
            report_crime(2, active.global_position)
    else:
        _police_car_flagged = false

    if heat == 0:
        return

    _prune()
    var centre := _follow_pos(active)

    # Keep enough officers around.
    _spawn_timer -= delta
    if _police.size() < heat * 2 and _spawn_timer <= 0.0:
        _spawn_timer = 1.5
        _spawn_officer(centre)

    # Bin any that have been left miles behind (they'll respawn closer).
    for p in _police.duplicate():
        var pos: Vector3 = p.global_position
        if pos.distance_to(centre) > 110.0:
            _police.erase(p)
            p.queue_free()

    var seen := false
    for p in _police:
        var pos: Vector3 = p.global_position
        if not p.is_down and pos.distance_to(centre) < SIGHT_RANGE:
            seen = true
            break
    if seen:
        _unseen_time = 0.0
    else:
        _unseen_time += delta
        if _unseen_time > LOSE_TIME:
            _unseen_time = 0.0
            heat -= 1
            hud.set_heat(heat)
            if heat == 0:
                _clear_police()
                hud.show_message("You've lost them.", 3.0)


func _spawn_officer(centre: Vector3) -> void:
    var angle := _rng.randf() * TAU
    var p := centre + Vector3(cos(angle), 0.0, sin(angle)) * _rng.randf_range(38.0, 50.0)
    # Snap onto the nearest road so nobody spawns inside a house.
    var road_x := roundf(p.x / 50.0) * 50.0
    var road_z := roundf(p.z / 50.0) * 50.0
    if absf(p.x - road_x) < absf(p.z - road_z):
        p.x = road_x + _rng.randf_range(-3.0, 3.0)
    else:
        p.z = road_z + _rng.randf_range(-3.0, 3.0)
    p.x = clampf(p.x, -100.0, 100.0)
    p.z = clampf(p.z, -100.0, 100.0)
    p.y = 0.5

    var cop = Police.new()
    cop.setup()
    cop.position = p
    cop.get_target = Callable(sm, "get_active")
    cop.arrested.connect(_on_arrested)
    get_parent().add_child(cop)
    _police.append(cop)


func _on_arrested(target) -> void:
    if _busy or target != sm.get_active():
        return
    _busted(target)


func _busted(target) -> void:
    _busy = true
    while sm.busy:
        await get_tree().process_frame
    if target != sm.get_active():
        _busy = false
        return
    sm.busy = true
    for c in sm.characters:
        c.controls_enabled = false

    hud.show_message("NICKED.", 2.0)
    await get_tree().create_timer(1.0).timeout
    await hud.fade_to_black(0.6)

    target.teleport(locs["station_spawn"])
    _clear_police()
    heat = 0
    hud.set_heat(0)
    sm.rig.snap()
    hud.advance_clock(_rng.randi_range(180, 300))
    await get_tree().create_timer(0.8).timeout
    await hud.fade_from_black(0.9)

    # The custody sergeant has the wrong name. Or does he.
    var other = sm.characters[(sm.index_of(target) + 1) % sm.characters.size()]
    hud.show_message("Released without charge.\nThe custody sergeant kept calling you \"%s\"." % other.display_name, 6.0)

    for c in sm.characters:
        c.controls_enabled = true
    sm.busy = false
    _busy = false


func _on_switched(character, _how) -> void:
    # Same body, same record. Officers re-appear round whoever you are now.
    _clear_police()
    _unseen_time = 0.0
    if heat > 0 and character == neil and not _neil_confused_shown:
        _neil_confused_shown = true
        hud.show_message("Sirens. Getting closer.\nWhy would they be after you?", 5.0)


func _clear_police() -> void:
    for p in _police:
        if is_instance_valid(p):
            p.queue_free()
    _police.clear()


func _prune() -> void:
    var alive: Array = []
    for p in _police:
        if is_instance_valid(p):
            alive.append(p)
    _police = alive


func _follow_pos(c) -> Vector3:
    if c.vehicle != null:
        return c.vehicle.global_position
    return c.global_position
