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
const BIN_COLOURS := [
    Color(0.06, 0.06, 0.06), Color(0.08, 0.2, 0.1), Color(0.1, 0.15, 0.35), Color(0.3, 0.2, 0.1),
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
    _bins(data.get("bins", []))
    _furniture(data.get("furniture", []))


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

## Low brick walls (with a coping on top) or privet hedges along the front of
## the terraces, each with a gap for the gate.
func _garden_walls(list: Array, brick: Material) -> void:
    var walls: Array = []
    var copings: Array = []
    var hedges: Array = []
    var bodies := {}
    for i in range(list.size()):
        var w: Array = list[i]
        var b := Basis(Vector3.UP, float(w[2]))
        var length: float = w[3]
        var p := Vector3(w[0], _pave, w[1])
        var size: Vector3
        if int(w[4]) == 1:
            var hh := 0.9 + (i % 4) * 0.12
            size = Vector3(0.55, hh, length)
            var green := Color(0.1, 0.18, 0.08).lerp(Color(0.16, 0.24, 0.1), (i % 7) / 7.0)
            hedges.append([Transform3D(b.scaled(size), p + Vector3.UP * hh * 0.5), green])
        else:
            size = Vector3(0.22, 0.7, length)
            walls.append([Transform3D(b.scaled(size), p + Vector3.UP * 0.35), Color.WHITE])
            copings.append([Transform3D(b.scaled(Vector3(0.3, 0.07, length)), p + Vector3.UP * 0.735), Color.WHITE])
        var cs := CollisionShape3D.new()
        var shape := BoxShape3D.new()
        shape.size = size
        cs.shape = shape
        cs.transform = Transform3D(b, p + Vector3.UP * size.y * 0.5)
        _body_at(bodies, "GardenWalls", p.x, p.z).add_child(cs)
    var unit := _box_mesh(Vector3.ONE)
    _instances("GardenWalls", unit, brick, walls, 160.0)
    _instances("Copings", unit, _grimy(Color(0.6, 0.58, 0.54), 0.85), copings, 160.0, false)
    _instances("Hedges", unit, _mat(Color(1, 1, 1), 0.95, 0.0, true), hedges, 200.0, true, true)


# ================================================================ bins and furniture

func _bins(list: Array) -> void:
    var bodies: Array = []
    var lids: Array = []
    for i in range(list.size()):
        var c: Array = list[i]
        var b := Basis(Vector3.UP, float(c[2]) + (i % 5) * 0.08)
        var p := Vector3(c[0], _pave, c[1])
        var col: Color = BIN_COLOURS[i % BIN_COLOURS.size()]
        bodies.append([Transform3D(b, p + Vector3.UP * 0.5), col])
        var lid := col.lightened(0.1) if i % 3 else Color(0.35, 0.05, 0.05).lerp(col, 0.3)
        lids.append([Transform3D(b, p + Vector3.UP * 1.03), lid])
    var plastic := _grimy(Color.WHITE, 0.6, 0.0, true)
    _instances("Bins", _box_mesh(Vector3(0.58, 1.0, 0.7)), plastic, bodies, 110.0, false, true)
    _instances("BinLids", _box_mesh(Vector3(0.62, 0.06, 0.76)), plastic, lids, 110.0, false, true)


func _furniture(list: Array) -> void:
    var seats: Array = []
    var backs: Array = []
    var legs: Array = []
    var litter: Array = []
    for f in list:
        var b := Basis(Vector3.UP, float(f[3]))
        var p := Vector3(f[1], _pave, f[2])
        if f[0] == "bench":
            seats.append([Transform3D(b, p + Vector3.UP * 0.45), Color.WHITE])
            backs.append([Transform3D(b, p + b * Vector3(0, 0.8, 0.22)), Color.WHITE])
            for k in [-0.7, 0.7]:
                legs.append([Transform3D(b, p + b * Vector3(k, 0.22, 0)), Color.WHITE])
        else:
            litter.append([Transform3D(b, p + Vector3.UP * 0.5), Color.WHITE])
    var wood := _grimy(Color(0.35, 0.24, 0.15), 0.85, 0.0, false, true)
    var iron := _grimy(Color(0.08, 0.1, 0.09), 0.5, 0.4, false, true)
    _instances("BenchSeats", _box_mesh(Vector3(1.8, 0.06, 0.45)), wood, seats, 150.0)
    _instances("BenchBacks", _box_mesh(Vector3(1.8, 0.4, 0.05)), wood, backs, 150.0)
    _instances("BenchLegs", _box_mesh(Vector3(0.06, 0.45, 0.5)), iron, legs, 120.0, false)
    _instances("LitterBins", _cyl_mesh(0.25, 0.22, 1.0, 10), iron, litter, 150.0)
