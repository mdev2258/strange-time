extends CharacterBody3D
## Someone walking round the block. Laps the pavement, legs it if anything kicks
## off nearby, grasses you up if you hit them.

const Humanoid := preload("res://scripts/humanoid.gd")
const NpcUtil := preload("res://scripts/npc_util.gd")

enum State { WALK, FLEE, DOWN }

const CORNERS := [Vector2(-1, -1), Vector2(1, -1), Vector2(1, 1), Vector2(-1, 1)]
const INSET := 18.6   # distance from block centre: middle of the pavement

var block_centre := Vector3.ZERO
var clockwise := true
var walk_speed := 1.4
var max_health := 30.0
var health := 30.0
var state := State.WALK

var _gravity: float = ProjectSettings.get_setting("physics/3d/default_gravity")
var _corner := 0
var _state_time := 0.0
var _flee_from := Vector3.ZERO
var _stuck_time := 0.0
var _visual: Node3D
var _parts: Dictionary = {}


func setup(centre: Vector3, rng: RandomNumberGenerator) -> void:
    add_to_group("damageable")
    add_to_group("pedestrians")
    collision_layer = NpcUtil.LAYER_NPC
    collision_mask = NpcUtil.LAYER_WORLD

    block_centre = centre
    clockwise = rng.randf() < 0.5
    walk_speed = rng.randf_range(1.1, 1.7)
    _corner = rng.randi() % 4

    var cs := CollisionShape3D.new()
    var capsule := CapsuleShape3D.new()
    capsule.radius = 0.3
    capsule.height = 1.8
    cs.shape = capsule
    cs.position.y = 0.9
    add_child(cs)

    var coat: Color = NpcUtil.PALETTE[rng.randi() % NpcUtil.PALETTE.size()]
    var legs: Color = NpcUtil.PALETTE[rng.randi() % NpcUtil.PALETTE.size()]
    var hair: Color = NpcUtil.HAIR[rng.randi() % NpcUtil.HAIR.size()]
    var female := rng.randf() < 0.5
    var styles: Array = Humanoid.FEMALE_HAIR if female else Humanoid.MALE_HAIR
    var shoes: Color = [Color(0.06, 0.05, 0.05), Color(0.3, 0.2, 0.12), Color(0.85, 0.85, 0.82)][rng.randi() % 3]
    _parts = Humanoid.build(self, coat, legs.darkened(0.3), hair, {
        "body": "female" if female else "male",
        "hair_style": styles[rng.randi() % styles.size()],
        "beard": not female and rng.randf() < 0.25,
        "light_skin": rng.randf() < 0.6,
        "skin": Color.WHITE.darkened(rng.randf_range(0.0, 0.25)),
        "shoes": shoes,
    })
    _visual = _parts["root"]

    # Start somewhere along the edge leading to our first corner.
    var prev := (_corner + 3) % 4 if clockwise else (_corner + 1) % 4
    position = _corner_pos(prev).lerp(_corner_pos(_corner), rng.randf()) + Vector3.UP * 0.2


func _physics_process(delta: float) -> void:
    if not is_on_floor():
        velocity.y -= _gravity * delta
    _state_time -= delta

    if state != State.DOWN:
        var car = NpcUtil.incoming_car(self)
        if car != null:
            _hit_by_car(car)

    var dir := Vector3.ZERO
    var speed := walk_speed
    match state:
        State.WALK:
            var to := _corner_pos(_corner) - global_position
            to.y = 0.0
            if to.length() < 0.7:
                _next_corner()
            else:
                dir = to.normalized()
            # Wedged on something after fleeing? Give up on that corner.
            var flat_speed := Vector2(velocity.x, velocity.z).length()
            _stuck_time = _stuck_time + delta if flat_speed < 0.2 else 0.0
            if _stuck_time > 4.0:
                _stuck_time = 0.0
                _next_corner()
        State.FLEE:
            var away := global_position - _flee_from
            away.y = 0.0
            if away.length() < 0.1:
                away = Vector3.RIGHT
            dir = away.normalized()
            speed = 5.0
            if _state_time <= 0.0:
                state = State.WALK
                _corner = _nearest_corner()
        State.DOWN:
            if _state_time <= 0.0:
                _get_up()

    var blend := 1.0 - exp(-8.0 * delta)
    if state == State.DOWN:
        blend = 1.0 - exp(-2.0 * delta)  # slide to a stop
    velocity.x = lerpf(velocity.x, dir.x * speed, blend)
    velocity.z = lerpf(velocity.z, dir.z * speed, blend)
    if dir.length() > 0.1:
        _visual.rotation.y = lerp_angle(_visual.rotation.y, atan2(-dir.x, -dir.z), 1.0 - exp(-10.0 * delta))
    move_and_slide()
    if state != State.DOWN:
        Humanoid.animate(_parts, Vector2(velocity.x, velocity.z).length(), delta)


func take_hit(damage: float, from_dir: Vector3) -> void:
    if state == State.DOWN:
        return
    health -= damage
    velocity += from_dir * 5.0 + Vector3.UP * 2.0
    Humanoid.hit(_parts)
    NpcUtil.report_crime(self, 1, global_position)
    NpcUtil.panic_nearby(self, global_position)
    if health <= 0.0:
        _knock_down(15.0)
    else:
        _flee(global_position - from_dir * 3.0, 8.0)


func panic(from: Vector3) -> void:
    if state == State.WALK:
        _flee(from, 6.0)


func _hit_by_car(car) -> void:
    var car_vel: Vector3 = car.linear_velocity
    velocity = car_vel * 0.7 + Vector3.UP * 4.0
    _knock_down(18.0)
    if car.driver != null:
        NpcUtil.report_crime(self, 2, global_position)
        NpcUtil.panic_nearby(self, global_position, 20.0)


func _flee(from: Vector3, seconds: float) -> void:
    state = State.FLEE
    _flee_from = from
    _state_time = seconds


func _knock_down(seconds: float) -> void:
    state = State.DOWN
    _state_time = seconds
    remove_from_group("damageable")
    Humanoid.knock_down(_parts)


func _get_up() -> void:
    health = max_health
    add_to_group("damageable")
    Humanoid.get_up(_parts)
    _flee(global_position + Vector3(randf_range(-1.0, 1.0), 0.0, randf_range(-1.0, 1.0)), 4.0)


func _next_corner() -> void:
    _corner = (_corner + (1 if clockwise else 3)) % 4


func _nearest_corner() -> int:
    var best := 0
    var best_d := INF
    for i in range(4):
        var d := global_position.distance_to(_corner_pos(i))
        if d < best_d:
            best_d = d
            best = i
    return best


func _corner_pos(i: int) -> Vector3:
    var c: Vector2 = CORNERS[i]
    return block_centre + Vector3(c.x * INSET, 0.0, c.y * INSET)
