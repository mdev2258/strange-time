extends Node3D
## Third-person camera. Yaw on this node, pitch on a child, spring arm so it
## doesn't clip through walls. Follows the active character, or their car.

var character = null
var yaw := 0.0
var pitch := -0.3
var mouse_sensitivity := 0.0025
var camera: Camera3D
var spring: SpringArm3D

const FOOT_LENGTH := 4.2
const CAR_LENGTH := 6.5
const FOOT_HEIGHT := 1.6
const CAR_HEIGHT := 1.9

var _pitch_node: Node3D
var _last_look_time := -10.0
var _excluded_for = null


func _ready() -> void:
    top_level = true
    _pitch_node = Node3D.new()
    add_child(_pitch_node)
    spring = SpringArm3D.new()
    spring.spring_length = FOOT_LENGTH
    spring.margin = 0.2
    var ball := SphereShape3D.new()
    ball.radius = 0.25
    spring.shape = ball
    _pitch_node.add_child(spring)
    camera = Camera3D.new()
    camera.fov = 70.0
    camera.far = 4500.0
    spring.add_child(camera)
    camera.make_current()


func _unhandled_input(event: InputEvent) -> void:
    if event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
        var motion := event as InputEventMouseMotion
        yaw -= motion.relative.x * mouse_sensitivity
        pitch = clampf(pitch - motion.relative.y * mouse_sensitivity, -1.2, 0.45)
        _last_look_time = _now()


func follow_target():
    if character == null:
        return null
    if character.vehicle != null:
        return character.vehicle
    return character


func _physics_process(delta: float) -> void:
    var target = follow_target()
    if target == null:
        return

    var stick := Input.get_vector("look_left", "look_right", "look_up", "look_down")
    if stick.length() > 0.1:
        yaw -= stick.x * 2.6 * delta
        pitch = clampf(pitch - stick.y * 1.8 * delta, -1.2, 0.45)
        _last_look_time = _now()

    var in_car: bool = character.vehicle != null
    spring.spring_length = lerpf(spring.spring_length, CAR_LENGTH if in_car else FOOT_LENGTH, 1.0 - exp(-4.0 * delta))

    # In a car, drift back behind it when you stop moving the mouse.
    if in_car and _now() - _last_look_time > 1.2:
        var vel: Vector3 = target.linear_velocity
        if vel.length() > 3.0:
            yaw = lerp_angle(yaw, _heading_yaw(target), 1.0 - exp(-2.5 * delta))
            pitch = lerpf(pitch, -0.22, 1.0 - exp(-2.0 * delta))

    var target_pos: Vector3 = target.global_position
    var goal := target_pos + Vector3.UP * (CAR_HEIGHT if in_car else FOOT_HEIGHT)
    global_position = global_position.lerp(goal, 1.0 - exp(-18.0 * delta))
    rotation = Vector3(0.0, yaw, 0.0)
    _pitch_node.rotation.x = pitch
    _update_exclusions(target)


## Jump straight to the current target (used after a switch).
func snap() -> void:
    var target = follow_target()
    if target == null:
        return
    var in_car: bool = character.vehicle != null
    if in_car:
        yaw = _heading_yaw(target)
    spring.spring_length = CAR_LENGTH if in_car else FOOT_LENGTH
    var target_pos: Vector3 = target.global_position
    global_position = target_pos + Vector3.UP * (CAR_HEIGHT if in_car else FOOT_HEIGHT)
    rotation = Vector3(0.0, yaw, 0.0)
    _pitch_node.rotation.x = pitch
    _update_exclusions(target)


func _heading_yaw(car) -> float:
    var f: Vector3 = car.global_transform.basis.z
    return atan2(-f.x, -f.z)


func _update_exclusions(target) -> void:
    if target == _excluded_for:
        return
    _excluded_for = target
    spring.clear_excluded_objects()
    spring.add_excluded_object(target.get_rid())
    if character != null:
        spring.add_excluded_object(character.get_rid())


func _now() -> float:
    return Time.get_ticks_msec() / 1000.0
