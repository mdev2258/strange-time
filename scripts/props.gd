extends RefCounted
## The clutter that makes Pompey look lived in: parked cars nose to tail down
## every terraced street, wheelie bins out front, chimney stacks, trees on the
## Common, benches on the seafront, litter bins on the main roads.
##
## Positions come from data/pompey.json. Everything is drawn as MultiMeshes
## split into 100 m cells, and only the cells near the camera exist at all: the
## island has 35,000 parked cars of 40-odd parts each, and building all of them
## up front is hundreds of thousands of GPU buffers (which crashed Vulkan).
## Parked cars and tree trunks get collision everywhere (that's cheap).

const CarScript := preload("res://scripts/car.gd")
const WeatheredShader := preload("res://shaders/weathered.gdshader")
const CELL := 100.0

const PAINTS := [
    Color(0.62, 0.63, 0.65), Color(0.08, 0.08, 0.09), Color(0.85, 0.85, 0.84), Color(0.35, 0.05, 0.06),
    Color(0.08, 0.14, 0.32), Color(0.32, 0.34, 0.36), Color(0.15, 0.25, 0.18), Color(0.55, 0.42, 0.18),
]

var root: Node3D
var _mats := {}
## Parked cars you can nick: [Vector3 position, Transform3D, model, paint, CollisionShape3D, unused].
var _parked: Array = []
## What could be drawn: [name, mesh, material, range_end, shadows, colours, {cell: items}].
var _specs: Array = []
## What is drawn: "spec|x|z" -> [MultiMeshInstance3D, PackedInt32Array of parked-car ids or empty].
var _built := {}
var _woken := {}          # parked-car ids that have been driven off
const BUDGET_US := 5000   # building per frame, after the first


## Builds and drops the cells as the camera moves.
class Streamer extends Node3D:
    var props
    var _timer := 0.0
    var _first := true

    func _process(delta: float) -> void:
        _timer -= delta
        if _timer > 0.0 and not props.has_backlog():
            return
        _timer = 0.4
        var cam := get_viewport().get_camera_3d()
        if cam == null:
            return
        props.stream(cam.global_position, 0 if _first else BUDGET_US)
        _first = false

## The props built most recently, so a character can find the parked cars.
static var current = null
var _pave := 0.06     # pavement height, from the map data


func build(parent: Node3D, data: Dictionary, brick: Material) -> void:
    current = self
    var st := Streamer.new()
    st.props = self
    root = st
    root.name = "Props"
    _pave = float(data.get("pave_h", 0.06))
    parent.add_child(root)
    _parked_cars(data.get("parked", []))
    _trees(data.get("trees", []))
    _chimneys(data.get("chimneys", []), brick)
    _garden_walls(data.get("garden_walls", []), brick)
    _yard(data.get("yard", []))
    _palisade(data.get("fences", []))
    # Wheelie bins, benches, litter bins and the rest of the pavement clutter are
    # modelled parts of the house kit now (tools/kit/make_kit.py, st_*), placed
    # by the map builder and drawn by kit_streamer.gd.


# ================================================================ helpers

func _mat(c: Color, rough := 0.8, metal := 0.0, use_colour := false) -> StandardMaterial3D:
    var key := "%s|%s|%s|%s" % [c.to_html(), rough, metal, use_colour]
    if _mats.has(key):
        return _mats[key]
    var m := StandardMaterial3D.new()
    m.albedo_color = c
    m.roughness = rough
    m.metallic = metal
    m.vertex_color_use_as_albedo = use_colour
    _mats[key] = m
    return m


## Street clutter gets the area's grime (shaders/weathered.gdshader).
func _grimy(c: Color, rough := 0.8, metal := 0.0, use_colour := false, painted := false) -> ShaderMaterial:
    var key := "g|%s|%s|%s|%s|%s" % [c.to_html(), rough, metal, use_colour, painted]
    if _mats.has(key):
        return _mats[key]
    var m := ShaderMaterial.new()
    m.shader = WeatheredShader
    m.set_shader_parameter("base_color", c)
    m.set_shader_parameter("roughness_value", rough)
    m.set_shader_parameter("metallic_value", metal)
    m.set_shader_parameter("use_vertex_color", use_colour)
    m.set_shader_parameter("painted", painted)
    _mats[key] = m
    return m


func _cell(x: float, z: float) -> Vector2i:
    return Vector2i(floori(x / CELL), floori(z / CELL))


## One static body per cell, so no body holds tens of thousands of shapes (removing
## children from a huge list is quadratic, and the island has 100,000 garden walls).
func _body_at(bodies: Dictionary, name: String, x: float, z: float) -> StaticBody3D:
    var c := _cell(x, z)
    if not bodies.has(c):
        var b := StaticBody3D.new()
        b.name = "%s_%d_%d" % [name, c.x, c.y]
        root.add_child(b)
        bodies[c] = b
    return bodies[c]


## Register a kind of prop, split into cells. `items` is an Array of [Transform3D, Color]
## (and a parked-car id). Nothing is built until the camera comes near: see stream().
func _instances(name: String, mesh: Mesh, mat: Material, items: Array, range_end: float, shadows := true, colours := false) -> void:
    var cells := {}
    for it in items:
        var xf: Transform3D = it[0]
        var c := _cell(xf.origin.x, xf.origin.z)
        if not cells.has(c):
            cells[c] = []
        cells[c].append(it)
    _specs.append([name, mesh, mat, range_end, shadows, colours, cells])


var _backlog := false

func has_backlog() -> bool:
    return _backlog


## Build the cells in range of `at` and drop the ones well out of it. With a budget
## (microseconds) it stops early and carries on next frame.
func stream(at: Vector3, budget_us: int) -> void:
    var t0 := Time.get_ticks_usec()
    var here := _cell(at.x, at.z)
    _backlog = false
    var keep := {}
    for si in range(_specs.size()):
        var spec: Array = _specs[si]
        var reach: float = spec[3] + 30.0
        var n := ceili(reach / CELL)
        var cells: Dictionary = spec[6]
        for dx in range(-n, n + 1):
            for dz in range(-n, n + 1):
                var c := here + Vector2i(dx, dz)
                if not cells.has(c) or _cell_dist(c, at) > reach:
                    continue
                var key := "%d|%d|%d" % [si, c.x, c.y]
                keep[key] = true
                if _built.has(key):
                    continue
                if budget_us > 0 and Time.get_ticks_usec() - t0 > budget_us:
                    _backlog = true
                    continue
                _built[key] = _build_cell(spec, cells[c])
    # Drop what's well out of range (a cell's margin past where it was kept).
    for key in _built.keys():
        if keep.has(key):
            continue
        var parts: PackedStringArray = key.split("|")
        var spec: Array = _specs[int(parts[0])]
        var c := Vector2i(int(parts[1]), int(parts[2]))
        if _cell_dist(c, at) > float(spec[3]) + 30.0 + CELL:
            (_built[key][0] as Node).queue_free()
            _built.erase(key)


func _cell_dist(c: Vector2i, p: Vector3) -> float:
    var r := Rect2(Vector2(c) * CELL, Vector2(CELL, CELL))
    var q := Vector2(clampf(p.x, r.position.x, r.end.x), clampf(p.z, r.position.y, r.end.y))
    return q.distance_to(Vector2(p.x, p.z))


func _build_cell(spec: Array, list: Array) -> Array:
    var colours: bool = spec[5]
    var mm := MultiMesh.new()
    mm.transform_format = MultiMesh.TRANSFORM_3D
    mm.use_colors = colours
    mm.mesh = spec[1]
    mm.instance_count = list.size()
    var ids := PackedInt32Array()
    for i in range(list.size()):
        var xf: Transform3D = list[i][0]
        if list[i].size() > 2:
            # A parked car: remember which is which so it can be woken up.
            ids.append(list[i][2])
            if _woken.has(list[i][2]):
                xf = Transform3D(Basis.from_scale(Vector3.ZERO), xf.origin)
        mm.set_instance_transform(i, xf)
        if colours:
            mm.set_instance_color(i, list[i][1])
    var mmi := MultiMeshInstance3D.new()
    mmi.name = String(spec[0])
    mmi.multimesh = mm
    mmi.material_override = spec[2]
    mmi.visibility_range_end = spec[3]
    mmi.visibility_range_end_margin = 20.0
    if not spec[4]:
        mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    root.add_child(mmi)
    return [mmi, ids]


func built_count() -> int:
    return _built.size()


func _box_mesh(size: Vector3) -> BoxMesh:
    var b := BoxMesh.new()
    b.size = size
    return b


func _cyl_mesh(r_top: float, r_bottom: float, h: float, segs := 10) -> CylinderMesh:
    var c := CylinderMesh.new()
    c.top_radius = r_top
    c.bottom_radius = r_bottom
    c.height = h
    c.radial_segments = segs
    c.rings = 1
    return c


# ================================================================ parked cars

func _parked_cars(list: Array) -> void:
    if list.is_empty():
        return
    var models := CarScript.models()
    var kinds := {}    # model name -> {parts, shape, items (per part)}
    var bodies := {}
    for c in list:
        var x: float = c[0]
        var z: float = c[1]
        # Same car in the same spot every time.
        var roll := fposmod(sin(x * 12.9898 + z * 78.233) * 43758.5453, 1.0)
        var name := CarScript.pick_model(roll)
        if c.size() > 4 and models.has(String(c[4])):
            name = String(c[4])     # the vans backed up to the sheds (tools/pompey/sheds.py)
        if not kinds.has(name):
            var kind := _parked_kind(name, models[name])
            if kind.is_empty():
                continue
            kinds[name] = kind
        var k: Dictionary = kinds[name]
        var xf := Transform3D(Basis(Vector3.UP, float(c[2])), Vector3(x, 0.0, z))
        var paint: Color = PAINTS[int(c[3]) % PAINTS.size()]
        var parts: Array = k["parts"]
        var id := _parked.size()
        for i in range(parts.size()):
            k["items"][i].append([xf * (parts[i][1] as Transform3D), paint, id])
        var cs := CollisionShape3D.new()
        cs.shape = k["shape"]
        cs.transform = Transform3D(xf.basis, xf * (k["shape_at"] as Vector3))
        _body_at(bodies, "ParkedCars", x, z).add_child(cs)
        _parked.append([xf.origin, xf, name, paint, cs, []])
    for name in kinds:
        var k: Dictionary = kinds[name]
        var parts: Array = k["parts"]
        for i in range(parts.size()):
            if (k["items"][i] as Array).is_empty():
                continue
            var small: bool = (parts[i][0] as Mesh).get_aabb().size.length() < 1.0
            var range_end := 120.0 if small else 220.0
            match String(parts[i][4]):
                "Interior":
                    range_end = 45.0      # only seen through the glass, close up
                "Trim", "Plastic", "FrontLights", "RearLights", "Mirrors":
                    range_end = 110.0
            _instances("Parked_%s_%d" % [name, i], parts[i][0], parts[i][2], k["items"][i], range_end, not small and parts[i][4] != "Interior", parts[i][3])


## Swap the nearest parked car within max_d of pos for a real, drivable one.
## Returns the new car, or null if there's nothing parked that close.
func wake_parked_near(pos: Vector3, max_d: float) -> RigidBody3D:
    var best := -1
    var best_d := max_d
    for i in range(_parked.size()):
        var e: Array = _parked[i]
        if e[4] == null:
            continue
        var d := Vector2(pos.x, pos.z).distance_to(Vector2(e[0].x, e[0].z))
        if d < best_d:
            best = i
            best_d = d
    if best < 0:
        return null
    var e: Array = _parked[best]
    _woken[best] = true
    var c := _cell(e[0].x, e[0].z)
    for si in range(_specs.size()):
        var key := "%d|%d|%d" % [si, c.x, c.y]
        if _built.has(key):
            var ids: PackedInt32Array = _built[key][1]
            var k := ids.find(best)
            if k >= 0:
                var mm: MultiMesh = (_built[key][0] as MultiMeshInstance3D).multimesh
                mm.set_instance_transform(k, Transform3D(Basis.from_scale(Vector3.ZERO), e[0]))
    (e[4] as Node).queue_free()
    e[4] = null
    var car := CarScript.new()
    car.name = "Nicked%s" % e[2].capitalize()
    car.plate = _random_plate(best)
    var xf: Transform3D = e[1]
    car.transform = Transform3D(xf.basis, xf.origin + Vector3.UP * 0.1)
    car.setup(e[3], false, e[2])
    var parent: Node = root.get_tree().current_scene if root.get_tree().current_scene != null else root.get_parent()
    parent.add_child(car)
    return car


## A made-up UK plate, the same one for the same parked car.
static func _random_plate(seed_id: int) -> String:
    var rng := RandomNumberGenerator.new()
    rng.seed = 7919 + seed_id
    var letters := "ABCDEFGHJKLMNOPRSTUVWXY"
    var l := func() -> String: return letters[rng.randi_range(0, letters.length() - 1)]
    return "%s%s%02d %s%s%s" % [l.call(), l.call(), rng.randi_range(51, 74), l.call(), l.call(), l.call()]


## The meshes of one car model, split up for MultiMeshes, plus its collision box.
func _parked_kind(name: String, info: Dictionary) -> Dictionary:
    var scene = load(info["path"]) if ResourceLoader.exists(info["path"]) else null
    if not scene is PackedScene:
        return {}
    var model := (scene as PackedScene).instantiate() as Node3D
    var generated := info.has("boxes")
    var to_car := Transform3D.IDENTITY
    var gain := 1.0
    var shape := BoxShape3D.new()
    var shape_at := Vector3(0.0, 0.75, 0.0)
    if generated:
        var h: float = info["height"]
        shape.size = Vector3(float(info["width"]), h - 0.25, float(info["length"]))
        shape_at.y = (h + 0.25) / 2.0
    else:
        to_car = Transform3D(Basis.from_scale(CarScript.MODEL_SCALE), CarScript.MODEL_OFFSET * CarScript.MODEL_SCALE)
        to_car.origin.y += 0.02
        gain = 1.35    # the A02City's paint texture is mid-grey
        shape.size = Vector3(1.8, 1.35, 4.2)
    var parts: Array = []   # [mesh, Transform3D relative to car, material, coloured?]
    for n in model.find_children("*", "MeshInstance3D", true, false):
        var mi: MeshInstance3D = n
        var rel := mi.transform
        var p := mi.get_parent()
        while p != null and p != model:
            if p is Node3D:
                rel = (p as Node3D).transform * rel
            p = p.get_parent()
        var key := String(mi.name)
        var mat: Material
        var coloured := false
        if key == "Car" or key == "Mirrors":
            var src := mi.mesh.surface_get_material(0)
            var m: StandardMaterial3D = src.duplicate() if src is StandardMaterial3D else StandardMaterial3D.new()
            m.albedo_color = Color(gain, gain, gain)
            m.vertex_color_use_as_albedo = true
            m.metallic = 0.45
            m.roughness = 0.28
            mat = m
            coloured = true
        elif key == "Windows" and generated:
            mat = CarScript.glass_material()
        elif key in ["Windshield", "Windows", "RearWindow"]:
            mat = _mat(Color(0.05, 0.06, 0.07), 0.05, 0.6)
        elif key in ["FrontLights", "RearLights"]:
            mat = _mat(Color(0.5, 0.5, 0.5) if key == "FrontLights" else Color(0.35, 0.05, 0.05), 0.2)
        elif mi.mesh.surface_get_material(0) == null:
            mat = _mat(Color(0.1, 0.1, 0.1))
        # Anything else (wheels, trim) keeps its own materials, one per surface.
        parts.append([mi.mesh, to_car * rel, mat, coloured, key])
    model.free()
    var items: Array = []
    for i in range(parts.size()):
        items.append([])
    return {"parts": parts, "shape": shape, "shape_at": shape_at, "items": items}


# ================================================================ trees

func _trees(list: Array) -> void:
    if list.is_empty():
        return
    var trunk_mesh := _cyl_mesh(0.14, 0.22, 1.0, 7)
    var blob := SphereMesh.new()
    blob.radius = 0.5
    blob.height = 1.0
    blob.radial_segments = 10
    blob.rings = 6
    var bark := _mat(Color(0.22, 0.17, 0.12), 0.95)
    var leaves := _mat(Color(0.75, 0.85, 0.7), 0.95, 0.0, true)
    var trunks: Array = []
    var crowns: Array = []
    var bodies := {}
    var shape := CylinderShape3D.new()
    shape.radius = 0.25
    shape.height = 4.0
    var rng := RandomNumberGenerator.new()
    rng.seed = 77
    for t in list:
        var s: float = t[2]
        var p := Vector3(t[0], _pave, t[1])
        var h := 3.5 * s
        trunks.append([Transform3D(Basis.from_scale(Vector3(s, h, s)), p + Vector3.UP * h * 0.5), Color.WHITE])
        var green := Color(0.13, 0.22, 0.11).lerp(Color(0.2, 0.26, 0.12), rng.randf())
        for k in range(3):
            var off := Vector3(rng.randf_range(-1.2, 1.2), h + rng.randf_range(0.2, 1.8), rng.randf_range(-1.2, 1.2)) * s
            var r := rng.randf_range(2.6, 3.8) * s
            var b := Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3(r, r * 0.85, r))
            crowns.append([Transform3D(b, p + off), green])
        var cs := CollisionShape3D.new()
        cs.shape = shape
        cs.position = p + Vector3.UP * 2.0
        _body_at(bodies, "TreeTrunks", p.x, p.z).add_child(cs)
    _instances("Trunks", trunk_mesh, bark, trunks, 500.0)
    _instances("Crowns", blob, leaves, crowns, 700.0, true, true)


# ================================================================ chimneys

func _chimneys(list: Array, brick: Material) -> void:
    var stacks: Array = []
    var pots: Array = []
    for c in list:
        var y0: float = c[2]
        var y1: float = c[3]
        var b := Basis(Vector3.UP, float(c[4]))
        var mid := Vector3(c[0], (y0 + y1) * 0.5, c[1])
        stacks.append([Transform3D(b.scaled(Vector3(1.1, y1 - y0, 0.6)), mid), Color.WHITE])
        for k in [-0.28, 0.0, 0.28]:
            if absf(k) < 0.01 and int(c[0] * 7.0) % 2 == 0:
                continue  # two pots or three
            var pos := Vector3(c[0], y1 + 0.18, c[1]) + b * Vector3(k, 0, 0)
            pots.append([Transform3D(Basis(), pos), Color.WHITE])
    _instances("Chimneys", _box_mesh(Vector3.ONE), brick, stacks, 450.0)
    _instances("Pots", _cyl_mesh(0.07, 0.09, 0.36, 6), _grimy(Color(0.5, 0.25, 0.15), 0.9), pots, 200.0, false)


# ================================================================ front gardens

## Collision for the low brick walls and privet hedges along the front of the
## terraces (each with a gap for the gate). They're drawn by the house kit
## (st_wall, st_coping, st_pier, st_railing, st_hedge).
func _garden_walls(list: Array, _brick: Material) -> void:
    var bodies := {}
    for i in range(list.size()):
        var w: Array = list[i]
        var b := Basis(Vector3.UP, float(w[2]))
        var length: float = w[3]
        var p := Vector3(w[0], _pave, w[1])
        var size := Vector3(0.6, 1.0, length) if int(w[4]) == 1 else Vector3(0.3, 0.8, length)
        var cs := CollisionShape3D.new()
        var shape := BoxShape3D.new()
        shape.size = size
        cs.shape = shape
        cs.transform = Transform3D(b, p + Vector3.UP * size.y * 0.5)
        _body_at(bodies, "GardenWalls", p.x, p.z).add_child(cs)


# ================================================================ industrial estates

## The clutter in the sheds' yards (tools/pompey/sheds.py): [type, x, z, rot, variant].
## Each thing's length runs along its local z.
const BOLLARD := 0
const PALLETS := 1
const SKIP := 2
const CONTAINER := 3
const TRAILER := 4
const SKIP_COLS := [Color(0.85, 0.6, 0.05), Color(0.12, 0.3, 0.15), Color(0.1, 0.2, 0.5), Color(0.55, 0.08, 0.06)]
const BOX_COLS := [Color(0.1, 0.24, 0.45), Color(0.5, 0.12, 0.08), Color(0.15, 0.32, 0.2), Color(0.48, 0.48, 0.47),
    Color(0.75, 0.35, 0.06), Color(0.4, 0.27, 0.15)]
const CURTAINS := [Color(0.85, 0.86, 0.85), Color(0.55, 0.57, 0.58), Color(0.08, 0.13, 0.35), Color(0.5, 0.07, 0.06)]


## A face of a box (or any flat quad), wound so it faces `n`.
func _quad(st: SurfaceTool, a: Vector3, b: Vector3, c: Vector3, d: Vector3, n: Vector3, col := Color.WHITE) -> void:
    var tri := [a, b, c, a, c, d]
    if (b - a).cross(c - a).dot(n) > 0.0:
        tri = [a, c, b, a, d, c]
    for p in tri:
        st.set_normal(n)
        st.set_color(col)
        st.set_uv(Vector2(p.x + p.z, p.y))
        st.add_vertex(p)


func _box_into(st: SurfaceTool, c: Vector3, s: Vector3, col := Color.WHITE, top := true) -> void:
    var h := s * 0.5
    var axes := [Vector3.RIGHT, Vector3.UP, Vector3.BACK]
    for i in range(3):
        var ea: Vector3 = axes[(i + 1) % 3] * h[(i + 1) % 3]
        var eb: Vector3 = axes[(i + 2) % 3] * h[(i + 2) % 3]
        for sd: float in [-1.0, 1.0]:
            if i == 1 and sd > 0.0 and not top:
                continue
            var n: Vector3 = axes[i] * sd
            var o: Vector3 = c + n * h[i]
            _quad(st, o - ea - eb, o + ea - eb, o + ea + eb, o - ea + eb, n, col)


func _yard(list: Array) -> void:
    if list.is_empty():
        return
    var bodies := {}
    var bollards: Array = []
    var caps: Array = []
    var pallets: Array = []
    var skips: Array = []
    var boxes: Array = []
    var bodies_t: Array = []
    var chassis: Array = []
    for it in list:
        var kind := int(it[0])
        var p := Vector3(float(it[1]), _pave, float(it[2]))
        var b := Basis(Vector3.UP, float(it[3]))
        var v := int(it[4])
        var shape := BoxShape3D.new()
        var at := p
        match kind:
            BOLLARD:
                bollards.append([Transform3D(Basis(), p + Vector3.UP * 0.5), Color.WHITE])
                caps.append([Transform3D(Basis(), p + Vector3.UP * 1.05), Color.WHITE])
                shape.size = Vector3(0.24, 1.1, 0.24)
                at = p + Vector3.UP * 0.55
            PALLETS:
                var blue := fposmod(p.x * 3.7 + p.z * 1.3, 1.0) < 0.3
                var col := Color(0.15, 0.3, 0.6) if blue else Color(0.62, 0.52, 0.4).lerp(Color(0.45, 0.42, 0.38), fposmod(p.x * 0.7, 1.0))
                for k in range(v):
                    var jit := Basis(Vector3.UP, sin(float(k) * 12.9 + p.x) * 0.06)
                    pallets.append([Transform3D(b * jit, p + Vector3.UP * (0.144 * k)), col])
                shape.size = Vector3(1.0, 0.144 * v, 1.2)
                at = p + Vector3.UP * (0.072 * v)
            SKIP:
                skips.append([Transform3D(b, p), SKIP_COLS[v % SKIP_COLS.size()]])
                shape.size = Vector3(1.75, 1.25, 3.7)
                at = p + Vector3.UP * 0.62
            CONTAINER:
                boxes.append([Transform3D(b, p), BOX_COLS[v % BOX_COLS.size()]])
                shape.size = Vector3(2.44, 2.59, 6.06)
                at = p + Vector3.UP * 1.3
            TRAILER:
                bodies_t.append([Transform3D(b, p), CURTAINS[v % CURTAINS.size()]])
                chassis.append([Transform3D(b, p), Color.WHITE])
                shape.size = Vector3(2.55, 2.9, 13.6)
                at = p + Vector3.UP * 2.5
        var cs := CollisionShape3D.new()
        cs.shape = shape
        cs.transform = Transform3D(b, at)
        _body_at(bodies, "Yards", p.x, p.z).add_child(cs)
    var yellow := _grimy(Color(0.85, 0.62, 0.05), 0.5, 0.2, false, true)
    _instances("Bollards", _cyl_mesh(0.1, 0.1, 1.0, 8), yellow, bollards, 160.0)
    _instances("BollardCaps", _cyl_mesh(0.1, 0.1, 0.1, 8), _grimy(Color(0.03, 0.03, 0.03), 0.5), caps, 120.0, false)
    _instances("Pallets", _pallet_mesh(), _grimy(Color.WHITE, 0.9, 0.0, true), pallets, 140.0, true, true)
    _instances("Skips", _skip_mesh(), _grimy(Color.WHITE, 0.6, 0.2, true, true), skips, 250.0, true, true)
    _instances("Containers", _container_mesh(), _grimy(Color.WHITE, 0.55, 0.3, true, true), boxes, 320.0, true, true)
    _instances("Trailers", _trailer_body_mesh(), _grimy(Color.WHITE, 0.75, 0.0, true), bodies_t, 350.0, true, true)
    _instances("TrailerChassis", _trailer_chassis_mesh(), _grimy(Color.WHITE, 0.7, 0.2, true), chassis, 220.0, true)


func _pallet_mesh() -> ArrayMesh:
    var st := SurfaceTool.new()
    st.begin(Mesh.PRIMITIVE_TRIANGLES)
    for i in range(5):                                         # top boards
        _box_into(st, Vector3(-0.42 + i * 0.21, 0.133, 0.0), Vector3(0.14, 0.022, 1.2))
    for i in range(3):                                         # blocks and stringers
        _box_into(st, Vector3(-0.43 + i * 0.43, 0.067, 0.0), Vector3(0.1, 0.09, 1.2), Color(0.85, 0.85, 0.85))
    for i in range(3):                                         # bottom boards
        _box_into(st, Vector3(0.0, 0.011, -0.5 + i * 0.5), Vector3(1.0, 0.022, 0.14))
    return st.commit()


func _skip_mesh() -> ArrayMesh:
    # Tapered: 3.0 x 1.4 at the bottom, 3.7 x 1.75 at the top, open, full of rubble.
    var st := SurfaceTool.new()
    st.begin(Mesh.PRIMITIVE_TRIANGLES)
    var lo := [Vector3(-0.7, 0.08, -1.5), Vector3(0.7, 0.08, -1.5), Vector3(0.7, 0.08, 1.5), Vector3(-0.7, 0.08, 1.5)]
    var hi := [Vector3(-0.875, 1.25, -1.85), Vector3(0.875, 1.25, -1.85), Vector3(0.875, 1.25, 1.85), Vector3(-0.875, 1.25, 1.85)]
    for i in range(4):
        var j := (i + 1) % 4
        var mid: Vector3 = (lo[i] + lo[j] + hi[i] + hi[j]) * 0.25
        var n: Vector3 = (hi[j] - lo[i]).cross(hi[i] - lo[j]).normalized()
        if n.dot(Vector3(mid.x, 0.0, mid.z)) < 0.0:
            n = -n
        _quad(st, lo[i], lo[j], hi[j], hi[i], n)
        _quad(st, lo[i], lo[j], hi[j], hi[i], -n, Color(0.35, 0.35, 0.35))
    _quad(st, lo[0], lo[1], lo[2], lo[3], Vector3.DOWN, Color(0.2, 0.2, 0.2))
    # Rubble, timber and plasterboard, near the top.
    var rub := Color(0.38, 0.33, 0.28)
    _quad(st, Vector3(-0.8, 1.0, -1.7), Vector3(0.8, 1.0, -1.7), Vector3(0.8, 1.1, 1.7), Vector3(-0.8, 1.1, 1.7), Vector3.UP, rub)
    _box_into(st, Vector3(0.2, 1.15, 0.3), Vector3(0.12, 0.08, 2.4), Color(0.55, 0.42, 0.28))
    _box_into(st, Vector3(-0.3, 1.12, -0.8), Vector3(0.9, 0.03, 0.7), Color(0.85, 0.85, 0.82))
    # Lifting lugs.
    for z in [-1.3, 1.3]:
        for x in [-0.82, 0.82]:
            _box_into(st, Vector3(x, 0.9, z), Vector3(0.12, 0.15, 0.1), Color(0.3, 0.3, 0.3))
    st.index()
    return st.commit()


func _container_mesh() -> ArrayMesh:
    # A twenty-foot box: corrugated sides, doors at one end, a frame round it all.
    var st := SurfaceTool.new()
    st.begin(Mesh.PRIMITIVE_TRIANGLES)
    var L := 6.06
    var W := 2.44
    var H := 2.59
    var period := 0.28
    var n := int(L / period)
    for sd: float in [-1.0, 1.0]:
        var pts: Array = []
        for k in range(n + 1):
            var z0 := -L * 0.5 + k * period
            pts.append(Vector2(z0, 0.0))
            if k < n:
                pts.append(Vector2(z0 + period * 0.2, 0.0))
                pts.append(Vector2(z0 + period * 0.3, 0.035))
                pts.append(Vector2(z0 + period * 0.8, 0.035))
                pts.append(Vector2(z0 + period * 0.9, 0.0))
        for k in range(pts.size() - 1):
            var a: Vector2 = pts[k]
            var b2: Vector2 = pts[k + 1]
            var xa: float = sd * (W * 0.5 - 0.04 + a.y)
            var xb: float = sd * (W * 0.5 - 0.04 + b2.y)
            var t := Vector3(xb - xa, 0.0, b2.x - a.x).normalized()
            var nn := Vector3.UP.cross(t) * -sd
            if nn.x * sd < 0.0:
                nn = -nn
            _quad(st, Vector3(xa, 0.12, a.x), Vector3(xb, 0.12, b2.x), Vector3(xb, H - 0.12, b2.x), Vector3(xa, H - 0.12, a.x), nn)
    # Ends: doors with locking bars at +z, plain corrugated at -z.
    _box_into(st, Vector3(0.0, H * 0.5, L * 0.5 - 0.03), Vector3(W - 0.1, H - 0.2, 0.06), Color(0.92, 0.92, 0.92))
    for x in [-0.9, -0.55, 0.55, 0.9]:
        _box_into(st, Vector3(x, H * 0.5, L * 0.5 + 0.02), Vector3(0.04, H - 0.3, 0.04), Color(0.4, 0.4, 0.4))
    _box_into(st, Vector3(0.0, H * 0.5, L * 0.5 + 0.005), Vector3(0.02, H - 0.25, 0.02), Color(0.3, 0.3, 0.3))
    _box_into(st, Vector3(0.0, H * 0.5, -L * 0.5 + 0.03), Vector3(W - 0.1, H - 0.2, 0.06))
    # Roof, and the steel frame (corner posts and rails), a shade darker.
    _box_into(st, Vector3(0.0, H - 0.03, 0.0), Vector3(W - 0.08, 0.06, L - 0.08))
    var fr := Color(0.75, 0.75, 0.75)
    for x in [-1.0, 1.0]:
        for z in [-1.0, 1.0]:
            _box_into(st, Vector3(x * (W * 0.5 - 0.08), H * 0.5, z * (L * 0.5 - 0.08)), Vector3(0.16, H, 0.16), fr)
        _box_into(st, Vector3(x * (W * 0.5 - 0.06), 0.06, 0.0), Vector3(0.12, 0.12, L), fr)
        _box_into(st, Vector3(x * (W * 0.5 - 0.06), H - 0.06, 0.0), Vector3(0.12, 0.12, L), fr)
    st.index()
    return st.commit()


func _trailer_body_mesh() -> ArrayMesh:
    # Curtain-sider box: rear (doors) at -z, against the shed, kingpin end at +z.
    var st := SurfaceTool.new()
    st.begin(Mesh.PRIMITIVE_TRIANGLES)
    var L := 13.6
    for k in range(34):                                        # the curtain hangs in folds
        var z0 := -L * 0.5 + k * L / 34.0
        var z1 := z0 + L / 34.0
        var f := 0.94 + 0.06 * float(k % 2)
        for sd: float in [-1.0, 1.0]:
            var x := sd * 1.27
            _quad(st, Vector3(x, 1.35, z0), Vector3(x, 1.35, z1), Vector3(x, 3.9, z1), Vector3(x, 3.9, z0), Vector3(sd, 0, 0), Color(f, f, f))
    _box_into(st, Vector3(0.0, 4.0, 0.0), Vector3(2.55, 0.2, L), Color(0.9, 0.9, 0.9))         # roof and cant rails
    _box_into(st, Vector3(0.0, 2.65, -L * 0.5 + 0.05), Vector3(2.55, 2.7, 0.1), Color(0.8, 0.8, 0.8))   # rear doors
    _box_into(st, Vector3(0.0, 2.65, L * 0.5 - 0.05), Vector3(2.55, 2.7, 0.1), Color(0.9, 0.9, 0.9))    # headboard
    st.index()
    return st.commit()


func _trailer_chassis_mesh() -> ArrayMesh:
    var st := SurfaceTool.new()
    st.begin(Mesh.PRIMITIVE_TRIANGLES)
    var dark := Color(0.06, 0.06, 0.065)
    var L := 13.6
    _box_into(st, Vector3(0.0, 1.27, 0.0), Vector3(2.5, 0.18, L), dark)                       # deck
    for x in [-0.5, 0.5]:
        _box_into(st, Vector3(x, 1.0, 0.0), Vector3(0.16, 0.4, L - 0.2), dark)                  # main beams
    for z in [-2.2, -3.5, -4.8]:                                                              # three axles
        for x in [-1.0, 1.0]:
            _box_into(st, Vector3(x, 0.48, z), Vector3(0.6, 0.96, 0.96), Color(0.03, 0.03, 0.03))
            _box_into(st, Vector3(x * 1.31, 0.48, z), Vector3(0.02, 0.5, 0.5), Color(0.5, 0.5, 0.5))
    for x in [-0.95, 0.95]:                                                                   # landing legs
        _box_into(st, Vector3(x, 0.55, 3.6), Vector3(0.12, 1.1, 0.12), dark)
        _box_into(st, Vector3(x, 0.03, 3.6), Vector3(0.3, 0.06, 0.3), dark)
    _box_into(st, Vector3(0.0, 1.0, -L * 0.5 + 0.1), Vector3(2.5, 0.25, 0.12), Color(0.75, 0.6, 0.1))   # rear bumper
    for x in [-1.05, 1.05]:
        _box_into(st, Vector3(x, 1.0, -L * 0.5 + 0.03), Vector3(0.3, 0.12, 0.04), Color(0.5, 0.04, 0.03))  # lamps
    st.index()
    return st.commit()


## Steel palisade round the yards: [x1, z1, x2, z2, green], one 2.75 m panel at a time.
func _palisade(list: Array) -> void:
    if list.is_empty():
        return
    var panel := _palisade_mesh()
    var items: Array = []
    var bodies := {}
    for f in list:
        var a := Vector3(float(f[0]), _pave, float(f[1]))
        var b := Vector3(float(f[2]), _pave, float(f[3]))
        var d := b - a
        var length := d.length()
        if length < 0.3:
            continue
        var yaw := atan2(-d.z, d.x)
        var n := maxi(1, int(ceil(length / 2.75)))
        var step := length / n
        var col := Color(0.12, 0.26, 0.15) if int(f[4]) == 1 else Color(0.58, 0.6, 0.6)
        for k in range(n):
            var basis := Basis(Vector3.UP, yaw).scaled(Vector3(step / 2.75, 1.0, 1.0))
            items.append([Transform3D(basis, a + d * ((k + 0.5) / n)), col])
        var cs := CollisionShape3D.new()
        var shape := BoxShape3D.new()
        shape.size = Vector3(length, 2.4, 0.12)
        cs.shape = shape
        cs.transform = Transform3D(Basis(Vector3.UP, yaw), (a + b) * 0.5 + Vector3.UP * 1.2)
        _body_at(bodies, "Palisade", a.x, a.z).add_child(cs)
    _instances("Palisade", panel, _grimy(Color.WHITE, 0.55, 0.45, true, true), items, 220.0, true, true)


func _palisade_mesh() -> ArrayMesh:
    # One 2.75 m panel along local x, centred: pales with pointed tops on two rails, a post at one end.
    var st := SurfaceTool.new()
    st.begin(Mesh.PRIMITIVE_TRIANGLES)
    var w := 0.068
    for k in range(18):
        var x := -1.375 + 0.076 + k * 0.152
        for sd: float in [-1.0, 1.0]:
            var z := 0.06 * sd
            var nn := Vector3(0, 0, sd)
            _quad(st, Vector3(x - w * 0.5, 0.0, z), Vector3(x + w * 0.5, 0.0, z), Vector3(x + w * 0.5, 2.3, z), Vector3(x - w * 0.5, 2.3, z), nn)
            var tip := [Vector3(x - w * 0.5, 2.3, z), Vector3(x + w * 0.5, 2.3, z), Vector3(x, 2.45, z)]
            if (tip[1] - tip[0]).cross(tip[2] - tip[0]).dot(nn) > 0.0:
                tip = [tip[0], tip[2], tip[1]]
            for p in tip:
                st.set_normal(nn)
                st.set_color(Color.WHITE)
                st.set_uv(Vector2(p.x, p.y))
                st.add_vertex(p)
    for y in [0.35, 2.0]:
        _box_into(st, Vector3(0.0, y, 0.0), Vector3(2.75, 0.06, 0.08), Color(0.85, 0.85, 0.85))
    _box_into(st, Vector3(-1.375, 1.25, 0.0), Vector3(0.1, 2.5, 0.1), Color(0.8, 0.8, 0.8))
    return st.commit()
