extends RefCounted
## Greybox person. Everyone gets the same proportions and the same face.
## Faces -Z.

const SKIN := Color(0.87, 0.72, 0.62)


static func build(parent: Node3D, jacket: Color, trousers: Color) -> Dictionary:
    var root := Node3D.new()
    root.name = "Visual"
    parent.add_child(root)

    _part(root, _box(Vector3(0.42, 0.85, 0.26)), Vector3(0.0, 0.43, 0.0), trousers)

    var torso := CapsuleMesh.new()
    torso.radius = 0.27
    torso.height = 0.85
    _part(root, torso, Vector3(0.0, 1.2, 0.0), jacket)

    var head := SphereMesh.new()
    head.radius = 0.16
    head.height = 0.32
    _part(root, head, Vector3(0.0, 1.78, 0.0), SKIN)

    # Eyes, so you can tell which way they're facing.
    _part(root, _box(Vector3(0.2, 0.04, 0.03)), Vector3(0.0, 1.81, -0.15), Color(0.08, 0.08, 0.08))

    var fist_mesh := SphereMesh.new()
    fist_mesh.radius = 0.08
    fist_mesh.height = 0.16
    var fist := _part(root, fist_mesh, Vector3(0.3, 1.15, -0.1), SKIN)

    return {"root": root, "fist": fist}


static func _box(size: Vector3) -> BoxMesh:
    var b := BoxMesh.new()
    b.size = size
    return b


static func _part(root: Node3D, mesh: Mesh, pos: Vector3, color: Color) -> MeshInstance3D:
    var mi := MeshInstance3D.new()
    mi.mesh = mesh
    mi.position = pos
    var m := StandardMaterial3D.new()
    m.albedo_color = color
    m.roughness = 0.85
    mi.material_override = m
    root.add_child(mi)
    return mi
