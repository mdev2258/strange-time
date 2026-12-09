extends CharacterBody3D
## A bobby on foot. Runs at whoever's active and nicks them if they get hold of
## you for long enough. Faster than Neil, slower than Kane.

const Humanoid := preload("res://scripts/humanoid.gd")
const NpcUtil := preload("res://scripts/npc_util.gd")
const Audio := preload("res://scripts/audio.gd")
const Voice := preload("res://scripts/voice.gd")

signal arrested(target)

const HIVIS := Color(0.85, 0.9, 0.15)
const NAVY := Color(0.07, 0.09, 0.18)
const ARREST_TIME := 1.2

var get_target: Callable
var health := 50.0
var is_down := false
var run_speed := 5.6

var _gravity: float = ProjectSettings.get_setting("physics/3d/default_gravity")
var _arrest_progress := 0.0
var _shout_timer := randf_range(0.3, 1.5)   # till the next "Oi! Stop!"
var _down_time := 0.0
var _visual: Node3D
var _parts: Dictionary = {}


func setup() -> void:
    add_to_group("damageable")
    add_to_group("police")
    collision_layer = NpcUtil.LAYER_NPC
    collision_mask = NpcUtil.LAYER_WORLD

    var cs := CollisionShape3D.new()
    var capsule := CapsuleShape3D.new()
    capsule.radius = 0.32
    capsule.height = 1.8
    cs.shape = capsule
    cs.position.y = 0.9
    add_child(cs)

    var female := randf() < 0.35
    set_meta("voice", "police_f" if female else "police_m")
    var opts := {"body": "female" if female else "male", "hair_style": "",   # under the helmet
             "light_skin": randf() < 0.6}
    var who := Humanoid.people("copper", 0 if female else 1)
    if not who.is_empty():
        opts["person"] = who[randi() % who.size()]
    _parts = Humanoid.build(self, HIVIS, NAVY, Color(0.1, 0.08, 0.06), opts)
    _visual = _parts["root"]
    # The helmet. Obviously.
    var helmet := MeshInstance3D.new()
    var cm := CylinderMesh.new()
    cm.top_radius = 0.07
    cm.bottom_radius = 0.125
    cm.height = 0.27
    helmet.mesh = cm
    var m := StandardMaterial3D.new()
    m.albedo_color = NAVY
    helmet.material_override = m
    Humanoid.attach_to_head(_parts, helmet, Vector3(0.0, 0.18, -0.01))


func _physics_process(delta: float) -> void:
    if not is_on_floor():
        velocity.y -= _gravity * delta

    if is_down:
        _down_time -= delta
        velocity.x = lerpf(velocity.x, 0.0, 1.0 - exp(-2.0 * delta))
        velocity.z = lerpf(velocity.z, 0.0, 1.0 - exp(-2.0 * delta))
        move_and_slide()
        if _down_time <= 0.0:
            _get_up()
        return

    var car = NpcUtil.incoming_car(self)
    if car != null:
        var car_vel: Vector3 = car.linear_velocity
        velocity = car_vel * 0.7 + Vector3.UP * 4.0
        _knock_down(20.0)
        if car.driver != null:
            NpcUtil.report_crime(self, 2, global_position)
        return

    var dir := Vector3.ZERO
    var target = get_target.call() if get_target.is_valid() else null
    if target != null:
        var target_pos: Vector3 = target.global_position
        var to := target_pos - global_position
        to.y = 0.0
        var d := to.length()
        if d > 0.01:
            _visual.rotation.y = lerp_angle(_visual.rotation.y, atan2(-to.x, -to.z), 1.0 - exp(-10.0 * delta))
        _shout_timer -= delta
        if _shout_timer <= 0.0 and d < 25.0:
            _shout_timer = randf_range(8.0, 14.0)
            Voice.bark("police_chase", self)
        if target.vehicle == null and d < 1.6:
            _arrest_progress += delta
            if _arrest_progress >= ARREST_TIME:
                _arrest_progress = 0.0
                Voice.bark("police_nick", self)
                arrested.emit(target)
        else:
            _arrest_progress = maxf(_arrest_progress - delta * 2.0, 0.0)
            if d > 1.2:
                dir = to / d

    var blend := 1.0 - exp(-8.0 * delta)
    velocity.x = lerpf(velocity.x, dir.x * run_speed, blend)
    velocity.z = lerpf(velocity.z, dir.z * run_speed, blend)
    move_and_slide()
    Humanoid.animate(_parts, Vector2(velocity.x, velocity.z).length(), delta)


func take_hit(damage: float, from_dir: Vector3) -> void:
    if is_down:
        return
    health -= damage
    _arrest_progress = 0.0
    velocity += from_dir * 5.0 + Vector3.UP * 2.0
    Humanoid.hit(_parts)
    Audio.play("hit", global_position + Vector3.UP)
    NpcUtil.report_crime(self, 1, global_position)
    Voice.bark("police_hit", self)
    if health <= 0.0:
        _knock_down(20.0)


func _knock_down(seconds: float) -> void:
    is_down = true
    _down_time = seconds
    _arrest_progress = 0.0
    remove_from_group("damageable")
    Humanoid.knock_down(_parts)
    Audio.play("fall", global_position)


func _get_up() -> void:
    is_down = false
    health = 50.0
    add_to_group("damageable")
    Humanoid.get_up(_parts)
