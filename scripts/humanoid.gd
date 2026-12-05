extends RefCounted
## Greybox person with jointed arms and legs and a procedural walk cycle.
## Everyone gets the same proportions and the same face. Faces -Z.
##
## build() returns a Dictionary of parts. Call animate() every physics frame with
## the horizontal speed, and punch() to throw a right hand.

const SKIN := Color(0.87, 0.72, 0.62)
const SHOES := Color(0.07, 0.06, 0.06)
const PUNCH_TIME := 0.22


static func build(parent: Node3D, jacket: Color, trousers: Color, hair := Color(0.2, 0.14, 0.09)) -> Dictionary:
    var root := Node3D.new()
    root.name = "Visual"
    parent.add_child(root)

    var cloth := 0.9
    # Legs hang from hip pivots so they can swing.
    var leg_l := _pivot(root, Vector3(-0.11, 0.9, 0.0))
    var leg_r := _pivot(root, Vector3(0.11, 0.9, 0.0))
    for leg in [leg_l, leg_r]:
        var l: Node3D = leg
        _part(l, _box(Vector3(0.17, 0.82, 0.2)), Vector3(0.0, -0.42, 0.0), trousers, cloth)
        _part(l, _box(Vector3(0.18, 0.1, 0.3)), Vector3(0.0, -0.85, -0.05), SHOES, 0.4)

    var torso := CapsuleMesh.new()
    torso.radius = 0.25
    torso.height = 0.8
    _part(root, torso, Vector3(0.0, 1.27, 0.0), jacket, cloth)
    # Collar, so jackets read as jackets.
    _part(root, _box(Vector3(0.3, 0.08, 0.22)), Vector3(0.0, 1.62, 0.0), jacket.darkened(0.25), cloth)

    var neck := CylinderMesh.new()
    neck.top_radius = 0.06
    neck.bottom_radius = 0.07
    neck.height = 0.12
    _part(root, neck, Vector3(0.0, 1.68, 0.0), SKIN, 0.6)

    var head := SphereMesh.new()
    head.radius = 0.14
    head.height = 0.3
    _part(root, head, Vector3(0.0, 1.85, 0.0), SKIN, 0.6)
    var hair_mesh := SphereMesh.new()
    hair_mesh.radius = 0.15
    hair_mesh.height = 0.2
    _part(root, hair_mesh, Vector3(0.0, 1.93, 0.02), hair, 0.8)
    # Eyes and a nose, so you can tell which way they're facing.
    _part(root, _box(Vector3(0.035, 0.03, 0.02)), Vector3(-0.05, 1.87, -0.133), Color(0.05, 0.05, 0.05), 0.3)
    _part(root, _box(Vector3(0.035, 0.03, 0.02)), Vector3(0.05, 1.87, -0.133), Color(0.05, 0.05, 0.05), 0.3)
    _part(root, _box(Vector3(0.03, 0.05, 0.04)), Vector3(0.0, 1.83, -0.145), SKIN.darkened(0.08), 0.6)

    # Arms hang from shoulder pivots.
    var arm_l := _pivot(root, Vector3(-0.32, 1.55, 0.0))
    var arm_r := _pivot(root, Vector3(0.32, 1.55, 0.0))
    for arm in [arm_l, arm_r]:
        var a: Node3D = arm
        var sleeve := CapsuleMesh.new()
        sleeve.radius = 0.075
        sleeve.height = 0.62
        _part(a, sleeve, Vector3(0.0, -0.3, 0.0), jacket, cloth)
        var hand := SphereMesh.new()
        hand.radius = 0.065
        hand.height = 0.13
        _part(a, hand, Vector3(0.0, -0.64, 0.0), SKIN, 0.6)

    return {
        "root": root, "leg_l": leg_l, "leg_r": leg_r, "arm_l": arm_l, "arm_r": arm_r,
        "phase": 0.0, "punch": 0.0,
    }


## Swing arms and legs based on horizontal speed (m/s).
static func animate(parts: Dictionary, speed: float, delta: float) -> void:
    var phase: float = parts["phase"]
    var stride := clampf(speed / 4.0, 0.0, 1.0)
    phase += delta * (3.0 + speed * 1.6)
    parts["phase"] = phase
    var swing := sin(phase) * 0.75 * stride
    var blend := 1.0 - exp(-14.0 * delta)

    var leg_l: Node3D = parts["leg_l"]
    var leg_r: Node3D = parts["leg_r"]
    var arm_l: Node3D = parts["arm_l"]
    var arm_r: Node3D = parts["arm_r"]
    leg_l.rotation.x = lerpf(leg_l.rotation.x, swing, blend)
    leg_r.rotation.x = lerpf(leg_r.rotation.x, -swing, blend)
    arm_l.rotation.x = lerpf(arm_l.rotation.x, -swing * 0.8, blend)

    var punch: float = parts["punch"]
    if punch > 0.0:
        punch = maxf(punch - delta, 0.0)
        parts["punch"] = punch
        var t := 1.0 - punch / PUNCH_TIME
        arm_r.rotation.x = sin(t * PI) * PI * 0.5   # straight out in front
    else:
        arm_r.rotation.x = lerpf(arm_r.rotation.x, swing * 0.8, blend)


static func punch(parts: Dictionary) -> void:
    parts["punch"] = PUNCH_TIME


static func _pivot(root: Node3D, pos: Vector3) -> Node3D:
    var p := Node3D.new()
    p.position = pos
    root.add_child(p)
    return p


static func _box(size: Vector3) -> BoxMesh:
    var b := BoxMesh.new()
    b.size = size
    return b


static func _part(root: Node3D, mesh: Mesh, pos: Vector3, color: Color, rough := 0.85) -> MeshInstance3D:
    var mi := MeshInstance3D.new()
    mi.mesh = mesh
    mi.position = pos
    var m := StandardMaterial3D.new()
    m.albedo_color = color
    m.roughness = rough
    mi.material_override = m
    root.add_child(mi)
    return mi
