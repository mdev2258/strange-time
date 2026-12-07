extends RigidBody3D
## A car. Front is +Z. Rear-wheel drive, because it's funnier.
## Physics are our own raycast car rather than Godot's VehicleBody3D: each wheel has
## a spring and damper, and a tyre that grips up to a peak slip angle and then
## slides, sharing its grip between cornering and accelerating/braking. Anti-roll
## bars, an engine that's grip-limited off the line and power-limited after,
## drag, a handbrake that unsticks the rear, and a little counter-steer help.
## Models: the A02City hatchback ("a02city"), or one of the generated cars in
## assets/cars/gen (supermini, hatch, saloon, estate, suv, van; see tools/cars).
## A greybox if neither loads.
## Driven by whichever personality is sitting in it; Neil's has a 30 mph limiter.

const MODEL_PATH := "res://assets/cars/A02City.glb"
const TyreFx := preload("res://scripts/tyre_fx.gd")
const GEN_INDEX := "res://assets/cars/gen/cars.json"
## How often the A02City turns up among the generated cars (they have weights 2-5).
const A02_WEIGHT := 4
## Shifts the model so the middle of the wheelbase sits on the body origin.
const MODEL_OFFSET := Vector3(0.0, 0.0, -0.24)
## The model is a 3.1 m city car. Scaled up GTA-style (games oversize cars so they read
## right from a chase cam): ~4.3 m long, 1.8 m wide, 1.6 m tall. Stretched more in
## length and width than height so it doesn't turn into a van.
const MODEL_SCALE := Vector3(1.3, 1.22, 1.38)
## Wheels scale evenly (or they'd go oval). Matches the height scale so they fill the arches.
const WHEEL_SCALE := 1.22

var driver = null
var passenger = null
var plate := "KN19 NEL"
var model_name := ""
## Half the width and half the length of the body (for running people over).
var half_extents := Vector2(0.9, 2.15)

## Missions: hold the car under this speed whoever's driving (m/s). Kane's corner.
var speed_cap := INF
## With nobody at the wheel, follow this route (world x/z) at about this speed.
## autopilot_done goes true once it's stopped at the end.
var autopilot := PackedVector2Array()
var autopilot_speed := 12.0
var autopilot_done := false
var _ap_seg := 0
var _ap_stuck := 0.0
var _ap_reverse := 0.0
## Biggest jolt last physics frame (m/s^2 of sudden velocity change). Eggs hate it.
var jolt := 0.0
var _last_vel := Vector3.ZERO

# ---- Handling. Tuned for a chase cam and a keyboard: GTA-ish, not a sim. ----
## Tyre grip (friction coefficient) at its peak, and once it's sliding.
var grip := 1.15
var slide_grip := 0.85
## Slip angle (radians) where a tyre gives its most sideways grip (~7 degrees).
var peak_slip := 0.12
## Rear grip left with the handbrake on.
var handbrake_grip := 0.42
## Engine: launch acceleration (m/s^2) and the speed (m/s) where it stops being
## grip-limited and becomes power-limited.
var launch_accel := 5.2
var power_knee := 12.0
var reverse_speed := 8.0
## Brakes, as a fraction of g, and how much of it goes to the front.
var brake_g := 1.0
var brake_front := 0.62
## Steering lock at walking pace and flat out (radians), and how fast it moves.
var lock_slow := 0.6
var lock_fast := 0.085
var steer_speed := 2.4
## How much the front wheels steer into a slide on their own (0 = none).
var countersteer := 0.5
## Aero: drag in N per (m/s)^2, and downforce likewise.
var drag := 0.42
var downforce := 1.5
## Suspension: ride frequency (Hz), damping (fraction of critical), anti-roll bar
## (fraction of the spring rate), and travel either side of ride height (m).
var ride_hz := 1.45
var damping := 0.38
var anti_roll := 0.25
var bump_travel := 0.11
var droop_travel := 0.13

## One wheel: where it hangs, its visuals, and its suspension/tyre state.
## Mount is the hub at ride height, in car space.
class Wheel:
    var mount: Vector3
    var radius := 0.35
    var steer := false
    var drive := false
    var left := false
    var pivot: Node3D
    var spinner: Node3D
    var compression := 0.0      # metres above full droop
    var last_compression := 0.0
    var contact := false
    var point := Vector3.ZERO   # contact point, global
    var normal := Vector3.UP
    var load := 0.0
    var static_load := 0.0
    var spin := 0.0
    var sliding := 0.0          # 0..1: how much this tyre is skidding

var _wheels: Array[Wheel] = []
var _steer := 0.0
var _flip_timer := 0.0
var _wheel_scale := WHEEL_SCALE
## Flat out for this model, whoever's driving (m/s).
var model_top_speed := 45.0

## How each model differs from the defaults above. COM is extra centre-of-mass height.
const HANDLING := {
    "supermini": {"launch_accel": 4.7, "grip": 1.12, "lock_slow": 0.66, "ride_hz": 1.6, "model_top_speed": 36.0},
    "hatch": {},
    "saloon": {"launch_accel": 5.5, "grip": 1.18, "ride_hz": 1.4, "lock_fast": 0.08},
    "estate": {"launch_accel": 5.1, "ride_hz": 1.35},
    "suv": {"launch_accel": 4.9, "grip": 1.06, "ride_hz": 1.3, "anti_roll": 0.35, "com": 0.1, "brake_g": 0.92},
    "van": {"launch_accel": 3.7, "grip": 0.98, "ride_hz": 1.25, "anti_roll": 0.4, "com": 0.15, "brake_g": 0.85,
            "lock_slow": 0.55, "reverse_speed": 6.0, "model_top_speed": 31.0},
    "police": {"launch_accel": 6.2, "grip": 1.22, "ride_hz": 1.6, "anti_roll": 0.4},
}

## Forward speed (m/s) and how much any tyre is sliding (0..1), for anyone who wants them.
var forward_speed := 0.0
var slip := 0.0

static var _models: Dictionary = {}


## Every model: name -> info (from cars.json; the A02City just has path and weight).
static func models() -> Dictionary:
    if _models.is_empty():
        _models["a02city"] = {"path": MODEL_PATH, "weight": A02_WEIGHT}
        var f := FileAccess.open(GEN_INDEX, FileAccess.READ)
        if f != null:
            var data = JSON.parse_string(f.get_as_text())
            if data is Dictionary:
                for key in data:
                    if ResourceLoader.exists(data[key]["path"]):
                        _models[key] = data[key]
    return _models


## A model name picked by weight, from a number in [0, 1).
static func pick_model(roll: float) -> String:
    var all := models()
    var total := 0.0
    for key in all:
        total += float(all[key]["weight"])
    var at := roll * total
    for key in all:
        at -= float(all[key]["weight"])
        if at < 0.0:
            return key
    return "a02city"


func setup(paint: Color, police := false, model := "a02city") -> void:
    add_to_group("vehicles")
    collision_layer = 4   # vehicles: hit the world and players, not NPCs (see npc_util.gd)
    collision_mask = 1
    mass = 1100.0
    center_of_mass_mode = RigidBody3D.CENTER_OF_MASS_MODE_CUSTOM
    center_of_mass = Vector3(0.0, 0.35, 0.0)
    linear_damp_mode = RigidBody3D.DAMP_MODE_REPLACE
    linear_damp = 0.0           # drag is ours
    angular_damp_mode = RigidBody3D.DAMP_MODE_REPLACE
    angular_damp = 0.4
    continuous_cd = true
    can_sleep = false
    var pm := PhysicsMaterial.new()
    pm.friction = 0.35          # scraping along walls, not the tyres
    pm.bounce = 0.05
    physics_material_override = pm

    model_name = model
    var info: Dictionary = models().get(model, {})
    if info.has("width") and info.has("length"):
        half_extents = Vector2(float(info["width"]) * 0.5, float(info["length"]) * 0.5)
    var built := info.has("boxes") and _build_generated(info, paint, police)
    if not built:
        var scene = load(MODEL_PATH) if ResourceLoader.exists(MODEL_PATH) else null
        built = scene is PackedScene and _build_model(scene, paint, police)
    if not built:
        _build_greybox(paint, police)
    _apply_handling(HANDLING.get(model, {}))
    if police:
        _apply_handling(HANDLING["police"])
    var fx := TyreFx.new()
    fx.name = "TyreFx"
    add_child(fx)


func _apply_handling(h: Dictionary) -> void:
    for key in h:
        if key == "com":
            center_of_mass.y += float(h[key])
        else:
            set(key, h[key])
    _sort_wheels()    # weight split depends on the centre of mass


func _build_greybox(paint: Color, police: bool) -> void:
    _shape(Vector3(1.75, 0.6, 4.0), Vector3(0.0, 0.8, 0.0))
    _shape(Vector3(1.5, 0.5, 2.0), Vector3(0.0, 1.35, -0.25))

    _build_body(paint, police)
    _headlamp(Vector3(0.0, 0.9, 2.1))

    _add_wheel(Vector3(0.8, 0.35, 1.3), true, false)
    _add_wheel(Vector3(-0.8, 0.35, 1.3), true, false)
    _add_wheel(Vector3(0.8, 0.35, -1.25), false, true)
    _add_wheel(Vector3(-0.8, 0.35, -1.25), false, true)


## The A02City hatchback (kaytomasu). Its wheels are separate meshes, which we hang
## off the VehicleWheel3Ds so they spin and steer. Returns false if it isn't usable.
func _build_model(scene: PackedScene, paint: Color, police: bool) -> bool:
    var model := scene.instantiate() as Node3D
    if model == null:
        return false
    model.name = "Model"
    model.position = MODEL_OFFSET * MODEL_SCALE
    model.scale = MODEL_SCALE
    add_child(model)

    # Godot's importer turns nodes named "*_Wheel" into VehicleWheel3Ds holding the mesh.
    # Those don't work outside a VehicleBody3D, so we take the meshes and make our own.
    var wheels := {}
    for n in model.find_children("*", "MeshInstance3D", true, false):
        var mi: MeshInstance3D = n
        var key := String(mi.name)
        if mi.get_parent() is VehicleWheel3D or key.ends_with("_Wheel"):
            wheels[key] = mi
        elif key == "Car" or key == "Mirrors":
            # The texture's panels are mid-grey, so brighten the tint to land on the paint colour.
            _restyle(mi, Color(paint.r * 1.35, paint.g * 1.35, paint.b * 1.35), 0.45, 0.28, Color.BLACK, 0.0)
        elif key in ["Windshield", "Windows", "RearWindow"]:
            _restyle(mi, Color(0.35, 0.38, 0.42), 0.8, 0.04, Color.BLACK, 0.0)
        elif key == "FrontLights":
            _restyle(mi, Color.WHITE, 0.0, 0.2, Color(1.0, 0.95, 0.85), 2.5)
        elif key == "RearLights":
            _restyle(mi, Color.WHITE, 0.0, 0.2, Color(1.0, 0.3, 0.25), 1.2)
    if wheels.size() != 4:
        push_warning("Car: expected 4 wheel meshes in %s, using greybox" % MODEL_PATH)
        model.free()
        return false

    # Body is ~1.4 wide, 3.1 long, 1.3 tall. Lower box for the shell, upper for the cabin.
    var k := MODEL_SCALE
    _shape(Vector3(1.4, 0.55, 3.05) * k, Vector3(0.0, 0.48, 0.08) * k)
    _shape(Vector3(1.22, 0.45, 1.6) * k, Vector3(0.0, 0.98, -0.33) * k)
    center_of_mass = Vector3(0.0, 0.3, 0.0) * k

    for key in wheels:
        var mi: MeshInstance3D = wheels[key]
        var box: AABB = mi.get_aabb()
        var holder := mi.get_parent() as Node3D
        var local := mi.transform
        if holder != model:
            local = holder.transform * local
        var centre: Vector3 = model.transform * (local * box.get_center())
        var radius := box.size.y * 0.5 * WHEEL_SCALE
        var front := centre.z > 0.0
        _add_wheel(centre, front, not front, radius, mi)
        if holder != model:
            holder.free()

    _headlamp(Vector3(0.0, 0.62, 1.62) * k)
    var f := (1.875 + MODEL_OFFSET.z) * k.z
    var r := (-1.232 + MODEL_OFFSET.z) * k.z
    _mesh(Vector3(0.52, 0.12, 0.02), Vector3(0.0, 0.38 * k.y, f + 0.01), Color(0.92, 0.92, 0.9), false, 0.5)
    _mesh(Vector3(0.52, 0.12, 0.02), Vector3(0.0, 0.5 * k.y, r - 0.01), Color(0.95, 0.8, 0.1), false, 0.5)
    _plate_text(Vector3(0.0, 0.38 * k.y, f + 0.025), 0.0)
    _plate_text(Vector3(0.0, 0.5 * k.y, r - 0.025), PI)

    if police:
        _mesh(Vector3(0.9, 0.1, 0.25) * k, Vector3(0.0, 1.36, -0.35) * k, Color(0.15, 0.35, 1.0), true)   # light bar
        # Battenburg, roughly. Yellow and blue blocks down each side.
        for side in [-1.0, 1.0]:
            var sx: float = side
            for i in range(6):
                var col := Color(0.95, 0.85, 0.1) if i % 2 == 0 else Color(0.1, 0.25, 0.7)
                _mesh(Vector3(0.02, 0.18, 0.38) * k, Vector3(sx * 0.705, 0.62, -1.15 + i * 0.38) * k, col, false, 0.4)
    return true


## One of the generated cars. Already at game scale with the nose on +Z and the
## wheels as separate meshes (FL_Wheel etc.); cars.json says where everything is.
func _build_generated(info: Dictionary, paint: Color, police: bool) -> bool:
    var scene = load(info["path"])
    if not scene is PackedScene:
        return false
    var model := (scene as PackedScene).instantiate() as Node3D
    if model == null:
        return false
    model.name = "Model"
    add_child(model)
    var wheels := {}
    for n in model.find_children("*", "MeshInstance3D", true, false):
        var mi: MeshInstance3D = n
        var key := String(mi.name)
        if mi.get_parent() is VehicleWheel3D or key.ends_with("_Wheel"):
            wheels[key] = mi
        elif key == "Car" or key == "Mirrors":
            _restyle(mi, paint, 0.45, 0.28, Color.BLACK, 0.0)
            # Car carries baked ambient occlusion in its vertex colours.
            (mi.get_surface_override_material(0) as StandardMaterial3D).vertex_color_use_as_albedo = key == "Car"
        elif key == "Windows":
            mi.material_override = glass_material()
        elif key == "FrontLights":
            _restyle(mi, Color.WHITE, 0.0, 0.2, Color(1.0, 0.95, 0.85), 2.5)
        elif key == "RearLights":
            _restyle(mi, Color(1.0, 0.3, 0.25), 0.0, 0.2, Color(1.0, 0.2, 0.15), 1.2)
    if wheels.size() != 4:
        push_warning("Car: expected 4 wheel meshes in %s" % info["path"])
        model.free()
        return false

    mass = float(info["mass"])
    var r: float = info["wheel_r"]
    center_of_mass = Vector3(0.0, r + 0.02, 0.0)
    for b in info["boxes"]:
        _shape(_v3(b[0]), _v3(b[1]))

    _wheel_scale = 1.0
    for key in wheels:
        var mi: MeshInstance3D = wheels[key]
        var holder := mi.get_parent() as Node3D
        var local := mi.transform
        if holder != model:
            local = holder.transform * local
        var centre: Vector3 = local * mi.get_aabb().get_center()
        var front := centre.z > 0.0
        _add_wheel(centre, front, not front, mi.get_aabb().size.y * 0.5, mi)
        if holder != model:
            holder.free()

    _headlamp(_v3(info["lamp"]))
    var nose: float = info["nose_z"]
    var tail: float = info["tail_z"]
    var fy: float = info["plate_front_y"]
    var ry: float = info["plate_rear_y"]
    _mesh(Vector3(0.52, 0.12, 0.02), Vector3(0.0, fy, nose + 0.012), Color(0.92, 0.92, 0.9), false, 0.5)
    _mesh(Vector3(0.52, 0.12, 0.02), Vector3(0.0, ry, tail - 0.012), Color(0.95, 0.8, 0.1), false, 0.5)
    _plate_text(Vector3(0.0, fy, nose + 0.025), 0.0)
    _plate_text(Vector3(0.0, ry, tail - 0.025), PI)

    if police:
        var roof := _v3(info["roof"])
        _mesh(Vector3(0.95, 0.1, 0.28), roof + Vector3(0.0, 0.05, 0.0), Color(0.15, 0.35, 1.0), true)   # light bar
        # Battenburg down each side, between the arches' tops and the windows.
        var lo := r * 2.0 + 0.09
        var hi: float = float(info["belt_y"]) - 0.04
        var h := minf(0.26, hi - lo)
        var y := hi - h / 2.0
        var x: float = info["side_x"]
        var n := 8
        var run: float = float(info["length"]) * 0.82
        for side in [-1.0, 1.0]:
            for i in range(n):
                var col := Color(0.95, 0.85, 0.1) if i % 2 == 0 else Color(0.1, 0.25, 0.7)
                var z := -run / 2.0 + run * (i + 0.5) / n
                _mesh(Vector3(0.02, h, run / n), Vector3(float(side) * x, y, z), col, false, 0.4)
    return true


static var _glass: StandardMaterial3D = null


## Tinted, see-through, shiny: the generated cars have interiors to see.
static func glass_material() -> StandardMaterial3D:
    if _glass == null:
        _glass = StandardMaterial3D.new()
        _glass.albedo_color = Color(0.08, 0.1, 0.12, 0.55)
        _glass.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
        _glass.metallic = 0.2
        _glass.roughness = 0.04
        _glass.metallic_specular = 0.9
    return _glass


static func _v3(a: Array) -> Vector3:
    return Vector3(float(a[0]), float(a[1]), float(a[2]))


## Swap an imported material for a tinted copy that keeps its texture.
func _restyle(mi: MeshInstance3D, tint: Color, metal: float, rough: float, glow: Color, glow_energy: float) -> void:
    for s in range(mi.mesh.get_surface_count()):
        var src := mi.get_active_material(s)
        var m: StandardMaterial3D = src.duplicate() if src is StandardMaterial3D else StandardMaterial3D.new()
        m.albedo_color = tint
        m.metallic = metal
        m.roughness = rough
        if glow_energy > 0.0:
            m.emission_enabled = true
            m.emission = glow
            m.emission_energy_multiplier = glow_energy
            m.emission_texture = m.albedo_texture
        mi.set_surface_override_material(s, m)


func _headlamp(pos: Vector3) -> void:
    var lamp := SpotLight3D.new()
    lamp.position = pos
    lamp.rotation_degrees = Vector3(-8.0, 180.0, 0.0)
    lamp.spot_range = 28.0
    lamp.spot_angle = 32.0
    lamp.light_energy = 3.0
    add_child(lamp)


func _physics_process(delta: float) -> void:
    if _wheels.is_empty():
        return
    var controlled: bool = driver != null and driver.is_active and driver.controls_enabled
    var throttle := 0.0
    var steer_input := 0.0
    var handbrake := false
    if controlled:
        throttle = Input.get_axis("move_back", "move_forward")
        steer_input = Input.get_axis("move_right", "move_left")
        handbrake = Input.is_action_pressed("jump")
    elif driver == null and autopilot.size() > 1:
        var ai := _autopilot_inputs()
        throttle = ai.x
        steer_input = ai.y

    var dv := (linear_velocity - _last_vel).length() / delta
    _last_vel = linear_velocity
    jolt = dv

    var basis_now := global_transform.basis
    var up := basis_now.y
    var vel := linear_velocity
    var speed := vel.length()
    forward_speed = vel.dot(basis_now.z)
    var g: float = ProjectSettings.get_setting("physics/3d/default_gravity")

    # ---- Suspension: where is each wheel, and how hard is it pushing? ----
    var space := get_world_3d().direct_space_state
    var grounded := 0
    for w in _wheels:
        var top := global_transform * (w.mount + Vector3.UP * bump_travel)
        var reach := bump_travel + droop_travel + w.radius
        var q := PhysicsRayQueryParameters3D.create(top, top - up * reach, 1, [get_rid()])
        var hit := space.intersect_ray(q)
        w.last_compression = w.compression
        if hit.is_empty():
            w.contact = false
            w.compression = 0.0
            continue
        var dist: float = top.distance_to(hit["position"]) - w.radius
        w.contact = true
        w.compression = clampf(bump_travel + droop_travel - dist, 0.0, bump_travel + droop_travel + 0.1)
        w.point = hit["position"]
        w.normal = hit["normal"]
        grounded += 1

    # Spring rate from the ride frequency: k = m_corner * (2 pi f)^2.
    var corner_mass := mass / 4.0
    var k := corner_mass * pow(TAU * ride_hz, 2.0)
    var c := 2.0 * damping * sqrt(k * corner_mass)
    for w in _wheels:
        if not w.contact:
            w.load = 0.0
            continue
        var x := w.compression - droop_travel          # + = squashed below ride height
        # Capped so a kerb edge (a step in one frame) isn't a hammer blow.
        var v := clampf((w.compression - w.last_compression) / delta, -2.0, 2.0)
        var f := w.static_load + k * x + c * v * (0.75 if v > 0.0 else 1.25)
        var over := w.compression - (bump_travel + droop_travel)
        if over > 0.0:
            f += k * 12.0 * over + c * 3.0 * maxf(v, 0.0)   # bump stop, damped
        w.load = maxf(f, 0.0)
    # Anti-roll bars: pass load from the more squashed side to the other.
    for axle in [[0, 1], [2, 3]]:
        var a: Wheel = _wheels[axle[0]]
        var b: Wheel = _wheels[axle[1]]
        if a.contact and b.contact:
            var t := (a.compression - b.compression) * k * anti_roll
            a.load = maxf(a.load + t, 0.0)
            b.load = maxf(b.load - t, 0.0)
    for w in _wheels:
        if w.contact:
            apply_force(up * w.load, w.point - global_position)

    # ---- Driver inputs -> engine, brakes, steering ----
    var power := 1.0
    var top_speed := 45.0
    if driver != null:
        power = driver.drive_power
        top_speed = driver.top_speed
    elif autopilot.size() > 1:
        top_speed = autopilot_speed
    top_speed = minf(top_speed, speed_cap)
    if forward_speed > speed_cap + 1.0:
        throttle = -1.0           # brakes on, whatever your right foot says
    var drive_force := 0.0
    var brake_force := 0.0
    if throttle > 0.0:
        if forward_speed < -1.0:
            brake_force = throttle * brake_g * mass * g
        else:
            var v := maxf(forward_speed, 0.0)
            drive_force = throttle * mass * launch_accel * power * minf(1.0, power_knee / maxf(v, 0.1))
            drive_force *= clampf((minf(top_speed, model_top_speed) - v) / 2.5, 0.0, 1.0)   # limiter
    elif throttle < 0.0:
        if forward_speed > 1.0:
            brake_force = -throttle * brake_g * mass * g
        elif forward_speed > -reverse_speed:
            drive_force = throttle * mass * 3.0
    var holding := throttle == 0.0 and ((not controlled and autopilot.size() < 2) or speed < 0.6)

    # Speed-sensitive lock, and a nudge into slides so they're catchable.
    var lock := lerpf(lock_slow, lock_fast, clampf(speed / 38.0, 0.0, 1.0))
    var target := steer_input * lock
    var local_v := basis_now.inverse() * vel
    if speed > 4.0 and local_v.z > 0.0 and grounded >= 3:
        var beta := atan2(local_v.x, local_v.z)
        target += clampf(beta * countersteer, -0.35, 0.35)
    var rate := steer_speed * (1.6 if absf(target) < absf(_steer) else 1.0)
    _steer = move_toward(_steer, clampf(target, -lock_slow, lock_slow), rate * delta)

    # ---- Tyres ----
    var drive_wheels := 0
    for w in _wheels:
        if w.drive and w.contact:
            drive_wheels += 1
    slip = 0.0
    for w in _wheels:
        w.sliding = 0.0
        if not w.contact or w.load <= 0.0:
            continue
        var n := w.normal
        var heading := basis_now.z.rotated(up, _steer) if w.steer else basis_now.z
        var fwd := (heading - n * heading.dot(n)).normalized()
        var side := n.cross(fwd).normalized()
        var r := w.point - global_position
        var pv := vel + angular_velocity.cross(r)
        var vf := pv.dot(fwd)
        var vs := pv.dot(side)
        var load := minf(w.load, w.static_load * 2.5)
        var rear_hand := handbrake and not w.steer
        var mu := grip * (handbrake_grip if rear_hand else 1.0)
        var max_f := mu * load
        var m_eff := corner_mass / delta        # force that would stop this corner dead in one step

        # Sideways: rises with slip angle to a peak, then eases off to sliding grip.
        var alpha := atan2(vs, maxf(absf(vf), 0.5))
        var a := absf(alpha)
        var curve := a / peak_slip if a < peak_slip else lerpf(1.0, slide_grip / grip, clampf((a - peak_slip) / (peak_slip * 2.5), 0.0, 1.0))
        var fy := -signf(vs) * max_f * curve
        fy = clampf(fy, -absf(vs) * m_eff, absf(vs) * m_eff)

        # Along: engine, brakes, handbrake, rolling resistance.
        var fx := 0.0
        if w.drive and drive_wheels > 0:
            fx += drive_force / drive_wheels
        var bf := brake_force * (brake_front if w.steer else 1.0 - brake_front) * 0.5
        if rear_hand:
            bf = maxf(bf, slide_grip * load * 0.9)
        if holding:
            bf = maxf(bf, 0.5 * load)
        bf += 0.012 * load
        fx -= signf(vf) * minf(bf, absf(vf) * m_eff)

        # Grip is shared: cornering + driving/braking can't add up to more than the tyre has.
        # Traction control trims the engine first so the rear doesn't just step out.
        if not rear_hand and w.drive and fx * vf > 0.0:
            var room := sqrt(maxf(max_f * max_f - fy * fy, 0.0))
            fx = clampf(fx, -maxf(room, 0.25 * max_f), maxf(room, 0.25 * max_f))
        var total := sqrt(fx * fx + fy * fy)
        if total > max_f:
            fx *= max_f / total
            fy *= max_f / total
            w.sliding = clampf((total - max_f) / max_f + (1.0 if rear_hand and absf(vf) > 2.0 else 0.0), 0.0, 1.0)
        if a > peak_slip * 1.5 and absf(vs) > 1.5:
            w.sliding = maxf(w.sliding, clampf((a - peak_slip) / 0.3, 0.0, 1.0))
        slip = maxf(slip, w.sliding)

        apply_force(fwd * fx + side * fy, w.point - global_position)

        # Spin the wheel to match the road (a locked rear just stops).
        if rear_hand:
            pass
        else:
            w.spin = fmod(w.spin + vf / w.radius * delta, TAU)

    # ---- Aero ----
    apply_central_force(-vel * speed * drag)
    if grounded > 0 and up.y > 0.5:
        apply_central_force(-up * minf(downforce * forward_speed * forward_speed, mass * g * 0.6))

    _update_wheel_visuals(delta)
    _auto_right(delta)


## Where someone sits, in car space: hips on the cushion, facing +Z. British, so the
## driver's on the right (-X). Rough per model; the A02City is the one Neil drives.
func seat_transform(which: String) -> Transform3D:
    # The origin is where the sitter's feet go: the "Driving" pose holds the hips
    # ~0.57 m above them, so this sits near the floor pan, not the cushion.
    var x := 0.37
    var y := 0.02
    var z := 0.1
    match model_name:
        "a02city", "":
            x = 0.36
            y = 0.08
            z = 0.2
        "van":
            z = 0.55
            y = 0.45
        "suv":
            y = 0.3
        "supermini":
            x = 0.34
            y = 0.02
            z = 0.2
    if which == "driver":
        x = -x
    return Transform3D(Basis(), Vector3(x, y, z))


## Who's in which seat, for whoever's asking.
func seat_free(which: String) -> bool:
    return (driver if which == "driver" else passenger) == null


## Drive yourself along `route` (world x/z). Clears when you hand it a fresh one.
func drive_route(route: PackedVector2Array, speed: float) -> void:
    autopilot = route
    autopilot_speed = speed
    autopilot_done = false
    _ap_seg = 0


func stop_autopilot() -> void:
    autopilot = PackedVector2Array()
    autopilot_done = false


## Pure pursuit: aim at a point a little way up the route, and slow for bends.
## Returns (throttle, steer).
func _autopilot_inputs() -> Vector2:
    var here := Vector2(global_position.x, global_position.z)
    # Move along the route as we pass points.
    while _ap_seg < autopilot.size() - 2:
        var a := autopilot[_ap_seg]
        var b := autopilot[_ap_seg + 1]
        var ab := b - a
        if ab.length_squared() < 0.01 or (here - a).dot(ab) / ab.length_squared() > 1.0:
            _ap_seg += 1
        else:
            break
    var end := autopilot[autopilot.size() - 1]
    var to_end := here.distance_to(end)
    var speed := maxf(forward_speed, 0.0)
    # Wedged on a corner: back out on the opposite lock for a moment.
    var dt := get_physics_process_delta_time()
    if _ap_reverse > 0.0:
        _ap_reverse -= dt
        var lk := _route_point_ahead(here, 4.0)
        var l2 := global_transform.basis.inverse() * Vector3(lk.x - here.x, 0.0, lk.y - here.y)
        return Vector2(-0.7, -signf(atan2(l2.x, l2.z)))
    var look := _route_point_ahead(here, 3.0 + speed * 0.55)
    var far := _route_point_ahead(here, 10.0 + speed * 1.6)
    var local := global_transform.basis.inverse() * Vector3(look.x - here.x, 0.0, look.y - here.y)
    var angle := atan2(local.x, local.z)
    var lock := lerpf(lock_slow, lock_fast, clampf(speed / 38.0, 0.0, 1.0))
    var steer := clampf(angle / maxf(lock, 0.05), -1.0, 1.0)
    var flocal := global_transform.basis.inverse() * Vector3(far.x - here.x, 0.0, far.y - here.y)
    var bend := absf(atan2(flocal.x, flocal.z))
    var want := autopilot_speed * clampf(1.0 - bend * 1.3, 0.25, 1.0)
    want = minf(want, maxf(to_end * 0.45, 0.0))   # ease in to a stop at the end
    if to_end < 3.5:
        want = 0.0
        if speed < 0.4:
            autopilot_done = true
    var throttle := clampf((want - forward_speed) * 0.35, -1.0, 1.0)
    if want == 0.0 and speed < 0.6:
        throttle = 0.0
    if throttle > 0.3 and absf(forward_speed) < 0.4:
        _ap_stuck += dt
        if _ap_stuck > 1.2:
            _ap_stuck = 0.0
            _ap_reverse = 1.4
    else:
        _ap_stuck = 0.0
    return Vector2(throttle, steer)


func _route_point_ahead(here: Vector2, dist: float) -> Vector2:
    var i := _ap_seg
    var a := autopilot[i]
    var b := autopilot[i + 1]
    # Start from the closest point on the current segment.
    var p := Geometry2D.get_closest_point_to_segment(here, a, b)
    var left := dist
    while true:
        var seg_left := p.distance_to(b)
        if seg_left >= left or i >= autopilot.size() - 2:
            return p + (b - p).normalized() * minf(left, seg_left) if seg_left > 0.001 else b
        left -= seg_left
        i += 1
        p = autopilot[i]
        b = autopilot[i + 1]
    return b


func _update_wheel_visuals(delta: float) -> void:
    for w in _wheels:
        if w.pivot == null:
            continue
        # Hub height follows the suspension; with no ground under it, droop.
        var drop := droop_travel - w.compression if w.contact else droop_travel
        var y := w.pivot.position.y
        var goal := w.mount.y - drop
        w.pivot.position = Vector3(w.mount.x, y + (goal - y) * (1.0 - exp(-30.0 * delta)) if not w.contact else goal, w.mount.z)
        w.pivot.rotation = Vector3(0.0, _steer if w.steer else 0.0, 0.0)
        w.spinner.rotation = Vector3(w.spin, 0.0, 0.0)


## If it's on its roof and not moving, put it back on its wheels after 2 s.
func _auto_right(delta: float) -> void:
    if global_transform.basis.y.y < 0.3 and linear_velocity.length() < 2.0:
        _flip_timer += delta
        if _flip_timer > 2.0:
            _flip_timer = 0.0
            var f: Vector3 = global_transform.basis.z
            f.y = 0.0
            if f.length() < 0.1:
                f = Vector3.BACK
            var heading := atan2(f.x, f.z)
            global_transform = Transform3D(Basis(Vector3.UP, heading), global_position + Vector3.UP)
            linear_velocity = Vector3.ZERO
            angular_velocity = Vector3.ZERO
    else:
        _flip_timer = 0.0


func _shape(size: Vector3, pos: Vector3) -> void:
    var cs := CollisionShape3D.new()
    var box := BoxShape3D.new()
    box.size = size
    cs.shape = box
    cs.position = pos
    add_child(cs)


func _mesh(size: Vector3, pos: Vector3, color: Color, glow := false, rough := 0.4, metal := 0.0, rot_x := 0.0) -> void:
    var mi := MeshInstance3D.new()
    var bm := BoxMesh.new()
    bm.size = size
    mi.mesh = bm
    mi.position = pos
    mi.rotation.x = rot_x
    var m := StandardMaterial3D.new()
    m.albedo_color = color
    m.roughness = rough
    m.metallic = metal
    if glow:
        m.emission_enabled = true
        m.emission = color
        m.emission_energy_multiplier = 3.0
    mi.material_override = m
    add_child(mi)


## Greybox hatchback, a bit less grey. Front is +Z.
func _build_body(paint: Color, police: bool) -> void:
    var shiny := 0.22
    var metal := 0.35
    var trim := Color(0.06, 0.06, 0.07)
    var glass := Color(0.04, 0.05, 0.07)

    _mesh(Vector3(1.75, 0.5, 4.0), Vector3(0.0, 0.75, 0.0), paint, false, shiny, metal)           # body
    _mesh(Vector3(1.5, 0.52, 2.1), Vector3(0.0, 1.26, -0.3), paint, false, shiny, metal)         # cabin
    _mesh(Vector3(1.45, 0.05, 1.75), Vector3(0.0, 1.54, -0.35), paint.darkened(0.1), false, shiny, metal)  # roof

    # Glass: raked windscreen, rear screen, side windows.
    _mesh(Vector3(1.42, 0.62, 0.04), Vector3(0.0, 1.25, 0.82), glass, false, 0.04, 0.6, -0.6)
    _mesh(Vector3(1.42, 0.5, 0.04), Vector3(0.0, 1.27, -1.37), glass, false, 0.04, 0.6, 0.45)
    for side in [-1.0, 1.0]:
        var sx: float = side
        _mesh(Vector3(0.03, 0.36, 1.75), Vector3(sx * 0.755, 1.3, -0.3), glass, false, 0.04, 0.6)
        _mesh(Vector3(0.02, 0.45, 0.02), Vector3(sx * 0.877, 0.82, 0.25), trim)                  # door shut lines
        _mesh(Vector3(0.02, 0.45, 0.02), Vector3(sx * 0.877, 0.82, -0.95), trim)
        _mesh(Vector3(0.03, 0.04, 0.16), Vector3(sx * 0.885, 0.92, 0.05), trim, false, 0.3, 0.8)  # handle
        _mesh(Vector3(0.2, 0.12, 0.1), Vector3(sx * 0.95, 1.15, 0.62), paint, false, shiny, metal)  # mirror
        _mesh(Vector3(0.04, 0.34, 1.0), Vector3(sx * 0.88, 0.6, 1.3), trim)                       # arches
        _mesh(Vector3(0.04, 0.34, 1.0), Vector3(sx * 0.88, 0.6, -1.25), trim)
        _mesh(Vector3(0.38, 0.14, 0.05), Vector3(sx * 0.58, 0.88, 2.0), Color(1.0, 0.95, 0.85), true)   # headlights
        _mesh(Vector3(0.32, 0.16, 0.05), Vector3(sx * 0.62, 0.9, -2.0), Color(0.75, 0.03, 0.03), true)  # tail lights

    _mesh(Vector3(1.8, 0.22, 0.18), Vector3(0.0, 0.55, 2.05), trim, false, 0.6)                 # bumpers
    _mesh(Vector3(1.8, 0.22, 0.18), Vector3(0.0, 0.55, -2.05), trim, false, 0.6)
    _mesh(Vector3(0.75, 0.14, 0.03), Vector3(0.0, 0.8, 2.01), trim, false, 0.5)                 # grille

    # UK plates: white on the front, yellow on the back.
    _mesh(Vector3(0.52, 0.12, 0.02), Vector3(0.0, 0.55, 2.15), Color(0.92, 0.92, 0.9), false, 0.5)
    _mesh(Vector3(0.52, 0.12, 0.02), Vector3(0.0, 0.8, -2.025), Color(0.95, 0.8, 0.1), false, 0.5)
    _plate_text(Vector3(0.0, 0.55, 2.165), 0.0)
    _plate_text(Vector3(0.0, 0.8, -2.04), PI)

    if police:
        _mesh(Vector3(1.0, 0.12, 0.3), Vector3(0.0, 1.62, -0.3), Color(0.15, 0.35, 1.0), true)   # light bar
        for side in [-1.0, 1.0]:
            var sx: float = side
            _mesh(Vector3(0.02, 0.2, 3.9), Vector3(sx * 0.878, 0.78, 0.0), Color(0.95, 0.85, 0.1), false, 0.4)
            _mesh(Vector3(0.021, 0.1, 3.9), Vector3(sx * 0.879, 0.78, 0.0), Color(0.1, 0.25, 0.7), false, 0.4)


func _plate_text(pos: Vector3, rot_y: float) -> void:
    var l := Label3D.new()
    l.text = plate
    l.font_size = 26
    l.pixel_size = 0.004
    l.outline_size = 0
    l.modulate = Color(0.05, 0.05, 0.05)
    l.position = pos
    l.rotation.y = rot_y
    add_child(l)


## A wheel with its hub at `pos` (car space, at ride height). The visual mesh, if
## given, is moved onto a pivot (steers, rides the suspension) and a spinner (rolls).
func _add_wheel(pos: Vector3, steer: bool, traction: bool, radius := 0.35, visual: MeshInstance3D = null) -> Wheel:
    var w := Wheel.new()
    w.mount = pos
    w.radius = radius
    w.steer = steer
    w.drive = traction
    w.left = pos.x > 0.0
    w.pivot = Node3D.new()
    w.pivot.name = "Wheel%d" % _wheels.size()
    w.pivot.position = pos
    add_child(w.pivot)
    w.spinner = Node3D.new()
    w.pivot.add_child(w.spinner)
    _wheels.append(w)
    _sort_wheels()

    if visual != null:
        # The model's wheel vertices sit where the wheel is on the car, so shift the
        # mesh back by its own centre to put the hub on the pivot.
        var centre: Vector3 = visual.get_aabb().get_center()
        visual.get_parent().remove_child(visual)
        visual.owner = null
        visual.transform = Transform3D(Basis().scaled(Vector3.ONE * _wheel_scale), -centre * _wheel_scale)
        w.spinner.add_child(visual)
        return w

    var mi := MeshInstance3D.new()
    var cm := CylinderMesh.new()
    cm.top_radius = radius
    cm.bottom_radius = radius
    cm.height = 0.25
    mi.mesh = cm
    mi.rotation.z = PI * 0.5
    var m := StandardMaterial3D.new()
    m.albedo_color = Color(0.08, 0.08, 0.08)
    mi.material_override = m
    w.spinner.add_child(mi)
    var hub := MeshInstance3D.new()
    var hm := CylinderMesh.new()
    hm.top_radius = radius * 0.57
    hm.bottom_radius = radius * 0.57
    hm.height = 0.27
    hub.mesh = hm
    hub.rotation.z = PI * 0.5
    var hub_mat := StandardMaterial3D.new()
    hub_mat.albedo_color = Color(0.6, 0.6, 0.62)
    hub_mat.metallic = 0.8
    hub_mat.roughness = 0.3
    hub.material_override = hub_mat
    w.spinner.add_child(hub)
    return w


## Front pair first, then rear; left before right in each (the anti-roll bars pair
## them up). Also share the car's weight out by how far each axle is from the
## centre of mass.
func _sort_wheels() -> void:
    _wheels.sort_custom(func(a: Wheel, b: Wheel) -> bool:
        if absf(a.mount.z - b.mount.z) > 0.5:
            return a.mount.z > b.mount.z
        return a.left and not b.left)
    if _wheels.size() < 4:
        return
    var zf := (_wheels[0].mount.z + _wheels[1].mount.z) / 2.0
    var zr := (_wheels[2].mount.z + _wheels[3].mount.z) / 2.0
    var g: float = ProjectSettings.get_setting("physics/3d/default_gravity")
    var front_share := clampf((center_of_mass.z - zr) / maxf(zf - zr, 0.1), 0.3, 0.7)
    for i in range(4):
        var share := front_share if i < 2 else 1.0 - front_share
        _wheels[i].static_load = mass * g * share / 2.0
