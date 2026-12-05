extends RefCounted
## Greybox town for the vertical slice.
## Roads every 50 m in a 4x4 grid of blocks. Most blocks are terraced houses;
## a few special blocks hold the story locations. Returns a Dictionary of
## named positions the missions use.
##
## Hints planted here (keep them subtle when adding art later):
##  - Neil's flat and Kane's flat are built by the SAME function: same layout,
##    same red mug, same stain on the floor, same poster, both "Flat 2B".
##  - The car Kane is told to nick on "Mill Road" is parked outside Neil's door.

const SPACING := 50.0
const ROAD_W := 10.0
const BLOCK_HALF := 20.0
const PAVEMENT := 2.0

const BRICKS := [
    Color(0.45, 0.25, 0.2), Color(0.5, 0.3, 0.24), Color(0.38, 0.22, 0.18),
    Color(0.55, 0.52, 0.48), Color(0.62, 0.6, 0.55), Color(0.42, 0.4, 0.38),
]
const PAVING := Color(0.42, 0.42, 0.43)
const ASPHALT := Color(0.14, 0.14, 0.15)
const HEDGE := Color(0.16, 0.26, 0.14)
const PEBBLEDASH := Color(0.72, 0.69, 0.6)

var root: Node3D
var rng := RandomNumberGenerator.new()
var locations := {}
var _mats := {}
var _ped_blocks: Array = []


func build(parent: Node3D) -> Dictionary:
    root = Node3D.new()
    root.name = "World"
    parent.add_child(root)
    rng.seed = 1999
    _environment()
    _ground()
    _roads()
    _street_lamps()
    _blocks()
    _boundary()
    locations["ped_blocks"] = _ped_blocks
    return locations


# ---------------------------------------------------------------- helpers

func _mat(c: Color, emissive := false) -> StandardMaterial3D:
    var key := "%s|%s" % [c.to_html(), emissive]
    if _mats.has(key):
        return _mats[key]
    var m := StandardMaterial3D.new()
    m.albedo_color = c
    m.roughness = 0.9
    if emissive:
        m.emission_enabled = true
        m.emission = c
        m.emission_energy_multiplier = 1.6
    _mats[key] = m
    return m


func _box(pos: Vector3, size: Vector3, color: Color, collide := true, emissive := false, parent: Node3D = null, rot_y := 0.0) -> Node3D:
    var p: Node3D = parent if parent != null else root
    var mi := MeshInstance3D.new()
    var bm := BoxMesh.new()
    bm.size = size
    mi.mesh = bm
    mi.material_override = _mat(color, emissive)
    if collide:
        var body := StaticBody3D.new()
        var cs := CollisionShape3D.new()
        var shape := BoxShape3D.new()
        shape.size = size
        cs.shape = shape
        body.add_child(cs)
        body.add_child(mi)
        body.position = pos
        body.rotation.y = rot_y
        p.add_child(body)
        return body
    mi.position = pos
    mi.rotation.y = rot_y
    p.add_child(mi)
    return mi


func _cylinder(pos: Vector3, radius: float, height: float, color: Color, collide := true, parent: Node3D = null) -> Node3D:
    var p: Node3D = parent if parent != null else root
    var mi := MeshInstance3D.new()
    var cm := CylinderMesh.new()
    cm.top_radius = radius
    cm.bottom_radius = radius
    cm.height = height
    mi.mesh = cm
    mi.material_override = _mat(color)
    if collide:
        var body := StaticBody3D.new()
        var cs := CollisionShape3D.new()
        var shape := CylinderShape3D.new()
        shape.radius = radius
        shape.height = height
        cs.shape = shape
        body.add_child(cs)
        body.add_child(mi)
        body.position = pos
        p.add_child(body)
        return body
    mi.position = pos
    p.add_child(mi)
    return mi


func _sign(text: String, pos: Vector3, rot_y: float, color := Color.WHITE, size := 96, parent: Node3D = null) -> Label3D:
    var p: Node3D = parent if parent != null else root
    var l := Label3D.new()
    l.text = text
    l.font_size = size
    l.pixel_size = 0.012
    l.outline_size = 16
    l.modulate = color
    l.outline_modulate = Color(0.0, 0.0, 0.0, 1.0)
    l.position = pos
    l.rotation.y = rot_y
    p.add_child(l)
    return l


## Size of a box whose long side runs along `tangent` (X or Z).
func _axis_size(tangent: Vector3, along: float, height: float, depth: float) -> Vector3:
    if absf(tangent.x) > 0.5:
        return Vector3(along, height, depth)
    return Vector3(depth, height, along)


# ---------------------------------------------------------------- environment

func _environment() -> void:
    var env := Environment.new()
    var sky := Sky.new()
    var sky_mat := ProceduralSkyMaterial.new()
    sky_mat.sky_top_color = Color(0.2, 0.22, 0.28)
    sky_mat.sky_horizon_color = Color(0.48, 0.45, 0.45)
    sky_mat.ground_horizon_color = Color(0.35, 0.35, 0.37)
    sky_mat.ground_bottom_color = Color(0.12, 0.12, 0.13)
    sky.sky_material = sky_mat
    env.background_mode = Environment.BG_SKY
    env.sky = sky
    env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
    env.ambient_light_energy = 0.6
    env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
    env.fog_enabled = true
    env.fog_light_color = Color(0.42, 0.43, 0.46)
    env.fog_density = 0.006
    env.ssao_enabled = true

    var world_env := WorldEnvironment.new()
    world_env.environment = env
    root.add_child(world_env)

    # Low December sun, nearly gone.
    var sun := DirectionalLight3D.new()
    sun.rotation_degrees = Vector3(-18.0, 35.0, 0.0)
    sun.light_energy = 0.35
    sun.light_color = Color(1.0, 0.75, 0.6)
    sun.shadow_enabled = true
    sun.directional_shadow_max_distance = 120.0
    root.add_child(sun)


func _ground() -> void:
    var body := StaticBody3D.new()
    body.name = "Ground"
    var cs := CollisionShape3D.new()
    var shape := BoxShape3D.new()
    shape.size = Vector3(600.0, 2.0, 600.0)
    cs.shape = shape
    cs.position.y = -1.0
    body.add_child(cs)
    var mi := MeshInstance3D.new()
    var pm := PlaneMesh.new()
    pm.size = Vector2(600.0, 600.0)
    mi.mesh = pm
    mi.material_override = _mat(Color(0.26, 0.28, 0.25))
    body.add_child(mi)
    root.add_child(body)


func _roads() -> void:
    var length := SPACING * 4.0 + ROAD_W
    var line := Color(0.85, 0.85, 0.8)
    for i in range(-2, 3):
        var c: float = i * SPACING
        _box(Vector3(c, 0.01, 0.0), Vector3(ROAD_W, 0.02, length), ASPHALT, false)
        _box(Vector3(0.0, 0.012, c), Vector3(length, 0.02, ROAD_W), ASPHALT, false)
        for j in range(-20, 21):
            var d: float = j * 5.0
            _box(Vector3(c, 0.025, d), Vector3(0.15, 0.01, 2.0), line, false)
            _box(Vector3(d, 0.026, c), Vector3(2.0, 0.01, 0.15), line, false)


func _street_lamps() -> void:
    var offset := ROAD_W * 0.5 + 0.8
    for i in range(-2, 3):
        var c: float = i * SPACING
        for k in range(-2, 2):
            var a: float = k * SPACING + 12.5
            var b: float = k * SPACING + 37.5
            _lamp(Vector3(c + offset, 0.0, a))
            _lamp(Vector3(c - offset, 0.0, b))
            _lamp(Vector3(a, 0.0, c + offset))
            _lamp(Vector3(b, 0.0, c - offset))


func _lamp(p: Vector3) -> void:
    _cylinder(p + Vector3(0.0, 2.5, 0.0), 0.1, 5.0, Color(0.25, 0.26, 0.27))
    _box(p + Vector3(0.0, 5.0, 0.0), Vector3(0.45, 0.15, 0.45), Color(1.0, 0.65, 0.3), false, true)
    var light := OmniLight3D.new()
    light.position = p + Vector3(0.0, 4.7, 0.0)
    light.light_color = Color(1.0, 0.68, 0.35)
    light.omni_range = 11.0
    light.light_energy = 1.6
    root.add_child(light)


func _boundary() -> void:
    var concrete := Color(0.5, 0.5, 0.48)
    _box(Vector3(0.0, 1.5, -108.0), Vector3(220.0, 3.0, 1.0), concrete)
    _box(Vector3(-108.0, 1.5, 0.0), Vector3(1.0, 3.0, 220.0), concrete)
    _box(Vector3(108.0, 1.5, 0.0), Vector3(1.0, 3.0, 220.0), concrete)
    # Sea wall along the south, and the grey Solent beyond it.
    _box(Vector3(0.0, 1.1, 108.0), Vector3(220.0, 2.2, 1.2), concrete)
    _box(Vector3(0.0, 0.05, 200.0), Vector3(600.0, 0.1, 182.0), Color(0.16, 0.22, 0.25), false)


# ---------------------------------------------------------------- blocks

func _blocks() -> void:
    for bx in [-75.0, -25.0, 25.0, 75.0]:
        for bz in [-75.0, -25.0, 25.0, 75.0]:
            var c := Vector3(bx, 0.0, bz)
            _box(c + Vector3(0.0, 0.02, 0.0), Vector3(40.0, 0.04, 40.0), PAVING, false)
            _ped_blocks.append(c)
            var key := Vector2(bx, bz)
            if key == Vector2(-75, 75):
                _neil_block(c)
            elif key == Vector2(75, -75):
                _kane_block(c)
            elif key == Vector2(25, 25):
                _pub_block(c)
            elif key == Vector2(-25, -75):
                _garage_block(c)
            elif key == Vector2(-25, 25):
                _park_block(c)
            elif key == Vector2(75, 25):
                _shop_block(c)
            elif key == Vector2(-25, -25):
                _police_block(c)
            else:
                _terrace_block(c)


## Rows of terraced houses round the edge of a block.
## Edges: n = -Z side, s = +Z side, w = -X side, e = +X side.
func _terrace_block(c: Vector3, skip: Array = []) -> void:
    var edges := {
        "n": [Vector3(0, 0, -1), Vector3(1, 0, 0), 18.0],
        "s": [Vector3(0, 0, 1), Vector3(1, 0, 0), 18.0],
        "w": [Vector3(-1, 0, 0), Vector3(0, 0, 1), 9.0],
        "e": [Vector3(1, 0, 0), Vector3(0, 0, 1), 9.0],
    }
    var depth := 9.0
    var dist := BLOCK_HALF - PAVEMENT - depth * 0.5
    for edge in edges:
        if edge in skip:
            continue
        var normal: Vector3 = edges[edge][0]
        var tangent: Vector3 = edges[edge][1]
        var half_len: float = edges[edge][2]
        var t := -half_len
        while t < half_len - 3.0:
            var w := minf(rng.randf_range(6.0, 9.0), half_len - t)
            var h := rng.randf_range(6.0, 11.0)
            var base := c + tangent * (t + w * 0.5) + normal * dist
            var colour: Color = BRICKS[rng.randi() % BRICKS.size()]
            _box(base + Vector3.UP * h * 0.5, _axis_size(tangent, w, h, depth), colour)
            _facade(base, normal, tangent, w, h, depth)
            t += w
            if rng.randf() < 0.1:
                t += 3.0  # alleyway


func _facade(base: Vector3, normal: Vector3, tangent: Vector3, w: float, h: float, depth: float) -> void:
    var face := base + normal * (depth * 0.5 + 0.04)
    var door_off := -w * 0.28
    _box(face + tangent * door_off + Vector3.UP * 1.05, _axis_size(tangent, 1.0, 2.1, 0.08), Color(0.15, 0.12, 0.1), false)
    var floors := int(h / 3.0)
    for f in range(floors):
        var y: float = 1.6 + f * 3.0
        if y + 0.8 > h:
            break
        for side in [-1.0, 1.0]:
            if f == 0 and side < 0.0:
                continue  # that's where the door is
            var off: float = side * w * 0.28
            var lit := rng.randf() < 0.3
            var col := Color(1.0, 0.8, 0.5) if lit else Color(0.12, 0.14, 0.18)
            _box(face + tangent * off + Vector3.UP * y, _axis_size(tangent, 1.1, 1.3, 0.08), col, false, lit)


## The flat. Neil's and Kane's are both built with this. Room faces local -Z.
func _flat(origin: Vector3, rot_y: float, messy: bool) -> Node3D:
    var flat := Node3D.new()
    flat.position = origin
    flat.rotation.y = rot_y
    root.add_child(flat)

    var W := 9.0
    var D := 7.0
    var H := 3.0
    var T := 0.3
    var wall := PEBBLEDASH

    _box(Vector3(0.0, 0.05, D * 0.5), Vector3(W, 0.1, D), Color(0.4, 0.33, 0.26), true, false, flat)
    _box(Vector3(0.0, H * 0.5, D - T * 0.5), Vector3(W, H, T), wall, true, false, flat)
    _box(Vector3(-W * 0.5 + T * 0.5, H * 0.5, D * 0.5), Vector3(T, H, D), wall, true, false, flat)
    _box(Vector3(W * 0.5 - T * 0.5, H * 0.5, D * 0.5), Vector3(T, H, D), wall, true, false, flat)
    # Front wall with a door gap.
    var door_x := -2.5
    var door_w := 1.6
    var left_w := (door_x - door_w * 0.5) + W * 0.5
    _box(Vector3(-W * 0.5 + left_w * 0.5, H * 0.5, T * 0.5), Vector3(left_w, H, T), wall, true, false, flat)
    var right_start := door_x + door_w * 0.5
    var right_w := W * 0.5 - right_start
    _box(Vector3(right_start + right_w * 0.5, H * 0.5, T * 0.5), Vector3(right_w, H, T), wall, true, false, flat)
    _box(Vector3(door_x, H - 0.4, T * 0.5), Vector3(door_w, 0.8, T), wall, true, false, flat)
    _box(Vector3(0.0, H + 0.1, D * 0.5), Vector3(W + 0.4, 0.2, D + 0.4), Color(0.25, 0.25, 0.27), true, false, flat)
    _box(Vector3(2.2, 1.6, -0.02), Vector3(2.0, 1.2, 0.06), Color(1.0, 0.8, 0.5), false, true, flat)
    _sign("FLAT 2B", Vector3(door_x, 2.45, -0.06), PI, Color(0.9, 0.9, 0.85), 22, flat)

    # Furniture. Identical positions in both flats.
    _box(Vector3(-3.0, 0.35, 5.8), Vector3(1.4, 0.5, 2.0), Color(0.5, 0.5, 0.62), true, false, flat)       # bed
    var sofa := _box(Vector3(2.0, 0.5, 6.2), Vector3(2.4, 0.8, 0.9), Color(0.35, 0.22, 0.18), true, false, flat)
    var table := _box(Vector3(2.0, 0.33, 4.7), Vector3(1.2, 0.45, 0.7), Color(0.3, 0.22, 0.15), true, false, flat)
    _box(Vector3(2.0, 0.4, 3.3), Vector3(1.6, 0.6, 0.4), Color(0.2, 0.2, 0.2), true, false, flat)          # TV unit
    _box(Vector3(2.0, 1.05, 3.3), Vector3(1.2, 0.7, 0.06), Color(0.05, 0.05, 0.07), false, false, flat)    # TV
    _box(Vector3(3.2, 0.55, 0.75), Vector3(2.4, 0.9, 0.6), Color(0.8, 0.8, 0.78), true, false, flat)       # kitchen counter
    _box(Vector3(-0.4, 1.6, D - T - 0.02), Vector3(0.8, 1.1, 0.03), Color(0.85, 0.65, 0.15), false, false, flat)  # the poster
    # The stain. Same shape, same place.
    _box(Vector3(-0.5, 0.105, 3.5), Vector3(1.0, 0.005, 0.7), Color(0.22, 0.12, 0.08), false, false, flat, 0.4)

    var mug := _cylinder(Vector3(2.25, 0.6, 4.7), 0.05, 0.11, Color(0.75, 0.1, 0.1), false, flat)
    if messy:
        sofa.rotation.y = 0.3
        table.rotation = Vector3(0.0, 0.5, 1.45)
        table.position += Vector3(-0.3, 0.25, 0.0)
        mug.position = Vector3(1.4, 0.15, 4.2)
        mug.rotation.z = PI * 0.5
        for i in range(5):
            var bx: float = rng.randf_range(-1.5, 3.5)
            var bz: float = rng.randf_range(1.5, 5.5)
            _cylinder(Vector3(bx, 0.25, bz), 0.04, 0.3, Color(0.1, 0.35, 0.15), false, flat)

    var light := OmniLight3D.new()
    light.position = Vector3(0.0, 2.6, 3.5)
    light.omni_range = 7.0
    light.light_energy = 1.0
    light.light_color = Color(1.0, 0.55, 0.45) if messy else Color(1.0, 0.85, 0.65)
    flat.add_child(light)
    return flat


func _street_sign(text: String, pos: Vector3, rot_y: float) -> void:
    _cylinder(pos + Vector3(0.0, 1.1, 0.0), 0.05, 2.2, Color(0.2, 0.2, 0.2))
    _box(pos + Vector3(0.0, 2.0, 0.0), Vector3(2.2, 0.4, 0.05), Color(0.95, 0.95, 0.95), false, false, null, rot_y)
    var forward := Basis(Vector3.UP, rot_y) * Vector3(0.0, 0.0, 0.04)
    var label := _sign(text, pos + Vector3(0.0, 2.0, 0.0) + forward, rot_y, Color(0.05, 0.05, 0.05), 22)
    label.outline_size = 0


func _neil_block(c: Vector3) -> void:
    _terrace_block(c, ["n"])
    var flat := _flat(Vector3(c.x, 0.0, c.z - 18.0), 0.0, false)
    locations["neil_spawn"] = flat.transform * Vector3(-1.5, 0.3, 2.0)
    # His car, parked on the road out front.
    locations["car_spawn"] = Vector3(c.x + 5.0, 0.7, c.z - 22.5)
    locations["home_parking"] = Vector3(c.x + 5.0, 0.0, c.z - 22.5)
    _box(Vector3(c.x - 12.5, 0.5, c.z - 17.6), Vector3(13.0, 1.0, 0.8), HEDGE)
    _box(Vector3(c.x + 12.5, 0.5, c.z - 17.6), Vector3(13.0, 1.0, 0.8), HEDGE)
    _street_sign("MILL ROAD", Vector3(c.x + 8.0, 0.0, c.z - 19.3), PI)


func _kane_block(c: Vector3) -> void:
    _terrace_block(c, ["s"])
    var flat := _flat(Vector3(c.x, 0.0, c.z + 18.0), PI, true)
    locations["kane_spawn"] = flat.transform * Vector3(-1.5, 0.3, 2.0)
    for i in range(3):
        var x: float = c.x + 6.0 + i * 0.9
        _box(Vector3(x, 0.55, c.z + 17.6), Vector3(0.7, 1.1, 0.7), Color(0.1, 0.25, 0.12))  # wheelie bins


func _pub_block(c: Vector3) -> void:
    _terrace_block(c, ["n"])
    var front := c.z - 18.0
    _box(Vector3(c.x, 4.0, front + 6.0), Vector3(16.0, 8.0, 12.0), Color(0.16, 0.26, 0.2))
    for x_off in [-5.5, -2.5, 2.5, 5.5]:
        var xo: float = x_off
        _box(Vector3(c.x + xo, 1.6, front - 0.04), Vector3(2.0, 1.4, 0.08), Color(1.0, 0.75, 0.4), false, true)
    _box(Vector3(c.x, 1.1, front - 0.04), Vector3(1.4, 2.2, 0.08), Color(0.12, 0.08, 0.05), false)
    _sign("THE ANCHOR", Vector3(c.x, 5.8, front - 0.1), PI, Color(0.95, 0.85, 0.5))
    locations["pub"] = Vector3(c.x, 0.0, front - 3.0)
    locations["dave_spawn"] = Vector3(c.x + 3.0, 0.3, front - 1.2)


func _garage_block(c: Vector3) -> void:
    var back := c.z - BLOCK_HALF + PAVEMENT + 3.0
    var doors := [Color(0.35, 0.4, 0.45), Color(0.45, 0.42, 0.3), Color(0.3, 0.33, 0.3), Color(0.5, 0.2, 0.15)]
    for i in range(8):
        var x: float = c.x - 15.75 + i * 4.5
        _box(Vector3(x, 1.5, back), Vector3(4.4, 3.0, 6.0), Color(0.5, 0.5, 0.47))
        var door_col: Color = doors[i % doors.size()]
        _box(Vector3(x, 1.2, back + 3.02), Vector3(3.6, 2.4, 0.06), door_col, false)
    _box(Vector3(c.x - 17.5, 0.9, c.z - 1.5), Vector3(0.4, 1.8, 33.0), Color(0.45, 0.28, 0.22))
    _box(Vector3(c.x + 17.5, 0.9, c.z - 1.5), Vector3(0.4, 1.8, 33.0), Color(0.45, 0.28, 0.22))
    _box(Vector3(c.x + 10.0, 0.75, c.z + 4.0), Vector3(2.0, 1.5, 1.4), Color(0.75, 0.6, 0.1))  # skip
    _sign("LOCK-UPS", Vector3(c.x, 3.6, back + 3.1), 0.0, Color(0.9, 0.9, 0.9), 64)
    locations["garages"] = Vector3(c.x, 0.0, c.z + 3.0)


func _park_block(c: Vector3) -> void:
    _box(c + Vector3(0.0, 0.05, 0.0), Vector3(36.0, 0.06, 36.0), Color(0.2, 0.32, 0.18), false)
    for i in range(12):
        var p := c + Vector3(rng.randf_range(-15.0, 15.0), 0.0, rng.randf_range(-15.0, 15.0))
        _cylinder(p + Vector3(0.0, 1.5, 0.0), 0.25, 3.0, Color(0.3, 0.22, 0.15))
        var leaves := MeshInstance3D.new()
        var sm := SphereMesh.new()
        sm.radius = 2.0
        sm.height = 3.6
        leaves.mesh = sm
        leaves.material_override = _mat(Color(0.14, 0.24, 0.12))
        leaves.position = p + Vector3(0.0, 4.2, 0.0)
        root.add_child(leaves)
    _box(c + Vector3(0.0, 0.25, 4.0), Vector3(2.0, 0.5, 0.6), Color(0.35, 0.25, 0.15))  # bench


func _shop_block(c: Vector3) -> void:
    _terrace_block(c, ["w"])
    var front := c.x - BLOCK_HALF + PAVEMENT
    _box(Vector3(front + 4.5, 3.0, c.z), Vector3(9.0, 6.0, 14.0), Color(0.55, 0.52, 0.48))
    _box(Vector3(front - 0.04, 1.4, c.z + 2.5), Vector3(0.08, 1.8, 7.0), Color(0.85, 0.92, 1.0), false, true)
    _box(Vector3(front - 0.04, 1.1, c.z - 4.5), Vector3(0.08, 2.2, 1.2), Color(0.15, 0.12, 0.1), false)
    _sign("HOLLIS LOCAL", Vector3(front - 0.1, 3.9, c.z), -PI * 0.5, Color(0.6, 0.85, 1.0))
    locations["shop"] = Vector3(front - 3.0, 0.0, c.z)


func _police_block(c: Vector3) -> void:
    _terrace_block(c, ["s"])
    var front := c.z + BLOCK_HALF - PAVEMENT
    _box(Vector3(c.x, 3.5, front - 6.0), Vector3(18.0, 7.0, 12.0), Color(0.6, 0.58, 0.52))
    for x_off in [-6.0, -3.0, 3.0, 6.0]:
        var xo: float = x_off
        _box(Vector3(c.x + xo, 1.6, front + 0.04), Vector3(1.8, 1.3, 0.08), Color(0.85, 0.9, 1.0), false, true)
        _box(Vector3(c.x + xo, 4.6, front + 0.04), Vector3(1.8, 1.3, 0.08), Color(0.12, 0.14, 0.18), false)
    _box(Vector3(c.x, 1.15, front + 0.04), Vector3(1.8, 2.3, 0.08), Color(0.1, 0.12, 0.2), false)
    _box(Vector3(c.x, 2.75, front + 0.15), Vector3(0.45, 0.45, 0.3), Color(0.2, 0.4, 1.0), false, true)  # blue lamp
    _sign("POLICE", Vector3(c.x, 5.9, front + 0.1), 0.0, Color(0.85, 0.9, 1.0))
    locations["station_spawn"] = Vector3(c.x + 2.0, 0.3, front + 1.2)
    locations["police_car_spawn"] = Vector3(c.x - 8.0, 0.7, front + 4.5)
