extends RefCounted
## The stations: Portsmouth Harbour, Portsmouth & Southsea, Fratton, Hilsea, and
## Cosham (just over the creek: the map reaches it). Built on the platforms,
## footbridges and building outlines in data/rail.json (from OpenStreetMap), with
## the same mesh helpers as the track (scripts/railway.gd).
##
## Every station gets real platforms: the right height (915 mm above the rail),
## coping, tactile strip and yellow line on the edges that face a track, lamps,
## benches, bins, running-in boards, dot-matrix departure boards, canopies where
## the real ones have them. The staffed stations get walkable halls with a ticket
## office, ticket machines, a gateline, a shop, toilets and a waiting room.
## Layouts follow the OSM outlines; what's inside each building is made up.
##
## Hooks for later phases: `boards` (departure boards to fill in), `gates` (the
## ticket barriers Kane vaults), `stops` (where trains stop at each platform).

const Railway := preload("res://scripts/railway.gd")
const UP := Vector3.UP

static var boards: Array = []      # {station, platform, label: Label3D}
static var gates: Array = []       # {station, xf: Transform3D (gateline centre), width}
static var halls: Array = []       # {station, name, xf, size} for missions and phase 4

var rw                             # railway.gd (helpers + materials)
var wb                             # world_builder.gd
var root: Node3D
var data: Dictionary
var rng := RandomNumberGenerator.new()


func _init(builder) -> void:
    wb = builder
    root = builder.root
    rng.seed = 1847


func build() -> void:
    rw = Railway.current
    if rw == null:
        return
    data = Railway.data
    boards.clear()
    gates.clear()
    halls.clear()
    _materials()
    for p in data["platforms"]:
        _platform(p)
    var st: Dictionary = data["stations"]
    if st.has("fratton"):
        _fratton(st["fratton"])
    if st.has("pns"):
        _pns(st["pns"])
    if st.has("harbour"):
        _harbour(st["harbour"])
    for k in ["hilsea", "cosham"]:
        if st.has(k):
            _halt(st[k])
    rw.flush()


func _materials() -> void:
    var m: Dictionary = rw.mats
    m["plat_top"] = wb._weathered(Color(0.5, 0.5, 0.52), "asphalt_06", 0.85, 1.0)
    m["plat_side"] = wb._weathered(Color(0.8, 0.66, 0.6), "red_bricks_04", 0.9, 1.0)
    m["edge"] = wb._weathered(Color(0.86, 0.85, 0.8), "concrete_pavement", 0.85, 0.8)
    m["tactile"] = wb._weathered(Color(0.85, 0.72, 0.5), "", 0.8, 0.8)
    m["floor"] = wb._weathered(Color(0.78, 0.76, 0.72), "concrete_pavement", 0.6, 0.6)
    m["render"] = wb._weathered(Color(0.93, 0.92, 0.88), "plastered_wall_02", 0.9, 1.0)
    var gs: StandardMaterial3D = rw._std(Color(0.3, 0.38, 0.42, 0.45), 0.05, 0.5)
    gs.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
    gs.cull_mode = BaseMaterial3D.CULL_DISABLED
    m["glass"] = gs
    var gl: StandardMaterial3D = rw._std(Color(0.75, 0.82, 0.85, 0.35), 0.05, 0.2, 0.0)
    gl.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
    gl.emission_enabled = true
    gl.emission = Color(1.0, 0.85, 0.6)
    gl.emission_energy_multiplier = 0.12
    m["glass_lit"] = gl
    m["lining"] = wb._weathered(Color(0.9, 0.88, 0.82), "plastered_wall_02", 0.8, 0.2)
    var so: StandardMaterial3D = rw._std(Color(0.82, 0.84, 0.85), 0.8, 0.0)
    so.emission_enabled = true
    so.emission = Color(0.55, 0.57, 0.6)
    so.emission_energy_multiplier = 0.35     # stands in for light bounced up off the platform
    m["soffit"] = so
    m["ceiling"] = rw._std(Color(0.7, 0.7, 0.68), 0.95, 0.0)
    m["dark"] = rw._std(Color(0.08, 0.09, 0.1), 0.5, 0.3)
    m["navy"] = rw._std(Color(0.06, 0.12, 0.28), 0.6, 0.0)
    m["teal"] = rw._std(Color(0.05, 0.32, 0.36), 0.6, 0.0)
    m["counter"] = rw._std(Color(0.55, 0.38, 0.22), 0.6, 0.0)
    m["shelf"] = rw._std(Color(0.85, 0.85, 0.83), 0.5, 0.1)
    m["screen"] = rw._std(Color(0.35, 0.55, 0.85), 0.3, 0.0, 1.2)
    m["lamp_head"] = rw._std(Color(1.0, 0.96, 0.85), 0.3, 0.0, 2.5)
    m["ceiling_light"] = rw._std(Color(1.0, 0.98, 0.92), 0.3, 0.0, 1.8)
    m["paddle"] = rw._std(Color(0.8, 0.1, 0.1), 0.3, 0.0, 0.2)
    m["green"] = rw._std(Color(0.1, 0.45, 0.2), 0.6, 0.0)
    m["bench"] = rw._std(Color(0.25, 0.3, 0.32), 0.5, 0.6)
    m["product_a"] = rw._std(Color(0.8, 0.2, 0.15), 0.6, 0.0)
    m["product_b"] = rw._std(Color(0.95, 0.8, 0.2), 0.6, 0.0)
    m["product_c"] = rw._std(Color(0.2, 0.4, 0.8), 0.6, 0.0)
    m["fridge"] = rw._std(Color(0.8, 0.92, 1.0), 0.2, 0.0, 0.8)
    m["tile_wall"] = rw._std(Color(0.88, 0.9, 0.9), 0.3, 0.0)
    m["cubicle"] = rw._std(Color(0.3, 0.38, 0.45), 0.6, 0.0)
    m["poster"] = rw._std(Color(0.85, 0.75, 0.55), 0.7, 0.0)


# ================================================================ helpers

func _pts2(flat: Array) -> PackedVector2Array:
    var out := PackedVector2Array()
    for i in range(0, flat.size() - 1, 2):
        out.append(Vector2(float(flat[i]), float(flat[i + 1])))
    return out


func _v3(p: Vector2, y: float) -> Vector3:
    return Vector3(p.x, y, p.y)


## A box in frame f (local position and size; local x across, z along).
func bx(f: Transform3D, pos: Vector3, size: Vector3, mat: String, collide := false, vis := 260.0) -> void:
    rw.box_xf(mat, Transform3D(f.basis, f * pos), size, vis, collide)


func label(f: Transform3D, pos: Vector3, text: String, facing_yaw: float, color := Color.WHITE, px := 0.006, size := 64, outline := 0) -> Label3D:
    var l := Label3D.new()
    l.text = text
    l.font_size = size
    l.pixel_size = px
    l.outline_size = outline
    l.modulate = color
    l.double_sided = false
    var w := f * pos
    l.position = w
    l.rotation.y = f.basis.get_euler().y + facing_yaw
    l.visibility_range_end = 120.0
    root.add_child(l)
    return l


## Frame for a platform's long axis: origin at its middle on top, +z along it.
func _axis_frame(p: Dictionary) -> Transform3D:
    var ax: Array = p["axis"]
    return Transform3D(Basis(UP, float(ax[2])), Vector3(float(ax[0]), float(p["top"]), float(ax[1])))


func _inside(poly: PackedVector2Array, q: Vector3, margin := 0.0) -> bool:
    var p2 := Vector2(q.x, q.z)
    if not Geometry2D.is_point_in_polygon(p2, poly):
        return false
    if margin <= 0.0:
        return true
    for i in range(poly.size()):
        var a := poly[i]
        var b := poly[(i + 1) % poly.size()]
        if Geometry2D.get_closest_point_to_segment(p2, a, b).distance_to(p2) < margin:
            return false
    return true


func _near_span(q: Vector3, r: float) -> bool:
    for s in data["spans"]:
        if Vector2(q.x - float(s["pos"][0]), q.z - float(s["pos"][1])).length() < r + float(s["width"]) * 0.5:
            return true
    return false


func _platform_by_ref(station: String, ref: String) -> Dictionary:
    for p in data["platforms"]:
        if p["station"] == station and (p["ref"] == ref or ref in String(p["ref"]).split(";")):
            return p
    return {}


# ================================================================ platforms

func _platform(p: Dictionary) -> void:
    var poly := _pts2(p["poly"])
    if poly.size() < 3:
        return
    var top: float = p["top"]
    var gy: float = wb._pave_h
    var elevated := top > 3.0
    var bottom := top - 0.9 if elevated else gy - 0.02
    var cw := Geometry2D.is_polygon_clockwise(poly)
    # Top surface.
    var idx := Geometry2D.triangulate_polygon(poly)
    for i in range(0, idx.size(), 3):
        var a := _v3(poly[idx[i]], top)
        var b := _v3(poly[idx[i + 1]], top)
        var c := _v3(poly[idx[i + 2]], top)
        if (b - a).cross(c - a).y < 0.0:
            rw.tri("plat_top", a, c, b, true, 600.0)
            if elevated:
                rw.tri("plat_side", Vector3(a.x, bottom, a.z), Vector3(b.x, bottom, b.z), Vector3(c.x, bottom, c.z), false, 600.0)
        else:
            rw.tri("plat_top", a, b, c, true, 600.0)
            if elevated:
                rw.tri("plat_side", Vector3(a.x, bottom, a.z), Vector3(c.x, bottom, c.z), Vector3(b.x, bottom, b.z), false, 600.0)
    # Sides, facing out.
    for i in range(poly.size()):
        var a := poly[i]
        var b := poly[(i + 1) % poly.size()]
        if a.distance_to(b) < 0.05:
            continue
        var A := _v3(a, bottom)
        var B := _v3(b, bottom)
        var d := Vector3(b.x - a.x, 0, b.y - a.y).normalized()
        var right := d.cross(UP)
        var mid := (a + b) * 0.5 + Vector2(right.x, right.z) * 0.05
        var out_is_right := not Geometry2D.is_point_in_polygon(mid, poly)
        if out_is_right:
            rw.quad("plat_side", A, B, B + UP * (top - bottom), A + UP * (top - bottom), true, 600.0)
        else:
            rw.quad("plat_side", B, A, A + UP * (top - bottom), B + UP * (top - bottom), true, 600.0)
    # Piers under the raised ones (not where a road runs under).
    if elevated:
        var f := _axis_frame(p)
        var L: float = p["axis"][3]
        var W: float = p["axis"][4]
        var t := -L * 0.5 + 3.0
        while t < L * 0.5 - 2.0:
            for x in [-W * 0.3, 0.0, W * 0.3]:
                var q: Vector3 = f * Vector3(x, 0, t)
                if _inside(poly, q, 0.8) and not _near_span(q, 2.5):
                    rw.box_at("brick", Vector3(q.x, (gy + bottom) * 0.5, q.z), Vector3(0.9, bottom - gy, 0.9), float(p["axis"][2]), 600.0, true)
            t += 7.5
    # Edges that face a track: coping, tactile paving, yellow line.
    for e in p["edges"]:
        var pts := _pts2(e)
        for i in range(pts.size() - 1):
            var a := pts[i]
            var b := pts[i + 1]
            if a.distance_to(b) < 0.05:
                continue
            var d := Vector3(b.x - a.x, 0, b.y - a.y).normalized()
            var r := d.cross(UP)
            var inward := r if Geometry2D.is_point_in_polygon((a + b) * 0.5 + Vector2(r.x, r.z) * 0.6, poly) else -r
            var A := _v3(a, top)
            var B := _v3(b, top)
            _strip("edge", A, B, inward, 0.0, 0.55, 0.012)
            _strip("tactile", A, B, inward, 0.55, 0.95, 0.016)
            _strip("yellow", A, B, inward, 1.25, 1.35, 0.014)
            # The coping's lip over the track side.
            rw.quad("edge", A - inward * 0.04 + UP * 0.012, B - inward * 0.04 + UP * 0.012, B - inward * 0.04 + UP * -0.25, A - inward * 0.04 + UP * -0.25, false, 300.0) if inward == r else \
                rw.quad("edge", B - inward * 0.04 + UP * 0.012, A - inward * 0.04 + UP * 0.012, A - inward * 0.04 + UP * -0.25, B - inward * 0.04 + UP * -0.25, false, 300.0)
    _back_fence(p, poly, top)
    _furnish(p, poly)


## Palisade along the long sides of a platform that don't face a track (the
## back of a side platform), so it doesn't open straight onto a car park or
## a six-metre drop. The ends stay open for the ramps, stairs and concourses.
func _back_fence(p: Dictionary, poly: PackedVector2Array, top: float) -> void:
    var segs: Array = []
    for e in p["edges"]:
        var pts := _pts2(e)
        for i in range(pts.size() - 1):
            segs.append([pts[i], pts[i + 1]])
    var yaw: float = p["axis"][2]
    var axis := Vector2(sin(yaw), cos(yaw))
    var u := 0.0
    for i in range(poly.size()):
        var a := poly[i]
        var b := poly[(i + 1) % poly.size()]
        var L := a.distance_to(b)
        if L < 0.5 or absf((b - a).normalized().dot(axis)) < 0.85:
            continue
        var faces_track := false
        for k in 5:
            var q := a.lerp(b, (k + 0.5) / 5.0)
            for sg in segs:
                if Geometry2D.get_closest_point_to_segment(q, sg[0], sg[1]).distance_to(q) < 1.2:
                    faces_track = true
                    break
            if faces_track:
                break
        if faces_track:
            continue
        # Pull it 0.15 m in from the edge.
        var d := (b - a) / L
        var r := Vector2(-d.y, d.x)
        if not Geometry2D.is_point_in_polygon((a + b) * 0.5 + r * 0.3, poly):
            r = -r
        var A := _v3(a + r * 0.15, top)
        var B := _v3(b + r * 0.15, top)
        var hgt := 1.6
        var uvs := PackedVector2Array([Vector2(u, 1.0), Vector2(u + L, 1.0), Vector2(u + L, 0.0), Vector2(u, 0.0)])
        rw.quad("fence", A, B, B + UP * hgt, A + UP * hgt, true, 300.0, uvs, true)
        u += L
        var k2 := 0.0
        while k2 <= L:
            rw.box_at("fence_post", A + Vector3(d.x, 0, d.y) * k2 + UP * (hgt * 0.5), Vector3(0.08, hgt, 0.08), atan2(d.x, d.y), 200.0)
            k2 += 2.75


## A flat strip on the platform, from `from` to `to` metres in from the edge a-b.
func _strip(mat: String, a: Vector3, b: Vector3, inward: Vector3, from: float, to: float, lift: float) -> void:
    var a0 := a + inward * from + UP * lift
    var b0 := b + inward * from + UP * lift
    var a1 := a + inward * to + UP * lift
    var b1 := b + inward * to + UP * lift
    var n := (b0 - a0).cross(a1 - a0)
    if n.y > 0.0:
        rw.quad(mat, a0, b0, b1, a1, false, 250.0, PackedVector2Array(), false)
    else:
        rw.quad(mat, a0, a1, b1, b0, false, 250.0, PackedVector2Array(), false)


## Lamps, benches, bins, running-in boards, a departure board, a canopy.
func _furnish(p: Dictionary, poly: PackedVector2Array) -> void:
    var f := _axis_frame(p)
    var L: float = p["axis"][3]
    var st: String = p["station"] if p["station"] != null else ""
    var name := ""
    if data["stations"].has(st):
        name = data["stations"][st]["name"]
    var yaw: float = p["axis"][2]
    var k := 0
    var t := -L * 0.5 + 5.0
    var board_done := false
    var big := st in ["harbour", "pns", "fratton"]
    while t < L * 0.5 - 4.0:
        var q := f * Vector3(0, 0, t)
        if _inside(poly, q, 1.6):
            # Lamp post: tall, with a cowl over a lit panel.
            var lp := q + (f.basis * Vector3(0, 0, 0))
            rw.cyl_at("girder", lp + UP * 2.6, 0.07, 5.2, 300.0)
            rw.box_at("girder", lp + UP * 5.25, Vector3(0.5, 0.12, 0.9), yaw, 300.0)
            rw.box_at("lamp_head", lp + UP * 5.17, Vector3(0.4, 0.04, 0.8), yaw, 300.0)
            if k % 3 == 1:
                _bench(f, Vector3(0, 0, t + 3.5), yaw)
                rw.box_at("dark", f * Vector3(0, 0.5, t + 6.0), Vector3(0.45, 1.0, 0.45), yaw, 150.0, true)
            if k % 4 == 2 and name != "":
                _name_board(f, Vector3(0, 0, t + 5.5), name)
            if not board_done and t > -L * 0.12:
                _departure_board(f, Vector3(0, 0, t + 2.0), st, p["ref"])
                board_done = true
            k += 1
        t += 12.0
    if p.get("shelter", false) or big:
        var cl := L * (0.45 if big else 0.18)
        var W := minf(float(p["axis"][4]) - 2.2, 7.5 if big else 2.4)
        if W > 1.5:
            _canopy(f, cl, W, 3.3 if big else 2.4, poly, big)


func _bench(f: Transform3D, pos: Vector3, yaw: float) -> void:
    var q := f * pos
    rw.box_at("bench", q + UP * 0.45, Vector3(0.45, 0.06, 1.8), yaw, 120.0, true)
    rw.box_at("bench", q + UP * 0.75 + (f.basis * Vector3(0.2, 0, 0)), Vector3(0.06, 0.55, 1.8), yaw, 120.0)
    for s: float in [-0.8, 0.8]:
        rw.box_at("dark", q + UP * 0.22 + (f.basis * Vector3(0, 0, s)), Vector3(0.4, 0.44, 0.06), yaw, 120.0)


## Running-in board: the station's name in white on navy, on two legs.
func _name_board(f: Transform3D, pos: Vector3, name: String) -> void:
    var w := maxf(2.4, name.length() * 0.22 + 0.6)
    for s: float in [-1.0, 1.0]:
        bx(f, pos + Vector3(0, 1.25, s * (w * 0.5 - 0.15)), Vector3(0.08, 2.5, 0.08), "dark", false, 200.0)
    bx(f, pos + Vector3(0, 2.15, 0), Vector3(0.1, 0.6, w), "navy", false, 200.0)
    for s: float in [-1.0, 1.0]:
        label(f, pos + Vector3(s * 0.056, 2.15, 0), name, PI * 0.5 * s, Color.WHITE, 0.0045, 96)


## Dot-matrix departure board: amber on black, both faces.
func _departure_board(f: Transform3D, pos: Vector3, st: String, ref) -> void:
    bx(f, pos + Vector3(0, 1.4, 0), Vector3(0.12, 2.8, 0.12), "dark", false, 200.0)
    bx(f, pos + Vector3(0, 2.85, 0), Vector3(0.16, 0.62, 1.7), "dark", false, 200.0)
    var plat := String(ref).split(";")[0] if ref != null else ""
    for s: float in [-1.0, 1.0]:
        var l := label(f, pos + Vector3(s * 0.085, 2.85, 0), "", PI * 0.5 * s, Color(1.0, 0.68, 0.1), 0.0032, 64)
        l.font_size = 34
        l.horizontal_alignment = HORIZONTAL_ALIGNMENT_LEFT
        # Width only counts with wrapping on: without it the text would start
        # at the middle of the board.
        l.width = 500.0
        l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        l.text = "Platform %s\nPlease check the\nscreens" % plat if plat != "" else "Please check the screens"
        boards.append({"station": st, "platform": plat, "label": l})


## Platform canopy down the middle: columns, a pitched roof, a valance.
func _canopy(f: Transform3D, L: float, W: float, h: float, poly: PackedVector2Array, big: bool) -> void:
    # Columns down the middle of the covered stretch (most of a big station's
    # platform, under half a halt's); the roof only spans the columns.
    var cover := L
    var t := -cover * 0.5
    var step := 6.0
    var t0 := INF
    var t1 := -INF
    while t <= cover * 0.5 + 0.01:
        var q := f * Vector3(0, 0, t)
        if _inside(poly, q, 1.2):
            bx(f, Vector3(0, h * 0.5, t), Vector3(0.22, h, 0.22), "green", true, 400.0)
            bx(f, Vector3(0, h - 0.25, t), Vector3(W, 0.14, 0.14), "green", false, 400.0)
            t0 = minf(t0, t - 3.0)
            t1 = maxf(t1, t + 3.0)
        t += step
    if t0 == INF:
        return
    var m := "coping" if big else "steel"
    for s: float in [-1.0, 1.0]:
        var a := f * Vector3(0, h + 0.35, t0)
        var b := f * Vector3(0, h + 0.35, t1)
        var e0 := f * Vector3(s * W * 0.5, h - 0.05, t0)
        var e1 := f * Vector3(s * W * 0.5, h - 0.05, t1)
        # quad()'s front is (b-a)x(c-a): roof up, soffit down.
        if s > 0.0:
            rw.quad(m, a, b, e1, e0, false, 700.0)
            rw.quad("soffit", a + UP * -0.08, e0 + UP * -0.08, e1 + UP * -0.08, b + UP * -0.08, false, 700.0)
        else:
            rw.quad(m, a, e0, e1, b, false, 700.0)
            rw.quad("soffit", a + UP * -0.08, b + UP * -0.08, e1 + UP * -0.08, e0 + UP * -0.08, false, 700.0)
        # Valance boards along the eaves.
        bx(f, Vector3(s * W * 0.5, h - 0.25, (t0 + t1) * 0.5), Vector3(0.04, 0.45, t1 - t0), "white", false, 400.0)
    # Strip lights under the ridge.
    var k := t0 + 3.0
    while k < t1 - 2.0:
        bx(f, Vector3(0, h + 0.1, k), Vector3(0.18, 0.06, 1.4), "ceiling_light", false, 150.0)
        k += 6.0


# ================================================================ halls

## A walkable building in frame f (origin: floor centre; x across, z along):
## brick or render walls with windows, doors where asked, a flat roof, ceiling
## lights and one real light. doors: Array of [side, offset, width] where side is
## "x+", "x-", "z+", "z-" and offset is along that wall from its middle.
func hall(f: Transform3D, W: float, L: float, H: float, doors: Array, wall := "brick", lit := true) -> void:
    bx(f, Vector3(0, -0.1, 0), Vector3(W, 0.24, L), "floor", true, 400.0)
    var sides := {
        "x+": [Vector3(W * 0.5, 0, 0), Vector3(0, 0, 1), L],
        "x-": [Vector3(-W * 0.5, 0, 0), Vector3(0, 0, -1), L],
        "z+": [Vector3(0, 0, L * 0.5), Vector3(-1, 0, 0), W],
        "z-": [Vector3(0, 0, -L * 0.5), Vector3(1, 0, 0), W],
    }
    for key in sides:
        var c: Vector3 = sides[key][0]
        var along: Vector3 = sides[key][1]
        var S: float = sides[key][2]
        var ops: Array = []
        for d in doors:
            if d[0] == key:
                ops.append([float(d[1]) - float(d[2]) * 0.5, float(d[1]) + float(d[2]) * 0.5])
        ops.sort_custom(func(a, b): return a[0] < b[0])
        var cur := -S * 0.5
        var pieces: Array = []
        for o in ops:
            if o[0] > cur:
                pieces.append([cur, o[0], false])
            pieces.append([o[0], o[1], true])
            cur = o[1]
        if cur < S * 0.5:
            pieces.append([cur, S * 0.5, false])
        var thick := 0.3
        var out := c.normalized() if c.length() > 0.0 else Vector3.ZERO
        for pc in pieces:
            var a: float = pc[0]
            var b: float = pc[1]
            var len := b - a
            if len < 0.02:
                continue
            var mid: Vector3 = c + along * ((a + b) * 0.5)
            var sz := Vector3(thick, 0, len) if absf(along.z) > 0.5 else Vector3(len, 0, thick)
            if pc[2]:
                # Door: lintel above, open below.
                _wall(f, mid, sz, 2.6, H, wall, out)
                bx(f, mid + UP * 2.6 + out * 0.2, Vector3(maxf(sz.x, 0.5) if absf(along.z) > 0.5 else len, 0.12, maxf(sz.z, 0.5) if absf(along.x) > 0.5 else len), "dark", false, 200.0)
            elif len > 3.2:
                _wall(f, mid, sz, 0.0, 1.0, wall, out)
                _wall(f, mid, sz, 2.7, H, wall, out)
                bx(f, mid + UP * 1.85, Vector3(sz.x * 0.4 if sz.x < 1.0 else sz.x, 1.7, sz.z * 0.4 if sz.z < 1.0 else sz.z), "glass_lit" if lit else "glass", true, 500.0)
                # Mullions every 1.5 m, standing proud of the glass on both faces.
                var nm := int(len / 1.5)
                for k in range(1, nm):
                    var mp: Vector3 = c + along * (a + len * k / nm) + UP * 1.85
                    bx(f, mp, Vector3(thick + 0.08, 1.7, 0.08) if absf(along.z) > 0.5 else Vector3(0.08, 1.7, thick + 0.08), "steel", false, 150.0)
            else:
                _wall(f, mid, sz, 0.0, H, wall, out)
    # Roof with a fascia; ceiling with light panels.
    bx(f, Vector3(0, H + 0.15, 0), Vector3(W + 0.5, 0.3, L + 0.5), "coping", true, 800.0)
    for e: float in [-1.0, 1.0]:
        bx(f, Vector3(e * (W * 0.5 + 0.3), H + 0.35, 0), Vector3(0.12, 0.7, L + 0.72), "navy", false, 800.0)
        bx(f, Vector3(0, H + 0.35, e * (L * 0.5 + 0.3)), Vector3(W + 0.72, 0.7, 0.12), "navy", false, 800.0)
    var nx := maxi(1, int(W / 5.0))
    var nz := maxi(1, int(L / 5.0))
    for i in range(nx):
        for j in range(nz):
            bx(f, Vector3(-W * 0.5 + W * (i + 0.5) / nx, H - 0.03, -L * 0.5 + L * (j + 0.5) / nz), Vector3(1.2, 0.04, 1.2), "ceiling_light", false, 120.0)
    # Suspended ceiling, pale, just under the roof slab.
    bx(f, Vector3(0, H - 0.08, 0), Vector3(W - 0.3, 0.06, L - 0.3), "ceiling", false, 300.0)
    if lit:
        # A light every ~11 m each way: one lamp can't fill a big hall.
        var lx := maxi(1, int(round(W / 11.0)))
        var lz := maxi(1, int(round(L / 11.0)))
        for i in range(lx):
            for j in range(lz):
                var light := OmniLight3D.new()
                light.position = f * Vector3(-W * 0.5 + W * (i + 0.5) / lx, H - 0.7, -L * 0.5 + L * (j + 0.5) / lz)
                light.omni_range = maxf(W / lx, L / lz) * 1.1 + 2.0
                light.omni_attenuation = 0.7
                light.light_energy = 1.1
                light.light_color = Color(1.0, 0.95, 0.86)
                light.shadow_enabled = false
                light.distance_fade_enabled = true
                light.distance_fade_begin = 60.0
                light.distance_fade_length = 20.0
                root.add_child(light)


## One solid run of hall wall from y0 to y1, its outside in the wall material and
## a pale painted lining on the inside face (so halls aren't brick caves).
func _wall(f: Transform3D, mid: Vector3, sz: Vector3, y0: float, y1: float, wall: String, out: Vector3) -> void:
    bx(f, mid + UP * ((y0 + y1) * 0.5), Vector3(sz.x, y1 - y0, sz.z), wall, true, 500.0)
    var t := Vector3(0.02, 0, 0) if sz.x < sz.z else Vector3(0, 0, 0.02)
    var lin := Vector3(t.x if t.x > 0.0 else sz.x, y1 - y0, t.z if t.z > 0.0 else sz.z)
    bx(f, mid - out * (0.16) + UP * ((y0 + y1) * 0.5), lin, "lining", false, 200.0)


## Ticket office: a counter with glass screens and two windows, the office behind.
func ticket_office(f: Transform3D, pos: Vector3, w: float) -> void:
    bx(f, pos + Vector3(0, 0.55, 0), Vector3(0.7, 1.1, w), "counter", true)
    bx(f, pos + Vector3(-0.05, 1.75, 0), Vector3(0.03, 1.3, w), "glass", true)
    bx(f, pos + Vector3(0, 2.55, 0), Vector3(0.5, 0.3, w + 0.2), "navy")
    label(f, pos + Vector3(0.26, 2.55, 0), "Tickets & Travel Centre", PI * 0.5, Color.WHITE, 0.004, 64)
    for s: float in [-0.25, 0.25]:
        bx(f, pos + Vector3(0.36, 1.15, s * w), Vector3(0.05, 0.08, 0.35), "dark")
    # Staff side: desks and a screen.
    bx(f, pos + Vector3(-1.2, 0.4, 0), Vector3(0.8, 0.8, w * 0.8), "shelf", true)
    bx(f, pos + Vector3(-1.2, 1.0, w * 0.2), Vector3(0.05, 0.35, 0.5), "screen")


func ticket_machines(f: Transform3D, pos: Vector3, n: int) -> void:
    for i in range(n):
        var q := pos + Vector3(0, 0, (i - (n - 1) * 0.5) * 1.0)
        bx(f, q + Vector3(0, 0.9, 0), Vector3(0.55, 1.8, 0.8), "teal", true)
        bx(f, q + Vector3(0.29, 1.3, 0), Vector3(0.02, 0.45, 0.5), "screen")
        bx(f, q + Vector3(0.29, 0.95, 0), Vector3(0.04, 0.12, 0.4), "dark")
    label(f, pos + Vector3(0.3, 2.05, 0), "Tickets", PI * 0.5, Color.WHITE, 0.004, 64)


## Ticket gates across the hall: cabinets with paddles between, one wide gate.
## local x of the line; runs across z from -span/2 to span/2.
func gateline(f: Transform3D, x: float, span: float, st: String, max_gates := 8) -> void:
    # A bank of gates in the middle (the first lane is the wide one), glass
    # barrier from each end of the bank to the walls.
    var n := mini(max_gates, int((span - 1.2) / 0.9))
    var bank := 0.28 + 1.2 + (n - 1) * 0.9
    var z := -bank * 0.5
    var z0 := z
    for i in range(n):
        bx(f, Vector3(x, 0.5, z), Vector3(1.6, 1.0, 0.28), "dark", true)
        bx(f, Vector3(x + 0.81, 0.85, z), Vector3(0.02, 0.1, 0.18), "screen")
        bx(f, Vector3(x - 0.81, 0.85, z), Vector3(0.02, 0.1, 0.18), "screen")
        var gap := 1.2 if i == 0 else 0.62
        bx(f, Vector3(x, 0.75, z + 0.14 + gap * 0.25), Vector3(0.06, 0.6, gap * 0.48), "paddle")
        bx(f, Vector3(x, 0.75, z + 0.14 + gap * 0.75), Vector3(0.06, 0.6, gap * 0.48), "paddle")
        z += 0.28 + gap
    bx(f, Vector3(x, 0.5, z), Vector3(1.6, 1.0, 0.28), "dark", true)
    var z1 := z + 0.14
    z0 -= 0.14
    for e in [[-span * 0.5, z0], [z1, span * 0.5]]:
        var a: float = e[0]
        var b: float = e[1]
        if b - a < 0.1:
            continue
        bx(f, Vector3(x, 0.6, (a + b) * 0.5), Vector3(0.03, 1.2, b - a), "glass", true)
        bx(f, Vector3(x, 1.22, (a + b) * 0.5), Vector3(0.06, 0.05, b - a), "steel")
        var k := a
        while k <= b + 0.01:
            bx(f, Vector3(x, 0.62, k), Vector3(0.06, 1.24, 0.06), "steel")
            k += 1.5
    gates.append({"station": st, "xf": f * Transform3D(Basis(), Vector3(x, 0, 0)), "span": span, "bank": [z0, z1]})


## A kiosk shop: counter, shelves, a lit fridge, its name over the top.
func shop(f: Transform3D, pos: Vector3, w: float, d: float, name: String) -> void:
    bx(f, pos + Vector3(d * 0.5 - 0.4, 0.5, -w * 0.25), Vector3(0.7, 1.0, w * 0.45), "counter", true)
    for i in range(3):
        var z := -w * 0.5 + 0.5 + i * (w - 1.0) / 2.0
        bx(f, pos + Vector3(-d * 0.5 + 0.35, 0.9, z), Vector3(0.5, 1.8, 0.9), "shelf", true)
        for k in range(4):
            bx(f, pos + Vector3(-d * 0.5 + 0.62, 0.35 + k * 0.42, z), Vector3(0.05, 0.22, 0.8), ["product_a", "product_b", "product_c", "product_a"][(k + i) % 4])
    bx(f, pos + Vector3(0, 1.0, w * 0.5 - 0.45), Vector3(d * 0.6, 2.0, 0.7), "fridge", true)
    bx(f, pos + Vector3(d * 0.5, 2.7, 0), Vector3(0.12, 0.45, w), "teal")
    label(f, pos + Vector3(d * 0.5 + 0.07, 2.7, 0), name, PI * 0.5, Color.WHITE, 0.005, 64)


## Toilets: two rooms behind a partition, cubicles and basins.
func toilets(f: Transform3D, pos: Vector3, w: float, d: float) -> void:
    # pos: centre of the block; the doors face +x.
    bx(f, pos + Vector3(d * 0.5, 1.4, -w * 0.25 - 0.5), Vector3(0.15, 2.8, w * 0.5 - 1.0), "tile_wall", true)
    bx(f, pos + Vector3(d * 0.5, 1.4, w * 0.25 + 0.5), Vector3(0.15, 2.8, w * 0.5 - 1.0), "tile_wall", true)
    bx(f, pos + Vector3(d * 0.5, 1.4, 0), Vector3(0.15, 2.8, 0.2), "tile_wall", true)
    bx(f, pos + Vector3(0, 1.4, 0), Vector3(d, 2.8, 0.12), "tile_wall", true)
    for s: float in [-1.0, 1.0]:
        var zc := s * w * 0.25
        for i in range(2):
            bx(f, pos + Vector3(-d * 0.5 + 0.8, 1.0, zc + (i - 0.5) * 1.1), Vector3(1.4, 2.0, 0.05), "cubicle", true)
        bx(f, pos + Vector3(d * 0.5 - 0.6, 0.85, zc + s * 0.8), Vector3(0.45, 0.1, 1.2), "white", true)
        label(f, pos + Vector3(d * 0.5 + 0.09, 2.3, zc - s * 0.0), "Ladies" if s < 0.0 else "Gents", PI * 0.5, Color.WHITE, 0.004, 64)
    label(f, pos + Vector3(d * 0.5 + 0.09, 2.65, 0), "Toilets", PI * 0.5, Color(0.9, 0.9, 0.9), 0.004, 64)


func waiting_room(f: Transform3D, pos: Vector3, w: float) -> void:
    for i in range(int(w / 2.2)):
        var z := -w * 0.5 + 1.1 + i * 2.2
        rw.box_at("bench", f * (pos + Vector3(0, 0.45, z)), Vector3(0.45, 0.06, 1.8), f.basis.get_euler().y, 120.0, true)
        rw.box_at("bench", f * (pos + Vector3(-0.22, 0.75, z)), Vector3(0.06, 0.55, 1.8), f.basis.get_euler().y, 120.0)
    label(f, pos + Vector3(0.6, 2.4, 0), "Waiting Room", PI * 0.5, Color.WHITE, 0.004, 64)


## Departure screens on a wall: a row of TVs, filled in by phase 3.
func screens(f: Transform3D, pos: Vector3, n: int, st: String) -> void:
    for i in range(n):
        var q := pos + Vector3(0, 0, (i - (n - 1) * 0.5) * 1.15)
        bx(f, q, Vector3(0.08, 0.62, 1.05), "dark")
        var l := label(f, q + Vector3(0.045, 0, 0), "", PI * 0.5, Color(1.0, 0.95, 0.6), 0.0022, 48)
        l.horizontal_alignment = HORIZONTAL_ALIGNMENT_LEFT
        l.width = 440.0
        l.font_size = 30
        l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        l.text = "Departures\n--:--  ---\n--:--  ---"
        boards.append({"station": st, "platform": "", "label": l})


func posters(f: Transform3D, pos: Vector3, n: int) -> void:
    for i in range(n):
        bx(f, pos + Vector3(0, 1.6, (i - (n - 1) * 0.5) * 1.6), Vector3(0.03, 1.5, 1.0), ["poster", "product_c", "teal"][i % 3], false, 80.0)


## Stairs between two levels, running along +dir from `bottom` (Vector3 floor)
## up to height top_y. Returns the top landing point.
func up_stairs(bottom: Vector3, dir: Vector3, top_y: float, width: float) -> Vector3:
    var rise := top_y - bottom.y
    var run := rise / 0.17 * 0.29
    var top := bottom + dir * run
    top.y = top_y
    rw.stairs(top, -dir, bottom.y, width)
    return top


# ================================================================ Fratton

## Fratton: platform 1 on the south side, the 2/3 island with its canopy, the
## covered footbridge from the island north over the line to the booking hall on
## the street, and a second footbridge from platform 1 to the island.
func _fratton(s: Dictionary) -> void:
    var fbs: Array = s["footbridges"]
    var island := _platform_by_ref("fratton", "2")
    var p1 := _platform_by_ref("fratton", "1")
    for fi in fbs:
        var pts := _pts2(data["footbridges"][fi]["p"])
        var top: float = data["footbridges"][fi]["top"]
        if pts[0].distance_to(pts[pts.size() - 1]) > 30.0:
            _station_footbridge(pts, top, island, null, "fratton")
        else:
            _station_footbridge(pts, top, p1, island, "fratton")
    # Booking hall at the north foot of the main footbridge.
    var main_fb := _pts2(data["footbridges"][fbs[0]]["p"]) if fbs.size() > 0 else PackedVector2Array()
    for fi in fbs:
        var pts := _pts2(data["footbridges"][fi]["p"])
        if pts[0].distance_to(pts[pts.size() - 1]) > 30.0:
            main_fb = pts
    if main_fb.size() >= 2:
        var north := main_fb[main_fb.size() - 1] if main_fb[main_fb.size() - 1].y < main_fb[0].y else main_fb[0]
        var prev := main_fb[main_fb.size() - 2] if north == main_fb[main_fb.size() - 1] else main_fb[1]
        var dir := Vector3(north.x - prev.x, 0, north.y - prev.y).normalized()
        var stair_run: float = (5.55 - float(wb._pave_h)) / 0.17 * 0.29
        var foot: Vector3 = Vector3(north.x, float(wb._pave_h), north.y) + dir * (stair_run + 1.5)
        var yaw := atan2(dir.x, dir.z)
        var f := Transform3D(Basis(UP, yaw), foot + dir * 7.0)
        # Hall: 14 m across, 11 m deep; doors front (to the footbridge stairs) and back (the street).
        hall(f, 14.0, 11.0, 4.2, [["z-", 0.0, 3.0], ["z+", -3.0, 2.4], ["z+", 3.5, 2.4]], "brick")
        ticket_office(f * Transform3D(Basis(UP, PI * 0.5), Vector3(0, 0, 0)), Vector3(-4.6, 0, -3.0), 5.0)
        ticket_machines(f, Vector3(-6.4, 0, -3.5), 2)
        gateline(f * Transform3D(Basis(UP, PI * 0.5), Vector3.ZERO), 2.4, 14.0, "fratton", 5)
        shop(f, Vector3(5.0, 0, 2.5), 4.0, 3.2, "Station News")
        screens(f * Transform3D(Basis(UP, -PI * 0.5), Vector3.ZERO), Vector3(-5.35, 2.6, 0), 2, "fratton")
        bx(f, Vector3(0, 4.8, 5.6), Vector3(9.0, 0.9, 0.15), "navy", false, 400.0)
        label(f, Vector3(0, 4.8, 5.69), "Fratton", 0.0, Color.WHITE, 0.012, 96)
        halls.append({"station": "fratton", "name": "booking hall", "xf": f, "size": Vector3(14, 4.2, 11)})
    # Platform building on the island: waiting room and toilets.
    if not island.is_empty():
        var fa := _axis_frame(island)
        var fb := fa * Transform3D(Basis(), Vector3(0, 0, -18.0))
        hall(fb, 5.0, 16.0, 3.2, [["x+", -4.0, 1.6], ["x-", 4.0, 1.6], ["x+", 5.5, 1.2]], "brick")
        waiting_room(fb, Vector3(-1.6, 0, -4.0), 6.0)
        toilets(fb, Vector3(0.6, 0, 5.0), 5.0, 3.6)


## A station footbridge: covered deck over the tracks, and stairs that turn to
## run along the platform at each end (so they land on it, not off its edge).
func _station_footbridge(pts: PackedVector2Array, top: float, plat_a: Dictionary, plat_b, st: String) -> void:
    var hw := 1.4
    for i in range(pts.size() - 1):
        var a := Vector3(pts[i].x, top, pts[i].y)
        var b := Vector3(pts[i + 1].x, top, pts[i + 1].y)
        var d := b - a
        if d.length() < 0.05:
            continue
        var r := d.normalized().cross(UP)
        rw.quad("concrete", a - r * hw, a + r * hw, b + r * hw, b - r * hw, true, 600.0)
        rw.quad("steel", a - r * hw + UP * -0.5, b - r * hw + UP * -0.5, b + r * hw + UP * -0.5, a + r * hw + UP * -0.5, false, 600.0)
        for s: float in [-1.0, 1.0]:
            var e0 := a + r * (s * hw)
            var e1 := b + r * (s * hw)
            # Steel lower panel (both faces), glazing above (double-sided material).
            rw.quad("steel", e0 + UP * -0.5, e1 + UP * -0.5, e1 + UP * 1.1, e0 + UP * 1.1, true, 600.0)
            rw.quad("steel", e1 + UP * -0.5, e0 + UP * -0.5, e0 + UP * 1.1, e1 + UP * 1.1, false, 300.0)
            rw.quad("glass", e0 + UP * 1.1, e1 + UP * 1.1, e1 + UP * 2.4, e0 + UP * 2.4, true, 600.0)
        rw.quad("steel", a + r * (hw + 0.3) + UP * 2.4, b + r * (hw + 0.3) + UP * 2.4, b - r * (hw + 0.3) + UP * 2.4, a - r * (hw + 0.3) + UP * 2.4, false, 600.0)
        rw.quad("steel", a - r * (hw + 0.3) + UP * 2.38, b - r * (hw + 0.3) + UP * 2.38, b + r * (hw + 0.3) + UP * 2.38, a + r * (hw + 0.3) + UP * 2.38, false, 600.0)
    # Ends: onto a platform, turn and go down along it; otherwise straight down.
    for e: int in [0, 1]:
        var end := pts[0] if e == 0 else pts[pts.size() - 1]
        var nxt := pts[1] if e == 0 else pts[pts.size() - 2]
        var out := Vector3(end.x - nxt.x, 0, end.y - nxt.y).normalized()
        var land := Vector3(end.x, top, end.y)
        var plat: Dictionary = {}
        for cand in [plat_a, plat_b]:
            if cand is Dictionary and not cand.is_empty():
                var poly := _pts2(cand["poly"])
                if Geometry2D.is_point_in_polygon(Vector2(end.x, end.y), poly) or \
                        Geometry2D.is_point_in_polygon(Vector2(end.x, end.y) + Vector2(out.x, out.z) * 2.0, poly):
                    plat = cand
        if plat.is_empty():
            rw.stairs(land, out, wb._pave_h, hw * 2.0)
            continue
        var ax: Vector3 = _axis_frame(plat).basis * Vector3(0, 0, 1)
        # Down the platform, away from its middle... pick the direction with more platform.
        var poly2 := _pts2(plat["poly"])
        var dirs := [ax, -ax]
        var best: Vector3 = ax
        var best_n := -1
        for dd: Vector3 in dirs:
            var n := 0
            for k in range(1, 7):
                if Geometry2D.is_point_in_polygon(Vector2(end.x, end.y) + Vector2(out.x, out.z) * 1.5 + Vector2(dd.x, dd.z) * (k * 2.5), poly2):
                    n += 1
            if n > best_n:
                best_n = n
                best = dd
        # Landing, then the flight.
        var landing := land + out * 1.5
        rw.quad("concrete", landing - best * 1.5 - out * 1.5, landing - best * 1.5 + out * 1.5, landing + best * 1.5 + out * 1.5, landing + best * 1.5 - out * 1.5, true, 400.0) if out.cross(best).y > 0.0 else \
            rw.quad("concrete", landing - best * 1.5 - out * 1.5, landing + best * 1.5 - out * 1.5, landing + best * 1.5 + out * 1.5, landing - best * 1.5 + out * 1.5, true, 400.0)
        rw.box_at("steel", Vector3(landing.x, (wb._pave_h + top) * 0.5, landing.z), Vector3(0.3, top - wb._pave_h, 0.3), 0.0, 400.0, true)
        rw.stairs(landing + best * 1.5, best, float(plat["top"]), hw * 2.0)


# ================================================================ Portsmouth & Southsea

## PNS: the 1866 building on Commercial Road (landmarks.gd draws its front),
## the concourse behind it with the gateline across the ends of the low-level
## platforms 3 and 4, and stairs up to the high-level island (1 and 2) on the
## line to Harbour.
func _pns(s: Dictionary) -> void:
    var hi := _platform_by_ref("pns", "1")
    var p3 := _platform_by_ref("pns", "3")
    var p4 := _platform_by_ref("pns", "4")
    if p3.is_empty() or hi.is_empty():
        return
    # Concourse: from the platform ends westwards to the old building, under the roof.
    var ax3: Vector3 = _axis_frame(p3).basis * Vector3(0, 0, 1)
    if ax3.x < 0.0:
        ax3 = -ax3                 # +x: east, down the low-level platforms
    var yaw := atan2(ax3.x, ax3.z)
    var gy: float = wb._pave_h
    var west_end := Vector3(-446.0, gy, -808.0)
    var c := west_end - ax3 * 9.0 + Vector3(0, 0, -6.0) * 0.0
    var f := Transform3D(Basis(UP, yaw), Vector3(c.x, gy, -820.0))
    # In the frame: z runs east (towards the platforms), x across (north is -x).
    hall(f, 34.0, 18.0, 6.5, [["z+", -6.0, 6.0], ["z+", 6.0, 6.0], ["z-", 8.0, 3.0], ["x+", -4.0, 3.0], ["x-", -5.0, 3.0]], "brick")
    # Gateline across the hall (along x), 5 m short of the platform-side doors.
    gateline(f * Transform3D(Basis(UP, PI * 0.5), Vector3(0, 0, 0)), -5.0, 34.0, "pns", 9)
    var fo := f * Transform3D(Basis(UP, PI), Vector3.ZERO)
    ticket_office(f * Transform3D(Basis(UP, -PI * 0.5), Vector3.ZERO), Vector3(6.5, 0, 9.0), 7.0)
    ticket_machines(f * Transform3D(Basis(UP, -PI * 0.5), Vector3.ZERO), Vector3(6.6, 0, -2.0), 4)
    shop(f * Transform3D(Basis(UP, PI * 0.5), Vector3.ZERO), Vector3(-6.0, 0, -13.0), 5.0, 3.6, "Signal Box Coffee")
    shop(f * Transform3D(Basis(UP, PI * 0.5), Vector3.ZERO), Vector3(-6.0, 0, 13.0), 5.0, 3.6, "Solent News")
    toilets(fo, Vector3(-14.0, 0, 6.5), 6.0, 4.0)
    waiting_room(f, Vector3(14.0, 0, 3.0), 6.0)
    screens(f * Transform3D(Basis(UP, PI * 0.5), Vector3.ZERO), Vector3(-8.85, 3.2, 0), 4, "pns")
    posters(f * Transform3D(Basis(UP, -PI * 0.5), Vector3.ZERO), Vector3(-8.85, 0, -8.0), 4)
    halls.append({"station": "pns", "name": "concourse", "xf": f, "size": Vector3(34, 6.5, 18)})
    # Up to the high level: stairs from the concourse's north door, along the
    # platform, onto a landing bridge onto platform 1/2.
    var hf := _axis_frame(hi)
    var hax: Vector3 = hf.basis * Vector3(0, 0, 1)
    if hax.x > 0.0:
        hax = -hax                 # west
    var hpoly := _pts2(hi["poly"])
    # Walk the high platform's south edge to find where it's nearest the concourse.
    var target := f * Vector3(-17.0, 0, -4.0)
    var best := Vector2(hpoly[0])
    for q in hpoly:
        if q.distance_to(Vector2(target.x, target.z)) < best.distance_to(Vector2(target.x, target.z)):
            best = q
    var foot := Vector3(best.x, gy, best.y) + (Vector3(target.x, 0, target.z) - Vector3(best.x, 0, best.y)).normalized() * 3.0 - hax * 6.0
    var top_pt := up_stairs(foot, hax, float(hi["top"]), 2.6)
    # Bridge from the stair head onto the platform.
    var into := (Vector3(best.x, 0, best.y) - Vector3(foot.x, 0, foot.z))
    into.y = 0.0
    into = into.normalized()
    var tp := top_pt + hax * 1.2
    rw.box_at("concrete", tp + into * 1.6 + UP * -0.15, Vector3(3.4, 0.3, 4.6), atan2(into.x, into.z), 400.0, true)
    for s2: float in [-1.0, 1.0]:
        rw.box_at("steel", tp + into * 1.6 + into.cross(UP) * (s2 * 1.7) + UP * 0.55, Vector3(0.06, 1.1, 4.6), atan2(into.x, into.z), 300.0, true)
    # Lift shaft beside the stairs (glass, for the look of it: take the stairs).
    var lift := foot - hax.cross(UP) * 2.6 + hax * 2.0
    rw.box_at("glass", lift + UP * (float(hi["top"]) + 1.4) * 0.5, Vector3(2.0, float(hi["top"]) + 1.4, 2.0), atan2(hax.x, hax.z), 400.0, true)
    rw.box_at("steel", lift + UP * (float(hi["top"]) + 1.5), Vector3(2.2, 0.2, 2.2), atan2(hax.x, hax.z), 400.0)


# ================================================================ Portsmouth Harbour

## Harbour: out over the water on its pier, everything up at deck level. A
## concourse across the buffer-stop ends, the booking hall on the south side
## where OSM has the entrances, and the walkway down to the Hard.
func _harbour(s: Dictionary) -> void:
    var plats: Array = []
    for i in s["platforms"]:
        plats.append(data["platforms"][i])
    if plats.is_empty():
        return
    var top: float = plats[0]["top"]
    var gy: float = wb._pave_h
    var ax: Vector3 = _axis_frame(plats[0]).basis * Vector3(0, 0, 1)
    if ax.x > 0.0:
        ax = -ax                 # west, towards the buffers
    var yaw := atan2(ax.x, ax.z)
    # Head concourse: a deck across the ends of all the platforms, past the buffers.
    var west := INF
    var zmin := INF
    var zmax := -INF
    for p in plats:
        for q in _pts2(p["poly"]):
            west = minf(west, q.x)
            zmin = minf(zmin, q.y)
            zmax = maxf(zmax, q.y)
    var head := Vector3(west - 7.0, top, (zmin + zmax) * 0.5)
    var f := Transform3D(Basis(UP, yaw), head)
    var span := (zmax - zmin) + 6.0
    # Deck slab on piles, then the hall over it.
    bx(f, Vector3(0, -0.6, 0), Vector3(span, 1.0, 16.0), "concrete", true, 800.0)
    var k := -span * 0.5 + 2.0
    while k < span * 0.5:
        for z in [-6.0, 0.0, 6.0]:
            var q := f * Vector3(k, 0, z)
            rw.cyl_at("concrete", Vector3(q.x, (top - 1.1 - 1.7) * 0.5, q.z), 0.35, top - 1.1 + 1.7, 600.0)
        k += 6.0
    hall(f * Transform3D(Basis(UP, PI * 0.5), Vector3.ZERO), 16.0, span, 5.2, [["x-", 0.0, span - 4.0], ["z-", 0.0, 3.0]], "render")
    var fl := f * Transform3D(Basis(UP, PI * 0.5), Vector3.ZERO)
    gateline(fl, -3.5, span, "harbour", 10)
    ticket_office(f * Transform3D(Basis(UP, PI), Vector3.ZERO), Vector3(-6.5, 0, -span * 0.25), 6.0)
    ticket_machines(f * Transform3D(Basis(UP, PI), Vector3.ZERO), Vector3(-6.6, 0, span * 0.15), 3)
    shop(f * Transform3D(Basis(UP, PI), Vector3.ZERO), Vector3(-6.0, 0, span * 0.38), 4.5, 3.2, "Signal Box Coffee")
    toilets(f, Vector3(5.0, 0, -span * 0.5 + 4.0), 6.0, 4.0)
    waiting_room(f * Transform3D(Basis(UP, PI), Vector3.ZERO), Vector3(-6.8, 0, -span * 0.02), 5.0)
    screens(f, Vector3(7.85, 3.1, 0), 5, "harbour")
    halls.append({"station": "harbour", "name": "concourse", "xf": fl, "size": Vector3(16, 5.2, span)})
    label(f, Vector3(8.4, 4.4, 0), "PORTSMOUTH HARBOUR", PI * 0.5, Color(0.95, 0.95, 0.9), 0.01, 96)
    # The south walkway: from the concourse's south door, east along the
    # station at deck level, then down a ramp and stairs to the street.
    var walk_dir := -ax
    var w0 := Vector3(head.x, top, zmax + 3.0)
    var w1 := w0 + walk_dir * 70.0
    var wf := Transform3D(Basis(UP, atan2(walk_dir.x, walk_dir.z)), (w0 + w1) * 0.5)
    bx(wf, Vector3(0, -0.3, 0), Vector3(4.0, 0.6, 70.0), "concrete", true, 800.0)
    for s2: float in [-1.0, 1.0]:
        bx(wf, Vector3(s2 * 2.0, 0.55, 0), Vector3(0.08, 1.1, 70.0), "steel", true, 400.0)
    var kk := -30.0
    while kk <= 30.0:
        var q := wf * Vector3(0, 0, kk)
        rw.box_at("concrete", Vector3(q.x, (gy + top - 0.6) * 0.5, q.z), Vector3(0.6, top - 0.6 - gy + 1.7, 0.6), 0.0, 500.0, true)
        kk += 10.0
    # Down to the street at the east end.
    rw.stairs(w1 + UP * 0.0, walk_dir, gy, 3.0)
    halls.append({"station": "harbour", "name": "walkway", "xf": wf, "size": Vector3(4, 1, 70)})


# ================================================================ halts

## Hilsea and Cosham: shelters, a ticket machine, help point, the footbridge.
func _halt(s: Dictionary) -> void:
    var st := ""
    for k in data["stations"]:
        if data["stations"][k] == s:
            st = k
    for i in s["platforms"]:
        var p: Dictionary = data["platforms"][i]
        var f := _axis_frame(p)
        var poly := _pts2(p["poly"])
        # Bus-stop style shelter near the middle.
        var sf := f * Transform3D(Basis(), Vector3(0, 0, 6.0))
        if _inside(poly, sf.origin, 1.6):
            for z: float in [-1.8, 1.8]:
                for x: float in [-0.6, 0.6]:
                    bx(sf, Vector3(x, 1.2, z), Vector3(0.06, 2.4, 0.06), "steel", true, 200.0)
            bx(sf, Vector3(0, 2.45, 0), Vector3(1.6, 0.08, 4.0), "steel", false, 200.0)
            bx(sf, Vector3(0, 1.3, 0), Vector3(1.2, 1.8, 0.03), "glass", false, 200.0)
            bx(sf, Vector3(-0.6, 1.3, 0), Vector3(0.03, 1.8, 3.6), "glass", true, 200.0)
            bx(sf, Vector3(-0.3, 0.45, 0), Vector3(0.4, 0.05, 3.0), "bench", true, 150.0)
        var tm := f * Transform3D(Basis(), Vector3(0, 0, -6.0))
        if _inside(poly, tm.origin, 1.2):
            ticket_machines(tm, Vector3.ZERO, 1)
            bx(tm, Vector3(0, 0.8, 2.0), Vector3(0.3, 1.6, 0.3), "yellow", true, 150.0)
            label(tm, Vector3(0.16, 1.4, 2.0), "Help", PI * 0.5, Color.BLACK, 0.003, 48)
    for fi in s["footbridges"]:
        var pts := _pts2(data["footbridges"][fi]["p"])
        var pl: Array = []
        for i in s["platforms"]:
            pl.append(data["platforms"][i])
        _station_footbridge(pts, float(data["footbridges"][fi]["top"]), pl[0] if pl.size() > 0 else {}, pl[1] if pl.size() > 1 else null, st)
    # Cosham's little booking office (OSM has its outline).
    for b in s["buildings"]:
        if b["kind"] == "train_station":
            var poly := _pts2(b["poly"])
            var c := Vector2.ZERO
            for q in poly:
                c += q
            c /= poly.size()
            var f := Transform3D(Basis(), Vector3(c.x, wb._pave_h, c.y))
            hall(f, 8.0, 10.0, 3.4, [["x+", 0.0, 2.0], ["x-", 2.0, 2.0]], "brick")
            ticket_office(f, Vector3(-2.6, 0, 0), 4.0)
            label(f, Vector3(4.2, 3.0, 0), s["name"], PI * 0.5, Color.WHITE, 0.008, 96)
            break
