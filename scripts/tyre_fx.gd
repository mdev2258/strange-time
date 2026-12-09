extends Node
## Skid marks and tyre smoke for one car. Reads how hard each tyre is sliding
## (Wheel.sliding, worked out in car.gd's tyre model) and:
##  - lays dark strips on the road under any tyre that's sliding, into one shared
##    ring buffer (a MultiMesh), so the oldest marks are overwritten rather than
##    piling up forever;
##  - puffs smoke off it, from an emitter made the first time that tyre skids, so
##    a parked car costs nothing.

const MAX_MARKS := 3000          # strips in the whole town (~0.3 m each)
const MARK_WIDTH := 0.24
const MARK_STEP := 0.3           # lay a strip every this many metres
const MARK_FROM := 0.3           # sliding needed to leave rubber
const SMOKE_FROM := 0.45         # and to smoke
const MIN_SPEED := 3.0           # m/s across the road at the contact patch

static var _marks: MultiMeshInstance3D
static var _next := 0
static var _count := 0

var car: RigidBody3D
var _last: Array = []            # per wheel: last mark position, or null
var _smoke: Array = []           # per wheel: CPUParticles3D, or null


func _ready() -> void:
    car = get_parent()


func _physics_process(_delta: float) -> void:
    var wheels: Array = car._wheels
    if _last.size() != wheels.size():
        _last.resize(wheels.size())
        _smoke.resize(wheels.size())
    var vel := car.linear_velocity
    var speed := Vector2(vel.x, vel.z).length()
    for i in range(wheels.size()):
        var w = wheels[i]
        var sliding: float = w.sliding if w.contact else 0.0
        if speed < MIN_SPEED:
            sliding = 0.0
        _lay_mark(i, w, sliding)
        _puff(i, w, sliding, vel)


func _lay_mark(i: int, w, sliding: float) -> void:
    if sliding < MARK_FROM:
        _last[i] = null
        return
    var here: Vector3 = w.point
    var prev = _last[i]
    if prev == null:
        _last[i] = here
        return
    var step := here - (prev as Vector3)
    var d := step.length()
    if d < MARK_STEP:
        return
    _last[i] = here
    if d > 3.0:
        return               # teleported (a retry, a mission placing the car): no streak
    _add_strip(prev, here, w.normal, clampf((sliding - MARK_FROM) / 0.5 + 0.35, 0.35, 1.0))


func _puff(i: int, w, sliding: float, vel: Vector3) -> void:
    var p = _smoke[i]
    var on := sliding >= SMOKE_FROM
    if p == null:
        if not on:
            return
        p = _make_smoke()
        _smoke[i] = p
    p.global_position = w.point + Vector3.UP * 0.15
    # Drift back along the car's path a little, not shot off at speed.
    p.direction = -vel.normalized() if vel.length() > 0.5 else Vector3.UP
    p.emitting = on


static func _ensure_marks(tree: SceneTree) -> void:
    if _marks != null and is_instance_valid(_marks):
        return
    var quad := PlaneMesh.new()
    quad.size = Vector2(1.0, 1.0)            # lies flat, facing +Y
    var mat := StandardMaterial3D.new()
    mat.albedo_color = Color(0.03, 0.03, 0.03, 0.6)
    mat.vertex_color_use_as_albedo = true
    mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
    mat.roughness = 0.9
    mat.cull_mode = BaseMaterial3D.CULL_DISABLED
    mat.render_priority = 1
    quad.material = mat
    var mm := MultiMesh.new()
    mm.transform_format = MultiMesh.TRANSFORM_3D
    mm.use_colors = true
    mm.mesh = quad
    mm.instance_count = MAX_MARKS
    mm.visible_instance_count = 0
    _marks = MultiMeshInstance3D.new()
    _marks.name = "SkidMarks"
    _marks.multimesh = mm
    _marks.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    tree.current_scene.add_child(_marks)
    _next = 0
    _count = 0


func _add_strip(a: Vector3, b: Vector3, normal: Vector3, strength: float) -> void:
    _ensure_marks(get_tree())
    var along := b - a
    var length := along.length()
    var n := normal.normalized()
    var z := (along - n * along.dot(n)).normalized()
    var x := n.cross(z).normalized()
    # A little past each end so consecutive strips overlap without gaps.
    var xf := Transform3D(Basis(x * MARK_WIDTH, n, z * (length + 0.06)), (a + b) * 0.5 + n * 0.025)
    var mm := _marks.multimesh
    mm.set_instance_transform(_next, xf)
    mm.set_instance_color(_next, Color(1.0, 1.0, 1.0, strength))
    _next = (_next + 1) % MAX_MARKS
    _count = mini(_count + 1, MAX_MARKS)
    mm.visible_instance_count = _count


func _make_smoke() -> CPUParticles3D:
    var p := CPUParticles3D.new()
    p.amount = 36
    p.lifetime = 1.8
    p.local_coords = false
    p.emitting = false
    p.explosiveness = 0.0
    p.spread = 35.0
    p.initial_velocity_min = 0.6
    p.initial_velocity_max = 1.6
    p.gravity = Vector3(0.0, 0.7, 0.0)        # warm: it lifts
    p.damping_min = 0.8
    p.damping_max = 1.4
    p.angle_min = -180.0
    p.angle_max = 180.0
    p.scale_amount_min = 0.6
    p.scale_amount_max = 1.0
    var grow := Curve.new()
    grow.add_point(Vector2(0.0, 0.5))
    grow.add_point(Vector2(1.0, 2.6))
    p.scale_amount_curve = grow
    var fade := Gradient.new()
    fade.set_color(0, Color(0.7, 0.7, 0.7, 0.5))
    fade.set_color(1, Color(0.65, 0.65, 0.68, 0.0))
    p.color_ramp = fade

    var puff := QuadMesh.new()
    puff.size = Vector2(0.9, 0.9)
    var mat := StandardMaterial3D.new()
    # Lit, so it's grey under a street lamp and nearly invisible in the dark,
    # rather than glowing like a ghost.
    mat.shading_mode = BaseMaterial3D.SHADING_MODE_PER_PIXEL
    mat.roughness = 1.0
    mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
    mat.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
    mat.vertex_color_use_as_albedo = true
    mat.albedo_texture = _soft_dot()
    mat.cull_mode = BaseMaterial3D.CULL_DISABLED
    puff.material = mat
    p.mesh = puff
    p.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    # (No current scene when a test script runs the game: hang it off the root then.)
    var host: Node = car.get_tree().current_scene if car.get_tree().current_scene != null else car.get_tree().root
    host.add_child(p)
    car.tree_exiting.connect(p.queue_free)
    return p


static var _dot: Texture2D

static func _soft_dot() -> Texture2D:
    if _dot != null:
        return _dot
    var g := Gradient.new()
    g.set_color(0, Color(1, 1, 1, 1))
    g.set_color(1, Color(1, 1, 1, 0))
    var t := GradientTexture2D.new()
    t.gradient = g
    t.fill = GradientTexture2D.FILL_RADIAL
    t.fill_from = Vector2(0.5, 0.5)
    t.fill_to = Vector2(1.0, 0.5)
    t.width = 64
    t.height = 64
    _dot = t
    return t
