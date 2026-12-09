extends CharacterBody3D
## Everyone in the story who isn't Neil or Kane: Dodgy Dave and his mates, Tully and
## his lads, Lou, Kev, the people on Tully's list, and the "puppets" in the staged
## flashbacks. One script, a few modes.
##
## Like everyone else in Portsmouth, they only ever see whoever you're playing:
## get_target defaults to the active character, so nobody ever swings at the other one.

const Humanoid := preload("res://scripts/humanoid.gd")
const PompeyMap := preload("res://scripts/pompey_map.gd")
const Audio := preload("res://scripts/audio.gd")
const NpcUtil := preload("res://scripts/npc_util.gd")
const Voice := preload("res://scripts/voice.gd")

signal knocked_out(who)
signal caught(who)
signal arrived(who)

enum Mode { IDLE, FIGHT, FLEE, WALK, FOLLOW, SHADOWBOX }

## Set by main: returns whoever you're playing.
static var active_getter: Callable
## Set by main: called with the name of anyone Kane knocks out (grudges).
static var grudge_hook: Callable

var display_name := ""
var max_health := 60.0
var health := 60.0
var punch_damage := 9.0
var punch_cooldown := 1.1
var run_speed := 3.4
var flee_speed := 5.6
var walk_speed := 1.3
var mode := Mode.IDLE
var is_ko := false
var get_target: Callable          # who to fight / run from / follow; defaults to you
var goal = null                   # WALK: Vector3
var stay_down := true             # out for the count, or back up after a while
var vehicle = null
var seat := ""
var asleep := false
var catch_range := 1.5            # FLEE: this close and you've caught them
var times_knocked := 0

var _gravity: float = ProjectSettings.get_setting("physics/3d/default_gravity")
var _cooldown := 0.0
var _visual: Node3D
var _parts: Dictionary = {}
var _label: Label3D
var _flee_point := Vector3.ZERO
var _flee_timer := 0.0
var _stuck := 0.0
var _down_timer := 0.0
var _collision: CollisionShape3D


## look: {person, jacket, trousers, hair, female, beard, label (bool)}
func setup(npc_name: String, look := {}, stats := {}) -> void:
    display_name = npc_name
    name = npc_name.replace(" ", "")
    for k in stats:
        set(k, stats[k])
    health = max_health
    add_to_group("story_npcs")
    collision_layer = NpcUtil.LAYER_NPC
    collision_mask = NpcUtil.LAYER_WORLD
    _collision = CollisionShape3D.new()
    var capsule := CapsuleShape3D.new()
    capsule.radius = 0.33
    capsule.height = 1.8
    _collision.shape = capsule
    _collision.position.y = 0.9
    add_child(_collision)

    var female: bool = look.get("female", false)
    var opts := {
        "body": "female" if female else "male",
        "hair_style": look.get("hair_style", "Hair_Long" if female else "Hair_Buzzed"),
        "beard": look.get("beard", false),
        "light_skin": look.get("light_skin", true),
        "shoes": look.get("shoes", Color(0.08, 0.07, 0.07)),
    }
    if look.has("person"):
        opts["person"] = look["person"]
    _parts = Humanoid.build(self, look.get("jacket", Color(0.3, 0.3, 0.32)), look.get("trousers", Color(0.15, 0.15, 0.18)),
            look.get("hair", Color(0.2, 0.14, 0.09)), opts)
    _visual = _parts["root"]

    if look.get("label", false):
        _label = Label3D.new()
        _label.text = display_name
        _label.position.y = 2.25
        _label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
        _label.font_size = 48
        _label.pixel_size = 0.006
        _label.outline_size = 8
        add_child(_label)
    set_mode(mode)


func set_mode(m: int) -> void:
    mode = m
    if m == Mode.FIGHT and not is_ko:
        add_to_group("hostiles")
    else:
        remove_from_group("hostiles")
    if is_ko:
        remove_from_group("damageable")
    else:
        add_to_group("damageable")
    if m == Mode.FLEE:
        _flee_timer = 0.0


func fight() -> void:
    if mode != Mode.FIGHT and not display_name.begins_with("_"):
        Voice.bark("thug_fight", self, display_name)
    set_mode(Mode.FIGHT)


func flee() -> void:
    set_mode(Mode.FLEE)


func walk_to(p: Vector3, run := false) -> void:
    goal = p
    set_mode(Mode.WALK)
    set_meta("run", run)


func follow(target: Callable) -> void:
    get_target = target
    set_mode(Mode.FOLLOW)


func facing() -> float:
    return _visual.rotation.y


func face_towards(p: Vector3) -> void:
    var to := p - global_position
    _visual.rotation.y = atan2(-to.x, -to.z)


func face(yaw: float) -> void:
    _visual.rotation.y = yaw


func punch_anim() -> void:
    Humanoid.punch(_parts)
    Audio.play("swing", global_position + Vector3.UP, -6.0)


## Back on their feet, full health (missions reuse people).
func revive() -> void:
    if is_ko:
        Humanoid.get_up(_parts)
    is_ko = false
    health = max_health
    collision_layer = NpcUtil.LAYER_NPC
    if _label != null:
        _label.text = display_name
    set_mode(mode)


func knock_down_now() -> void:
    _knock_out()


func _target():
    if get_target.is_valid():
        return get_target.call()
    if active_getter.is_valid():
        return active_getter.call()
    return null


func _physics_process(delta: float) -> void:
    _cooldown = maxf(_cooldown - delta, 0.0)
    if vehicle != null:
        global_position = vehicle.global_position
        var xf: Transform3D = vehicle.global_transform * vehicle.seat_transform(seat)
        if asleep:
            xf.basis = xf.basis * Basis(Vector3(0, 0, 1), -0.22)
        _visual.global_transform = Transform3D(xf.basis * Basis(Vector3.UP, PI), xf.origin)
        if mode == Mode.FOLLOW and seat == "passenger":
            var t = _target()
            if t != null and t.vehicle != vehicle and vehicle.linear_velocity.length() < 2.0:
                exit_vehicle()
        return
    if not is_on_floor():
        velocity.y -= _gravity * delta

    if is_ko:
        if not stay_down:
            _down_timer -= delta
            if _down_timer <= 0.0:
                revive()
        velocity.x = lerpf(velocity.x, 0.0, 1.0 - exp(-3.0 * delta))
        velocity.z = lerpf(velocity.z, 0.0, 1.0 - exp(-3.0 * delta))
        move_and_slide()
        return

    var dir := Vector3.ZERO
    var speed := 0.0
    var target = _target()
    match mode:
        Mode.FIGHT:
            if target != null and target.vehicle == null:
                var to := _flat(target.global_position - global_position)
                var d := to.length()
                if d < 40.0 and d > 0.01:
                    _turn_to(to, delta)
                    if d > 1.3:
                        dir = to / d
                        speed = run_speed
                    elif _cooldown <= 0.0:
                        _cooldown = punch_cooldown
                        Humanoid.punch(_parts)
                        Audio.play("swing", global_position + Vector3.UP, -6.0)
                        target.take_hit(punch_damage, to / d)
        Mode.FLEE:
            if target != null:
                var chaser: Vector3 = target.global_position
                var away := _flat(global_position - chaser)
                if away.length() < catch_range:
                    caught.emit(self)
                _flee_timer -= delta
                if _flee_timer <= 0.0 or _flat(_flee_point - global_position).length() < 2.0:
                    _pick_flee_point(chaser)
                dir = _flat(_flee_point - global_position).normalized()
                speed = flee_speed
                var moving := _flat(velocity).length()
                _stuck = _stuck + delta if moving < 1.0 else 0.0
                if _stuck > 0.8:
                    _stuck = 0.0
                    _pick_flee_point(chaser, true)
        Mode.WALK:
            if goal != null:
                var to := _flat(goal - global_position)
                if to.length() < 0.6:
                    goal = null
                    mode = Mode.IDLE
                    arrived.emit(self)
                else:
                    dir = to.normalized()
                    speed = flee_speed if get_meta("run", false) else walk_speed
        Mode.FOLLOW:
            if target != null:
                if target.vehicle != null:
                    var car = target.vehicle
                    var to := _flat(car.global_position - global_position)
                    if car.passenger == null and (to.length() < 3.0 or to.length() > 45.0):
                        enter_vehicle(car, "passenger")
                        return
                    dir = to.normalized()
                    speed = flee_speed
                else:
                    var to := _flat(target.global_position - global_position)
                    if to.length() > 60.0:
                        global_position = target.global_position + Vector3(1.5, 0.3, 1.5)
                    elif to.length() > 1.8:
                        dir = to.normalized()
                        speed = clampf(to.length(), walk_speed, flee_speed)
        Mode.SHADOWBOX:
            if _cooldown <= 0.0:
                _cooldown = randf_range(0.35, 0.8)
                Humanoid.punch(_parts)
                Audio.play("swing", global_position + Vector3.UP, -6.0)

    var blend := 1.0 - exp(-8.0 * delta)
    velocity.x = lerpf(velocity.x, dir.x * speed, blend)
    velocity.z = lerpf(velocity.z, dir.z * speed, blend)
    if dir.length() > 0.1:
        _turn_to(dir, delta)
    move_and_slide()
    Humanoid.animate(_parts, _flat(velocity).length(), delta)


func _turn_to(dir: Vector3, delta: float) -> void:
    _visual.rotation.y = lerp_angle(_visual.rotation.y, atan2(-dir.x, -dir.z), 1.0 - exp(-10.0 * delta))


## Somewhere down the road, away from whoever's after us.
func _pick_flee_point(chaser: Vector3, sideways := false) -> void:
    _flee_timer = 1.2
    var away := _flat(global_position - chaser)
    if away.length() < 0.1:
        away = Vector3.RIGHT
    away = away.normalized()
    if sideways:
        away = away.rotated(Vector3.UP, (PI * 0.5) * (1.0 if randf() < 0.5 else -1.0))
    var ahead := global_position + away * 14.0
    var q := PompeyMap.nearest_road_point(Vector2(ahead.x, ahead.z))
    _flee_point = Vector3(q.x, global_position.y, q.y)
    # Not back past them.
    if _flat(_flee_point - chaser).length() < _flat(global_position - chaser).length():
        _flee_point = ahead


func take_hit(damage: float, from_dir: Vector3) -> void:
    if is_ko:
        return
    health -= damage
    velocity += from_dir * 6.0 + Vector3.UP * 2.0
    Humanoid.hit(_parts)
    Audio.play("hit", global_position + Vector3.UP)
    if health <= 0.0:
        _knock_out()
        var who = active_getter.call() if active_getter.is_valid() else null
        if who != null and who.display_name == "Kane":
            if grudge_hook.is_valid():
                grudge_hook.call(display_name)
            if randf() < 0.6:
                Voice.bark("kane_punch", who, "kane")
    elif mode == Mode.IDLE and has_meta("fights_back"):
        fight()


func _knock_out() -> void:
    is_ko = true
    times_knocked += 1
    remove_from_group("damageable")
    remove_from_group("hostiles")
    collision_layer = 0
    _down_timer = 25.0
    if _label != null:
        _label.text = display_name + " (sparko)"
    Humanoid.knock_down(_parts)
    Audio.play("fall", global_position)
    knocked_out.emit(self)


func enter_vehicle(car, which := "passenger") -> void:
    vehicle = car
    seat = which
    if which == "passenger":
        car.passenger = self
    _collision.disabled = true
    Humanoid.sit(_parts, true)


func exit_vehicle() -> void:
    if vehicle == null:
        return
    var car = vehicle
    if car.passenger == self:
        car.passenger = null
    var side: Vector3 = car.global_transform.basis.x * (1.0 if seat == "passenger" else -1.0)
    global_position = car.global_position + side * 2.0 + Vector3.UP * 0.4
    vehicle = null
    seat = ""
    asleep = false
    _collision.disabled = false
    Humanoid.sit(_parts, false)
    _visual.transform = Transform3D(Basis(Vector3.UP, _visual.global_rotation.y), Vector3.ZERO)
    velocity = Vector3.ZERO


func _flat(v: Vector3) -> Vector3:
    return Vector3(v.x, 0.0, v.z)
