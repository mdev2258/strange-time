extends VehicleBody3D
## A car. Front is +Z. Rear-wheel drive, because it's funnier.
## Models: the A02City hatchback ("a02city"), or one of the generated cars in
## assets/cars/gen (supermini, hatch, saloon, estate, suv, van; see tools/cars).
## A greybox if neither loads.
## Driven by whichever personality is sitting in it; Neil's has a 30 mph limiter.

const MODEL_PATH := "res://assets/cars/A02City.glb"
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
var max_engine_force := 2600.0
var max_brake := 30.0
var max_steer := 0.5
var plate := "KN19 NEL"
## Downforce in newtons per (m/s)^2. At 30 m/s (~67 mph) that's ~5.4 kN, about half
## the car's weight again. Turn it up if it still feels floaty, down if it feels glued.
var downforce := 6.0
## Never push down harder than this many times the car's own weight.
var max_downforce_ratio := 1.2

var _rear_wheels: Array[VehicleWheel3D] = []
var _flip_timer := 0.0
var _wheel_scale := WHEEL_SCALE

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
    linear_damp = 0.12
    angular_damp = 0.6

    var info: Dictionary = models().get(model, {})
    if info.has("boxes") and _build_generated(info, paint, police):
        return
    var scene = load(MODEL_PATH) if ResourceLoader.exists(MODEL_PATH) else null
    if scene is PackedScene and _build_model(scene, paint, police):
        return
    _build_greybox(paint, police)


func _build_greybox(paint: Color, police: bool) -> void:
    _shape(Vector3(1.75, 0.6, 4.0), Vector3(0.0, 0.8, 0.0))
    _shape(Vector3(1.5, 0.5, 2.0), Vector3(0.0, 1.35, -0.25))

    _build_body(paint, police)
    _headlamp(Vector3(0.0, 0.9, 2.1))

    _add_wheel(Vector3(0.8, 0.5, 1.3), true, false)
    _add_wheel(Vector3(-0.8, 0.5, 1.3), true, false)
    _rear_wheels.append(_add_wheel(Vector3(0.8, 0.5, -1.25), false, true))
    _rear_wheels.append(_add_wheel(Vector3(-0.8, 0.5, -1.25), false, true))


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
        # Hang the suspension a bit above the hub so it settles at the model's ride height.
        var w := _add_wheel(centre + Vector3.UP * 0.1, front, not front, radius, mi)
        if not front:
            _rear_wheels.append(w)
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
    max_engine_force = 2600.0 * mass / 1100.0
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
        var w := _add_wheel(centre + Vector3.UP * 0.1, front, not front, mi.get_aabb().size.y * 0.5, mi)
        if not front:
            _rear_wheels.append(w)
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
    var controlled: bool = driver != null and driver.is_active and driver.controls_enabled
    var throttle := 0.0
    var steer_input := 0.0
    var handbrake := false
    if controlled:
        throttle = Input.get_axis("move_back", "move_forward")
        steer_input = Input.get_axis("move_right", "move_left")
        handbrake = Input.is_action_pressed("jump")

    var speed := linear_velocity.length()
    var forward_speed := linear_velocity.dot(global_transform.basis.z)
    var steer_limit := max_steer * (1.0 - clampf(speed / 45.0, 0.0, 0.55))
    steering = move_toward(steering, steer_input * steer_limit, 2.5 * delta)

    var power := 1.0
    var top := 30.0
    if driver != null:
        power = driver.drive_power
        top = driver.top_speed

    var force := 0.0
    var braking := 0.0
    if throttle > 0.0:
        if forward_speed < -1.0:
            braking = max_brake
        elif forward_speed < top:
            force = throttle * max_engine_force * power
    elif throttle < 0.0:
        if forward_speed > 1.0:
            braking = max_brake * -throttle
        elif forward_speed > -7.0:
            force = throttle * max_engine_force * 0.6
    elif not controlled or speed < 0.5:
        braking = 2.0
    else:
        braking = 0.6  # engine braking

    engine_force = force
    brake = braking
    for w in _rear_wheels:
        w.brake = 45.0 if handbrake else braking
        w.wheel_friction_slip = 1.6 if handbrake else 3.5

    _apply_downforce(forward_speed)
    _auto_right(delta)


## Push the car into the road, scaling with speed squared like real aero.
## Only while it's roughly upright, so it doesn't pin itself to its roof.
func _apply_downforce(forward_speed: float) -> void:
    var up: Vector3 = global_transform.basis.y
    if up.y < 0.5:
        return
    var g: float = ProjectSettings.get_setting("physics/3d/default_gravity")
    var force := minf(downforce * forward_speed * forward_speed, mass * g * max_downforce_ratio)
    apply_central_force(-up * force)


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


func _add_wheel(pos: Vector3, steer: bool, traction: bool, radius := 0.35, visual: MeshInstance3D = null) -> VehicleWheel3D:
    var w := VehicleWheel3D.new()
    w.position = pos
    w.use_as_steering = steer
    w.use_as_traction = traction
    w.wheel_radius = radius
    w.wheel_rest_length = 0.2 if visual == null else 0.15
    w.suspension_travel = 0.2 if visual == null else 0.15
    w.suspension_stiffness = 50.0
    w.suspension_max_force = 8000.0
    w.damping_compression = 0.4
    w.damping_relaxation = 0.6
    w.wheel_friction_slip = 3.5
    w.wheel_roll_influence = 0.1
    add_child(w)

    if visual != null:
        # The model's wheel vertices sit where the wheel is on the car, so shift the
        # mesh back by its own centre to put the hub on the wheel's origin.
        var centre: Vector3 = visual.get_aabb().get_center()
        visual.get_parent().remove_child(visual)
        visual.owner = null
        visual.transform = Transform3D(Basis().scaled(Vector3.ONE * _wheel_scale), -centre * _wheel_scale)
        w.add_child(visual)
        return w

    var mi := MeshInstance3D.new()
    var cm := CylinderMesh.new()
    cm.top_radius = 0.35
    cm.bottom_radius = 0.35
    cm.height = 0.25
    mi.mesh = cm
    mi.rotation.z = PI * 0.5
    var m := StandardMaterial3D.new()
    m.albedo_color = Color(0.08, 0.08, 0.08)
    mi.material_override = m
    w.add_child(mi)
    var hub := MeshInstance3D.new()
    var hm := CylinderMesh.new()
    hm.top_radius = 0.2
    hm.bottom_radius = 0.2
    hm.height = 0.27
    hub.mesh = hm
    hub.rotation.z = PI * 0.5
    var hub_mat := StandardMaterial3D.new()
    hub_mat.albedo_color = Color(0.6, 0.6, 0.62)
    hub_mat.metallic = 0.8
    hub_mat.roughness = 0.3
    hub.material_override = hub_mat
    w.add_child(hub)
    return w
