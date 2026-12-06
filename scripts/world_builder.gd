extends RefCounted
## The town. Roads every 50 m in a 4x4 grid of blocks. Most blocks are terraced
## houses; a few special blocks hold the story locations. Returns a Dictionary of
## named positions the missions use (plus the Environment, for the F3 toggle).
##
## Rendering: anything static and non-interactive goes into MultiMeshes (one
## draw call per material) via _batch(). Collision is separate, invisible bodies.
## Flats are the exception: they're built from real nodes so they can be messy.
##
## Hints planted here (keep them subtle when adding art later):
##  - Neil's flat and Kane's flat are built by the SAME function: same layout,
##    same red mug, same stain on the floor, same poster, both "Flat 2B".
##  - The car Kane is told to nick on "Mill Road" is parked outside Neil's door.

const RoadShader := preload("res://shaders/road.gdshader")

## CC0 textures from Poly Haven (see CREDITS.md): folder name -> real-world size in metres.
const TEX_DIR := "res://assets/textures/"
const TEX_BRICK := "red_brick_03"
const TEX_RENDER := "plastered_wall_02"
const TEX_ASPHALT := "asphalt_02"
const TEX_PAVING := "concrete_pavement_02"
const TEX_ROOF := "roof_slates_03"
const TEX_SIZES := {
    "red_brick_03": 1.0, "plastered_wall_02": 2.23, "asphalt_02": 3.0,
    "concrete_pavement_02": 1.8, "roof_slates_03": 3.0,
}

const SPACING := 50.0
const ROAD_W := 10.0
const BLOCK_HALF := 20.0
const PAVEMENT := 2.0

# Tints multiplied over the textures, so each street isn't identical.
const BRICKS := [
    Color(1.0, 1.0, 1.0), Color(0.95, 0.88, 0.85), Color(0.8, 0.75, 0.72),
    Color(1.0, 0.92, 0.82), Color(0.88, 0.82, 0.8),
]
const RENDERS := [
    Color(1.0, 0.97, 0.88), Color(0.95, 0.95, 0.95), Color(0.85, 0.93, 0.88),
    Color(0.86, 0.9, 1.0), Color(1.0, 0.88, 0.85),
]
const DOORS := [
    Color(0.45, 0.07, 0.07), Color(0.08, 0.14, 0.32), Color(0.08, 0.22, 0.14),
    Color(0.05, 0.05, 0.05), Color(0.82, 0.82, 0.78), Color(0.4, 0.3, 0.1),
]
const LIT_WINDOWS := [
    Color(1.0, 0.78, 0.45), Color(1.0, 0.85, 0.6), Color(0.55, 0.65, 1.0), Color(1.0, 0.6, 0.35),
]
const PAVING := Color(0.45, 0.45, 0.46)
const ASPHALT := Color(0.11, 0.11, 0.12)
const HEDGE := Color(0.13, 0.22, 0.11)
const PEBBLEDASH := Color(1.0, 0.96, 0.85)
const SLATE := Color(0.16, 0.17, 0.2)
const WHITE_PAINT := Color(0.85, 0.85, 0.82)
const DARK_GLASS := Color(0.06, 0.07, 0.09)
const IRON := Color(0.12, 0.12, 0.13)

var root: Node3D
var rng := RandomNumberGenerator.new()
var locations := {}
var environment: Environment

var _mats := {}
var _wall_mats := {}
var _batches := {}
var _ped_blocks: Array = []
var _unit_box := BoxMesh.new()
var _unit_cyl := CylinderMesh.new()
var _unit_sphere := SphereMesh.new()
var _unit_prism := PrismMesh.new()


func build(parent: Node3D) -> Dictionary:
    root = Node3D.new()
    root.name = "World"
    parent.add_child(root)
    rng.seed = 1999
    _unit_cyl.height = 1.0
    _unit_cyl.top_radius = 0.5
    _unit_cyl.bottom_radius = 0.5

    _environment()
    _ground()
    _roads()
    _street_lamps()
    _blocks()
    _boundary()
    _flush_batches()

    locations["ped_blocks"] = _ped_blocks
    locations["environment"] = environment
    return locations


# ================================================================ materials

func _mat(c: Color, emissive := false, energy := 1.6, rough := 0.9) -> StandardMaterial3D:
    var key := "%s|%s|%s|%s" % [c.to_html(), emissive, energy, rough]
    if _mats.has(key):
        return _mats[key]
    var m := StandardMaterial3D.new()
    m.albedo_color = c
    m.roughness = rough
    if emissive:
        m.emission_enabled = true
        m.emission = c
        m.emission_energy_multiplier = energy
    _mats[key] = m
    return m


## Brick or painted render, tinted.
func _wall_mat(tint: Color, brick: bool) -> Material:
    return _tex_mat(TEX_BRICK if brick else TEX_RENDER, tint)


func _tex_path(id: String, map: String) -> String:
    return "%s%s/%s_%s_1k.jpg" % [TEX_DIR, id, id, map]


## A world-space triplanar material from one of the Poly Haven texture sets, so
## any box gets correctly-scaled texture without UVs. Falls back to a flat
## colour if the texture files aren't there.
func _tex_mat(id: String, tint := Color.WHITE, rough_mul := 1.0) -> Material:
    var key := "%s|%s|%s" % [id, tint.to_html(), rough_mul]
    if _wall_mats.has(key):
        return _wall_mats[key]
    var m := StandardMaterial3D.new()
    m.albedo_color = tint
    var diff := _tex_path(id, "diff")
    if ResourceLoader.exists(diff):
        m.albedo_texture = load(diff)
        m.normal_enabled = true
        m.normal_texture = load(_tex_path(id, "nor_gl"))
        m.roughness_texture = load(_tex_path(id, "rough"))
        m.roughness_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_RED
        m.roughness = rough_mul
        m.uv1_triplanar = true
        m.uv1_world_triplanar = true
        var size: float = TEX_SIZES[id]
        m.uv1_scale = Vector3.ONE / size
        m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
    else:
        push_warning("Missing texture %s, using flat colour" % diff)
        m.albedo_color = tint * 0.5
        m.roughness = 0.9
    _wall_mats[key] = m
    return m


# ================================================================ batching

func _batch(mesh: Mesh, mat: Material, xf: Transform3D, shadows := false) -> void:
    var key := "%d|%d|%s" % [mesh.get_instance_id(), mat.get_instance_id(), shadows]
    if not _batches.has(key):
        _batches[key] = {"mesh": mesh, "mat": mat, "shadows": shadows, "xforms": []}
    var list: Array = _batches[key]["xforms"]
    list.append(xf)


func _flush_batches() -> void:
    for key in _batches:
        var b: Dictionary = _batches[key]
        var xforms: Array = b["xforms"]
        var mm := MultiMesh.new()
        mm.transform_format = MultiMesh.TRANSFORM_3D
        mm.mesh = b["mesh"]
        mm.instance_count = xforms.size()
        for i in range(xforms.size()):
            mm.set_instance_transform(i, xforms[i])
        var mmi := MultiMeshInstance3D.new()
        mmi.multimesh = mm
        mmi.material_override = b["mat"]
        if not b["shadows"]:
            mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
        root.add_child(mmi)
    _batches.clear()


## Scale-then-rotate transform for the unit meshes.
func _xf(pos: Vector3, size: Vector3, rot_y := 0.0) -> Transform3D:
    return Transform3D(Basis(Vector3.UP, rot_y) * Basis.from_scale(size), pos)


func _collider_box(pos: Vector3, size: Vector3, rot_y := 0.0) -> void:
    var body := StaticBody3D.new()
    var cs := CollisionShape3D.new()
    var shape := BoxShape3D.new()
    shape.size = size
    cs.shape = shape
    body.add_child(cs)
    body.position = pos
    body.rotation.y = rot_y
    root.add_child(body)


func _collider_cyl(pos: Vector3, radius: float, height: float) -> void:
    var body := StaticBody3D.new()
    var cs := CollisionShape3D.new()
    var shape := CylinderShape3D.new()
    shape.radius = radius
    shape.height = height
    cs.shape = shape
    body.add_child(cs)
    body.position = pos
    root.add_child(body)


# ================================================================ helpers

## Box. In the world root it's batched (+ invisible collider if collide).
## With a parent (flats) it's a real node you can move about.
func _box(pos: Vector3, size: Vector3, color: Color, collide := true, emissive := false, parent: Node3D = null, rot_y := 0.0, material: Material = null) -> Node3D:
    var mat: Material = material if material != null else _mat(color, emissive)
    if parent == null:
        _batch(_unit_box, mat, _xf(pos, size, rot_y), collide)
        if collide:
            _collider_box(pos, size, rot_y)
        return null
    var mi := MeshInstance3D.new()
    var bm := BoxMesh.new()
    bm.size = size
    mi.mesh = bm
    mi.material_override = mat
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
        parent.add_child(body)
        return body
    mi.position = pos
    mi.rotation.y = rot_y
    parent.add_child(mi)
    return mi


func _cylinder(pos: Vector3, radius: float, height: float, color: Color, collide := true, parent: Node3D = null) -> Node3D:
    if parent == null:
        _batch(_unit_cyl, _mat(color), _xf(pos, Vector3(radius * 2.0, height, radius * 2.0)), collide)
        if collide:
            _collider_cyl(pos, radius, height)
        return null
    var mi := MeshInstance3D.new()
    var cm := CylinderMesh.new()
    cm.top_radius = radius
    cm.bottom_radius = radius
    cm.height = height
    mi.mesh = cm
    mi.material_override = _mat(color)
    mi.position = pos
    parent.add_child(mi)
    return mi


## A building wall block: brick or render shader, batched, with collision.
func _wall(pos: Vector3, size: Vector3, color: Color, brick: bool) -> void:
    _batch(_unit_box, _wall_mat(color, brick), _xf(pos, size), true)
    _collider_box(pos, size)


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


## Rotation that turns a Z-facing thing to face along `normal`.
func _face_rot(normal: Vector3) -> float:
    return atan2(normal.x, normal.z)


# ================================================================ environment

func _environment() -> void:
    var env := Environment.new()
    var sky := Sky.new()
    var sky_mat := ProceduralSkyMaterial.new()
    sky_mat.sky_top_color = Color(0.09, 0.1, 0.15)
    sky_mat.sky_horizon_color = Color(0.42, 0.33, 0.3)
    sky_mat.ground_horizon_color = Color(0.25, 0.24, 0.26)
    sky_mat.ground_bottom_color = Color(0.08, 0.08, 0.09)
    sky_mat.sun_angle_max = 20.0
    sky.sky_material = sky_mat
    env.background_mode = Environment.BG_SKY
    env.sky = sky
    env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
    env.ambient_light_energy = 0.45
    env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY

    env.tonemap_mode = Environment.TONE_MAPPER_ACES
    env.tonemap_exposure = 1.1

    # Halos round the lamps.
    env.fog_enabled = true
    env.fog_light_color = Color(0.32, 0.33, 0.37)
    env.fog_density = 0.004
    env.volumetric_fog_enabled = true
    env.volumetric_fog_density = 0.012
    env.volumetric_fog_albedo = Color(0.7, 0.7, 0.75)
    env.volumetric_fog_length = 80.0

    # Wet streets reflect.
    env.ssr_enabled = true
    env.ssr_max_steps = 64
    env.ssao_enabled = true

    env.glow_enabled = true
    env.glow_intensity = 0.7
    env.glow_bloom = 0.05
    env.glow_hdr_threshold = 1.0

    # Grim: a bit less colour, a bit more contrast.
    env.adjustment_enabled = true
    env.adjustment_saturation = 0.85
    env.adjustment_contrast = 1.08

    var world_env := WorldEnvironment.new()
    world_env.environment = env
    root.add_child(world_env)
    environment = env

    # Low December sun, nearly gone.
    var sun := DirectionalLight3D.new()
    sun.name = "Sun"
    sun.rotation_degrees = Vector3(-14.0, 35.0, 0.0)
    sun.light_energy = 0.3
    sun.light_color = Color(1.0, 0.7, 0.55)
    sun.shadow_enabled = true
    sun.directional_shadow_max_distance = 120.0
    sun.light_volumetric_fog_energy = 0.3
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
    mi.material_override = _mat(Color(0.2, 0.22, 0.19))
    body.add_child(mi)
    root.add_child(body)


func _noise_texture(frequency: float, size := 256) -> NoiseTexture2D:
    var noise := FastNoiseLite.new()
    noise.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
    noise.frequency = frequency
    noise.fractal_octaves = 3
    var tex := NoiseTexture2D.new()
    tex.width = size
    tex.height = size
    tex.seamless = true
    tex.generate_mipmaps = true
    tex.noise = noise
    return tex


func _roads() -> void:
    var road_mat := ShaderMaterial.new()
    road_mat.shader = RoadShader
    road_mat.set_shader_parameter("asphalt_albedo", load(_tex_path(TEX_ASPHALT, "diff")))
    road_mat.set_shader_parameter("asphalt_normal", load(_tex_path(TEX_ASPHALT, "nor_gl")))
    road_mat.set_shader_parameter("asphalt_rough", load(_tex_path(TEX_ASPHALT, "rough")))
    road_mat.set_shader_parameter("tile_size", TEX_SIZES[TEX_ASPHALT])
    road_mat.set_shader_parameter("puddle_noise", _noise_texture(0.035))

    var length := SPACING * 4.0 + ROAD_W
    var line := _mat(Color(0.8, 0.8, 0.75), false, 1.6, 0.6)
    for i in range(-2, 3):
        var c: float = i * SPACING
        _road_strip(Vector3(c, 0.01, 0.0), Vector3(ROAD_W, 0.02, length), road_mat)
        _road_strip(Vector3(0.0, 0.012, c), Vector3(length, 0.02, ROAD_W), road_mat)
        for j in range(-20, 21):
            var d: float = j * 5.0
            # Skip the dashes in the middle of junctions.
            if absf(fposmod(d + 25.0, SPACING) - 25.0) < 6.0:
                continue
            _batch(_unit_box, line, _xf(Vector3(c, 0.025, d), Vector3(0.15, 0.01, 2.0)))
            _batch(_unit_box, line, _xf(Vector3(d, 0.026, c), Vector3(2.0, 0.01, 0.15)))


func _road_strip(pos: Vector3, size: Vector3, mat: Material) -> void:
    var mi := MeshInstance3D.new()
    var bm := BoxMesh.new()
    bm.size = size
    mi.mesh = bm
    mi.material_override = mat
    mi.position = pos
    mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    root.add_child(mi)


func _street_lamps() -> void:
    var offset := ROAD_W * 0.5 + 0.8
    for i in range(-2, 3):
        var c: float = i * SPACING
        for k in range(-2, 2):
            var a: float = k * SPACING + 12.5
            var b: float = k * SPACING + 37.5
            _lamp(Vector3(c + offset, 0.0, a), Vector3(-1, 0, 0))
            _lamp(Vector3(c - offset, 0.0, b), Vector3(1, 0, 0))
            _lamp(Vector3(a, 0.0, c + offset), Vector3(0, 0, -1))
            _lamp(Vector3(b, 0.0, c - offset), Vector3(0, 0, 1))


## A street lamp at `p` whose arm leans out over the road (`toward`).
func _lamp(p: Vector3, toward: Vector3) -> void:
    _collider_cyl(p + Vector3(0.0, 2.6, 0.0), 0.09, 5.2)
    var steel := _mat(Color(0.2, 0.21, 0.22), false, 1.6, 0.5)
    _batch(_unit_cyl, steel, _xf(p + Vector3(0.0, 2.6, 0.0), Vector3(0.16, 5.2, 0.16)), true)
    _batch(_unit_cyl, steel, _xf(p + Vector3(0.0, 0.3, 0.0), Vector3(0.26, 0.6, 0.26)), true)
    var arm_end := p + toward * 0.9 + Vector3.UP * 5.15
    _batch(_unit_box, steel, _xf(p + toward * 0.45 + Vector3.UP * 5.15, _axis_size(toward, 0.9, 0.08, 0.08)), true)
    _batch(_unit_box, steel, _xf(arm_end + Vector3.UP * 0.05, Vector3(0.5, 0.12, 0.5)), true)
    _batch(_unit_box, _mat(Color(1.0, 0.62, 0.28), true, 6.0), _xf(arm_end - Vector3.UP * 0.04, Vector3(0.4, 0.05, 0.4)))
    var light := OmniLight3D.new()
    light.position = arm_end - Vector3.UP * 0.3
    light.light_color = Color(1.0, 0.66, 0.34)
    light.omni_range = 12.0
    light.light_energy = 1.8
    light.light_volumetric_fog_energy = 1.5
    root.add_child(light)


func _boundary() -> void:
    var concrete := Color(0.45, 0.45, 0.43)
    _box(Vector3(0.0, 1.5, -108.0), Vector3(220.0, 3.0, 1.0), concrete)
    _box(Vector3(-108.0, 1.5, 0.0), Vector3(1.0, 3.0, 220.0), concrete)
    _box(Vector3(108.0, 1.5, 0.0), Vector3(1.0, 3.0, 220.0), concrete)
    # Sea wall along the south, railings on top, and the grey Solent beyond it.
    _box(Vector3(0.0, 1.1, 108.0), Vector3(220.0, 2.2, 1.2), concrete)
    _box(Vector3(0.0, 2.95, 107.6), Vector3(220.0, 0.06, 0.06), IRON, false)
    _box(Vector3(0.0, 2.6, 107.6), Vector3(220.0, 0.05, 0.05), IRON, false)
    for i in range(111):
        _box(Vector3(-110.0 + i * 2.0, 2.6, 107.6), Vector3(0.05, 0.75, 0.05), IRON, false)
    var sea := MeshInstance3D.new()
    var pm := PlaneMesh.new()
    pm.size = Vector2(600.0, 190.0)
    sea.mesh = pm
    var water := StandardMaterial3D.new()
    water.albedo_color = Color(0.06, 0.09, 0.1)
    water.roughness = 0.08
    water.metallic = 0.1
    sea.material_override = water
    sea.position = Vector3(0.0, 0.1, 204.0)
    root.add_child(sea)


# ================================================================ blocks

func _blocks() -> void:
    var paving_mat := _tex_mat(TEX_PAVING, Color(0.85, 0.85, 0.85), 0.7)
    var kerb := _mat(Color(0.55, 0.55, 0.54), false, 1.6, 0.7)
    for bx in [-75.0, -25.0, 25.0, 75.0]:
        for bz in [-75.0, -25.0, 25.0, 75.0]:
            var c := Vector3(bx, 0.0, bz)
            _road_strip(c + Vector3(0.0, 0.03, 0.0), Vector3(40.0, 0.06, 40.0), paving_mat)
            # Kerbs round the edge.
            for side in [-1.0, 1.0]:
                var s: float = side
                _batch(_unit_box, kerb, _xf(c + Vector3(0.0, 0.05, s * 19.87), Vector3(40.0, 0.1, 0.26)))
                _batch(_unit_box, kerb, _xf(c + Vector3(s * 19.87, 0.05, 0.0), Vector3(0.26, 0.1, 40.0)))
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
            # Real terraces: 5-7 m wide, two storeys (sometimes three) of ~2.7 m.
            var w := minf(rng.randf_range(5.0, 7.0), half_len - t)
            var storeys := 3 if rng.randf() < 0.2 else 2
            var h := storeys * 2.7 + rng.randf_range(0.3, 0.7)
            var base := c + tangent * (t + w * 0.5) + normal * dist
            _house(base, normal, tangent, w, h, depth)
            t += w
            if rng.randf() < 0.1:
                t += 3.0  # alleyway


func _house(base: Vector3, normal: Vector3, tangent: Vector3, w: float, h: float, depth: float) -> void:
    var brick := rng.randf() < 0.65
    var colour: Color = BRICKS[rng.randi() % BRICKS.size()] if brick else RENDERS[rng.randi() % RENDERS.size()]
    _wall(base + Vector3.UP * h * 0.5, _axis_size(tangent, w, h, depth), colour, brick)

    # Pitched slate roof, ridge running along the street.
    var roof_h := depth * 0.32
    var roof_rot := PI * 0.5 if absf(tangent.x) > 0.5 else 0.0
    _batch(_unit_prism, _tex_mat(TEX_ROOF, Color(0.8, 0.82, 0.88), 0.8), _xf(base + Vector3.UP * (h + roof_h * 0.5), Vector3(depth + 0.3, roof_h, w), roof_rot), true)
    if rng.randf() < 0.6:
        var along := rng.randf_range(-0.35, 0.35) * w
        var chimney := base + tangent * along + Vector3.UP * (h + roof_h * 0.75)
        _batch(_unit_box, _wall_mat(BRICKS[0], true), _xf(chimney, _axis_size(tangent, 0.7, roof_h * 0.9, 0.9)), true)
        _batch(_unit_cyl, _mat(Color(0.35, 0.22, 0.15)), _xf(chimney + Vector3.UP * (roof_h * 0.45 + 0.15), Vector3(0.22, 0.3, 0.22)), true)

    _facade(base, normal, tangent, w, h, depth)


func _facade(base: Vector3, normal: Vector3, tangent: Vector3, w: float, h: float, depth: float) -> void:
    var face := base + normal * (depth * 0.5)
    var rot := _face_rot(normal)
    var door_off := -w * 0.28

    # Front door, frame, step.
    var door_col: Color = DOORS[rng.randi() % DOORS.size()]
    var door_pos := face + tangent * door_off
    _box(door_pos + normal * 0.03 + Vector3.UP * 1.1, Vector3(1.2, 2.3, 0.04), WHITE_PAINT, false, false, null, rot)
    _box(door_pos + normal * 0.05 + Vector3.UP * 1.05, Vector3(0.95, 2.1, 0.04), door_col, false, false, null, rot)
    _box(door_pos + normal * 0.25 + Vector3.UP * 0.08, Vector3(1.3, 0.16, 0.5), Color(0.5, 0.5, 0.48), false, false, null, rot)

    var floors := int(h / 2.7)
    for f in range(floors):
        var y: float = 1.55 + f * 2.7
        if y + 0.8 > h:
            break
        for side in [-1.0, 1.0]:
            if f == 0 and side < 0.0:
                continue  # that's where the door is
            var off: float = side * w * 0.28
            var wpos := face + tangent * off + Vector3.UP * y
            _window(wpos, normal, rot)


func _window(pos: Vector3, normal: Vector3, rot: float) -> void:
    var lit := rng.randf() < 0.3
    _box(pos + normal * 0.03, Vector3(1.25, 1.45, 0.04), WHITE_PAINT, false, false, null, rot)
    if lit:
        var glow: Color = LIT_WINDOWS[rng.randi() % LIT_WINDOWS.size()]
        _batch(_unit_box, _mat(glow, true, 2.2), _xf(pos + normal * 0.05, Vector3(1.05, 1.25, 0.04), rot))
    else:
        _batch(_unit_box, _mat(DARK_GLASS, false, 1.6, 0.05), _xf(pos + normal * 0.05, Vector3(1.05, 1.25, 0.04), rot))
    # Glazing bars and a sill.
    _box(pos + normal * 0.08, Vector3(0.05, 1.25, 0.03), WHITE_PAINT, false, false, null, rot)
    _box(pos + normal * 0.08, Vector3(1.05, 0.05, 0.03), WHITE_PAINT, false, false, null, rot)
    _box(pos + normal * 0.1 - Vector3.UP * 0.76, Vector3(1.4, 0.08, 0.2), Color(0.75, 0.74, 0.7), false, false, null, rot)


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
    var wall_mat := _wall_mat(PEBBLEDASH, false)
    var wall := PEBBLEDASH

    _box(Vector3(0.0, 0.05, D * 0.5), Vector3(W, 0.1, D), Color(0.36, 0.28, 0.2), true, false, flat)
    _box(Vector3(0.0, H * 0.5, D - T * 0.5), Vector3(W, H, T), wall, true, false, flat, 0.0, wall_mat)
    _box(Vector3(-W * 0.5 + T * 0.5, H * 0.5, D * 0.5), Vector3(T, H, D), wall, true, false, flat, 0.0, wall_mat)
    _box(Vector3(W * 0.5 - T * 0.5, H * 0.5, D * 0.5), Vector3(T, H, D), wall, true, false, flat, 0.0, wall_mat)
    # Front wall with a door gap.
    var door_x := -2.5
    var door_w := 1.6
    var left_w := (door_x - door_w * 0.5) + W * 0.5
    _box(Vector3(-W * 0.5 + left_w * 0.5, H * 0.5, T * 0.5), Vector3(left_w, H, T), wall, true, false, flat, 0.0, wall_mat)
    var right_start := door_x + door_w * 0.5
    var right_w := W * 0.5 - right_start
    _box(Vector3(right_start + right_w * 0.5, H * 0.5, T * 0.5), Vector3(right_w, H, T), wall, true, false, flat, 0.0, wall_mat)
    _box(Vector3(door_x, H - 0.4, T * 0.5), Vector3(door_w, 0.8, T), wall, true, false, flat, 0.0, wall_mat)
    _box(Vector3(0.0, H + 0.1, D * 0.5), Vector3(W + 0.4, 0.2, D + 0.4), Color(0.22, 0.22, 0.24), true, false, flat)
    # Front window: frame + warm glow.
    _box(Vector3(2.2, 1.6, -0.02), Vector3(2.2, 1.4, 0.05), WHITE_PAINT, false, false, flat)
    _box(Vector3(2.2, 1.6, -0.05), Vector3(2.0, 1.2, 0.04), Color(1.0, 0.78, 0.5), false, true, flat)
    _sign("FLAT 2B", Vector3(door_x, 2.45, -0.06), PI, Color(0.9, 0.9, 0.85), 22, flat)

    # Furniture. Identical positions in both flats.
    _box(Vector3(-3.0, 0.35, 5.8), Vector3(1.4, 0.5, 2.0), Color(0.5, 0.5, 0.62), true, false, flat)       # bed
    _box(Vector3(-3.0, 0.65, 6.55), Vector3(1.2, 0.15, 0.4), Color(0.85, 0.85, 0.82), false, false, flat)  # pillow
    var sofa := _box(Vector3(2.0, 0.5, 6.2), Vector3(2.4, 0.8, 0.9), Color(0.35, 0.22, 0.18), true, false, flat)
    var table := _box(Vector3(2.0, 0.33, 4.7), Vector3(1.2, 0.45, 0.7), Color(0.3, 0.22, 0.15), true, false, flat)
    _box(Vector3(2.0, 0.4, 3.3), Vector3(1.6, 0.6, 0.4), Color(0.2, 0.2, 0.2), true, false, flat)          # TV unit
    _box(Vector3(2.0, 1.05, 3.3), Vector3(1.2, 0.7, 0.06), Color(0.25, 0.35, 0.5), false, true, flat)      # TV, on
    _box(Vector3(3.2, 0.55, 0.75), Vector3(2.4, 0.9, 0.6), Color(0.8, 0.8, 0.78), true, false, flat)       # kitchen counter
    _box(Vector3(-0.4, 1.6, D - T - 0.02), Vector3(0.8, 1.1, 0.03), Color(0.85, 0.65, 0.15), false, false, flat)  # the poster
    _box(Vector3(0.6, 0.06, 3.8), Vector3(2.4, 0.02, 1.6), Color(0.35, 0.12, 0.12), false, false, flat)    # rug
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
    _cylinder(pos + Vector3(0.0, 1.0, 0.0), 0.04, 2.0, Color(0.2, 0.2, 0.2))
    _box(pos + Vector3(0.0, 1.85, 0.0), Vector3(1.3, 0.3, 0.05), Color(0.95, 0.95, 0.95), false, false, null, rot_y)
    var forward := Basis(Vector3.UP, rot_y) * Vector3(0.0, 0.0, 0.04)
    var label := _sign(text, pos + Vector3(0.0, 1.85, 0.0) + forward, rot_y, Color(0.05, 0.05, 0.05), 13)
    label.outline_size = 0


## Red phone box. Kept to the road edge of the pavement so walkers get past.
func _phone_box(pos: Vector3, rot_y: float) -> void:
    var red := _mat(Color(0.6, 0.04, 0.03), false, 1.6, 0.35)
    _collider_box(pos + Vector3.UP * 1.25, Vector3(0.95, 2.5, 0.95), rot_y)
    _batch(_unit_box, red, _xf(pos + Vector3.UP * 1.25, Vector3(0.95, 2.5, 0.95), rot_y), true)
    _batch(_unit_box, red, _xf(pos + Vector3.UP * 2.6, Vector3(1.05, 0.2, 1.05), rot_y), true)
    _batch(_unit_box, _mat(Color(1.0, 0.95, 0.85), true, 2.5), _xf(pos + Vector3.UP * 2.35, Vector3(0.98, 0.14, 0.98), rot_y))
    _batch(_unit_box, _mat(Color(0.9, 0.85, 0.6), true, 0.6), _xf(pos + Vector3.UP * 1.4, Vector3(0.97, 1.4, 0.6), rot_y))


func _post_box(pos: Vector3) -> void:
    _cylinder(pos + Vector3.UP * 0.65, 0.28, 1.3, Color(0.6, 0.04, 0.03))
    _batch(_unit_sphere, _mat(Color(0.6, 0.04, 0.03), false, 1.6, 0.35), _xf(pos + Vector3.UP * 1.3, Vector3(0.58, 0.3, 0.58)), true)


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
    var green := Color(0.3, 0.5, 0.38)
    _wall(Vector3(c.x, 4.0, front + 6.0), Vector3(16.0, 8.0, 12.0), green, false)
    _batch(_unit_prism, _tex_mat(TEX_ROOF, Color(0.8, 0.82, 0.88), 0.8), _xf(Vector3(c.x, 9.6, front + 6.0), Vector3(16.3, 3.2, 12.3), 0.0), true)
    # Gold fascia board over the windows.
    _box(Vector3(c.x, 3.2, front - 0.08), Vector3(15.0, 0.6, 0.12), Color(0.08, 0.12, 0.09), false, false, null, PI)
    for x_off in [-5.5, -2.5, 2.5, 5.5]:
        var xo: float = x_off
        var wpos := Vector3(c.x + xo, 1.7, front)
        _box(wpos - Vector3(0, 0, 0.03), Vector3(2.3, 1.7, 0.04), Color(0.7, 0.55, 0.2), false, false, null, PI)
        _batch(_unit_box, _mat(Color(1.0, 0.72, 0.38), true, 2.5), _xf(wpos - Vector3(0, 0, 0.05), Vector3(2.1, 1.5, 0.04), PI))
    _box(Vector3(c.x, 1.15, front - 0.04), Vector3(1.4, 2.3, 0.08), Color(0.25, 0.12, 0.05), false, false, null, PI)
    _sign("THE ANCHOR", Vector3(c.x, 3.2, front - 0.16), PI, Color(0.95, 0.82, 0.45), 64)
    # Hanging sign.
    _box(Vector3(c.x + 7.2, 4.6, front - 0.6), Vector3(0.06, 0.06, 1.2), IRON, false)
    _box(Vector3(c.x + 7.2, 4.0, front - 1.0), Vector3(0.05, 1.0, 0.8), Color(0.15, 0.2, 0.3), false)
    var lamp := OmniLight3D.new()
    lamp.position = Vector3(c.x, 2.5, front - 1.5)
    lamp.light_color = Color(1.0, 0.75, 0.45)
    lamp.omni_range = 8.0
    lamp.light_energy = 1.2
    root.add_child(lamp)
    _phone_box(Vector3(c.x - 10.0, 0.0, front - 1.4), 0.0)
    locations["pub"] = Vector3(c.x, 0.0, front - 3.0)
    locations["dave_spawn"] = Vector3(c.x + 3.0, 0.3, front - 1.2)


func _garage_block(c: Vector3) -> void:
    var back := c.z - BLOCK_HALF + PAVEMENT + 3.0
    var doors := [Color(0.35, 0.4, 0.45), Color(0.45, 0.42, 0.3), Color(0.3, 0.33, 0.3), Color(0.5, 0.2, 0.15)]
    for i in range(8):
        var x: float = c.x - 15.75 + i * 4.5
        _wall(Vector3(x, 1.5, back), Vector3(4.4, 3.0, 6.0), Color(0.75, 0.75, 0.72), false)
        var door_col: Color = doors[i % doors.size()]
        _box(Vector3(x, 1.2, back + 3.02), Vector3(3.6, 2.4, 0.06), door_col, false)
        # Up-and-over door ribs.
        for r in range(4):
            var ry: float = 0.4 + r * 0.55
            _box(Vector3(x, ry, back + 3.06), Vector3(3.5, 0.03, 0.03), door_col.darkened(0.3), false)
    _wall(Vector3(c.x - 17.5, 0.9, c.z - 1.5), Vector3(0.4, 1.8, 33.0), BRICKS[1], true)
    _wall(Vector3(c.x + 17.5, 0.9, c.z - 1.5), Vector3(0.4, 1.8, 33.0), BRICKS[1], true)
    _box(Vector3(c.x + 10.0, 0.75, c.z + 4.0), Vector3(2.0, 1.5, 1.4), Color(0.75, 0.6, 0.1))  # skip
    _sign("LOCK-UPS", Vector3(c.x, 3.6, back + 3.1), 0.0, Color(0.9, 0.9, 0.9), 64)
    var flood := OmniLight3D.new()
    flood.position = Vector3(c.x, 3.4, back + 4.0)
    flood.light_color = Color(0.8, 0.9, 1.0)
    flood.omni_range = 14.0
    flood.light_energy = 1.0
    root.add_child(flood)
    locations["garages"] = Vector3(c.x, 0.0, c.z + 3.0)


func _park_block(c: Vector3) -> void:
    _box(c + Vector3(0.0, 0.07, 0.0), Vector3(36.0, 0.06, 36.0), Color(0.14, 0.24, 0.12), false)
    # Railings round the park.
    for side in [-1.0, 1.0]:
        var s: float = side
        _box(c + Vector3(0.0, 1.0, s * 17.8), Vector3(36.0, 0.05, 0.05), IRON, false)
        _box(c + Vector3(s * 17.8, 1.0, 0.0), Vector3(0.05, 0.05, 36.0), IRON, false)
    var leaves := _mat(Color(0.11, 0.2, 0.1))
    var bark := _mat(Color(0.25, 0.18, 0.12))
    for i in range(14):
        var p := c + Vector3(rng.randf_range(-15.0, 15.0), 0.0, rng.randf_range(-15.0, 15.0))
        var h := rng.randf_range(3.0, 4.5)
        _collider_cyl(p + Vector3(0.0, h * 0.5, 0.0), 0.25, h)
        _batch(_unit_cyl, bark, _xf(p + Vector3(0.0, h * 0.5, 0.0), Vector3(0.45, h, 0.45)), true)
        for blob in range(3):
            var off := Vector3(rng.randf_range(-1.0, 1.0), h + rng.randf_range(0.3, 1.5), rng.randf_range(-1.0, 1.0))
            var r := rng.randf_range(2.2, 3.4)
            _batch(_unit_sphere, leaves, _xf(p + off, Vector3(r, r * 0.85, r)), true)
    _box(c + Vector3(0.0, 0.25, 4.0), Vector3(2.0, 0.5, 0.6), Color(0.35, 0.25, 0.15))  # bench
    _box(c + Vector3(0.0, 0.7, 4.25), Vector3(2.0, 0.5, 0.08), Color(0.35, 0.25, 0.15), false)


func _shop_block(c: Vector3) -> void:
    _terrace_block(c, ["w"])
    var front := c.x - BLOCK_HALF + PAVEMENT
    _wall(Vector3(front + 4.5, 3.0, c.z), Vector3(9.0, 6.0, 14.0), RENDERS[1], false)
    _box(Vector3(front - 0.04, 1.4, c.z + 2.5), Vector3(0.08, 1.8, 7.0), Color(0.85, 0.92, 1.0), false, true)
    _box(Vector3(front - 0.04, 1.1, c.z - 4.5), Vector3(0.08, 2.2, 1.2), Color(0.15, 0.12, 0.1), false)
    _box(Vector3(front - 0.1, 3.9, c.z), Vector3(0.12, 0.9, 12.0), Color(0.05, 0.15, 0.35), false)
    _sign("HOLLIS LOCAL", Vector3(front - 0.18, 3.9, c.z), -PI * 0.5, Color(0.6, 0.85, 1.0))
    _post_box(Vector3(front - 1.4, 0.0, c.z + 8.0))
    locations["shop"] = Vector3(front - 3.0, 0.0, c.z)


func _police_block(c: Vector3) -> void:
    _terrace_block(c, ["s"])
    var front := c.z + BLOCK_HALF - PAVEMENT
    _wall(Vector3(c.x, 3.5, front - 6.0), Vector3(18.0, 7.0, 12.0), Color(1.0, 0.85, 0.62), true)
    for x_off in [-6.0, -3.0, 3.0, 6.0]:
        var xo: float = x_off
        _box(Vector3(c.x + xo, 1.6, front + 0.04), Vector3(1.8, 1.3, 0.08), Color(0.85, 0.9, 1.0), false, true)
        _box(Vector3(c.x + xo, 4.6, front + 0.04), Vector3(1.8, 1.3, 0.08), DARK_GLASS, false)
    _box(Vector3(c.x, 1.15, front + 0.04), Vector3(1.8, 2.3, 0.08), Color(0.1, 0.12, 0.2), false)
    _box(Vector3(c.x, 2.75, front + 0.15), Vector3(0.45, 0.45, 0.3), Color(0.2, 0.4, 1.0), false, true)  # blue lamp
    var blue := OmniLight3D.new()
    blue.position = Vector3(c.x, 2.75, front + 0.8)
    blue.light_color = Color(0.3, 0.5, 1.0)
    blue.omni_range = 6.0
    blue.light_energy = 1.0
    root.add_child(blue)
    _sign("POLICE", Vector3(c.x, 5.9, front + 0.1), 0.0, Color(0.85, 0.9, 1.0))
    _post_box(Vector3(c.x + 7.0, 0.0, front + 1.5))
    locations["station_spawn"] = Vector3(c.x + 2.0, 0.3, front + 1.2)
    locations["police_car_spawn"] = Vector3(c.x - 8.0, 0.7, front + 4.5)
