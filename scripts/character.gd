extends CharacterBody3D
## One of the two playable personalities. Both use this exact script and body;
## only the stats from personalities.gd differ.

const Humanoid := preload("res://scripts/humanoid.gd")
const Props := preload("res://scripts/props.gd")

signal knocked_out(who)
signal hurt(who, amount)

# --- personality (overwritten by setup) ---
var display_name := "Nobody"
var walk_speed := 3.5
var sprint_speed := 6.0
var jump_velocity := 4.5
var punch_damage := 10.0
var punch_cooldown := 0.6
var punch_range := 1.9
var drive_power := 1.0
var top_speed := 30.0
var max_health := 100.0
var jacket_color := Color.GRAY
var trouser_color := Color.DIM_GRAY
var person := ""                 # MakeHuman model in assets/people/

# --- runtime ---
var health := 100.0
var is_active := false
var controls_enabled := true
var camera_rig = null
var vehicle = null
var spawn_point := Vector3.ZERO

var _gravity: float = ProjectSettings.get_setting("physics/3d/default_gravity")
var _punch_timer := 0.0
var _visual: Node3D
var _parts: Dictionary = {}
var _collision: CollisionShape3D
var _settle_frames := 0          # physics frames to wait before re-enabling collision
var _last_car = null             # car we just got out of
var _car_ignore_time := 0.0      # keep ignoring that car for a moment after exiting


func setup(data: Dictionary) -> void:
    for key in data:
        set(key, data[key])
    health = max_health
    add_to_group("player_chars")
    collision_layer = 1
    collision_mask = 1 | 2 | 4   # world + NPCs + vehicles (see npc_util.gd)

    _collision = CollisionShape3D.new()
    var capsule := CapsuleShape3D.new()
    capsule.radius = 0.35
    capsule.height = 1.8
    _collision.shape = capsule
    _collision.position.y = 0.9
    add_child(_collision)

    # Same face, same hair, same everything. Only the clothes differ.
    _parts = Humanoid.build(self, jacket_color, trouser_color, Color(0.2, 0.14, 0.09),
            {"hair_style": "Hair_SimpleParted", "person": person})
    _visual = _parts["root"]


func _physics_process(delta: float) -> void:
    _punch_timer = maxf(_punch_timer - delta, 0.0)
    var can_control := is_active and controls_enabled

    if can_control and Input.is_action_just_pressed("interact"):
        _interact()

    if vehicle != null:
        # Ride along so distance checks and switching know where we are.
        global_position = vehicle.global_position
        return

    if _car_ignore_time > 0.0:
        _car_ignore_time -= delta
        if _car_ignore_time <= 0.0 and _last_car != null:
            remove_collision_exception_with(_last_car)
            _last_car = null

    # Just got out: let the physics server catch up with the teleport before we
    # turn the capsule back on (see exit_vehicle).
    if _settle_frames > 0:
        _settle_frames -= 1
        if _settle_frames == 0:
            _collision.disabled = false
        return

    if not is_on_floor():
        velocity.y -= _gravity * delta

    var input := Vector2.ZERO
    var sprinting := false
    if can_control:
        input = Input.get_vector("move_left", "move_right", "move_forward", "move_back")
        sprinting = Input.is_action_pressed("sprint")
        if Input.is_action_just_pressed("jump") and is_on_floor():
            velocity.y = jump_velocity
        if Input.is_action_just_pressed("punch") and _punch_timer <= 0.0:
            _punch()

    var dir := Vector3.ZERO
    if input.length() > 0.05 and camera_rig != null:
        var yaw: float = camera_rig.yaw
        dir = Basis(Vector3.UP, yaw) * Vector3(input.x, 0.0, input.y)
        if dir.length() > 1.0:
            dir = dir.normalized()

    var speed := sprint_speed if sprinting else walk_speed
    var grip := 10.0 if is_on_floor() else 2.0
    var blend := 1.0 - exp(-grip * delta)
    velocity.x = lerpf(velocity.x, dir.x * speed, blend)
    velocity.z = lerpf(velocity.z, dir.z * speed, blend)

    if dir.length() > 0.1:
        var face := atan2(-dir.x, -dir.z)
        _visual.rotation.y = lerp_angle(_visual.rotation.y, face, 1.0 - exp(-12.0 * delta))

    move_and_slide()
    Humanoid.animate(_parts, Vector2(velocity.x, velocity.z).length(), delta)

    if global_position.y < -30.0:
        global_position = spawn_point
        velocity = Vector3.ZERO


func _punch() -> void:
    _punch_timer = punch_cooldown
    Humanoid.punch(_parts)

    var forward: Vector3 = -_visual.global_transform.basis.z
    forward.y = 0.0
    forward = forward.normalized()
    for target in get_tree().get_nodes_in_group("damageable"):
        if target == self or not (target is Node3D):
            continue
        var to: Vector3 = target.global_position - global_position
        to.y = 0.0
        var d := to.length()
        if d < punch_range and (d < 0.3 or forward.dot(to / d) > 0.35):
            target.take_hit(punch_damage, forward)


func take_hit(damage: float, from_dir: Vector3) -> void:
    if vehicle != null:
        return
    health -= damage
    velocity += from_dir * 5.0 + Vector3.UP * 2.0
    Humanoid.hit(_parts)
    hurt.emit(self, damage)
    if health <= 0.0:
        health = max_health
        knocked_out.emit(self)


## Move somewhere instantly without upsetting the physics (see exit_vehicle).
func teleport(pos: Vector3) -> void:
    if vehicle != null:
        exit_vehicle()
    _collision.disabled = true
    global_position = pos
    velocity = Vector3.ZERO
    _settle_frames = 2


# --- cars ---

func _interact() -> void:
    if vehicle != null:
        exit_vehicle()
        return
    var best = null
    var best_d := 3.8
    for v in get_tree().get_nodes_in_group("vehicles"):
        var d: float = global_position.distance_to(v.global_position)
        if d < best_d and v.driver == null:
            best = v
            best_d = d
    if best == null and Props.current != null:
        # Nothing running nearby: nick a parked one.
        best = Props.current.wake_parked_near(global_position, 3.2)
    if best != null:
        enter_vehicle(best)


func enter_vehicle(car) -> void:
    if _last_car != null and _last_car != car:
        remove_collision_exception_with(_last_car)
    _last_car = null
    _car_ignore_time = 0.0
    _settle_frames = 0
    vehicle = car
    car.driver = self
    add_collision_exception_with(car)
    _collision.disabled = true
    _visual.visible = false
    velocity = Vector3.ZERO


func exit_vehicle() -> void:
    if vehicle == null:
        return
    var car = vehicle
    vehicle = null
    car.driver = null
    # Car faces +Z, so its right-hand side is -X. British car, driver's door on the right.
    var right: Vector3 = -car.global_transform.basis.x
    var car_pos: Vector3 = car.global_position
    global_position = car_pos + right * 2.0 + Vector3.UP * 0.5
    _visual.visible = true
    velocity = Vector3.ZERO
    # Why the car used to go flying: a CharacterBody3D is kinematic, so a teleport
    # only lands on the next physics step, and the body is given whatever speed
    # covers that jump (2 m in 1/60 s = 120 m/s). If the capsule is re-enabled
    # straight away it spends that step back inside the car at 120 m/s and
    # launches it. So: keep the collision off for a couple of frames, and ignore
    # this car for a second anyway in case it's still rolling.
    _settle_frames = 2
    _last_car = car
    _car_ignore_time = 1.0
