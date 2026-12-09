extends Node
## Wanted level ("heat"), 0-3. It belongs to the BODY, not the personality:
## Kane kicks off, you switch to Neil, and the police come for Neil.
## Police spawn around whoever's active, on the nearest road. Stay out of sight
## of them for long enough and the heat drops a level.

const PompeyMap := preload("res://scripts/pompey_map.gd")
const Police := preload("res://scripts/police.gd")
const Voice := preload("res://scripts/voice.gd")

const MAX_HEAT := 3
const LOSE_TIME := 12.0      # seconds unseen to drop one level
const SIGHT_RANGE := 35.0
## With no police about, crimes only add suspicion; it fades, and someone calls
## the police once it reaches CALL_IN. A punch-up is 1, knocking someone flying with
## the car is 2: one slip won't do it, a spree will.
const CALL_IN := 3.0
const SUSPICION_FADE := 1.0 / 25.0   # per second
## Once they're after you, a crime only adds heat if an officer is this close.
const WITNESS_RANGE := 30.0

var sm = null
var hud = null
var neil = null
var police_car = null
var locs: Dictionary = {}
var heat := 0
## Asked first when you're nicked; return true if you've handled it (a mission failing).
var bust_handler: Callable
## A mission that mustn't be interrupted by the law (the finale) turns this on.
var suppressed := false

var _police: Array = []
var suspicion := 0.0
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
    if _busy or suppressed:
        return
    var active = sm.get_active()
    var here: Vector3 = active.global_position
    if Vector2(here.x - where.x, here.z - where.z).length() > 30.0:
        return
    var before := heat
    if _cop_sees(where):
        heat = mini(heat + severity, MAX_HEAT)
        _unseen_time = 0.0
    elif heat == 0:
        suspicion += severity
        if suspicion >= CALL_IN:
            suspicion = 0.0
            heat = 1
            _unseen_time = 0.0
    if heat != before:
        hud.set_heat(heat)
        if before == 0:
            hud.show_message("Someone's called the police.", 3.0)


## Straight to a star, witnesses or not (nicking a police car).
func report_blatant(where: Vector3) -> void:
    if _busy or suppressed:
        return
    if heat == 0:
        set_heat(1)
        hud.show_message("Someone's called the police.", 3.0)
    elif _cop_sees(where):
        set_heat(heat + 1)


func _cop_sees(where: Vector3) -> bool:
    for p in _police:
        if is_instance_valid(p) and not p.is_down and p.global_position.distance_to(where) < WITNESS_RANGE:
            return true
    return false


func _process(delta: float) -> void:
    suspicion = maxf(suspicion - SUSPICION_FADE * delta, 0.0)
    if _busy or sm.busy:
        return
    var active = sm.get_active()

    # Nicking a police car is never a good look.
    if active.vehicle != null and active.vehicle == police_car:
        if not _police_car_flagged:
            _police_car_flagged = true
            report_blatant(active.global_position)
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
    # Somewhere on a real road 38-50 m away, so nobody spawns inside a house.
    var spot := PompeyMap.random_road_spot(Vector2(centre.x, centre.z), 38.0, 50.0, _rng)
    var p: Vector3
    if spot.is_empty():
        var angle := _rng.randf() * TAU
        var q := PompeyMap.nearest_road_point(Vector2(centre.x, centre.z) + Vector2(cos(angle), sin(angle)) * 45.0)
        p = Vector3(q.x, 0.5, q.y)
    else:
        p = Vector3(spot[0].x, 0.5, spot[0].y)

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
    if bust_handler.is_valid() and bust_handler.call(target):
        clear()
        return
    _busted(target)


## Heat gone, coppers gone.
func clear() -> void:
    _clear_police()
    heat = 0
    suspicion = 0.0
    _unseen_time = 0.0
    hud.set_heat(0)


## Missions: straight to this many stars.
func set_heat(level: int) -> void:
    heat = clampi(level, 0, MAX_HEAT)
    _unseen_time = 0.0
    hud.set_heat(heat)
    if heat == 0:
        _clear_police()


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
    Voice.say("Released without charge.\nThe custody sergeant kept calling you \"Mr Kane\".", 6.0)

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
        Voice.say("Sirens. Getting closer.\nWhy would they be after you?", 5.0)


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
