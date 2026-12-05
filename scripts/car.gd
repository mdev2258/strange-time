extends VehicleBody3D
## Greybox hatchback. Front is +Z. Rear-wheel drive, because it's funnier.
## Driven by whichever personality is sitting in it; Neil's has a 30 mph limiter.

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


func setup(paint: Color, police := false) -> void:
    add_to_group("vehicles")
    collision_layer = 4   # vehicles: hit the world and players, not NPCs (see npc_util.gd)
    collision_mask = 1
    mass = 1100.0
    center_of_mass_mode = RigidBody3D.CENTER_OF_MASS_MODE_CUSTOM
    center_of_mass = Vector3(0.0, 0.35, 0.0)
    linear_damp = 0.12
    angular_damp = 0.6

    _shape(Vector3(1.75, 0.6, 4.0), Vector3(0.0, 0.8, 0.0))
    _shape(Vector3(1.5, 0.5, 2.0), Vector3(0.0, 1.35, -0.25))

    _build_body(paint, police)

    var lamp := SpotLight3D.new()
    lamp.position = Vector3(0.0, 0.9, 2.1)
    lamp.rotation_degrees = Vector3(-8.0, 180.0, 0.0)
    lamp.spot_range = 28.0
    lamp.spot_angle = 32.0
    lamp.light_energy = 3.0
    add_child(lamp)

    _add_wheel(Vector3(0.8, 0.5, 1.3), true, false)
    _add_wheel(Vector3(-0.8, 0.5, 1.3), true, false)
    _rear_wheels.append(_add_wheel(Vector3(0.8, 0.5, -1.25), false, true))
    _rear_wheels.append(_add_wheel(Vector3(-0.8, 0.5, -1.25), false, true))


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


func _add_wheel(pos: Vector3, steer: bool, traction: bool) -> VehicleWheel3D:
    var w := VehicleWheel3D.new()
    w.position = pos
    w.use_as_steering = steer
    w.use_as_traction = traction
    w.wheel_radius = 0.35
    w.wheel_rest_length = 0.2
    w.suspension_travel = 0.2
    w.suspension_stiffness = 50.0
    w.suspension_max_force = 8000.0
    w.damping_compression = 0.4
    w.damping_relaxation = 0.6
    w.wheel_friction_slip = 3.5
    w.wheel_roll_influence = 0.1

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
    add_child(w)
    return w
