extends RefCounted
## The railway: Portsmouth Harbour to the map edge past Cosham and Bedhampton,
## from data/rail.json (tools/rail/build_rail.py, from OpenStreetMap).
##
## Built once at start, as generated meshes split into 250 m cells so the far
## ones cull:
##  - the track: ballast, concrete sleepers, rails, and the 750 V conductor rail
##    (third rail: no wires anywhere on this line);
##  - the brick viaduct from Portsmouth & Southsea to Harbour, with plate-girder
##    spans where roads go under it;
##  - road bridges over the line. The map is flat, so the road is lifted over the
##    track on ramps, the way Fratton Bridge and Copnor Bridge hump over it;
##  - footbridges, the palisade fence along the line, Cosham level crossing.
## The stations themselves are scripts/stations.gd.
##
## Also answers questions about the line for everyone else: is this spot on the
## conductor rail (a knockout), is this a fence (Kane can climb it), and which
## props to keep off the track and the bridges (scrub()).

const PompeyMap := preload("res://scripts/pompey_map.gd")
const UP := Vector3.UP
const CELL := 250.0
const GAUGE_HALF := 0.7525        # rail centres either side of the track centre
const CONDUCTOR_OFF := 1.15       # conductor rail centre from the track centre
const PATH := "res://data/rail.json"

static var data: Dictionary = {}
static var current = null          # the built railway, for the queries below

var wb                             # world_builder.gd
var root: Node3D
var _meshes := {}                  # "mat|cx|cz" -> {verts, norms, uvs, mat, vis, shadow}
var _faces := {}                   # "cx|cz" -> PackedVector3Array (collision)
var _fence_faces := {}             # same, for the fence (its own bodies: climbable)
var _batches := {}                 # instanced boxes etc: "mesh|mat|vis" -> {mesh, mat, vis, shadow, xforms}
var _conductor := {}               # Vector2i cell -> Array of [a: Vector3, b: Vector3]
var _keep_out := {}                # Vector2i cell -> Array of [a: Vector2, b: Vector2, radius]
var mats := {}
var barriers: Array = []           # level crossing booms (Node3D pivots): trains lower them later
var _box := BoxMesh.new()
var _cyl := CylinderMesh.new()


static func load_data() -> void:
    if not data.is_empty():
        return
    var f := FileAccess.open(PATH, FileAccess.READ)
    if f == null:
        push_warning("No %s: no railway." % PATH)
        return
    data = JSON.parse_string(f.get_as_text())


func _init(builder) -> void:
    wb = builder
    root = builder.root
    _cyl.top_radius = 0.5
    _cyl.bottom_radius = 0.5
    _cyl.height = 1.0
    _cyl.radial_segments = 10
    _cyl.rings = 0


## Keep the map's lamp posts, parked cars, trees and street furniture off the
## track bed and the bridge ramps. Call before they're built.
func scrub(map: Dictionary) -> void:
    load_data()
    if data.is_empty():
        return
    for t in data["tracks"]:
        var p: Array = t["p"]
        for i in range(0, p.size() - 3, 3):
            _keep(Vector2(p[i], p[i + 2]), Vector2(p[i + 3], p[i + 5]), 2.6)
    for b in data["bridges"]:
        var p: Array = b["p"]
        var r: float = b["width"] * 0.5 + 0.8
        for i in range(0, p.size() - 3, 3):
            if float(p[i + 1]) > 0.15 or float(p[i + 4]) > 0.15:
                _keep(Vector2(p[i], p[i + 2]), Vector2(p[i + 3], p[i + 5]), r)
    # Station halls and platforms (stations.gd has built them by now).
    var Stations = load("res://scripts/stations.gd")
    for h in Stations.halls:
        var xf: Transform3D = h["xf"]
        var sz: Vector3 = h["size"]
        var along := xf.basis * Vector3(0, 0, sz.z * 0.5)
        var c := xf.origin
        _keep(Vector2(c.x - along.x, c.z - along.z), Vector2(c.x + along.x, c.z + along.z), sz.x * 0.5 + 1.5)
    for p in data["platforms"]:
        var ax: Array = p["axis"]
        var dir := Vector2(sin(float(ax[2])), cos(float(ax[2]))) * float(ax[3]) * 0.5
        var c2 := Vector2(float(ax[0]), float(ax[1]))
        _keep(c2 - dir, c2 + dir, float(ax[4]) * 0.5 + 0.5)
    for key in ["lamps", "parked", "trees"]:
        var keep := []
        for e in map.get(key, []):
            if not kept_out(Vector2(float(e[0]), float(e[1]))):
                keep.append(e)
        map[key] = keep
    var furn := []
    for e in map.get("furniture", []):
        if not kept_out(Vector2(float(e[1]), float(e[2]))):
            furn.append(e)
    map["furniture"] = furn


func _keep(a: Vector2, b: Vector2, r: float) -> void:
    var lo := Vector2(minf(a.x, b.x) - r, minf(a.y, b.y) - r)
    var hi := Vector2(maxf(a.x, b.x) + r, maxf(a.y, b.y) + r)
    for cx in range(floori(lo.x / 20.0), floori(hi.x / 20.0) + 1):
        for cz in range(floori(lo.y / 20.0), floori(hi.y / 20.0) + 1):
            var c := Vector2i(cx, cz)
            if not _keep_out.has(c):
                _keep_out[c] = []
            _keep_out[c].append([a, b, r])


func kept_out(p: Vector2) -> bool:
    for s in _keep_out.get(Vector2i(floori(p.x / 20.0), floori(p.y / 20.0)), []):
        if Geometry2D.get_closest_point_to_segment(p, s[0], s[1]).distance_to(p) < s[2]:
            return true
    return false


## True if pos (feet) is touching a conductor rail: 750 V DC. A knockout.
static func on_conductor(pos: Vector3) -> bool:
    if current == null:
        return false
    var c := Vector2i(floori(pos.x / 20.0), floori(pos.z / 20.0))
    for s in current._conductor.get(c, []):
        var q := Geometry3D.get_closest_point_to_segment(pos, s[0], s[1])
        if absf(q.y - pos.y) < 0.45 and Vector2(q.x - pos.x, q.z - pos.z).length() < 0.32:
            return true
    return false


# ================================================================ build

func build() -> void:
    load_data()
    if data.is_empty():
        return
    current = self
    _materials()
    for t in data["tracks"]:
        _track(t)
    for b in data["bridges"]:
        _road_bridge(b)
    for fb in data["footbridges"]:
        if fb.get("station") == null or not fb["station"] in ["fratton", "hilsea", "cosham"]:
            footbridge(_pts2(fb["p"]), float(fb["top"]), 2.4, false)
    for f in data["fences"]:
        _fence(_pts2(f))
    for c in data["crossings"]:
        _level_crossing(Vector2(c[0], c[1]))
    flush()


func _materials() -> void:
    mats["ballast"] = wb._weathered(Color(0.9, 0.84, 0.78), "dry_river_pebbles", 0.95, 1.2)
    mats["cess"] = wb._weathered(Color(0.42, 0.4, 0.37), "dry_river_pebbles", 1.0, 1.2)
    mats["sleeper"] = wb._weathered(Color(0.62, 0.61, 0.58), "concrete_pavement", 0.9, 1.0)
    mats["rail"] = _std(Color(0.3, 0.2, 0.15), 0.75, 0.35)
    mats["rail_head"] = _std(Color(0.78, 0.78, 0.8), 0.22, 0.95)
    mats["conductor"] = _std(Color(0.52, 0.5, 0.48), 0.5, 0.7)
    mats["pot"] = _std(Color(0.8, 0.78, 0.7), 0.4, 0.0)
    mats["brick"] = wb._weathered(Color(0.86, 0.7, 0.62), "red_bricks_04", 0.9, 1.0)
    mats["brick_dark"] = wb._weathered(Color(0.6, 0.44, 0.4), "red_bricks_04", 0.9, 1.0)
    mats["coping"] = wb._weathered(Color(0.66, 0.65, 0.62), "concrete_pavement", 0.9, 1.0)
    mats["girder"] = wb._weathered(Color(0.2, 0.27, 0.3), "", 0.6, 1.2, false, true)
    mats["concrete"] = wb._weathered(Color(0.7, 0.69, 0.66), "brushed_concrete", 0.9, 1.0)
    mats["road"] = wb._weathered(Color(0.55, 0.55, 0.56), "asphalt_06", 0.85, 1.0)
    mats["pave"] = wb._weathered(Color(0.8, 0.79, 0.76), "concrete_pavement", 0.9, 1.0)
    mats["steel"] = wb._weathered(Color(0.32, 0.4, 0.42), "", 0.55, 1.0, false, true)
    mats["fence"] = _fence_mat()
    mats["fence_post"] = _std(Color(0.45, 0.47, 0.46), 0.6, 0.6)
    mats["yellow"] = _std(Color(0.95, 0.75, 0.05), 0.6, 0.0)
    mats["red"] = _std(Color(0.85, 0.05, 0.03), 0.5, 0.0)
    mats["white"] = _std(Color(0.92, 0.92, 0.9), 0.6, 0.0)
    mats["lamp_red"] = _std(Color(1.0, 0.1, 0.05), 0.4, 0.0, 0.6)


func _std(c: Color, rough := 0.8, metal := 0.0, emit := 0.0) -> StandardMaterial3D:
    var m := StandardMaterial3D.new()
    m.albedo_color = c
    m.roughness = rough
    m.metallic = metal
    if emit > 0.0:
        m.emission_enabled = true
        m.emission = c
        m.emission_energy_multiplier = emit
    return m


## Palisade: galvanised pales with triple-pointed tops, drawn into a texture so
## a whole fence is one strip of quads.
func _fence_mat() -> StandardMaterial3D:
    var w := 128
    var h := 256
    var img := Image.create(w, h, false, Image.FORMAT_RGBA8)
    img.fill(Color(0, 0, 0, 0))
    var pale := 4                  # pales per texture width (1 m): 0.25 m pitch
    var pw := int(w / pale * 0.28 * 2.0)
    for k in range(pale):
        var x0 := int((k + 0.5) * w / pale) - pw / 2
        for x in range(x0, x0 + pw):
            var u := float(x - x0) / pw
            # Triple point: three teeth across the top.
            var tooth := absf(fmod(u * 3.0, 1.0) - 0.5) * 2.0
            var top := int(tooth * 14.0) + 2
            for y in range(top, h - 2):
                var shade := 0.62 + 0.1 * sin(u * PI) - 0.08 * float(y) / h
                img.set_pixel(clampi(x, 0, w - 1), y, Color(shade, shade + 0.01, shade, 1.0))
    # Two horizontal rails behind the pales.
    for ry in [int(h * 0.2), int(h * 0.82)]:
        for y in range(ry, ry + 7):
            for x in range(w):
                if img.get_pixel(x, y).a < 0.5:
                    img.set_pixel(x, y, Color(0.42, 0.44, 0.43, 1.0))
    img.generate_mipmaps()
    var m := StandardMaterial3D.new()
    m.albedo_texture = ImageTexture.create_from_image(img)
    m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
    m.alpha_scissor_threshold = 0.5
    m.cull_mode = BaseMaterial3D.CULL_DISABLED
    m.roughness = 0.55
    m.metallic = 0.5
    m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
    return m


# ================================================================ mesh building

func _pts2(flat: Array) -> PackedVector2Array:
    var out := PackedVector2Array()
    for i in range(0, flat.size() - 1, 2):
        out.append(Vector2(float(flat[i]), float(flat[i + 1])))
    return out


func _cell_key(p: Vector3) -> Vector2i:
    return Vector2i(floori(p.x / CELL), floori(p.z / CELL))


func _surf(mat_key: String, at: Vector3, vis := 700.0, shadow := true) -> Dictionary:
    var c := _cell_key(at)
    var key := "%s|%d|%d" % [mat_key, c.x, c.y]
    if not _meshes.has(key):
        _meshes[key] = {"verts": PackedVector3Array(), "norms": PackedVector3Array(), "uvs": PackedVector2Array(),
                        "mat": mats[mat_key], "vis": vis, "shadow": shadow}
    return _meshes[key]


## A quad a-b-c-d (counter-clockwise seen from the front), flat shaded.
func quad(mat_key: String, a: Vector3, b: Vector3, c: Vector3, d: Vector3, collide := false,
        vis := 700.0, uv := PackedVector2Array(), shadow := true) -> void:
    var s := _surf(mat_key, (a + c) * 0.5, vis, shadow)
    var n := (b - a).cross(c - a)
    if n.length_squared() < 1e-10:
        n = (c - a).cross(d - a)
    n = n.normalized()
    var v: PackedVector3Array = s["verts"]
    v.append_array([a, c, b, a, d, c])
    var nn: PackedVector3Array = s["norms"]
    nn.append_array([n, n, n, n, n, n])
    var uvs: PackedVector2Array = s["uvs"]
    if uv.size() == 4:
        uvs.append_array([uv[0], uv[2], uv[1], uv[0], uv[3], uv[2]])
    else:
        uvs.append_array([Vector2.ZERO, Vector2.ZERO, Vector2.ZERO, Vector2.ZERO, Vector2.ZERO, Vector2.ZERO])
    if collide:
        var f: PackedVector3Array = _faces.get(_cell_key(a), PackedVector3Array())
        f.append_array([a, b, c, a, c, d])
        _faces[_cell_key(a)] = f


## A single triangle (counter-clockwise seen from the front).
func tri(mat_key: String, a: Vector3, b: Vector3, c: Vector3, collide := false, vis := 700.0) -> void:
    var s := _surf(mat_key, (a + b + c) / 3.0, vis, true)
    var n := (b - a).cross(c - a).normalized()
    var v: PackedVector3Array = s["verts"]
    v.append_array([a, c, b])
    var nn: PackedVector3Array = s["norms"]
    nn.append_array([n, n, n])
    var uvs: PackedVector2Array = s["uvs"]
    uvs.append_array([Vector2.ZERO, Vector2.ZERO, Vector2.ZERO])
    if collide:
        var f: PackedVector3Array = _faces.get(_cell_key(a), PackedVector3Array())
        f.append_array([a, b, c])
        _faces[_cell_key(a)] = f


## A box with any transform (scale not included in xf): batched, optional collider.
func box_xf(mat_key: String, xf: Transform3D, size: Vector3, vis := 300.0, collide := false) -> void:
    _batch(_box, mat_key, Transform3D(xf.basis * Basis.from_scale(size), xf.origin), vis)
    if collide:
        _collider(xf, size)


## Sweep a 2D profile along a path. path: Array of Vector3; profile: Array of
## Vector2 (x right of travel, y up from the path point), in order, so each
## pair of consecutive profile points makes one strip of quads facing left of
## the direction profile[i] -> profile[i+1] when looking along the path.
func sweep(mat_key: String, path: Array, profile: Array, collide := false, vis := 700.0, closed := false) -> void:
    if path.size() < 2:
        return
    var rights: Array = []
    for i in range(path.size()):
        var a: Vector3 = path[maxi(i - 1, 0)]
        var b: Vector3 = path[mini(i + 1, path.size() - 1)]
        var d := Vector3(b.x - a.x, 0.0, b.z - a.z)
        if d.length_squared() < 1e-8:
            d = Vector3(0, 0, 1)
        var r := d.normalized().cross(UP)
        # Mitre the joint so the strip keeps its width round curves.
        if i > 0 and i < path.size() - 1:
            var d1 := Vector3(path[i].x - path[i - 1].x, 0.0, path[i].z - path[i - 1].z).normalized()
            var r1 := d1.cross(UP)
            var cosh := r.dot(r1)
            if cosh > 0.3:
                r = r / cosh
        rights.append(r)
    var n := profile.size()
    var segs := n if closed else n - 1
    for i in range(path.size() - 1):
        var p0: Vector3 = path[i]
        var p1: Vector3 = path[i + 1]
        var r0: Vector3 = rights[i]
        var r1: Vector3 = rights[i + 1]
        for k in range(segs):
            var q0: Vector2 = profile[k]
            var q1: Vector2 = profile[(k + 1) % n]
            var a := p0 + r0 * q0.x + UP * q0.y
            var b := p0 + r0 * q1.x + UP * q1.y
            var c := p1 + r1 * q1.x + UP * q1.y
            var d := p1 + r1 * q0.x + UP * q0.y
            quad(mat_key, a, b, c, d, collide, vis)


func _batch(mesh: Mesh, mat_key: String, xf: Transform3D, vis := 300.0, shadow := true) -> void:
    var key := "%d|%s|%s|%s" % [mesh.get_instance_id(), mat_key, vis, shadow]
    if not _batches.has(key):
        _batches[key] = {"mesh": mesh, "mat": mats[mat_key], "vis": vis, "shadow": shadow, "xforms": []}
    _batches[key]["xforms"].append(xf)


## An oriented box between two points (along a->b), w wide, h tall, bottom at a.y.
func box_between(mat_key: String, a: Vector3, b: Vector3, w: float, h: float, vis := 300.0, collide := false) -> void:
    var d := b - a
    var L := Vector2(d.x, d.z).length()
    if L < 0.01:
        return
    var yaw := atan2(d.x, d.z)
    var pitch := -atan2(d.y, L)
    var basis := Basis(UP, yaw) * Basis(Vector3.RIGHT, pitch)
    var mid := (a + b) * 0.5 + UP * (h * 0.5)
    _batch(_box, mat_key, Transform3D(basis * Basis.from_scale(Vector3(w, h, Vector3(d.x, d.y, d.z).length())), mid), vis)
    if collide:
        _collider(Transform3D(basis, mid), Vector3(w, h, d.length()))


func box_at(mat_key: String, pos: Vector3, size: Vector3, yaw := 0.0, vis := 300.0, collide := false) -> void:
    _batch(_box, mat_key, Transform3D(Basis(UP, yaw) * Basis.from_scale(size), pos), vis)
    if collide:
        _collider(Transform3D(Basis(UP, yaw), pos), size)


func cyl_at(mat_key: String, pos: Vector3, radius: float, height: float, vis := 300.0) -> void:
    _batch(_cyl, mat_key, Transform3D(Basis.from_scale(Vector3(radius * 2.0, height, radius * 2.0)), pos), vis)


func _collider(xf: Transform3D, size: Vector3) -> void:
    var body := StaticBody3D.new()
    var cs := CollisionShape3D.new()
    var shape := BoxShape3D.new()
    shape.size = size
    cs.shape = shape
    body.add_child(cs)
    body.transform = xf
    root.add_child(body)


func flush() -> void:
    for key in _meshes:
        var s: Dictionary = _meshes[key]
        if (s["verts"] as PackedVector3Array).is_empty():
            continue
        var arrays := []
        arrays.resize(Mesh.ARRAY_MAX)
        arrays[Mesh.ARRAY_VERTEX] = s["verts"]
        arrays[Mesh.ARRAY_NORMAL] = s["norms"]
        arrays[Mesh.ARRAY_TEX_UV] = s["uvs"]
        var am := ArrayMesh.new()
        am.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
        var mi := MeshInstance3D.new()
        mi.mesh = am
        mi.material_override = s["mat"]
        mi.visibility_range_end = s["vis"]
        if not s["shadow"]:
            mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
        root.add_child(mi)
    _meshes.clear()
    for c in _faces:
        _trimesh_body(_faces[c], false)
    _faces.clear()
    for c in _fence_faces:
        _trimesh_body(_fence_faces[c], true)
    _fence_faces.clear()
    for key in _batches:
        var b: Dictionary = _batches[key]
        var cells := {}
        for xf in b["xforms"]:
            var c := _cell_key(xf.origin)
            if not cells.has(c):
                cells[c] = []
            cells[c].append(xf)
        for c in cells:
            var xforms: Array = cells[c]
            var mm := MultiMesh.new()
            mm.transform_format = MultiMesh.TRANSFORM_3D
            mm.mesh = b["mesh"]
            mm.instance_count = xforms.size()
            for i in range(xforms.size()):
                mm.set_instance_transform(i, xforms[i])
            var mmi := MultiMeshInstance3D.new()
            mmi.multimesh = mm
            mmi.material_override = b["mat"]
            mmi.visibility_range_end = b["vis"]
            if not b["shadow"]:
                mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
            root.add_child(mmi)
    _batches.clear()


func _trimesh_body(faces: PackedVector3Array, climbable: bool) -> void:
    if faces.is_empty():
        return
    var body := StaticBody3D.new()
    var cs := CollisionShape3D.new()
    var shape := ConcavePolygonShape3D.new()
    shape.backface_collision = true
    shape.set_faces(faces)
    cs.shape = shape
    body.add_child(cs)
    if climbable:
        body.set_meta("climbable", true)
        body.add_to_group("rail_fence")
    root.add_child(body)


# ================================================================ the track

func _track(t: Dictionary) -> void:
    var p: Array = t["p"]
    var f: Array = t["f"]
    var path: Array = []
    for i in range(0, p.size(), 3):
        path.append(Vector3(p[i], p[i + 1], p[i + 2]))
    var n := path.size()
    if n < 2:
        return
    var gy: float = wb._pave_h
    # Ballast shoulder down to the ground (or to the deck, up on the viaduct).
    var bed: Array = []
    for q in path:
        bed.append(q)
    sweep("ballast", bed, [Vector2(-1.85, -0.3), Vector2(-1.3, -0.04), Vector2(1.3, -0.04), Vector2(1.85, -0.3)], false, 900.0)
    # Rails: a web and head, and a bright running band on top.
    for side in [-1.0, 1.0]:
        var o: float = side * GAUGE_HALF
        sweep("rail", path, [Vector2(o - 0.07, -0.02), Vector2(o - 0.033, 0.16), Vector2(o + 0.033, 0.16), Vector2(o + 0.07, -0.02)], false, 350.0)
        sweep("rail_head", path, [Vector2(o - 0.03, 0.163), Vector2(o + 0.03, 0.163)], false, 350.0)
    # Sleepers every 0.65 m.
    var acc := 0.0
    var next := 0.3
    for i in range(n - 1):
        var a: Vector3 = path[i]
        var b: Vector3 = path[i + 1]
        var L := Vector2(b.x - a.x, b.z - a.z).length()
        var yaw := atan2(b.x - a.x, b.z - a.z)
        while next < acc + L:
            var q := a.lerp(b, (next - acc) / L)
            _batch(_box, "sleeper", Transform3D(Basis(UP, yaw) * Basis.from_scale(Vector3(2.5, 0.13, 0.27)), q + UP * -0.07), 170.0, false)
            next += 0.65
        acc += L
    # Conductor rail on running lines: on insulator pots, the side the data says.
    var run: Array = []
    var run_side := 0
    for i in range(n):
        var fl: int = int(f[i]) if i < f.size() else 0
        var sd := -1 if fl & 4 else (1 if fl & 8 else 0)
        if sd != run_side or i == n - 1:
            if i == n - 1 and sd == run_side and sd != 0:
                run.append(path[i])
            if run_side != 0 and run.size() > 1:
                _conductor_rail(run, run_side)
            run = []
            run_side = sd
        if sd != 0:
            run.append(path[i])
    # Up on the viaduct: the structure under it.
    var hi_from := -1
    for i in range(n):
        var up := float(path[i].y) > gy + 0.9
        if up and hi_from < 0:
            hi_from = maxi(i - 1, 0)
        if (not up or i == n - 1) and hi_from >= 0:
            _viaduct(path.slice(hi_from, i + 1), f.slice(hi_from, i + 1))
            hi_from = -1


func _conductor_rail(path: Array, side: int) -> void:
    var o := side * CONDUCTOR_OFF
    # Ramp ends (the shoe rides up onto it) and a gap at each end.
    var cut := path.duplicate()
    sweep("conductor", cut, [Vector2(o - 0.04, 0.14), Vector2(o - 0.04, 0.24), Vector2(o + 0.04, 0.24), Vector2(o + 0.04, 0.14)], false, 260.0)
    var acc := 0.0
    var next := 1.0
    for i in range(cut.size() - 1):
        var a: Vector3 = cut[i]
        var b: Vector3 = cut[i + 1]
        var d := Vector3(b.x - a.x, 0.0, b.z - a.z)
        var L := d.length()
        if L < 0.01:
            continue
        var r := d.normalized().cross(UP)
        while next < acc + L:
            var q := a.lerp(b, (next - acc) / L) + r * o
            cyl_at("pot", q + UP * 0.07, 0.05, 0.14, 120.0)
            next += 3.0
        acc += L
        var ca := a + r * o + UP * 0.24
        var cb := b + r * o + UP * 0.24
        var c := Vector2i(floori(ca.x / 20.0), floori(ca.z / 20.0))
        if not _conductor.has(c):
            _conductor[c] = []
        _conductor[c].append([ca, cb])
        var c2 := Vector2i(floori(cb.x / 20.0), floori(cb.z / 20.0))
        if c2 != c:
            if not _conductor.has(c2):
                _conductor[c2] = []
            _conductor[c2].append([ca, cb])


# ================================================================ the viaduct

## Brick viaduct under a run of track that's up in the air. Solid brick with
## blind arches and pilasters, plate-girder spans where a road goes under,
## parapets on whichever sides nothing runs alongside.
func _viaduct(path: Array, flags: Array) -> void:
    var gy: float = wb._pave_h - 0.02
    var hw := 2.35
    var n := path.size()
    var acc := 0.0
    var bay_next := 4.5
    for i in range(n - 1):
        var a: Vector3 = path[i]
        var b: Vector3 = path[i + 1]
        var fa: int = int(flags[i]) if i < flags.size() else 0
        var fb: int = int(flags[i + 1]) if i + 1 < flags.size() else 0
        var span := ((fa | fb) & 16) != 0
        var d := Vector3(b.x - a.x, 0.0, b.z - a.z)
        var L := d.length()
        if L < 0.01:
            continue
        var r := d.normalized().cross(UP)
        var ta := a.y - 0.3
        var tb := b.y - 0.3
        var lfree := (fa & 1) != 0 and (fb & 1) != 0
        var rfree := (fa & 2) != 0 and (fb & 2) != 0
        var bot_a := ta - 0.95 if span else gy
        var bot_b := tb - 0.95 if span else gy
        var mat := "girder" if span else "brick"
        for s: float in [-1.0, 1.0]:
            var pa := Vector3(a.x, 0, a.z) + r * (s * hw)
            var pb := Vector3(b.x, 0, b.z) + r * (s * hw)
            # Side wall (or the girder face over a span), facing out.
            var qa := Vector3(pa.x, bot_a, pa.z)
            var qb := Vector3(pb.x, bot_b, pb.z)
            var qc := Vector3(pb.x, tb, pb.z)
            var qd := Vector3(pa.x, ta, pa.z)
            if s > 0.0:
                quad(mat, qa, qb, qc, qd, true, 1500.0)
            else:
                quad(mat, qb, qa, qd, qc, true, 1500.0)
            var free := rfree if s > 0.0 else lfree
            if free:
                # Parapet with a coping, or the top flange of the girder.
                var ph := 1.15 if not span else 1.3
                var ia := pa - r * (s * 0.32)
                var ib := pb - r * (s * 0.32)
                if s > 0.0:
                    quad(mat, Vector3(pa.x, ta, pa.z), Vector3(pb.x, tb, pb.z), Vector3(pb.x, tb + ph, pb.z), Vector3(pa.x, ta + ph, pa.z), true, 1500.0)
                    quad(mat, Vector3(ib.x, tb, ib.z), Vector3(ia.x, ta, ia.z), Vector3(ia.x, ta + ph, ia.z), Vector3(ib.x, tb + ph, ib.z), true, 900.0)
                else:
                    quad(mat, Vector3(pb.x, tb, pb.z), Vector3(pa.x, ta, pa.z), Vector3(pa.x, ta + ph, pa.z), Vector3(pb.x, tb + ph, pb.z), true, 1500.0)
                    quad(mat, Vector3(ia.x, ta, ia.z), Vector3(ib.x, tb, ib.z), Vector3(ib.x, tb + ph, ib.z), Vector3(ia.x, ta + ph, ia.z), true, 900.0)
                var cm := "coping" if not span else "girder"
                var ca := (pa + ia) * 0.5
                var cb := (pb + ib) * 0.5
                box_between(cm, Vector3(ca.x, ta + ph, ca.z), Vector3(cb.x, tb + ph, cb.z), 0.48, 0.12, 900.0)
                if span:
                    # Stiffeners down the girder face.
                    var k := 0.0
                    while k < L:
                        var q := Vector3(a.x, 0, a.z).lerp(Vector3(b.x, 0, b.z), k / L) + r * (s * (hw + 0.04))
                        box_at("girder", Vector3(q.x, lerpf(ta, tb, k / L) - 0.95 + (2.25 * 0.5), q.z), Vector3(0.08, 2.25, 0.12), atan2(d.x, d.z), 400.0)
                        k += 1.6
        # Deck top (under the ballast) and the span's underside.
        var la := Vector3(a.x, ta, a.z) - r * hw
        var lb := Vector3(b.x, tb, b.z) - r * hw
        var ra := Vector3(a.x, ta, a.z) + r * hw
        var rb := Vector3(b.x, tb, b.z) + r * hw
        quad("coping" if not span else "girder", la, ra, rb, lb, true, 900.0)
        if span:
            quad("girder", Vector3(la.x, ta - 0.95, la.z), Vector3(lb.x, tb - 0.95, lb.z), Vector3(rb.x, tb - 0.95, rb.z), Vector3(ra.x, ta - 0.95, ra.z), false, 900.0)
        # Abutment faces where a span starts or ends.
        var prev_span := i > 0 and ((int(flags[i - 1]) | fa) & 16) != 0
        if span != prev_span and i > 0:
            var e := Vector3(a.x, 0, a.z)
            var el := e - r * hw
            var er := e + r * hw
            if span:
                quad("brick", Vector3(er.x, gy, er.z), Vector3(el.x, gy, el.z), Vector3(el.x, ta - 0.95, el.z), Vector3(er.x, ta - 0.95, er.z), true, 1500.0)
                box_between("coping", el - d.normalized() * 0.6 + UP * (ta - 1.1), er - d.normalized() * 0.6 + UP * (ta - 1.1), 1.0, 0.15, 600.0)
            else:
                quad("brick", Vector3(el.x, gy, el.z), Vector3(er.x, gy, er.z), Vector3(er.x, ta - 0.95, er.z), Vector3(el.x, ta - 0.95, el.z), true, 1500.0)
        # Pilasters and blind arches on the outside faces of the solid parts.
        if not span and ta - gy > 3.5:
            while bay_next < acc + L:
                var u := (bay_next - acc) / L
                var c := Vector3(a.x, 0, a.z).lerp(Vector3(b.x, 0, b.z), u)
                var top := lerpf(ta, tb, u)
                var yaw := atan2(d.x, d.z)
                for s: float in [-1.0, 1.0]:
                    if (s > 0.0 and not rfree) or (s < 0.0 and not lfree):
                        continue
                    var face := c + r * (s * (hw + 0.14))
                    box_at("brick", Vector3(face.x, (gy + top) * 0.5, face.z), Vector3(0.28, top - gy, 0.9), yaw, 900.0)
                    # The arch between this pilaster and the next.
                    var mid := c + d.normalized() * 4.5 + r * (s * (hw + 0.02))
                    var rad := 3.4
                    var spring := top - 1.3 - rad
                    if spring > gy + 0.8:
                        _batch(_cyl, "brick_dark", Transform3D(Basis(UP, yaw) * Basis(Vector3.FORWARD, PI * 0.5) * Basis.from_scale(Vector3(rad * 2.0, 0.08, rad * 2.0)), Vector3(mid.x, spring, mid.z)), 900.0)
                        box_at("brick_dark", Vector3(mid.x, (gy + spring) * 0.5, mid.z), Vector3(0.08, spring - gy, rad * 2.0), yaw, 900.0)
                    box_at("coping", Vector3(face.x, top - 0.9, face.z) - r * (s * 0.08), Vector3(0.45, 0.25, 1.0), yaw, 600.0)
                bay_next += 9.0
        acc += L


# ================================================================ road bridges

## A road lifted over the line: ramps either side, a deck over the track,
## brick parapets. Data from build_rail.py: path [x, y, z, ...] (y = road surface),
## width (road plus pavements), span [s0, s1] along the path (the bit over the line).
func _road_bridge(b: Dictionary) -> void:
    var p: Array = b["p"]
    var w: float = b["width"]
    var hw := w * 0.5
    var s0: float = b["span"][0]
    var s1: float = b["span"][1]
    var path: Array = []
    for i in range(0, p.size(), 3):
        path.append(Vector3(p[i], maxf(float(p[i + 1]), 0.0), p[i + 2]))
    var acc := [0.0]
    for i in range(1, path.size()):
        acc.append(acc[i - 1] + Vector2(path[i].x - path[i - 1].x, path[i].z - path[i - 1].z).length())
    var gy := 0.0
    var road_hw := hw - 2.0
    for i in range(path.size() - 1):
        var a: Vector3 = path[i]
        var c: Vector3 = path[i + 1]
        if a.y < 0.02 and c.y < 0.02:
            continue
        var d := Vector3(c.x - a.x, 0.0, c.z - a.z)
        if d.length() < 0.01:
            continue
        var r := d.normalized().cross(UP)
        var ya := a.y + 0.03
        var yc := c.y + 0.03
        var over := float(acc[i]) >= s0 - 0.5 and float(acc[i + 1]) <= s1 + 0.5
        # Road and pavements on top.
        var A := Vector3(a.x, ya, a.z)
        var C := Vector3(c.x, yc, c.z)
        quad("road", A - r * road_hw, A + r * road_hw, C + r * road_hw, C - r * road_hw, true, 800.0)
        for s: float in [-1.0, 1.0]:
            var i0 := A + r * (s * road_hw)
            var i1 := C + r * (s * road_hw)
            var o0 := A + r * (s * (hw - 0.3))
            var o1 := C + r * (s * (hw - 0.3))
            var k := UP * 0.12
            if s > 0.0:
                quad("pave", i0 + k, o0 + k, o1 + k, i1 + k, true, 800.0)
                quad("coping", i1, i0, i0 + k, i1 + k, true, 400.0)
            else:
                quad("pave", o0 + k, i0 + k, i1 + k, o1 + k, true, 800.0)
                quad("coping", i0, i1, i1 + k, i0 + k, true, 400.0)
            # Side wall down to the ground (or the deck edge over the line), and a parapet.
            var e0 := Vector3(a.x, 0, a.z) + r * (s * hw)
            var e1 := Vector3(c.x, 0, c.z) + r * (s * hw)
            var low0 := ya - 1.0 if over else gy
            var low1 := yc - 1.0 if over else gy
            var top0 := ya + 1.25
            var top1 := yc + 1.25
            var m := "brick"
            if s > 0.0:
                quad(m, Vector3(e0.x, low0, e0.z), Vector3(e1.x, low1, e1.z), Vector3(e1.x, top1, e1.z), Vector3(e0.x, top0, e0.z), true, 1200.0)
            else:
                quad(m, Vector3(e1.x, low1, e1.z), Vector3(e0.x, low0, e0.z), Vector3(e0.x, top0, e0.z), Vector3(e1.x, top1, e1.z), true, 1200.0)
            var n0 := e0 - r * (s * 0.3)
            var n1 := e1 - r * (s * 0.3)
            if s > 0.0:
                quad(m, Vector3(n1.x, yc + 0.12, n1.z), Vector3(n0.x, ya + 0.12, n0.z), Vector3(n0.x, top0, n0.z), Vector3(n1.x, top1, n1.z), true, 700.0)
            else:
                quad(m, Vector3(n0.x, ya + 0.12, n0.z), Vector3(n1.x, yc + 0.12, n1.z), Vector3(n1.x, top1, n1.z), Vector3(n0.x, top0, n0.z), true, 700.0)
            var cc0 := (e0 + n0) * 0.5
            var cc1 := (e1 + n1) * 0.5
            box_between("coping", Vector3(cc0.x, top0, cc0.z), Vector3(cc1.x, top1, cc1.z), 0.42, 0.1, 600.0)
        if over:
            var L0 := Vector3(a.x, ya - 1.0, a.z)
            var L1 := Vector3(c.x, yc - 1.0, c.z)
            quad("concrete", L0 - r * hw, L1 - r * hw, L1 + r * hw, L0 + r * hw, false, 800.0)
            # The cess under the bridge (hides the old road surface crossing the line).
            quad("cess", Vector3(a.x, 0.085, a.z) - r * hw, Vector3(a.x, 0.085, a.z) + r * hw, Vector3(c.x, 0.085, c.z) + r * hw, Vector3(c.x, 0.085, c.z) - r * hw, false, 500.0)
        # Abutments at either end of the span.
        var was_over := i > 0 and float(acc[i - 1]) >= s0 - 0.5 and float(acc[i]) <= s1 + 0.5
        if over != was_over and i > 0:
            var e := Vector3(a.x, 0, a.z)
            if over:
                quad("brick", e + r * hw, e - r * hw, e - r * hw + UP * (ya - 1.0), e + r * hw + UP * (ya - 1.0), true, 1200.0)
            else:
                quad("brick", e - r * hw, e + r * hw, e + r * hw + UP * (ya - 1.0), e - r * hw + UP * (ya - 1.0), true, 1200.0)
    # A couple of lamp posts on the deck.
    var mid := (s0 + s1) * 0.5
    for i in range(path.size() - 1):
        if float(acc[i]) <= mid and float(acc[i + 1]) > mid:
            var a: Vector3 = path[i]
            var c: Vector3 = path[i + 1]
            var r := Vector3(c.x - a.x, 0, c.z - a.z).normalized().cross(UP)
            for s: float in [-1.0, 1.0]:
                var q := a + r * (s * (hw - 0.6)) + UP * 0.15
                cyl_at("steel", q + UP * 3.5, 0.08, 7.0, 500.0)
                box_at("white", q + UP * 7.0 - r * (s * 0.5), Vector3(0.25, 0.12, 0.6), atan2(r.x, r.z), 500.0)
            break


# ================================================================ footbridges

## A footbridge over the line: a deck at `top` along pts (2D), stairs down off
## both ends, steel sides (enclosed with a roof if asked: station footbridges).
func footbridge(pts: PackedVector2Array, top: float, width: float, enclosed: bool) -> void:
    if pts.size() < 2:
        return
    var hw := width * 0.5
    var yaw0 := 0.0
    for i in range(pts.size() - 1):
        var a := Vector3(pts[i].x, top, pts[i].y)
        var b := Vector3(pts[i + 1].x, top, pts[i + 1].y)
        var d := b - a
        if d.length() < 0.05:
            continue
        var r := d.normalized().cross(UP)
        quad("concrete", a - r * hw, a + r * hw, b + r * hw, b - r * hw, true, 600.0)
        quad("steel", a - r * hw + UP * -0.6, b - r * hw + UP * -0.6, b + r * hw + UP * -0.6, a + r * hw + UP * -0.6, false, 600.0)
        for s: float in [-1.0, 1.0]:
            var e0 := a + r * (s * hw)
            var e1 := b + r * (s * hw)
            var h := 2.3 if enclosed else 1.35
            if s > 0.0:
                quad("steel", e0 + UP * -0.6, e1 + UP * -0.6, e1 + UP * h, e0 + UP * h, true, 600.0)
                quad("steel", e1, e0, e0 + UP * h, e1 + UP * h, true, 400.0)
            else:
                quad("steel", e1 + UP * -0.6, e0 + UP * -0.6, e0 + UP * h, e1 + UP * h, true, 600.0)
                quad("steel", e0, e1, e1 + UP * h, e0 + UP * h, true, 400.0)
        if enclosed:
            quad("steel", a + r * hw + UP * 2.3, b + r * hw + UP * 2.3, b - r * hw + UP * 2.3, a - r * hw + UP * 2.3, false, 600.0)
        # Lattice uprights.
        var L := d.length()
        var k := 0.0
        while k <= L:
            for s: float in [-1.0, 1.0]:
                var q := a + d * (k / L) + r * (s * (hw + 0.05))
                box_at("steel", q + UP * -0.3 + UP * 1.2, Vector3(0.1, 2.4 if enclosed else 1.9, 0.1), atan2(d.x, d.z), 300.0)
            k += 2.0
        yaw0 = atan2(d.x, d.z)
    # Stairs off each end, carrying straight on.
    for e: int in [0, 1]:
        var end := pts[0] if e == 0 else pts[pts.size() - 1]
        var nxt := pts[1] if e == 0 else pts[pts.size() - 2]
        var out := Vector3(end.x - nxt.x, 0.0, end.y - nxt.y).normalized()
        stairs(Vector3(end.x, top, end.y), out, wb._pave_h, width)


## A flight of stairs from `top_at` going down along `dir` to floor height `bottom`.
## Visual steps plus a smooth collision slope you can walk up.
func stairs(top_at: Vector3, dir: Vector3, bottom: float, width: float, mat := "concrete") -> Vector3:
    var rise := top_at.y - bottom
    var n := maxi(1, int(ceil(rise / 0.17)))
    var tread := 0.29
    var r := dir.cross(UP)
    var hw := width * 0.5
    var yaw := atan2(dir.x, dir.z)
    for k in range(n):
        var y := top_at.y - (k + 1) * rise / n
        var c := top_at + dir * (tread * (k + 0.5)) + UP * (y - top_at.y)
        box_at(mat, Vector3(c.x, (y + bottom) * 0.5 + rise / n * 0.5, c.z), Vector3(width, y - bottom + rise / n, tread), yaw, 400.0)
    var foot := top_at + dir * (tread * n)
    foot.y = bottom
    # Walkable slope over the nosings.
    var a := top_at
    var b := foot
    var f: PackedVector3Array = _faces.get(_cell_key(a), PackedVector3Array())
    f.append_array([a - r * hw, b - r * hw, b + r * hw, a - r * hw, b + r * hw, a + r * hw])
    _faces[_cell_key(a)] = f
    # Handrails / sides.
    for s: float in [-1.0, 1.0]:
        var e0 := a + r * (s * (hw + 0.04))
        var e1 := b + r * (s * (hw + 0.04))
        box_between("steel", e0 + UP * 0.9, e1 + UP * 0.9, 0.06, 0.06, 300.0)
        box_between("steel", Vector3(e0.x, bottom, e0.z), Vector3(e1.x, bottom, e1.z), 0.08, 0.06, 300.0)
        var ff: PackedVector3Array = _faces.get(_cell_key(a), PackedVector3Array())
        ff.append_array([e0, e1, e1 + UP * 1.0, e0, e1 + UP * 1.0, e0 + UP * 1.0])
        _faces[_cell_key(a)] = ff
        for k in range(0, n, 4):
            var q := e0.lerp(e1, float(k) / n)
            box_at("steel", Vector3(q.x, (q.y + q.y + 0.95) * 0.5, q.z), Vector3(0.05, 0.95, 0.05), yaw, 200.0)
    return foot


# ================================================================ fences

## Steel palisade along the line, 2.4 m, with I-section posts. Kane can get over
## it (character.gd); Neil can't.
func _fence(pts: PackedVector2Array) -> void:
    if pts.size() < 2:
        return
    var gy := 0.0
    var hgt := 2.4
    var u := 0.0
    var since_post := 0.0
    for i in range(pts.size() - 1):
        var a := Vector3(pts[i].x, gy, pts[i].y)
        var b := Vector3(pts[i + 1].x, gy, pts[i + 1].y)
        var L := a.distance_to(b)
        if L < 0.05:
            continue
        var uvs := PackedVector2Array([Vector2(u, 1.0), Vector2(u + L, 1.0), Vector2(u + L, 0.0), Vector2(u, 0.0)])
        quad("fence", a, b, b + UP * hgt, a + UP * hgt, false, 320.0, uvs, true)
        var ff: PackedVector3Array = _fence_faces.get(_cell_key(a), PackedVector3Array())
        ff.append_array([a, b, b + UP * hgt, a, b + UP * hgt, a + UP * hgt])
        _fence_faces[_cell_key(a)] = ff
        u += L
        var d := (b - a) / L
        var k := 2.75 - since_post
        while k <= L:
            var q := a + d * k
            box_at("fence_post", q + UP * (hgt * 0.5 + 0.05), Vector3(0.1, hgt + 0.1, 0.08), atan2(d.x, d.z), 260.0)
            k += 2.75
        since_post = L - (k - 2.75)


## Is this collider the railway fence?
static func is_fence(collider) -> bool:
    return collider is Node and (collider as Node).has_meta("climbable")


# ================================================================ level crossing

## Cosham's level crossing: lifting barriers each side, wig-wag lights, the
## yellow box. Booms are up; trains lower them (barriers).
func _level_crossing(c: Vector2) -> void:
    # Track direction here.
    var best := INF
    var tdir := Vector2(1, 0)
    var ty := 0.3
    for t in data["tracks"]:
        var p: Array = t["p"]
        for i in range(0, p.size() - 3, 3):
            var a := Vector2(p[i], p[i + 2])
            var b := Vector2(p[i + 3], p[i + 5])
            var q := Geometry2D.get_closest_point_to_segment(c, a, b)
            var dd := q.distance_to(c)
            if dd < best:
                best = dd
                tdir = (b - a).normalized()
                ty = p[i + 1]
    var along := Vector3(tdir.x, 0, tdir.y)
    var across := along.cross(UP)
    var centre := Vector3(c.x, 0.0, c.y)
    # Road surface over the track: rubber crossing panels.
    quad("concrete", centre - along * 7.0 - across * 4.2 + UP * (ty + 0.17), centre - along * 7.0 + across * 4.2 + UP * (ty + 0.17),
            centre + along * 7.0 + across * 4.2 + UP * (ty + 0.17), centre + along * 7.0 - across * 4.2 + UP * (ty + 0.17), true, 400.0)
    for s: float in [-1.0, 1.0]:
        var post := centre + across * (s * 5.5) + along * (s * 4.0)
        box_at("white", post + UP * 0.6, Vector3(0.35, 1.2, 0.35), 0.0, 400.0)
        box_at("lamp_red", post + UP * 2.6 + across * (s * 0.2), Vector3(0.25, 0.25, 0.1), atan2(across.x, across.z), 400.0)
        cyl_at("white", post + UP * 1.6, 0.06, 2.4, 400.0)
        var pivot := Node3D.new()
        pivot.position = post + UP * 1.1
        pivot.rotation.y = atan2(-along.x * s, -along.z * s)
        root.add_child(pivot)
        var boom := MeshInstance3D.new()
        var bm := BoxMesh.new()
        bm.size = Vector3(0.12, 7.0, 0.12)
        boom.mesh = bm
        boom.material_override = mats["red"]
        boom.position = Vector3(0, 3.5, 0)
        pivot.add_child(boom)
        barriers.append(pivot)
