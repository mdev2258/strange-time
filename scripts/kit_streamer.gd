extends Node3D
## The house kit close up: sills, lintels, door cases, bays, chimneys, gutters,
## downpipes, alarm boxes and dishes. The parts are modelled in Blender
## (tools/kit/make_kit.py), and the map builder places them on every wall
## (tools/pompey/kit_place.py) and writes them per tile as X_Z.kit.
##
## The map streamer hands over each tile's kit data as it loads. Only the 40 m
## cells near the camera are built: one MultiMesh per part per cell, with the
## detailed mesh (L0) up close and the plain one (L1) further off. Past KIT_R the
## wall shader's painted windows carry on alone, and they sit on the same grid.
##
## The pk_ parts are window and door "pockets": the wall shader cuts a real hole
## near the camera (closer than its cut_dist, 55 m) and the pocket fills it with
## a reveal, frames, glass and a room behind. Their instances carry 32 bits of
## data in the sz and colour slots instead (tools/pompey/kit_place.py
## pack_pocket), handed to the shaders as INSTANCE_CUSTOM.

const KIT_SCENE := "res://assets/kit/house_kit.glb"
const KIT_R := 300.0          # build cells whose centre is this close
const KIT_DROP := 350.0       # free them past this
const CHECK_EVERY := 0.3
const BUILD_USEC := 3000      # main-thread time per frame for building cells

## [L0 end, L1 end] in metres from the cell's centre. 0 for L1: the part has none.
const RANGES := {
    "chimney2": [80.0, 340.0], "chimney3": [80.0, 340.0], "aerial": [110.0, 0.0],
    "satellite": [70.0, 0.0], "alarm_box": [60.0, 0.0], "meter_box": [45.0, 0.0],
    "gutter": [45.0, 170.0], "downpipe": [45.0, 150.0], "hopper": [45.0, 150.0],
    "balcony_rail": [60.0, 340.0], "balcony_panel": [60.0, 340.0], "bay_cap": [60.0, 300.0],
    # Pockets must be there wherever the wall has a hole: 55 m from the camera,
    # measured per pixel, is up to ~50 m more from a 40 m cell's middle.
    "pk_sash": [110.0, 0.0], "pk_sash2": [110.0, 0.0], "pk_upvc": [110.0, 0.0],
    "pk_door_vic": [110.0, 0.0], "pk_door_upvc": [110.0, 0.0], "pk_door_comp": [110.0, 0.0],
    # Street clutter.
    "st_hedge": [45.0, 170.0], "st_hedge2": [45.0, 170.0], "st_wall": [170.0, 0.0], "st_coping": [170.0, 0.0],
    "st_pier": [170.0, 0.0], "st_railing": [30.0, 110.0], "st_bin": [35.0, 110.0], "st_bin_green": [35.0, 110.0],
    "st_caddy": [50.0, 0.0], "st_bag": [60.0, 0.0], "st_bag2": [60.0, 0.0], "st_pot": [60.0, 0.0],
    "st_bike": [30.0, 70.0], "st_cabinet": [40.0, 150.0], "st_bollard": [100.0, 0.0], "st_litter": [40.0, 140.0],
    "st_bench": [40.0, 140.0], "st_aboard": [80.0, 0.0], "st_grit": [110.0, 0.0], "st_cone": [80.0, 0.0],
    # Back gardens.
    "st_fence": [40.0, 130.0], "st_yardwall": [140.0, 0.0], "st_shed": [50.0, 150.0],
}
const DEFAULT_RANGE := [55.0, 240.0]
## Parts whose L1 still casts a shadow (it shows on the street at a distance).
const L1_SHADOWS := ["chimney2", "chimney3", "bay_cap", "balcony_rail", "balcony_panel", "porch_gable",
                     "door_canopy", "pk_sash", "pk_sash2", "pk_upvc", "pk_door_vic", "pk_door_upvc", "pk_door_comp",
                     "st_hedge", "st_hedge2", "st_bin", "st_bin_green", "st_cabinet", "st_bench",
                     "st_fence", "st_shed"]

## Instance colours: the same list as PALETTE in tools/pompey/kit_place.py.
const PALETTE := [
    Color(0.86, 0.85, 0.8), Color(0.86, 0.8, 0.66), Color(0.66, 0.65, 0.62), Color(0.78, 0.7, 0.55),
    Color(0.55, 0.55, 0.53), Color(0.05, 0.05, 0.05), Color(0.07, 0.2, 0.12), Color(0.07, 0.13, 0.3),
    Color(0.85, 0.68, 0.08), Color(0.6, 0.08, 0.06), Color(0.1, 0.2, 0.55), Color(0.85, 0.85, 0.83),
    Color(0.05, 0.12, 0.3), Color(0.4, 0.05, 0.05), Color(0.05, 0.25, 0.12), Color(0.04, 0.04, 0.04),
    Color(0.45, 0.35, 0.05), Color(0.3, 0.08, 0.3),
    Color(0.8, 0.78, 0.7), Color(0.75, 0.75, 0.75), Color(0.68, 0.74, 0.7), Color(0.68, 0.71, 0.8),
    Color(0.8, 0.7, 0.67), Color(0.45, 0.3, 0.12), Color(0.2, 0.21, 0.23), Color(0.3, 0.2, 0.1),
    Color(0.17, 0.17, 0.175), Color(0.34, 0.35, 0.37), Color(0.4, 0.37, 0.31), Color(0.3, 0.38, 0.29), Color(0.56, 0.4, 0.25),
]

var _meshes := {}             # "sill_L0" -> Mesh
var _tiles := {}              # Vector2i -> {"origin": Vector2, "cell": float, "cells": {Vector2i: [[part, int offset, count], ...]}, "data": PackedInt32Array}
var _built := {}              # Vector4i(tile x, tile z, cell i, cell j) -> Node3D
var _todo: Array = []         # Vector4i, nearest first
var _timer := 0.0
var _focus := Vector3.ZERO


func setup(mats: Dictionary) -> bool:
    var scene := _load_kit()
    if scene == null:
        return false
    for mi in scene.find_children("*", "MeshInstance3D", true, false):
        var mesh: Mesh = (mi as MeshInstance3D).mesh
        for i in range(mesh.get_surface_count()):
            var m := mesh.surface_get_material(i)
            var key := m.resource_name if m != null else ""
            if mats.has(key):
                mesh.surface_set_material(i, mats[key])
        _meshes[String(mi.name)] = mesh
    scene.free()
    if not has_pockets():
        push_warning("House kit has no window pockets (pk_*): walls won't cut holes.")
    return not _meshes.is_empty()


## The kit straight from the .glb, not Godot's imported copy: that's only
## refreshed when the editor rescans, and a stale one (from before a part
## existed) left every window a see-through hole. The import is the fallback
## (an exported game has no raw .glb).
func _load_kit() -> Node:
    if FileAccess.file_exists(KIT_SCENE):
        var doc := GLTFDocument.new()
        var state := GLTFState.new()
        if doc.append_from_file(KIT_SCENE, state) == OK:
            var scene := doc.generate_scene(state)
            if scene != null:
                return scene
    if ResourceLoader.exists(KIT_SCENE):
        return (load(KIT_SCENE) as PackedScene).instantiate()
    return null


## Window and door pockets to fill the holes the wall shader cuts.
func has_pockets() -> bool:
    return _meshes.has("pk_sash_L0") and _meshes.has("pk_upvc_L0") and _meshes.has("pk_door_vic_L0")


## A map tile arrived. `kit` is what map_streamer read from its X_Z.kit.
func add_tile(key: Vector2i, origin: Vector2, kit: Dictionary) -> void:
    var head: Dictionary = kit["head"]
    var parts: Array = head["parts"]
    var cell := float(head["cell"])
    var cells := {}
    var off := 0
    for g in head["groups"]:
        var c := Vector2i(int(g[1]), int(g[2]))
        if not cells.has(c):
            cells[c] = []
        cells[c].append([parts[int(g[0])], off, int(g[3])])
        off += int(g[3]) * 4
    _tiles[key] = {"origin": origin, "cell": cell, "cells": cells, "data": kit["data"]}
    _timer = 0.0


func drop_tile(key: Vector2i) -> void:
    _tiles.erase(key)
    for k in _built.keys():
        if k.x == key.x and k.y == key.y:
            _built[k].queue_free()
            _built.erase(k)


## Build everything near `pos` right away (start of the game, tests).
func build_around(pos: Vector3) -> void:
    _focus = pos
    _plan()
    for k in _todo:
        _build_cell(k)
    _todo.clear()


## Nothing left to build near the camera.
func idle() -> bool:
    return _todo.is_empty()


func built_count() -> int:
    return _built.size()


func _process(delta: float) -> void:
    _timer -= delta
    if _timer <= 0.0:
        _timer = CHECK_EVERY
        var cam := get_viewport().get_camera_3d()
        if cam != null:
            _focus = cam.global_position
        _plan()
    var c3 := get_viewport().get_camera_3d()
    if c3 != null:
        # The wall shader cuts its holes round this (in every pass, shadows too).
        RenderingServer.global_shader_parameter_set("view_origin", c3.global_position)
    var t0 := Time.get_ticks_usec()
    while not _todo.is_empty() and Time.get_ticks_usec() - t0 < BUILD_USEC:
        _build_cell(_todo.pop_front())


func _cell_centre(k: Vector4i) -> Vector2:
    var t: Dictionary = _tiles[Vector2i(k.x, k.y)]
    return t["origin"] + (Vector2(k.z, k.w) + Vector2(0.5, 0.5)) * float(t["cell"])


func _plan() -> void:
    var p := Vector2(_focus.x, _focus.z)
    for k in _built.keys():
        if not _tiles.has(Vector2i(k.x, k.y)) or _cell_centre(k).distance_to(p) > KIT_DROP:
            _built[k].queue_free()
            _built.erase(k)
    var want := []
    for tk in _tiles:
        var t: Dictionary = _tiles[tk]
        for c in t["cells"]:
            var k := Vector4i(tk.x, tk.y, c.x, c.y)
            if not _built.has(k) and _cell_centre(k).distance_to(p) <= KIT_R:
                want.append(k)
    want.sort_custom(func(a, b): return _cell_centre(a).distance_squared_to(p) < _cell_centre(b).distance_squared_to(p))
    _todo = want


func _build_cell(k: Vector4i) -> void:
    var tk := Vector2i(k.x, k.y)
    if _built.has(k) or not _tiles.has(tk):
        return
    var t: Dictionary = _tiles[tk]
    var cell := float(t["cell"])
    var corner: Vector2 = t["origin"] + Vector2(k.z, k.w) * cell
    var node := Node3D.new()
    node.name = "Kit_%d_%d_%d_%d" % [k.x, k.y, k.z, k.w]
    node.position = Vector3(corner.x, 0.0, corner.y)
    var data: PackedInt32Array = t["data"]
    for g in t["cells"][Vector2i(k.z, k.w)]:
        var part: String = g[0]
        if not _meshes.has(part + "_L0"):
            continue
        var pocket := part.begins_with("pk_")
        var buf := _buffer(data, int(g[1]), int(g[2]), pocket)
        var r: Array = RANGES.get(part, DEFAULT_RANGE)
        var has_l1: bool = r[1] > 0.0 and _meshes.has(part + "_L1")
        _instance(node, _meshes[part + "_L0"], buf, int(g[2]), 0.0, r[0] if (has_l1 or r[1] <= 0.0) else r[1], true, pocket)
        if has_l1:
            _instance(node, _meshes[part + "_L1"], buf, int(g[2]), r[0], r[1], part in L1_SHADOWS, pocket)
    add_child(node)
    _built[k] = node


func _instance(parent: Node3D, mesh: Mesh, buf: PackedFloat32Array, n: int, begin: float, end: float, shadows: bool,
        custom := false) -> void:
    var mm := MultiMesh.new()
    mm.transform_format = MultiMesh.TRANSFORM_3D
    mm.use_colors = true
    mm.use_custom_data = custom
    mm.mesh = mesh
    mm.instance_count = n
    mm.buffer = buf
    var mmi := MultiMeshInstance3D.new()
    mmi.multimesh = mm
    mmi.visibility_range_begin = begin
    mmi.visibility_range_begin_margin = 4.0 if begin > 0.0 else 0.0
    mmi.visibility_range_end = end
    mmi.visibility_range_end_margin = 4.0
    mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if shadows else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    parent.add_child(mmi)


## Unpack 8 int16s per instance (two to an int32) into MultiMesh transforms and colours.
## x, z are centimetres from the cell corner, y centimetres, yaw in 1/10430 rad, scales
## in thousandths. A part faces (sin yaw, cos yaw): its +x runs along the wall, -z out.
## Pockets: sz and colour hold 32 bits of data, unpacked into the colour (a palette
## colour for the frame or door) and custom data (see shaders/pocket.gdshaderinc).
func _buffer(data: PackedInt32Array, off: int, n: int, pocket := false) -> PackedFloat32Array:
    var stride := 20 if pocket else 16
    var buf := PackedFloat32Array()
    buf.resize(n * stride)
    var j := 0
    for i in range(n):
        var a := data[off + i * 4]
        var b := data[off + i * 4 + 1]
        var c := data[off + i * 4 + 2]
        var d := data[off + i * 4 + 3]
        var x := float(((a & 0xFFFF) ^ 0x8000) - 0x8000) * 0.01
        var y := float(a >> 16) * 0.01
        var z := float(((b & 0xFFFF) ^ 0x8000) - 0x8000) * 0.01
        var yaw := float(b >> 16) / 10430.0
        var sx := float(((c & 0xFFFF) ^ 0x8000) - 0x8000) * 0.001
        var sy := float(c >> 16) * 0.001
        var sz := float(((d & 0xFFFF) ^ 0x8000) - 0x8000) * 0.001
        var col: Color
        var bits := 0
        if pocket:
            bits = (d & 0xFFFF) | ((d >> 16) << 16)
            sz = 1.0
            col = PALETTE[clampi((bits >> 23) & 31, 0, PALETTE.size() - 1)]
        else:
            col = PALETTE[clampi(d >> 16, 0, PALETTE.size() - 1)]
        var s := sin(yaw)
        var co := cos(yaw)
        # Basis columns: X = (-cos, 0, sin) * sx, Y = up * sy, Z = (-sin, 0, -cos) * sz.
        buf[j] = -co * sx; buf[j + 1] = 0.0; buf[j + 2] = -s * sz; buf[j + 3] = x
        buf[j + 4] = 0.0; buf[j + 5] = sy; buf[j + 6] = 0.0; buf[j + 7] = y
        buf[j + 8] = s * sx; buf[j + 9] = 0.0; buf[j + 10] = -co * sz; buf[j + 11] = z
        buf[j + 12] = col.r; buf[j + 13] = col.g; buf[j + 14] = col.b; buf[j + 15] = 1.0
        if pocket:
            buf[j + 16] = float((bits & 511))                                     # seed + 256 * brick
            buf[j + 17] = float((bits >> 9) & 1023)                               # window random
            buf[j + 18] = float(((bits >> 19) & 15) + 16 * ((bits >> 28) & 1) + 32 * ((bits >> 29) & 1))
            buf[j + 19] = 0.0
        j += stride
    return buf
