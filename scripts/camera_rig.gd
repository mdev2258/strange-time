extends Node3D
## Third-person camera. Yaw on this node, pitch on a child, and a swept ball so it
## doesn't clip through walls. Follows the active character, or their car.
##
## Indoors (something solid overhead) it closes in to a shorter, lower arm and the
## rain stops. The arm snaps in when a wall gets between you and the camera but eases
## back out, so walking past shelves doesn't make it twitch; if it's forced right up
## against you, you vanish rather than it showing the inside of your head.

var character = null
var yaw := 0.0
var pitch := -0.3
var mouse_sensitivity := 0.0025
var camera: Camera3D
var _ball := SphereShape3D.new()
const MARGIN := 0.2

const FOOT_LENGTH := 4.2
const CAR_LENGTH := 6.5
const FOOT_HEIGHT := 1.6
const CAR_HEIGHT := 1.9
const INDOOR_LENGTH := 2.6
const INDOOR_HEIGHT := 1.5
const TOO_CLOSE := 0.75
const TRAIN_LENGTH := 15.0
const TRAIN_HEIGHT := 3.4

var window_view := false          # on a train: out of the window instead of orbiting
var _train_yaw := 0.0             # the train's heading last frame, so we turn with it

var indoors := false

var _pitch_node: Node3D
var _last_look_time := -10.0
var _excluded_for = null
var _dist := FOOT_LENGTH          # how far back the camera actually is (smoothed)
var _roof_check := 0.0
var _hidden_char = null


func _ready() -> void:
    top_level = true
    _pitch_node = Node3D.new()
    add_child(_pitch_node)
    _ball.radius = 0.25
    camera = Camera3D.new()
    camera.fov = 70.0
    camera.far = 12000.0
    _pitch_node.add_child(camera)
    camera.make_current()


func _unhandled_input(event: InputEvent) -> void:
    if event.is_action_pressed("camera_view") and character != null and character.get("ride_body") != null:
        window_view = not window_view
        if window_view:
            # Look out of the nearest window.
            var b: Node3D = character.ride_body
            var side: Vector3 = b.global_transform.basis.x * signf(character.ride_seat.origin.x if character.ride_seat.origin.x != 0.0 else 1.0)
            yaw = atan2(-side.x, -side.z)
            pitch = -0.05
        else:
            pitch = -0.25
    if event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
        var motion := event as InputEventMouseMotion
        yaw -= motion.relative.x * mouse_sensitivity
        pitch = clampf(pitch - motion.relative.y * mouse_sensitivity, -1.2, 0.45)
        _last_look_time = _now()


func follow_target():
    if character == null:
        return null
    if character.get("ride_body") != null:
        return character.ride_body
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

    if character.get("ride_body") != null:
        _train_cam(target, delta)
        return
    var in_car: bool = character.vehicle != null
    _roof_check -= delta
    if _roof_check <= 0.0:
        _roof_check = 0.2
        _set_indoors(not in_car and _roof_over(target.global_position))
    if indoors:
        pitch = clampf(pitch, -0.75, 0.3)

    # In a car, drift back behind it when you stop moving the mouse.
    if in_car and _now() - _last_look_time > 1.2:
        var vel: Vector3 = target.linear_velocity
        if vel.length() > 3.0:
            yaw = lerp_angle(yaw, _heading_yaw(target), 1.0 - exp(-2.5 * delta))
            pitch = lerpf(pitch, -0.22, 1.0 - exp(-2.0 * delta))

    var target_pos: Vector3 = target.global_position
    var goal := target_pos + Vector3.UP * _height(in_car)
    global_position = global_position.lerp(goal, 1.0 - exp(-18.0 * delta))
    rotation = Vector3(0.0, yaw, 0.0)
    _pitch_node.rotation.x = pitch
    _update_exclusions(target)
    _place_camera(_arm(in_car), delta)


## On a train: turn with it, and either orbit the car or sit at the window.
func _train_cam(body: Node3D, delta: float) -> void:
    var f: Vector3 = body.global_transform.basis.z
    var heading := atan2(-f.x, -f.z)
    yaw += wrapf(heading - _train_yaw, -PI, PI)
    _train_yaw = heading
    if indoors:
        _set_indoors(false)
    if window_view:
        global_position = character.global_position + Vector3.UP * 1.22
        rotation = Vector3(0.0, yaw, 0.0)
        _pitch_node.rotation.x = clampf(pitch, -0.6, 0.4)
        camera.position = Vector3.ZERO
        _dist = 0.0
        _hide_character(true)
        return
    var goal := body.global_position + Vector3.UP * TRAIN_HEIGHT
    global_position = global_position.lerp(goal, 1.0 - exp(-25.0 * delta))
    rotation = Vector3(0.0, yaw, 0.0)
    _pitch_node.rotation.x = pitch
    _place_camera(TRAIN_LENGTH, delta)


func _arm(in_car: bool) -> float:
    if in_car:
        return CAR_LENGTH
    return INDOOR_LENGTH if indoors else FOOT_LENGTH


func _height(in_car: bool) -> float:
    if in_car:
        return CAR_HEIGHT
    return INDOOR_HEIGHT if indoors else FOOT_HEIGHT


## Sweep a ball back from the pivot. Snap in to whatever's in the way, ease back out.
func _place_camera(want: float, delta: float) -> void:
    var free := want
    var space := get_world_3d().direct_space_state
    var from: Vector3 = _pitch_node.global_position
    var back: Vector3 = _pitch_node.global_transform.basis.z * want
    var q := PhysicsShapeQueryParameters3D.new()
    q.shape = _ball
    q.transform = Transform3D(Basis(), from)
    q.motion = back
    q.collision_mask = 1
    q.exclude = _excluded_rids()
    var res := space.cast_motion(q)
    if res.size() == 2 and res[0] < 1.0:
        free = maxf(want * res[0] - MARGIN, 0.05)
    if free < _dist:
        _dist = free
    else:
        _dist = lerpf(_dist, free, 1.0 - exp(-3.0 * delta))
    camera.position = Vector3(0.0, 0.0, _dist)
    _hide_character(_dist < TOO_CLOSE and character != null and character.vehicle == null)


func _excluded_rids() -> Array[RID]:
    var out: Array[RID] = []
    if _excluded_for != null and is_instance_valid(_excluded_for):
        out.append(_excluded_for.get_rid())
    if character != null:
        out.append(character.get_rid())
        if character.vehicle != null:
            out.append(character.vehicle.get_rid())
        var tr = character.get("riding")
        if tr != null:
            out.append_array(tr.rids)
    return out


## Anything solid within a few metres straight up: a ceiling, so we're inside.
func _roof_over(p: Vector3) -> bool:
    var space := get_world_3d().direct_space_state
    var q := PhysicsRayQueryParameters3D.create(p + Vector3.UP * 1.9, p + Vector3.UP * 9.0, 1)
    q.exclude = _excluded_rids()
    return not space.intersect_ray(q).is_empty()


func _set_indoors(on: bool) -> void:
    if on == indoors:
        return
    indoors = on
    var rain := get_node_or_null("Rain") as Node3D
    if rain != null:
        rain.visible = not on


func _hide_character(on: bool) -> void:
    var who = character if on else null
    if who == _hidden_char and not on:
        return
    if _hidden_char != null and _hidden_char != who and is_instance_valid(_hidden_char):
        _set_layers(_hidden_char, 1)
    if who != null:
        _set_layers(who, 0)       # re-applied every frame: a change of clothes rebuilds the meshes
    _hidden_char = who


func _set_layers(c, layers: int) -> void:
    var vis = c.get("_visual")
    if vis == null:
        return
    for m in (vis as Node).find_children("*", "VisualInstance3D", true, false):
        (m as VisualInstance3D).layers = layers


## Jump straight to the current target (used after a switch).
func snap() -> void:
    var target = follow_target()
    if target == null:
        return
    if character.get("ride_body") != null:
        var f: Vector3 = (target as Node3D).global_transform.basis.z
        _train_yaw = atan2(-f.x, -f.z)
        global_position = (target as Node3D).global_position + Vector3.UP * (1.22 if window_view else TRAIN_HEIGHT)
        _dist = 0.0
        return
    var in_car: bool = character.vehicle != null
    if in_car:
        yaw = _heading_yaw(target)
    _set_indoors(not in_car and _roof_over(target.global_position))
    var target_pos: Vector3 = target.global_position
    global_position = target_pos + Vector3.UP * _height(in_car)
    rotation = Vector3(0.0, yaw, 0.0)
    _pitch_node.rotation.x = pitch
    _update_exclusions(target)
    _dist = 0.0
    _place_camera(_arm(in_car), 1.0)


func _heading_yaw(car) -> float:
    var f: Vector3 = car.global_transform.basis.z
    return atan2(-f.x, -f.z)


func _update_exclusions(target) -> void:
    if target == _excluded_for:
        return
    _excluded_for = target


func _now() -> float:
    return Time.get_ticks_msec() / 1000.0
