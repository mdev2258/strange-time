extends RefCounted
## Portsmouth's landmarks, built where tools/pompey/build_map.py left their
## outlines (data/pompey.json: "special", "extras", "gunwharf", "groynes",
## "piles", "pier_rails", "prom", "seafront"). Like the rest of the map, footprints are
## squashed to 60% and heights are real.
##
## Everything is boxes, cylinders and prisms batched through world_builder.gd,
## so it costs a handful of draw calls. Reference: Wikipedia and Historic
## England descriptions of each building (see CREDITS.md).

const PompeyMap := preload("res://scripts/pompey_map.gd")
const UP := Vector3.UP
const SEA_LEVEL := -2.0     # mid tide, 2 m below the prom (build_map.py SEA_LEVEL)
const SEA_FLOOR := -4.5

var wb          # world_builder.gd
var root: Node3D
var pave := 0.12
var data: Dictionary
var rng := RandomNumberGenerator.new()

var _mats := {}
var _meshes := {}

var brick: Material
var stone: Material
var white_render: Material
var slate: Material
var iron: Material
var steel: Material
var glass: Material
var glass_lit: Material
var white: Material
var lead: Material
var timber: Material


func _init(builder) -> void:
    wb = builder
    root = builder.root
    pave = builder._pave_h
    data = PompeyMap.data
    rng.seed = 1866
    brick = wb._tex_mat("red_brick_03", Color(0.95, 0.82, 0.76))
    stone = wb._tex_mat("plastered_wall_02", Color(0.86, 0.83, 0.74))
    white_render = wb._tex_mat("plastered_wall_02", Color(1.0, 1.0, 0.98))
    slate = wb._tex_mat("roof_slates_03", Color(0.62, 0.64, 0.7), 0.8)
    iron = _m(Color(0.07, 0.08, 0.09), 0.5, 0.5)
    steel = _m(Color(0.62, 0.64, 0.66), 0.35, 0.7)
    glass = _m(Color(0.05, 0.07, 0.09), 0.05, 0.7)
    glass_lit = _m(Color(1.0, 0.8, 0.52), 0.2, 0.0, 1.6)
    white = _m(Color(0.9, 0.9, 0.88), 0.5)
    lead = _m(Color(0.42, 0.47, 0.47), 0.6, 0.2)
    timber = _m(Color(0.24, 0.18, 0.13), 0.95)


func build() -> void:
    var sp: Dictionary = data.get("special", {})
    var ex: Dictionary = data.get("extras", {})
    if sp.has("pns_station"):
        _pns_station(sp["pns_station"])
    if sp.has("harbour_station"):
        _harbour_station(sp["harbour_station"])
    if sp.has("fratton_station"):
        _fratton_station(sp["fratton_station"])
    if ex.has("warrior"):
        _warrior(ex["warrior"])
    if sp.has("clarence_pier"):
        _clarence_pier(sp["clarence_pier"], ex.get("clarence", []))
    if sp.has("hoverport"):
        _hoverport(sp["hoverport"])
    if ex.has("memorial"):
        _naval_memorial(ex["memorial"])
    if sp.has("castle"):
        _castle(sp["castle"][0])
    if sp.has("south_parade_pier"):
        _south_parade_pier(sp["south_parade_pier"][0])
    if sp.has("pyramids"):
        _pyramids(sp["pyramids"][0])
    if sp.has("lct"):
        _lct(sp["lct"][0])
    _gunwharf(data.get("gunwharf", {}), ex)
    _piles(data.get("piles", []))
    for line in data.get("pier_rails", []):
        _railing(line, 2.5, 1.05, white, white, null, true)
    for line in data.get("prom", []):
        _railing(line, 2.2, 1.0, _m(Color(0.16, 0.36, 0.34), 0.5, 0.3), _m(Color(0.16, 0.36, 0.34), 0.5, 0.3))
    for g in data.get("groynes", []):
        _groyne(g)
    _seafront(data.get("seafront", {}))


# ================================================================ helpers

func _m(c: Color, rough := 0.8, metal := 0.0, emit := 0.0, alpha := 1.0) -> StandardMaterial3D:
    var key := "%s|%s|%s|%s|%s" % [c.to_html(), rough, metal, emit, alpha]
    if _mats.has(key):
        return _mats[key]
    var m := StandardMaterial3D.new()
    m.albedo_color = Color(c.r, c.g, c.b, alpha)
    m.roughness = rough
    m.metallic = metal
    if emit > 0.0:
        m.emission_enabled = true
        m.emission = c
        m.emission_energy_multiplier = emit
    if alpha < 1.0:
        m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
        m.cull_mode = BaseMaterial3D.CULL_DISABLED
    _mats[key] = m
    return m


## A cylinder or cone of unit height. sides == 4 gives a unit square (after
## the 45 degree turn _inst4 adds), so boxes can taper into pyramids and mansards.
func _cyl(top_ratio := 1.0, sides := 16) -> Mesh:
    var key := "%s|%s" % [top_ratio, sides]
    if _meshes.has(key):
        return _meshes[key]
    var c := CylinderMesh.new()
    var r := 0.5 / cos(PI / sides) if sides == 4 else 0.5
    c.bottom_radius = r
    c.top_radius = r * top_ratio
    c.height = 1.0
    c.radial_segments = sides
    c.rings = 0
    _meshes[key] = c
    return c


func _frame(r: Array, y := -1000.0) -> Transform3D:
    return Transform3D(Basis(UP, float(r[4])), Vector3(float(r[0]), pave if y < -999.0 else y, float(r[1])))


## Like _frame, but turned so local +x faces the nearest road (the front door).
func _front_frame(r: Array) -> Transform3D:
    var f := _frame(r)
    var near := PompeyMap.nearest_road_point(Vector2(float(r[0]), float(r[1])))
    var d := f.basis.inverse() * Vector3(near.x - float(r[0]), 0.0, near.y - float(r[1]))
    if d.x < 0.0:
        f.basis = Basis(UP, float(r[4]) + PI)
    return f


func _rot_of(f: Transform3D, local_dir := Vector3(0, 0, 1)) -> float:
    var d := f.basis * local_dir
    return atan2(d.x, d.z)


## A box in frame f: batched for drawing, with a real collider if asked.
func _bx(f: Transform3D, pos: Vector3, size: Vector3, mat: Material, collide := false, rot := 0.0, shadows := true) -> void:
    var w := f * Transform3D(Basis(UP, rot), pos)
    wb._batch(wb._unit_box, mat, Transform3D(w.basis * Basis.from_scale(size), w.origin), shadows)
    if collide:
        _collider(w, size)


func _inst(f: Transform3D, mesh: Mesh, local: Basis, pos: Vector3, mat: Material, shadows := true) -> void:
    wb._batch(mesh, mat, f * Transform3D(local, pos), shadows)


## A 4-sided taper (pyramid, mansard, hipped roof) of the given footprint.
func _taper(f: Transform3D, pos: Vector3, size: Vector3, ratio: float, mat: Material, rot := 0.0) -> void:
    _inst(f, _cyl(ratio, 4), Basis(UP, rot) * Basis.from_scale(size) * Basis(UP, PI / 4.0), pos, mat)


func _cyl_at(f: Transform3D, pos: Vector3, radius: float, height: float, mat: Material, sides := 16, ratio := 1.0, collide := false) -> void:
    _inst(f, _cyl(ratio, sides), Basis.from_scale(Vector3(radius * 2.0, height, radius * 2.0)), pos, mat, height > 2.0)
    if collide:
        var body := StaticBody3D.new()
        var cs := CollisionShape3D.new()
        var shape := CylinderShape3D.new()
        shape.radius = radius
        shape.height = height
        cs.shape = shape
        body.add_child(cs)
        body.transform = f * Transform3D(Basis(), pos)
        root.add_child(body)


func _sphere(f: Transform3D, pos: Vector3, size: Vector3, mat: Material) -> void:
    _inst(f, wb._unit_sphere, Basis.from_scale(size), pos, mat)


func _collider(w: Transform3D, size: Vector3) -> void:
    var body := StaticBody3D.new()
    var cs := CollisionShape3D.new()
    var shape := BoxShape3D.new()
    shape.size = size
    cs.shape = shape
    body.add_child(cs)
    body.transform = Transform3D(w.basis.orthonormalized(), w.origin)
    root.add_child(body)


## A line of text on a wall in frame f, facing local direction `facing`.
func _label(f: Transform3D, pos: Vector3, text: String, facing: Vector3, color := Color.WHITE, size := 96) -> Label3D:
    var l: Label3D = wb._sign(text, f * pos, _rot_of(f, facing), color, size)
    return l


## n windows across a face of a box. The face is at local x = depth in frame f,
## running from z0 to z1 at centre height y.
func _windows(f: Transform3D, depth: float, z0: float, z1: float, y: float, n: int, w: float, h: float, surround: Material, lit_odds := 0.3) -> void:
    if n <= 0:
        return
    for i in range(n):
        var z := lerpf(z0, z1, (i + 0.5) / n)
        _bx(f, Vector3(depth + 0.03, y, z), Vector3(0.08, h + 0.36, w + 0.36), surround, false, 0.0, false)
        _bx(f, Vector3(depth + 0.08, y, z), Vector3(0.06, h, w), glass_lit if rng.randf() < lit_odds else glass, false, 0.0, false)
        _bx(f, Vector3(depth + 0.12, y - h * 0.5 - 0.12, z), Vector3(0.2, 0.12, w + 0.4), surround, false, 0.0, false)


## Frames for the four faces of a box frame f: +x of each faces outwards.
## Returns [frame, half depth, half width] for each side.
func _faces(f: Transform3D, length: float, width: float) -> Array:
    return [
        [f, width * 0.5, length * 0.5],
        [f * Transform3D(Basis(UP, PI)), width * 0.5, length * 0.5],
        [f * Transform3D(Basis(UP, PI * 0.5)), length * 0.5, width * 0.5],
        [f * Transform3D(Basis(UP, -PI * 0.5)), length * 0.5, width * 0.5],
    ]


func _biggest(pieces: Array) -> Dictionary:
    var best: Dictionary = pieces[0]
    for b in pieces:
        if float(b["r"][2]) * float(b["r"][3]) > float(best["r"][2]) * float(best["r"][3]):
            best = b
    return best


func _v2(flat: Array) -> PackedVector2Array:
    var out := PackedVector2Array()
    for i in range(0, flat.size() - 1, 2):
        out.append(Vector2(float(flat[i]), float(flat[i + 1])))
    return out


## A railing along a polyline: posts, a top rail and a mid rail (or glass panels).
func _railing(flat: Array, step: float, height: float, post_mat: Material, rail_mat: Material, panel: Material = null, lamps := false) -> void:
    var pts := _v2(flat)
    var since_lamp := 10.0
    for i in range(pts.size() - 1):
        var a := pts[i]
        var b := pts[i + 1]
        var d := b - a
        var L := d.length()
        if L < 0.2:
            continue
        var rot := atan2(d.x, d.y)
        var mid := (a + b) * 0.5
        var f := Transform3D(Basis(UP, rot), Vector3(mid.x, pave, mid.y))
        _bx(f, Vector3(0, height, 0), Vector3(0.07, 0.07, L + 0.07), rail_mat, false, 0.0, false)
        if panel != null:
            _bx(f, Vector3(0, height * 0.5, 0), Vector3(0.03, height * 0.85, L - 0.1), panel, false, 0.0, false)
        else:
            _bx(f, Vector3(0, height * 0.5, 0), Vector3(0.05, 0.05, L), rail_mat, false, 0.0, false)
        var n := maxi(1, int(L / step))
        for k in range(n):
            var p := a + d * (float(k) / n)
            wb._batch(_cyl(), post_mat, Transform3D(Basis.from_scale(Vector3(0.08, height, 0.08)), Vector3(p.x, pave + height * 0.5, p.y)))
            since_lamp += L / n
            if lamps and since_lamp > 18.0:
                since_lamp = 0.0
                var lf := Transform3D(Basis(), Vector3(p.x, pave, p.y))
                _cyl_at(lf, Vector3(0, 2.2, 0), 0.07, 4.4, post_mat, 8)
                _sphere(lf, Vector3(0, 4.55, 0), Vector3(0.45, 0.45, 0.45), _m(Color(1.0, 0.92, 0.75), 0.3, 0.0, 2.5))


# ================================================================ stations

## Portsmouth & Southsea, 1866: red brick "French chateau", end towers with
## mansard roofs and iron cresting, stone balconies, a raised centre with a
## rounded top and a clock, and a glass canopy over the pavement.
func _pns_station(pieces: Array) -> void:
    var main := _biggest(pieces)
    for b in pieces:
        if b != main:
            _plain_block(b["r"], brick, 7.5)
    var r: Array = main["r"]
    var f := _front_frame(r)
    var L := float(r[2])
    var W := float(r[3])
    var hw := W * 0.5
    _bx(f, Vector3(0, 5.5, 0), Vector3(W, 11.0, L), brick, true)
    _taper(f, Vector3(0, 12.0, 0), Vector3(W, 2.0, L), 0.55, slate)
    for band in [[0.6, 1.2], [4.6, 0.35], [10.75, 0.5]]:
        _bx(f, Vector3(hw + 0.06, band[0], 0), Vector3(0.14, band[1], L), stone, false, 0.0, false)
        _bx(f, Vector3(-hw - 0.06, band[0], 0), Vector3(0.14, band[1], L), stone, false, 0.0, false)
    var bays := int((L - 11.0) / 2.6)
    _windows(f, hw, -L * 0.5 + 5.4, L * 0.5 - 5.4, 2.5, bays, 1.3, 2.7, stone, 0.5)
    _windows(f, hw, -L * 0.5 + 5.4, L * 0.5 - 5.4, 7.6, bays, 1.1, 2.2, stone, 0.25)
    var back := f * Transform3D(Basis(UP, PI))
    _windows(back, hw, -L * 0.5 + 5.4, L * 0.5 - 5.4, 2.5, bays, 1.3, 2.7, stone, 0.3)
    _windows(back, hw, -L * 0.5 + 5.4, L * 0.5 - 5.4, 7.6, bays, 1.1, 2.2, stone, 0.2)
    for s in [-1.0, 1.0]:
        var tz: float = s * (L * 0.5 - 2.6)
        _bx(f, Vector3(0.0, 6.75, tz), Vector3(W + 1.2, 13.5, 5.2), brick, true)
        for q in [-1.0, 1.0]:
            _bx(f, Vector3(hw + 0.62, 6.75, tz + q * 2.45), Vector3(0.1, 13.5, 0.5), stone, false, 0.0, false)
        _taper(f, Vector3(0.0, 15.75, tz), Vector3(W + 1.2, 4.5, 5.2), 0.45, slate)
        _bx(f, Vector3(0.0, 18.1, tz), Vector3((W + 1.2) * 0.45, 0.25, 5.2 * 0.45), iron)
        for c in [Vector2(-1, -1), Vector2(-1, 1), Vector2(1, -1), Vector2(1, 1)]:
            _cyl_at(f, Vector3(c.x * (W + 1.2) * 0.22, 18.6, tz + c.y * 5.2 * 0.22), 0.05, 1.0, iron, 6)
        # Dormer in the mansard, first-floor window over a stone balcony, door below.
        _bx(f, Vector3(hw + 0.2, 15.2, tz), Vector3(1.2, 1.8, 1.4), stone)
        _bx(f, Vector3(hw + 0.82, 15.2, tz), Vector3(0.06, 1.3, 0.9), glass)
        _windows(f, hw + 0.6, tz - 1.0, tz + 1.0, 8.6, 1, 1.4, 3.0, stone, 0.4)
        _bx(f, Vector3(hw + 1.1, 6.15, tz), Vector3(1.0, 0.3, 3.8), stone)
        _bx(f, Vector3(hw + 1.57, 6.8, tz), Vector3(0.06, 1.0, 3.8), iron, false, 0.0, false)
        for e in [-1.0, 1.0]:
            _bx(f, Vector3(hw + 1.1, 6.8, tz + e * 1.87), Vector3(1.0, 1.0, 0.06), iron, false, 0.0, false)
        _windows(f, hw + 0.6, tz - 1.0, tz + 1.0, 2.4, 1, 1.8, 3.6, stone, 0.6)
    # The raised centre with its rounded top and clock.
    var cx := hw + 0.2 - W * 0.4
    _bx(f, Vector3(cx, 13.0, 0), Vector3(W * 0.8, 4.0, 8.0), brick, true)
    _inst(f, _cyl(), Basis(Vector3.BACK, PI * 0.5) * Basis.from_scale(Vector3(3.0, W * 0.8, 8.0)), Vector3(cx, 15.0, 0), slate)
    _bx(f, Vector3(hw + 0.26, 11.2, 0), Vector3(0.14, 0.4, 8.2), stone)
    _inst(f, _cyl(1.0, 24), Basis(Vector3.BACK, PI * 0.5) * Basis.from_scale(Vector3(2.8, 0.12, 2.8)), Vector3(hw + 0.26, 13.4, 0), stone)
    _inst(f, _cyl(1.0, 24), Basis(Vector3.BACK, PI * 0.5) * Basis.from_scale(Vector3(2.2, 0.12, 2.2)), Vector3(hw + 0.33, 13.4, 0), _m(Color(0.95, 0.93, 0.85), 0.4, 0.0, 0.25))
    _bx(f, Vector3(hw + 0.42, 13.65, 0), Vector3(0.05, 0.55, 0.08), iron, false, 0.0, false)
    _bx(f, Vector3(hw + 0.42, 13.4, 0.28), Vector3(0.05, 0.07, 0.58), iron, false, 0.0, false)
    # Canopy over the pavement.
    var cl := L - 11.0
    _bx(f, Vector3(hw + 1.9, 4.1, 0), Vector3(3.6, 0.12, cl), _m(Color(0.55, 0.62, 0.65), 0.1, 0.3, 0.0, 0.55), false, 0.0, false)
    _bx(f, Vector3(hw + 3.7, 3.85, 0), Vector3(0.06, 0.5, cl), iron)
    var n := int(cl / 4.0)
    for i in range(n + 1):
        _bx(f, Vector3(hw + 3.5, 2.0, -cl * 0.5 + cl * i / maxf(n, 1)), Vector3(0.16, 4.0, 0.16), iron, true)
    _bx(f, Vector3(hw + 3.76, 4.75, 0), Vector3(0.1, 0.8, 7.5), _m(Color(0.7, 0.05, 0.05), 0.5))
    _label(f, Vector3(hw + 3.83, 4.75, 0), "Portsmouth & Southsea", Vector3(1, 0, 0), Color.WHITE, 52)
    _label(f, Vector3(hw + 0.15, 9.7, 0), "PORTSMOUTH & SOUTHSEA STATION", Vector3(1, 0, 0), Color(0.95, 0.92, 0.8), 40)


## Portsmouth Harbour: on a pier out over the water at the end of the line.
## Pale painted station buildings, long platform canopies, a big trainshed roof.
func _harbour_station(pieces: Array) -> void:
    var main: Dictionary = {}
    for b in pieces:
        var r: Array = b["r"]
        var L := float(r[2])
        var W := float(r[3])
        if W < 4.5:
            _canopy(_frame(r), L, maxf(W + 1.4, 3.2), 3.7)
        elif L > 100.0:
            _trainshed(_frame(r), L, W)
        else:
            if main.is_empty() or L * W > float(main["r"][2]) * float(main["r"][3]):
                main = b
            _station_block(_front_frame(r), L, W, 4.6)
    if not main.is_empty():
        var f := _front_frame(main["r"])
        _label(f, Vector3(float(main["r"][3]) * 0.5 + 0.1, 4.0, 0), "PORTSMOUTH HARBOUR", Vector3(1, 0, 0), Color(0.95, 0.95, 0.9), 64)


func _canopy(f: Transform3D, L: float, W: float, h: float) -> void:
    var green := _m(Color(0.12, 0.26, 0.2), 0.6)
    _bx(f, Vector3(0, h, 0), Vector3(W, 0.22, L), _m(Color(0.32, 0.34, 0.35), 0.7))
    for s in [-1.0, 1.0]:
        _bx(f, Vector3(s * W * 0.5, h - 0.25, 0), Vector3(0.05, 0.5, L), green, false, 0.0, false)
    var n := maxi(1, int(L / 6.0))
    for i in range(n + 1):
        var z := -L * 0.5 + L * i / n
        _bx(f, Vector3(0, h * 0.5, z), Vector3(0.18, h, 0.18), green, true, 0.0, false)
        _bx(f, Vector3(0, h - 0.3, z), Vector3(W * 0.8, 0.1, 0.1), green, false, 0.0, false)


func _trainshed(f: Transform3D, L: float, W: float) -> void:
    var roof := _m(Color(0.3, 0.36, 0.38), 0.15, 0.3, 0.0, 0.7)
    for s in [-1.0, 1.0]:
        _bx(f, Vector3(s * W * 0.25, 6.6, 0), Vector3(W * 0.52, 0.12, L), roof, false, s * 0.0, false)
        _bx(f, Vector3(s * W * 0.5, 6.2, 0), Vector3(0.1, 0.8, L), white)
        var n := maxi(1, int(L / 8.0))
        for i in range(n + 1):
            _bx(f, Vector3(s * (W * 0.5 - 0.3), 3.1, -L * 0.5 + L * i / n), Vector3(0.25, 6.2, 0.25), white, true, 0.0, false)
    _bx(f, Vector3(0, 7.0, 0), Vector3(1.2, 0.5, L), white)
    var n2 := maxi(1, int(L / 8.0))
    for i in range(n2 + 1):
        _bx(f, Vector3(0, 6.5, -L * 0.5 + L * i / n2), Vector3(W, 0.18, 0.18), white, false, 0.0, false)


## A low painted station building with rounded ends, a band of windows and
## a flat roof with an overhang.
func _station_block(f: Transform3D, L: float, W: float, h: float) -> void:
    var body := L - W if L > W * 1.6 else L
    _bx(f, Vector3(0, h * 0.5, 0), Vector3(W, h, body), white_render, true)
    if body < L:
        for s in [-1.0, 1.0]:
            _cyl_at(f, Vector3(0, h * 0.5, s * body * 0.5), W * 0.5, h, white_render, 20, 1.0, true)
            _cyl_at(f, Vector3(0, h + 0.15, s * body * 0.5), W * 0.5 + 0.4, 0.3, _m(Color(0.15, 0.17, 0.18), 0.7), 20)
    _bx(f, Vector3(0, h + 0.15, 0), Vector3(W + 0.8, 0.3, body), _m(Color(0.15, 0.17, 0.18), 0.7))
    for face in _faces(f, body, W):
        if float(face[2]) > 3.0:
            _bx(face[0], Vector3(face[1] + 0.02, h * 0.55, 0), Vector3(0.06, 1.5, face[2] * 2.0 - 1.2), glass_lit if rng.randf() < 0.5 else glass, false, 0.0, false)
    _bx(f, Vector3(0, 0.35, 0), Vector3(W + 0.05, 0.7, body + 0.05), _m(Color(0.12, 0.25, 0.22), 0.6), false, 0.0, false)


## Fratton: a small brick ticket office and a platform canopy.
func _fratton_station(pieces: Array) -> void:
    for b in pieces:
        var r: Array = b["r"]
        var f := _front_frame(r)
        var L := float(r[2])
        var W := float(r[3])
        var office := minf(10.0, L * 0.4)
        var oz := L * 0.5 - office * 0.5
        _bx(f, Vector3(0, 2.0, oz), Vector3(W, 4.0, office), brick, true)
        _bx(f, Vector3(0, 4.15, oz), Vector3(W + 0.8, 0.3, office + 0.8), _m(Color(0.12, 0.12, 0.13), 0.7))
        _windows(f, W * 0.5, oz - office * 0.5 + 1.0, oz + office * 0.5 - 1.0, 1.8, 3, 1.4, 1.6, stone, 0.6)
        _canopy(f * Transform3D(Basis(), Vector3(0, 0, -office * 0.5)), L - office, W + 1.2, 3.6)
        _bx(f, Vector3(W * 0.5 + 0.1, 4.75, oz), Vector3(0.1, 0.9, 4.0), _m(Color(0.05, 0.12, 0.3), 0.5))
        _label(f, Vector3(W * 0.5 + 0.17, 4.75, oz), "Fratton", Vector3(1, 0, 0), Color.WHITE, 64)


func _plain_block(r: Array, mat: Material, h: float) -> void:
    var f := _frame(r)
    _bx(f, Vector3(0, h * 0.5, 0), Vector3(float(r[3]), h, float(r[2])), mat, true)
    _taper(f, Vector3(0, h + 1.0, 0), Vector3(float(r[3]), 2.0, float(r[2])), 0.5, slate)


# ================================================================ HMS Warrior

## HMS Warrior (1860), the first iron-hulled armoured warship, moored at her
## jetty by the Hard: black hull, gunports, three masts, two funnels.
func _warrior(w: Array) -> void:
    var f := Transform3D(Basis(UP, float(w[2])), Vector3(float(w[0]), SEA_LEVEL, float(w[1])))
    var black := _m(Color(0.04, 0.04, 0.045), 0.6)
    var gold := _m(Color(0.75, 0.6, 0.2), 0.4, 0.6)
    var deck := _m(Color(0.55, 0.45, 0.32), 0.9)
    var spar := _m(Color(0.22, 0.15, 0.09), 0.8)
    var L := 62.0
    var B := 11.0
    _bx(f, Vector3(0, 3.0, 0), Vector3(B, 8.0, L), black, true)
    _inst(f, wb._unit_prism, Basis(Vector3.RIGHT, PI * 0.5) * Basis.from_scale(Vector3(B, 14.0, 8.0)), Vector3(0, 3.0, L * 0.5 + 7.0), black)
    _inst(f, wb._unit_prism, Basis(Vector3.RIGHT, -PI * 0.5) * Basis.from_scale(Vector3(B, 5.0, 8.0)), Vector3(0, 3.0, -L * 0.5 - 2.5), black)
    _collider(f * Transform3D(Basis(), Vector3(0, 3.0, L * 0.5 + 4.0)), Vector3(B * 0.6, 8.0, 7.0))
    # Gold line along the sheer, and a row of gunports.
    for s in [-1.0, 1.0]:
        _bx(f, Vector3(s * (B * 0.5 + 0.02), 6.4, 0), Vector3(0.05, 0.18, L), gold, false, 0.0, false)
        var n := 26
        for i in range(n):
            _bx(f, Vector3(s * (B * 0.5 + 0.03), 4.6, -L * 0.45 + L * 0.9 * i / (n - 1)), Vector3(0.05, 1.0, 1.0), _m(Color(0.16, 0.16, 0.17), 0.6), false, 0.0, false)
        _bx(f, Vector3(s * (B * 0.5 - 0.15), 7.6, 0), Vector3(0.3, 1.2, L), black)
    _bx(f, Vector3(0, 7.05, 0), Vector3(B - 0.4, 0.1, L), deck)
    _sphere(f, Vector3(0, 6.0, L * 0.5 + 13.0), Vector3(0.8, 1.6, 1.2), gold)
    # Masts, yards, bowsprit, funnels, rigging.
    var masts := [[L * 0.32, 40.0], [0.0, 44.0], [-L * 0.33, 34.0]]
    for m in masts:
        var mz: float = m[0]
        var mh: float = m[1]
        _cyl_at(f, Vector3(0, 7.0 + mh * 0.5, mz), 0.45, mh, spar, 10)
        for k in range(3):
            var yy := 7.0 + mh * (0.38 + k * 0.22)
            var span := B * (1.8 - k * 0.45)
            _inst(f, _cyl(1.0, 8), Basis(Vector3.BACK, PI * 0.5) * Basis.from_scale(Vector3(0.35, span, 0.35)), Vector3(0, yy, mz), black)
        for s in [-1.0, 1.0]:
            for k in range(4):
                var a: Vector3 = f * Vector3(s * B * 0.5, 7.5, mz - 3.0 + k * 1.6)
                var b: Vector3 = f * Vector3(s * 0.4, 7.0 + mh * 0.75, mz)
                wb._strut(root, a, b, 0.07, black)
    var bow: Vector3 = f * Vector3(0, 7.0, L * 0.5 + 12.0)
    wb._strut(root, bow, f * Vector3(0, 13.0, L * 0.5 + 30.0), 0.5, spar)
    wb._strut(root, f * Vector3(0, 7.0 + 40.0 * 0.85, L * 0.32), f * Vector3(0, 12.5, L * 0.5 + 28.0), 0.08, black)
    for fz in [L * 0.17, L * 0.09]:
        _cyl_at(f, Vector3(0, 10.0, fz), 1.5, 6.0, black, 16)
        _cyl_at(f, Vector3(0, 13.1, fz), 1.6, 0.3, gold, 16)
    _label(f, Vector3(B * 0.5 + 0.1, 5.5, -L * 0.36), "WARRIOR", Vector3(1, 0, 0), Color(0.85, 0.72, 0.3), 80)


# ================================================================ the seafront

## Clarence Pier: the 1961 amusements pavilion, white with yellow and blue,
## a little tower in the middle, and the funfair behind it.
func _clarence_pier(pieces: Array, park: Array) -> void:
    var main := _biggest(pieces)
    var r: Array = main["r"]
    var f := _front_frame(r)
    var L := float(r[2]) + 6.0
    var W := float(r[3]) + 2.0
    var blue := _m(Color(0.1, 0.3, 0.75), 0.4)
    var yellow := _m(Color(1.0, 0.8, 0.1), 0.4)
    _bx(f, Vector3(0, 3.75, 0), Vector3(W, 7.5, L), white_render, true)
    _bx(f, Vector3(0, 3.9, 0), Vector3(W + 0.12, 0.8, L + 0.12), blue, false, 0.0, false)
    _bx(f, Vector3(0, 7.4, 0), Vector3(W + 0.16, 0.6, L + 0.16), yellow, false, 0.0, false)
    var glows := [Color(1.0, 0.3, 0.7), Color(0.2, 0.9, 1.0), Color(1.0, 0.85, 0.2), Color(0.5, 1.0, 0.3)]
    var n := int(L / 4.0)
    for i in range(n):
        var z := -L * 0.5 + (i + 0.5) * L / n
        _bx(f, Vector3(W * 0.5 + 0.04, 1.7, z), Vector3(0.06, 2.8, L / n - 0.8), _m(glows[i % 4], 0.3, 0.0, 1.4), false, 0.0, false)
    # Tower with a pointed yellow top and a flag.
    _bx(f, Vector3(W * 0.5 - 2.0, 11.5, 0), Vector3(3.6, 8.0, 3.6), white_render, true)
    _bx(f, Vector3(W * 0.5 - 2.0, 12.5, 0), Vector3(3.7, 0.7, 3.7), blue, false, 0.0, false)
    _taper(f, Vector3(W * 0.5 - 2.0, 18.0, 0), Vector3(4.0, 5.0, 4.0), 0.0, yellow)
    _cyl_at(f, Vector3(W * 0.5 - 2.0, 22.0, 0), 0.05, 4.0, white, 6)
    _bx(f, Vector3(W * 0.5 - 2.0, 23.3, 0.7), Vector3(0.03, 0.9, 1.4), _m(Color(0.8, 0.1, 0.1), 0.6), false, 0.0, false)
    var sign := _label(f, Vector3(W * 0.5 + 0.12, 6.1, 0), "CLARENCE PIER", Vector3(1, 0, 0), Color(1.0, 0.85, 0.2), 120)
    sign.outline_modulate = Color(0.6, 0.05, 0.05)
    # Bulbs along the roofline.
    for i in range(int(L / 1.2)):
        _sphere(f, Vector3(W * 0.5 + 0.12, 7.85, -L * 0.5 + 0.6 + i * 1.2), Vector3(0.16, 0.16, 0.16), _m(Color(1.0, 0.9, 0.6), 0.3, 0.0, 3.0))
    for b in pieces:
        if b != main:
            var kr: Array = b["r"]
            var kf := _frame(kr)
            _bx(kf, Vector3(0, 1.6, 0), Vector3(float(kr[3]), 3.2, float(kr[2])), _m(Color(0.95, 0.95, 0.95), 0.6), true)
            _bx(kf, Vector3(0, 3.3, 0), Vector3(float(kr[3]) + 0.6, 0.25, float(kr[2]) + 0.6), [blue, yellow][rng.randi() % 2])
    if park.size() < 5:
        return
    var pf := _frame(park)
    var pl := float(park[2])
    var pw := float(park[3])
    # Pick spots for the rides away from the pavilion.
    var spots: Array = []
    for k in range(-2, 3):
        var p := Vector3(0, 0, k * pl * 0.2)
        var w: Vector3 = pf * p
        if Vector2(w.x, w.z).distance_to(Vector2(float(r[0]), float(r[1]))) > L * 0.5 + 9.0:
            spots.append(p)
    if spots.size() > 0:
        _big_wheel(pf * Transform3D(Basis(), spots[0]))
    if spots.size() > 1:
        _drop_tower(pf * Transform3D(Basis(), spots[spots.size() - 1]))
    if spots.size() > 2:
        _helter_skelter(pf * Transform3D(Basis(), spots[1] + Vector3(pw * 0.2, 0, 0)))


func _big_wheel(f: Transform3D) -> void:
    var white_m := _m(Color(0.95, 0.95, 0.95), 0.4, 0.3)
    var node := Node3D.new()
    node.name = "BigWheel"
    node.transform = f
    root.add_child(node)
    var hub := 14.0
    var rad := 11.5
    for s in [-1.0, 1.0]:
        for e in [-1.0, 1.0]:
            wb._strut(node, Vector3(s * 2.2, 0, e * 6.0), Vector3(s * 1.0, hub, 0), 0.4, white_m)
    _collider(f * Transform3D(Basis(), Vector3(0, 1.0, 0)), Vector3(5.0, 2.0, 12.0))
    var spin := Node3D.new()
    spin.position = Vector3(0, hub, 0)
    node.add_child(spin)
    var n := 24
    var colours := [Color(1, 0.2, 0.2), Color(1, 0.85, 0.2), Color(0.2, 0.6, 1), Color(0.3, 1, 0.4)]
    for i in range(n):
        var a0 := TAU * i / n
        var a1 := TAU * (i + 1) / n
        var p0 := Vector3(0, cos(a0) * rad, sin(a0) * rad)
        var p1 := Vector3(0, cos(a1) * rad, sin(a1) * rad)
        wb._strut(spin, p0, p1, 0.25, white_m)
        if i % 2 == 0:
            wb._strut(spin, Vector3.ZERO, p0, 0.12, white_m)
            var car := MeshInstance3D.new()
            var bm := BoxMesh.new()
            bm.size = Vector3(1.4, 1.5, 1.4)
            car.mesh = bm
            car.material_override = _m(colours[int(i * 0.5) % 4], 0.4, 0.0, 0.8)
            car.position = p0 * 1.04 - Vector3(0, 0.9, 0)
            spin.add_child(car)
        var bulb := MeshInstance3D.new()
        bulb.mesh = wb._unit_sphere
        bulb.scale = Vector3.ONE * 0.3
        bulb.material_override = _m(Color(1.0, 0.95, 0.75), 0.3, 0.0, 3.0)
        bulb.position = p0 * 1.02
        spin.add_child(bulb)
    var tw := node.create_tween().set_loops()
    tw.tween_property(spin, "rotation:x", TAU, 50.0).as_relative()


func _drop_tower(f: Transform3D) -> void:
    _cyl_at(f, Vector3(0, 16.0, 0), 0.9, 32.0, _m(Color(0.85, 0.85, 0.85), 0.4, 0.5), 12, 1.0, true)
    _cyl_at(f, Vector3(0, 32.5, 0), 1.6, 1.0, _m(Color(0.9, 0.1, 0.1), 0.4), 12)
    _cyl_at(f, Vector3(0, 9.0, 0), 2.4, 1.6, _m(Color(1.0, 0.75, 0.1), 0.4), 16)
    for k in range(10):
        _cyl_at(f, Vector3(0, 3.0 + k * 3.0, 0), 0.95, 0.2, _m(Color(0.3, 0.8, 1.0), 0.3, 0.0, 2.0), 12)


func _helter_skelter(f: Transform3D) -> void:
    var red := _m(Color(0.85, 0.12, 0.1), 0.5)
    for k in range(5):
        var r0 := 3.0 - k * 0.3
        _cyl_at(f, Vector3(0, 1.0 + k * 2.0, 0), r0, 2.0, red if k % 2 == 0 else white, 12, (r0 - 0.3) / r0, k == 0)
    _cyl_at(f, Vector3(0, 12.0, 0), 1.9, 2.0, red, 12, 0.0)
    _cyl_at(f, Vector3(0, 13.6, 0), 0.04, 1.2, white, 6)


func _hoverport(pieces: Array) -> void:
    var main := _biggest(pieces)
    var r: Array = main["r"]
    var f := _front_frame(r)
    var L := float(r[2])
    var W := float(r[3])
    _bx(f, Vector3(0, 2.2, 0), Vector3(W, 4.4, L), _m(Color(0.92, 0.93, 0.94), 0.5), true)
    _bx(f, Vector3(0, 4.55, 0), Vector3(W + 0.8, 0.3, L + 0.8), _m(Color(0.1, 0.25, 0.55), 0.5))
    for face in _faces(f, L, W):
        _bx(face[0], Vector3(face[1] + 0.02, 2.0, 0), Vector3(0.06, 2.6, face[2] * 2.0 - 1.0), glass, false, 0.0, false)
    _label(f, Vector3(W * 0.5 + 0.1, 3.9, 0), "HOVERPORT", Vector3(1, 0, 0), Color.WHITE, 56)
    for b in pieces:
        if b != main:
            _plain_block(b["r"], white_render, 3.5)
    # A hovercraft on the pad, south of the terminal, nose to the sea.
    var hf := Transform3D(Basis(UP, 0.25), Vector3(float(r[0]) - 4.0, pave, float(r[1]) + 20.0))
    var hwhite := _m(Color(0.95, 0.95, 0.96), 0.35, 0.1)
    var skirt := _m(Color(0.06, 0.06, 0.07), 0.9)
    _bx(hf, Vector3(0, 0.3, 0), Vector3(8.4, 1.4, 21.0), skirt, true)
    _bx(hf, Vector3(0, 1.55, 0), Vector3(7.8, 1.1, 20.0), hwhite)
    _bx(hf, Vector3(0, 1.4, 0), Vector3(7.86, 0.3, 20.06), _m(Color(0.1, 0.25, 0.6), 0.4), false, 0.0, false)
    _bx(hf, Vector3(0, 3.2, 1.0), Vector3(7.0, 2.2, 13.0), hwhite)
    _bx(hf, Vector3(0, 3.5, 1.0), Vector3(7.06, 0.8, 12.4), glass, false, 0.0, false)
    _bx(hf, Vector3(0, 3.5, 7.52), Vector3(5.0, 0.8, 0.06), glass, false, 0.0, false)
    for s in [-1.0, 1.0]:
        _inst(hf, _cyl(1.0, 20), Basis(Vector3.RIGHT, PI * 0.5) * Basis.from_scale(Vector3(3.4, 0.9, 3.4)), Vector3(s * 2.1, 4.0, -8.6), _m(Color(0.2, 0.2, 0.22), 0.5, 0.4))
        _bx(hf, Vector3(s * 2.1, 4.0, -9.6), Vector3(0.12, 2.6, 1.4), _m(Color(0.8, 0.1, 0.12), 0.5))


## The Royal Naval War Memorial on the Common: a Portland stone obelisk with
## ship's prows and lions at the foot, a copper globe held up by four figures,
## and the walled WWII extension with its bronze name panels.
func _naval_memorial(r: Array) -> void:
    var f := _frame(r)
    var L := float(r[2])
    var W := float(r[3])
    # The obelisk goes at the seaward (south) end.
    var s := 1.0 if (f * Vector3(0, 0, 1)).z > f.origin.z else -1.0
    var portland: Material = wb._tex_mat("plastered_wall_02", Color(0.93, 0.91, 0.85))
    var bronze := _m(Color(0.22, 0.2, 0.12), 0.45, 0.6)
    var copper := _m(Color(0.32, 0.6, 0.5), 0.55, 0.3)
    # Low walls round the enclosure, with gaps for the paths in.
    for side in [-1.0, 1.0]:
        for half in [-1.0, 1.0]:
            _bx(f, Vector3(side * W * 0.5, 0.8, half * L * 0.28), Vector3(0.8, 1.6, L * 0.44), portland, true)
        _bx(f, Vector3(0, 0.8, side * L * 0.5), Vector3(W, 1.6, 0.8), portland, true)
        # Inner walls lined with bronze panels.
        var z0 := -L * 0.5 + 4.0
        var z1 := L * 0.5 - 16.0
        if s < 0.0:
            z0 = -L * 0.5 + 16.0
            z1 = L * 0.5 - 4.0
        _bx(f, Vector3(side * (W * 0.5 - 4.0), 1.2, (z0 + z1) * 0.5), Vector3(0.7, 2.4, z1 - z0), portland, true)
        var n := int((z1 - z0) / 1.6)
        for i in range(n):
            _bx(f, Vector3(side * (W * 0.5 - 4.0) - side * 0.38, 1.25, z0 + 0.8 + i * 1.6), Vector3(0.04, 1.6, 1.3), bronze, false, 0.0, false)
    var o := Vector3(0, 0, s * (L * 0.5 - 8.0))
    _bx(f, o + Vector3(0, 0.4, 0), Vector3(10.0, 0.8, 10.0), portland, true)
    _bx(f, o + Vector3(0, 1.2, 0), Vector3(7.6, 0.8, 7.6), portland, true)
    _bx(f, o + Vector3(0, 3.6, 0), Vector3(4.6, 4.0, 4.6), portland, true)
    for c in [Vector2(1, 1), Vector2(1, -1), Vector2(-1, 1), Vector2(-1, -1)]:
        var corner := o + Vector3(c.x * 2.3, 2.5, c.y * 2.3)
        var ang := atan2(c.x, c.y)
        _inst(f, wb._unit_prism, Basis(UP, ang) * Basis(Vector3.RIGHT, PI * 0.5) * Basis.from_scale(Vector3(1.4, 2.6, 2.2)), corner + Vector3(c.x, 0, c.y).normalized() * 1.2, portland)
        # A lion on each corner of the lower step.
        var lp := o + Vector3(c.x * 4.2, 2.2, c.y * 4.2)
        _bx(f, lp, Vector3(0.9, 0.9, 1.8), portland, false, ang)
        _bx(f, lp + Vector3(c.x, 0, c.y).normalized() * 0.8 + Vector3(0, 0.55, 0), Vector3(0.8, 0.8, 0.7), portland, false, ang)
    _taper(f, o + Vector3(0, 16.6, 0), Vector3(2.8, 22.0, 2.8), 0.68, portland)
    _collider(f * Transform3D(Basis(), o + Vector3(0, 16.0, 0)), Vector3(2.4, 22.0, 2.4))
    _bx(f, o + Vector3(0, 27.9, 0), Vector3(2.2, 0.6, 2.2), portland)
    for c in [Vector2(1, 0), Vector2(-1, 0), Vector2(0, 1), Vector2(0, -1)]:
        _bx(f, o + Vector3(c.x * 0.75, 29.2, c.y * 0.75), Vector3(0.45, 2.0, 0.45), bronze)
    _sphere(f, o + Vector3(0, 31.0, 0), Vector3(2.6, 2.6, 2.6), copper)


## Southsea Castle (1544): stone curtain walls on the real outline, the square
## keep, and the black-and-white lighthouse on the western gun platform.
func _castle(b: Dictionary) -> void:
    var pts := _v2(b["p"])
    var r: Array = b["r"]
    var c := Vector2(float(r[0]), float(r[1]))
    var castle_stone: Material = wb._tex_mat("plastered_wall_02", Color(0.78, 0.74, 0.64))
    var wall_h := 7.0
    var west := 0
    for i in range(pts.size()):
        if pts[i].x < pts[west].x:
            west = i
        var a := pts[i]
        var e := pts[(i + 1) % pts.size()]
        var d := e - a
        var L := d.length()
        if L < 1.0:
            continue
        var inward := Vector2(-d.y, d.x) / L
        if inward.dot(c - (a + e) * 0.5) < 0.0:
            inward = -inward
        var mid := (a + e) * 0.5 + inward * 1.25
        var f := Transform3D(Basis(UP, atan2(d.x, d.y)), Vector3(mid.x, pave, mid.y))
        var out := 1.0 if (f.basis.inverse() * Vector3(-inward.x, 0, -inward.y)).x > 0.0 else -1.0
        _bx(f, Vector3(0, wall_h * 0.5, 0), Vector3(2.5, wall_h, L + 2.5), castle_stone, true)
        var n := int(L / 2.0)
        for k in range(n):
            _bx(f, Vector3(out * 0.8, wall_h + 0.45, -L * 0.5 + (k + 0.5) * L / n), Vector3(0.9, 0.9, L / n * 0.55), castle_stone, false, 0.0, false)
    # The keep.
    var kf := _frame(r)
    _bx(kf, Vector3(0, 6.5, 0), Vector3(11.0, 13.0, 11.0), castle_stone, true)
    for q in [Vector2(1, 1), Vector2(1, -1), Vector2(-1, 1), Vector2(-1, -1)]:
        _bx(kf, Vector3(q.x * 5.7, 7.2, q.y * 5.7), Vector3(1.6, 14.4, 1.6), castle_stone)
    for face in _faces(kf, 11.0, 11.0):
        for k in range(5):
            _bx(face[0], Vector3(face[1] - 0.3, 13.45, -4.4 + k * 2.2), Vector3(0.6, 0.9, 1.1), castle_stone, false, 0.0, false)
        _bx(face[0], Vector3(face[1] + 0.03, 8.5, 0), Vector3(0.06, 1.6, 0.6), glass, false, 0.0, false)
    _cyl_at(kf, Vector3(0, 16.0, 0), 0.06, 6.0, white, 6)
    _bx(kf, Vector3(0, 18.4, 0.9), Vector3(0.03, 1.1, 1.8), _m(Color(0.1, 0.15, 0.45), 0.6), false, 0.0, false)
    # Lighthouse on the western wall.
    var lp := pts[west] + (c - pts[west]).normalized() * 3.5
    var lf := Transform3D(Basis(), Vector3(lp.x, pave, lp.y))
    _cyl_at(lf, Vector3(0, 7.5, 0), 1.7, 15.0, _m(Color(0.93, 0.93, 0.9), 0.6), 6, 0.85, true)
    _cyl_at(lf, Vector3(0, 10.0, 0), 1.62, 3.0, _m(Color(0.05, 0.05, 0.05), 0.6), 6, 0.95)
    _cyl_at(lf, Vector3(0, 15.1, 0), 2.1, 0.25, iron, 12)
    _cyl_at(lf, Vector3(0, 16.3, 0), 1.0, 2.2, _m(Color(1.0, 0.9, 0.65), 0.2, 0.0, 3.0), 12)
    _cyl_at(lf, Vector3(0, 17.8, 0), 1.25, 0.9, iron, 12, 0.1)
    _sphere(lf, Vector3(0, 18.4, 0), Vector3(0.35, 0.35, 0.35), iron)


## South Parade Pier (1908): white pavilion with a curved central roof, domed
## corner turrets, a glazed entrance canopy and a lit sign.
func _south_parade_pier(b: Dictionary) -> void:
    var r: Array = b["r"]
    var f := _frame(r)
    var L := float(r[2])
    var W := float(r[3])
    var land := -1.0 if (f * Vector3(0, 0, 1)).z > f.origin.z else 1.0
    _bx(f, Vector3(0, 4.25, 0), Vector3(W, 8.5, L), white_render, true)
    for face in _faces(f, L, W):
        var span: float = face[2] * 2.0 - 5.0
        var n := int(span / 2.4)
        _windows(face[0], face[1], -span * 0.5, span * 0.5, 2.3, n, 1.5, 2.6, white, 0.5)
        _windows(face[0], face[1], -span * 0.5, span * 0.5, 6.0, n, 1.3, 2.0, white, 0.3)
    _bx(f, Vector3(0, 8.6, 0), Vector3(W + 0.4, 0.3, L + 0.4), lead)
    _inst(f, _cyl(1.0, 24), Basis(Vector3.RIGHT, PI * 0.5) * Basis.from_scale(Vector3(W * 0.7, L * 0.7, 6.0)), Vector3(0, 8.6, 0), lead)
    for q in [Vector2(1, 1), Vector2(1, -1), Vector2(-1, 1), Vector2(-1, -1)]:
        var tp := Vector3(q.x * (W * 0.5 - 1.4), 0, q.y * (L * 0.5 - 1.4))
        _cyl_at(f, tp + Vector3(0, 5.5, 0), 2.0, 11.0, white_render, 8)
        _sphere(f, tp + Vector3(0, 11.0, 0), Vector3(4.2, 3.2, 4.2), lead)
        _cyl_at(f, tp + Vector3(0, 13.0, 0), 0.08, 1.6, iron, 6)
    var ez := land * (L * 0.5 + 2.2)
    _bx(f, Vector3(0, 4.0, ez), Vector3(W * 0.6, 0.15, 4.4), _m(Color(0.6, 0.68, 0.72), 0.1, 0.3, 0.0, 0.55), false, 0.0, false)
    for x in [-1.0, -0.33, 0.33, 1.0]:
        _bx(f, Vector3(x * W * 0.29, 2.0, land * (L * 0.5 + 4.2)), Vector3(0.18, 4.0, 0.18), iron, true)
    var bulb := _m(Color(1.0, 0.92, 0.7), 0.3, 0.0, 3.0)
    for face in _faces(f, L, W):
        var count := int(face[2] * 2.0 / 1.3)
        for i in range(count):
            _sphere(face[0], Vector3(face[1] + 0.15, 8.9, -face[2] + (i + 0.5) * face[2] * 2.0 / count), Vector3(0.18, 0.18, 0.18), bulb)
    _label(f, Vector3(0, 7.3, land * (L * 0.5 + 0.12)), "SOUTH PARADE PIER", Vector3(0, 0, land), Color(1.0, 0.95, 0.85), 90)


## The Pyramids Centre: glass pyramids on a low white base.
func _pyramids(b: Dictionary) -> void:
    var r: Array = b["r"]
    var f := _frame(r)
    var L := float(r[2]) * 0.92
    var W := float(r[3]) * 0.92
    var pglass := _m(Color(0.55, 0.68, 0.76), 0.12, 0.4)
    _bx(f, Vector3(0, 1.8, 0), Vector3(W, 3.6, L), _m(Color(0.93, 0.93, 0.92), 0.6), true)
    _bx(f, Vector3(0, 1.9, 0), Vector3(W + 0.06, 1.6, L + 0.06), glass, false, 0.0, false)
    var big := minf(W * 0.62, 26.0)
    _taper(f, Vector3(0, 3.6 + 8.5, 0), Vector3(big, 17.0, big), 0.0, pglass)
    for z in [-1.0, 1.0]:
        _taper(f, Vector3(0, 3.6 + 4.5, z * (L * 0.5 - 8.0)), Vector3(14.0, 9.0, 14.0), 0.0, pglass)
        _taper(f, Vector3(z * (W * 0.5 - 6.0), 3.6 + 3.5, z * L * 0.18), Vector3(10.0, 7.0, 10.0), 0.0, pglass)
    _label(f, Vector3(W * 0.5 + 0.1, 2.9, 0), "PYRAMIDS", Vector3(1, 0, 0), Color(0.1, 0.35, 0.7), 64)


## Landing Craft Tank 7074, outside the D-Day Story.
func _lct(b: Dictionary) -> void:
    var r: Array = b["r"]
    var f := _frame(r)
    var L := float(r[2])
    var W := float(r[3])
    var grey := _m(Color(0.47, 0.5, 0.52), 0.6, 0.2)
    var dark := _m(Color(0.2, 0.22, 0.23), 0.7)
    for k in range(4):
        _bx(f, Vector3(0, 0.4, -L * 0.36 + k * L * 0.24), Vector3(W * 0.6, 0.8, 1.2), _m(Color(0.6, 0.6, 0.58), 0.9), true)
    _bx(f, Vector3(0, 2.5, -L * 0.04), Vector3(W * 0.85, 3.4, L * 0.84), grey, true)
    _bx(f, Vector3(0, 4.3, -L * 0.04), Vector3(W * 0.87, 0.2, L * 0.84), dark, false, 0.0, false)
    _inst(f, wb._unit_box, Basis(Vector3.RIGHT, -0.5) * Basis.from_scale(Vector3(W * 0.8, 0.4, 5.0)), Vector3(0, 3.2, L * 0.38 + 2.3), grey)
    _bx(f, Vector3(0, 6.3, -L * 0.36), Vector3(W * 0.55, 3.6, 5.0), grey, true)
    _bx(f, Vector3(0, 7.2, -L * 0.36 + 2.52), Vector3(W * 0.5, 0.7, 0.05), glass, false, 0.0, false)
    _cyl_at(f, Vector3(0, 10.5, -L * 0.38), 0.12, 5.0, dark, 6)
    for s in [-1.0, 1.0]:
        _cyl_at(f, Vector3(s * W * 0.3, 4.8, -L * 0.2), 0.9, 1.0, grey, 12)
    _label(f, Vector3(W * 0.43, 2.8, L * 0.1), "LCT 7074", Vector3(1, 0, 0), Color.WHITE, 72)


# ================================================================ Gunwharf Quays

func _gunwharf(named: Dictionary, ex: Dictionary) -> void:
    # The Vulcan Building's clock tower and cupola.
    if named.has("The Vulcan Building"):
        var r: Array = named["The Vulcan Building"]
        var f := _frame(r, pave + 11.7)
        _bx(f, Vector3(0, 2.2, 0), Vector3(5.0, 4.4, 5.0), brick, true)
        _bx(f, Vector3(0, 4.55, 0), Vector3(5.4, 0.3, 5.4), stone)
        for face in _faces(f, 5.0, 5.0):
            _inst(face[0], _cyl(1.0, 24), Basis(Vector3.BACK, PI * 0.5) * Basis.from_scale(Vector3(2.6, 0.1, 2.6)), Vector3(face[1] + 0.06, 2.6, 0), _m(Color(0.95, 0.94, 0.88), 0.4, 0.0, 0.3))
            _bx(face[0], Vector3(face[1] + 0.13, 2.85, 0), Vector3(0.04, 0.6, 0.08), iron, false, 0.0, false)
            _bx(face[0], Vector3(face[1] + 0.13, 2.6, 0.3), Vector3(0.04, 0.07, 0.6), iron, false, 0.0, false)
        _cyl_at(f, Vector3(0, 6.0, 0), 1.7, 2.6, white, 8)
        _sphere(f, Vector3(0, 7.4, 0), Vector3(3.6, 2.6, 3.6), lead)
        _cyl_at(f, Vector3(0, 9.4, 0), 0.05, 2.4, _m(Color(0.8, 0.65, 0.25), 0.3, 0.8), 6)
        _bx(f, Vector3(0, 10.2, 0), Vector3(0.05, 0.3, 1.0), _m(Color(0.8, 0.65, 0.25), 0.3, 0.8))
    # Glass balustrades along the waterfront boardwalk.
    var panel := _m(Color(0.6, 0.75, 0.8), 0.05, 0.2, 0.0, 0.3)
    for line in ex.get("gw_edge", []):
        _railing(line, 2.0, 1.1, steel, steel, panel)
    # The marina: pontoons and yachts.
    var pontoon := _m(Color(0.78, 0.78, 0.76), 0.8)
    for p in ex.get("fingers", []):
        var f := _frame(p, SEA_LEVEL)
        _bx(f, Vector3(0, 0.25, 0), Vector3(float(p[3]), 0.3, float(p[2])), pontoon)
        _bx(f, Vector3(0, 0.0, 0), Vector3(float(p[3]) * 0.9, 0.3, float(p[2])), _m(Color(0.1, 0.1, 0.1), 0.9), false, 0.0, false)
    var hulls := [Color(0.95, 0.95, 0.95), Color(0.08, 0.12, 0.25), Color(0.95, 0.95, 0.95), Color(0.12, 0.25, 0.18)]
    for y in ex.get("yachts", []):
        var f := _frame([y[0], y[1], 0, 0, y[2]], SEA_LEVEL)
        var len := float(y[3])
        var beam := len * 0.32
        var hull := _m(hulls[int(y[4]) % 4], 0.3, 0.1)
        _bx(f, Vector3(0, 0.45, -len * 0.1), Vector3(beam, 1.1, len * 0.7), hull)
        _inst(f, wb._unit_prism, Basis(Vector3.RIGHT, PI * 0.5) * Basis.from_scale(Vector3(beam, len * 0.3, 1.1)), Vector3(0, 0.45, len * 0.4), hull)
        _bx(f, Vector3(0, 1.0, -len * 0.1), Vector3(beam + 0.04, 0.06, len * 0.7), _m(Color(0.55, 0.4, 0.25), 0.6), false, 0.0, false)
        _bx(f, Vector3(0, 1.35, -len * 0.05), Vector3(beam * 0.65, 0.6, len * 0.32), white)
        _bx(f, Vector3(0, 1.4, -len * 0.05), Vector3(beam * 0.67, 0.2, len * 0.28), glass, false, 0.0, false)
        _cyl_at(f, Vector3(0, 1.0 + len * 0.65, len * 0.08), 0.06, len * 1.3, white, 6)
        _inst(f, _cyl(1.0, 6), Basis(Vector3.RIGHT, PI * 0.5) * Basis.from_scale(Vector3(0.22, len * 0.42, 0.22)), Vector3(0, 2.3, len * 0.08 - len * 0.21), _m(Color(0.1, 0.2, 0.45), 0.8))


# ================================================================ the shore

func _piles(list: Array) -> void:
    var h := pave - SEA_FLOOR
    for p in list:
        wb._batch(_cyl(1.0, 8), iron, Transform3D(Basis.from_scale(Vector3(0.45, h, 0.45)), Vector3(float(p[0]), SEA_FLOOR + h * 0.5, float(p[1]))))


## A timber groyne running down the shingle into the sea.
func _groyne(g: Array) -> void:
    var a := Vector2(float(g[0]), float(g[1]))
    var b := Vector2(float(g[2]), float(g[3]))
    var d := b - a
    var L := d.length()
    if L < 2.0:
        return
    var wood := _m(Color(0.26, 0.2, 0.15), 0.95)
    var rot := atan2(d.x, d.y)
    var n := int(L / 2.0)
    for k in range(n):
        var t0 := float(k) / n
        var t1 := float(k + 1) / n
        # [4], [5]: the top at the wall and at the sea end; boards run down into the shingle.
        var y0 := float(g[4]) if g.size() > 5 else pave - 0.05
        var y1 := float(g[5]) if g.size() > 5 else -1.0
        var top := lerpf(y0, y1, (t0 + t1) * 0.5)
        var p := a + d * ((t0 + t1) * 0.5)
        var f := Transform3D(Basis(UP, rot), Vector3(p.x, 0.0, p.y))
        _bx(f, Vector3(0, top - 1.2, 0), Vector3(0.22, 2.4, L / n + 0.02), wood, false, 0.0, false)
        _bx(f, Vector3(0.2, top - 1.1, -L / n * 0.5), Vector3(0.26, 2.8, 0.26), wood, false, 0.0, false)


# ================================================================ the seafront

## Clarence Pier to Eastney (tools/pompey/seafront.py, data/seafront.json): the sea
## wall's parapet, the prom railings, the stone balustrades along the Common and the
## South Parade gardens, railings and wire fences further east, beach huts, shelters.
func _seafront(sf: Dictionary) -> void:
    var concrete := _m(Color(0.6, 0.59, 0.56), 0.95)
    var coping := _m(Color(0.68, 0.67, 0.63), 0.9)
    var galv := _m(Color(0.55, 0.57, 0.58), 0.5, 0.6)
    var balus: Material = wb._tex_mat("plastered_wall_02", Color(0.88, 0.85, 0.77))
    var black := _m(Color(0.05, 0.05, 0.055), 0.5, 0.4)
    var fence_post := _m(Color(0.1, 0.2, 0.13), 0.6, 0.3)
    var mesh := _m(Color(0.1, 0.18, 0.12), 0.7, 0.2, 0.0, 0.35)
    var rubble: Material = wb._tex_mat("plastered_wall_02", Color(0.42, 0.41, 0.39))
    for e in sf.get("edges", []):
        var kind: String = e[0]
        var line: Array = e[1]
        match kind:
            "parapet":
                _wall_along(line, 1.0, 0.45, concrete, coping, true, true)
            "prom_rail":
                _railing(line, 2.0, 1.05, galv, galv)
            "balustrade":
                _balustrade(line, balus)
            "railing":
                _bars(line, 1.1, black)
            "fence":
                _railing(line, 3.0, 2.8, fence_post, fence_post, mesh)
            "wall":
                _wall_along(line, 0.6, 0.4, rubble, rubble, true)
    for r in sf.get("huts", []):
        _huts(Vector2(float(r[0]), float(r[1])), float(r[2]), float(r[3]), float(r[4]))
    for h in sf.get("hut_rows", []):
        var a := Vector2(float(h[0]), float(h[1]))
        var b := Vector2(float(h[2]), float(h[3]))
        var d := b - a
        _huts((a + b) * 0.5, d.length(), 2.6, atan2(d.x, d.y))
    for r in sf.get("shelters", []):
        _shelter(r)


## A solid wall along a polyline, with a wider coping on top.
## lift: stand it on whatever's under it (the castle bank's walk) rather than the pavement.
func _wall_along(flat: Array, height: float, thick: float, mat: Material, top: Material, collide: bool, lift := false) -> void:
    var pts := _v2(flat)
    if lift:    # short pieces, so it follows the bank up and down
        var fine := PackedVector2Array()
        for i in range(pts.size() - 1):
            var n := maxi(1, ceili(pts[i].distance_to(pts[i + 1]) / 3.0))
            for k in range(n):
                fine.append(pts[i].lerp(pts[i + 1], float(k) / n))
        if pts.size() > 0:
            fine.append(pts[pts.size() - 1])
        pts = fine
    for i in range(pts.size() - 1):
        var a := pts[i]
        var b := pts[i + 1]
        var d := b - a
        var L := d.length()
        if L < 0.1:
            continue
        var y := pave
        if lift:
            y = maxf(pave, PompeyMap.ground_y((a + b) * 0.5, 99.0))
        var f := Transform3D(Basis(UP, atan2(d.x, d.y)), Vector3((a.x + b.x) * 0.5, y, (a.y + b.y) * 0.5))
        _bx(f, Vector3(0, height * 0.5 - 0.04, 0), Vector3(thick, height, L + 0.02), mat, collide)
        _bx(f, Vector3(0, height + 0.04, 0), Vector3(thick + 0.14, 0.1, L + 0.04), top, false, 0.0, false)


## A low stone balustrade: plinth, balusters, a handrail, and a pier every 3 m.
func _balustrade(flat: Array, stone_mat: Material) -> void:
    var pts := _v2(flat)
    for i in range(pts.size() - 1):
        var a := pts[i]
        var b := pts[i + 1]
        var d := b - a
        var L := d.length()
        if L < 0.1:
            continue
        var rot := atan2(d.x, d.y)
        var f := Transform3D(Basis(UP, rot), Vector3((a.x + b.x) * 0.5, pave, (a.y + b.y) * 0.5))
        _bx(f, Vector3(0, 0.13, 0), Vector3(0.42, 0.26, L + 0.02), stone_mat, true)
        _bx(f, Vector3(0, 0.86, 0), Vector3(0.3, 0.14, L + 0.02), stone_mat, false, 0.0, false)
        var n := maxi(1, int(L / 0.28))
        for k in range(n):
            var p := a + d * ((k + 0.5) / n)
            wb._batch(_cyl(0.7, 8), stone_mat, Transform3D(Basis.from_scale(Vector3(0.14, 0.53, 0.14)), Vector3(p.x, pave + 0.53, p.y)))
        var piers := maxi(1, int(L / 3.0))
        for k in range(piers + 1):
            var p := a + d * (float(k) / piers)
            var pf := Transform3D(Basis(UP, rot), Vector3(p.x, pave, p.y))
            _bx(pf, Vector3(0, 0.5, 0), Vector3(0.42, 1.0, 0.42), stone_mat, false, 0.0, true)
            _bx(pf, Vector3(0, 1.04, 0), Vector3(0.5, 0.08, 0.5), stone_mat, false, 0.0, false)


## Black iron railings: top and bottom rails, upright bars every 12 cm.
func _bars(flat: Array, height: float, mat: Material) -> void:
    var pts := _v2(flat)
    for i in range(pts.size() - 1):
        var a := pts[i]
        var b := pts[i + 1]
        var d := b - a
        var L := d.length()
        if L < 0.1:
            continue
        var f := Transform3D(Basis(UP, atan2(d.x, d.y)), Vector3((a.x + b.x) * 0.5, pave, (a.y + b.y) * 0.5))
        _bx(f, Vector3(0, height, 0), Vector3(0.05, 0.05, L), mat, true, 0.0, false)
        _bx(f, Vector3(0, 0.12, 0), Vector3(0.04, 0.04, L), mat, false, 0.0, false)
        var n := maxi(1, int(L / 0.12))
        for k in range(n):
            var p := a + d * ((k + 0.5) / n)
            wb._batch(wb._unit_box, mat, Transform3D(Basis.from_scale(Vector3(0.02, height, 0.02)), Vector3(p.x, pave + height * 0.5, p.y)))


## A row of beach huts filling a rectangle (centre, length along the row, depth, rot):
## pastel boards, white trim, a felt gable roof, doors facing the nearest road.
func _huts(c: Vector2, length: float, depth: float, rot: float) -> void:
    var cols := [Color(0.63, 0.8, 0.72), Color(0.67, 0.77, 0.87), Color(0.88, 0.73, 0.75), Color(0.93, 0.89, 0.76),
                 Color(0.71, 0.79, 0.67), Color(0.78, 0.73, 0.86), Color(0.55, 0.7, 0.78)]
    var felt := _m(Color(0.3, 0.33, 0.36), 0.95)
    var trim := _m(Color(0.92, 0.92, 0.9), 0.7)
    depth = clampf(depth, 1.8, 2.8)
    var along := Vector3(sin(rot), 0.0, cos(rot))
    var across := Vector3(cos(rot), 0.0, -sin(rot))
    var near := PompeyMap.nearest_road_point(c)
    if across.dot(Vector3(near.x - c.x, 0.0, near.y - c.y)) < 0.0:
        across = -across
    var n := maxi(1, int(round(length / 2.3)))
    var w := length / n
    var basis := Basis(across, UP, across.cross(UP))    # local x = out of the door, z = along the row
    for i in range(n):
        var p := Vector3(c.x, pave, c.y) + along * ((i + 0.5) * w - length * 0.5)
        var f := Transform3D(basis, p)
        var col: Color = cols[(int(abs(p.x * 7.0 + p.z * 3.0)) + i * 3) % cols.size()]
        var body := _m(col, 0.85)
        _bx(f, Vector3(0, 1.0, 0), Vector3(depth, 2.0, w - 0.12), body, true)
        _inst(f, wb._unit_prism, Basis(UP, PI * 0.5) * Basis.from_scale(Vector3(w - 0.02, 0.8, depth + 0.3)), Vector3(0, 2.4, 0), felt)
        _bx(f, Vector3(depth * 0.5 + 0.02, 0.95, 0), Vector3(0.04, 1.75, minf(1.1, w - 0.5)), _m(col.darkened(0.18), 0.8), false, 0.0, false)
        _bx(f, Vector3(depth * 0.5 + 0.04, 2.04, 0), Vector3(0.05, 0.08, w - 0.1), trim, false, 0.0, false)
        for s_ in [-1.0, 1.0]:
            _bx(f, Vector3(depth * 0.5 + 0.03, 1.0, s_ * (w * 0.5 - 0.1)), Vector3(0.05, 2.0, 0.08), trim, false, 0.0, false)


## A seafront shelter: a glazed screen down the middle, benches both sides, a hipped roof on posts.
func _shelter(r: Array) -> void:
    var f := _frame(r)
    var L := maxf(float(r[2]), 3.0)
    var W := maxf(float(r[3]), 2.4)
    var cream := _m(Color(0.93, 0.88, 0.72), 0.8)
    var wood := _m(Color(0.42, 0.3, 0.2), 0.8)
    _bx(f, Vector3(0, 0.5, 0), Vector3(0.25, 1.0, L - 0.4), cream, true)
    _bx(f, Vector3(0, 1.7, 0), Vector3(0.06, 1.4, L - 0.4), glass, false, 0.0, false)
    for s_ in [-1.0, 1.0]:
        _bx(f, Vector3(s_ * 0.5, 0.45, 0), Vector3(0.45, 0.08, L - 0.6), wood, false, 0.0, false)
        for q in [-1.0, 1.0]:
            _bx(f, Vector3(s_ * (W * 0.5 - 0.15), 1.25, q * (L * 0.5 - 0.15)), Vector3(0.16, 2.5, 0.16), cream, true)
    _bx(f, Vector3(0, 2.55, 0), Vector3(W + 0.4, 0.14, L + 0.4), wood, false, 0.0, true)
    _taper(f, Vector3(0, 2.95, 0), Vector3(W + 0.4, 0.8, L + 0.4), 0.35, slate)
