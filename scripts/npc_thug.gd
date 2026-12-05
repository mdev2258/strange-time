extends CharacterBody3D
## Dodgy Dave. Stands outside The Anchor. Fights back once you start on him
## (or once the mission says so).

const Humanoid := preload("res://scripts/humanoid.gd")

signal knocked_out(who)

var display_name := "Dodgy Dave"
var health := 60.0
var hostile := false
var is_ko := false
var punch_damage := 9.0
var get_target: Callable

var _gravity: float = ProjectSettings.get_setting("physics/3d/default_gravity")
var _cooldown := 0.0
var _visual: Node3D
var _fist: MeshInstance3D
var _fist_rest := Vector3.ZERO
var _label: Label3D


func setup() -> void:
    add_to_group("damageable")
    collision_layer = 2
    collision_mask = 1
    var cs := CollisionShape3D.new()
    var capsule := CapsuleShape3D.new()
    capsule.radius = 0.35
    capsule.height = 1.8
    cs.shape = capsule
    cs.position.y = 0.9
    add_child(cs)

    var tracksuit := Color(0.18, 0.28, 0.6)
    var parts: Dictionary = Humanoid.build(self, tracksuit, tracksuit)
    _visual = parts["root"]
    _fist = parts["fist"]
    _fist_rest = _fist.position

    _label = Label3D.new()
    _label.text = display_name
    _label.position.y = 2.25
    _label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
    _label.font_size = 48
    _label.pixel_size = 0.006
    _label.outline_size = 8
    add_child(_label)


func _physics_process(delta: float) -> void:
    _cooldown = maxf(_cooldown - delta, 0.0)
    if not is_on_floor():
        velocity.y -= _gravity * delta

    var dir := Vector3.ZERO
    if not is_ko and hostile and get_target.is_valid():
        var target = get_target.call()
        if target != null and target.vehicle == null:
            var target_pos: Vector3 = target.global_position
            var to := target_pos - global_position
            to.y = 0.0
            var d := to.length()
            if d < 30.0 and d > 0.01:
                var face := atan2(-to.x, -to.z)
                _visual.rotation.y = lerp_angle(_visual.rotation.y, face, 1.0 - exp(-10.0 * delta))
                if d > 1.3:
                    dir = to / d
                elif _cooldown <= 0.0:
                    _punch(target, to / d)

    var blend := 1.0 - exp(-8.0 * delta)
    velocity.x = lerpf(velocity.x, dir.x * 3.4, blend)
    velocity.z = lerpf(velocity.z, dir.z * 3.4, blend)
    move_and_slide()


func _punch(target, dir: Vector3) -> void:
    _cooldown = 1.1
    var tw := create_tween()
    tw.tween_property(_fist, "position", _fist_rest + Vector3(-0.15, 0.15, -0.55), 0.09)
    tw.tween_property(_fist, "position", _fist_rest, 0.18)
    target.take_hit(punch_damage, dir)


func take_hit(damage: float, from_dir: Vector3) -> void:
    if is_ko:
        return
    health -= damage
    hostile = true
    velocity += from_dir * 6.0 + Vector3.UP * 2.0
    if health <= 0.0:
        _knock_out()


func _knock_out() -> void:
    is_ko = true
    remove_from_group("damageable")
    collision_layer = 0
    _label.text = "Dodgy Dave (sparko)"
    var tw := create_tween()
    tw.set_parallel(true)
    tw.tween_property(_visual, "rotation:x", PI * 0.5, 0.35)
    tw.tween_property(_visual, "position:y", 0.25, 0.35)
    knocked_out.emit(self)
