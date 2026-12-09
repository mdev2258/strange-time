extends RefCounted
## Pompey: the whole of Portsea Island from OpenStreetMap at real scale, built
## offline by tools/pompey/build_map.py into streamed tiles (assets/map/tiles/,
## loaded by map_streamer.gd) + data/pompey.json.
##
## This script loads that, dresses it (materials, sea, lamps, the Spinnaker,
## and the bespoke landmarks in landmarks.gd) and
## builds the story buildings on the plots the map builder cleared for them.
## Returns a Dictionary of named positions the missions use (plus the
## Environment, for the F3 toggle).
##
## Hints planted here (keep them subtle when adding art later):
##  - Neil's flat and Kane's flat are built by the SAME function: same layout,
##    same red mug, same stain on the floor, same poster, both "Flat 2B".
##  - The car Kane is told to nick on Walmer Road is parked outside Neil's door.

const RoadShader := preload("res://shaders/road.gdshader")
const BuildingShader := preload("res://shaders/building.gdshader")
const PompeyMap := preload("res://scripts/pompey_map.gd")
const LampLights := preload("res://scripts/lamp_lights.gd")
const Props := preload("res://scripts/props.gd")
const Landmarks := preload("res://scripts/landmarks.gd")
const Railway := preload("res://scripts/railway.gd")
const Stations := preload("res://scripts/stations.gd")
const Trains := preload("res://scripts/trains.gd")
const ModernShader := preload("res://shaders/modern.gdshader")
const ShedShader := preload("res://shaders/shed.gdshader")
const ShedRoofShader := preload("res://shaders/shed_roof.gdshader")
const MapStreamer := preload("res://scripts/map_streamer.gd")

## CC0 textures from Poly Haven (see CREDITS.md): folder name -> real-world size in metres.
const TEX_DIR := "res://assets/textures/"
const TEX_BRICK := "red_brick_03"
const TEX_RENDER := "plastered_wall_02"
const TEX_ASPHALT := "asphalt_02"
const TEX_PAVING := "concrete_pavement_02"
const TEX_ROOF := "roof_slates_03"
const TEX_GRASS := "leafy_grass"
const TEX_SHINGLE := "dry_river_pebbles"
# The rest of the grime set (tools/fetch_textures.py downloads them all).
const TEX_BRICK2 := "brick_wall_02"
const TEX_BRICK3 := "red_bricks_04"
const TEX_RENDER_DIRTY := "grey_plaster_03"
const TEX_TARMAC := "asphalt_06"
const TEX_SLABS := "concrete_pavement"
const TEX_STAINS := "dirty_concrete"
const TEX_KERB := "brushed_concrete"
const TEX_ROOF_TILES := "grey_roof_tiles"
const TEX_ROOF_CLAY := "roof_07"
const TEX_SIZES := {
    "red_brick_03": 1.15, "plastered_wall_02": 2.23, "asphalt_02": 3.0,
    "concrete_pavement_02": 1.8, "roof_slates_03": 3.0,
    "leafy_grass": 2.0, "dry_river_pebbles": 1.2,
    "brick_wall_02": 1.65, "red_bricks_04": 3.2, "grey_plaster_03": 1.0,
    "asphalt_06": 3.0, "concrete_pavement": 1.8, "dirty_concrete": 3.0,
    "brushed_concrete": 2.5, "grey_roof_tiles": 3.0, "roof_07": 2.0,
}
const GroundShader := preload("res://shaders/ground.gdshader")
const RevealShader := preload("res://shaders/reveal.gdshader")
const WindowShader := preload("res://shaders/window.gdshader")
const FoliageShader := preload("res://shaders/foliage.gdshader")
const INTERIOR_Y := -20.0         # the flats' floors, under their houses (scripts/doors.gd)
const RoofShader := preload("res://shaders/roof.gdshader")
const WeatheredShader := preload("res://shaders/weathered.gdshader")
const SeaShader := preload("res://shaders/sea.gdshader")
const SEA_HOLES := 8                      # as many as shaders/sea.gdshader takes

const SEA_LEVEL := -2.0     # mid tide, 2 m below the prom (build_map.py SEA_LEVEL)
const SEA_FLOOR := -4.5

const BRICKS := [
    Color(1.0, 1.0, 1.0), Color(0.95, 0.88, 0.85), Color(0.8, 0.75, 0.72),
    Color(1.0, 0.92, 0.82), Color(0.88, 0.82, 0.8),
]
const RENDERS := [
    Color(1.0, 0.97, 0.88), Color(0.95, 0.95, 0.95), Color(0.85, 0.93, 0.88),
    Color(0.86, 0.9, 1.0), Color(1.0, 0.88, 0.85),
]
const HEDGE := Color(0.13, 0.22, 0.11)
const PEBBLEDASH := Color(1.0, 0.96, 0.85)
const WHITE_PAINT := Color(0.85, 0.85, 0.82)
const DARK_GLASS := Color(0.06, 0.07, 0.09)
const IRON := Color(0.12, 0.12, 0.13)

var root: Node3D
var rng := RandomNumberGenerator.new()
var locations := {}
var door_links: Array = []      # [key, label, outside spot, yaw, inside spot, yaw]
var environment: Environment

var _mats := {}
var _wall_mats := {}
var _batches := {}
var _unit_box := BoxMesh.new()
var _unit_cyl := CylinderMesh.new()
var _unit_sphere := SphereMesh.new()
var _unit_prism := PrismMesh.new()
var _pave_h := 0.12
var streamer = null


func build(parent: Node3D) -> Dictionary:
    root = Node3D.new()
    root.name = "World"
    parent.add_child(root)
    rng.seed = 1999
    _unit_cyl.height = 1.0
    _unit_cyl.top_radius = 0.5
    _unit_cyl.bottom_radius = 0.5
    PompeyMap.load_data()
    _pave_h = PompeyMap.pave_h()

    _environment()
    _map()
    _sea()
    _map_edges()
    # Railway and stations first, so the scrub knows where the halls went.
    var railway = Railway.new(self)
    railway.load_data()
    railway.build()
    Stations.new(self).build()
    Trains.park_static(root, Railway.data)   # standing at platforms till the timetable runs them
    railway.scrub(PompeyMap.data)      # lamps, parked cars and trees off the track, ramps, platforms and halls
    _street_lamps()
    Props.new().build(root, PompeyMap.data, _weathered(Color(0.9, 0.85, 0.82), TEX_BRICK, 0.9, 0.9))
    _spinnaker(PompeyMap.v2(PompeyMap.data["landmarks"]["spinnaker"]))
    Landmarks.new(self).build()
    _isle_of_wight()

    _neil_home()
    _kane_home()
    # Neil starts the game at home: have his streets there before the first frame.
    streamer.load_around(locations["neil_spawn"])
    _pub()
    _shop()
    _police_station()
    _garages()
    _flush_batches()

    locations["environment"] = environment
    locations["door_links"] = door_links
    return locations


# ================================================================ the map

## The map itself: streamed tiles of ground, kerbs, sea wall, buildings and roofs.
## Materials come in as named placeholders; the streamer swaps in the real ones.
func _map() -> void:
    streamer = MapStreamer.new()
    streamer.name = "Pompey"
    root.add_child(streamer)
    var map_mats := _map_materials()
    streamer.setup(PompeyMap.data.get("tiles", {}), map_mats,
        ["road", "pave", "kerb", "grass", "water", "rail", "beach", "pier", "prom", "verge", "cess"], _kit_materials())
    locations["streamer"] = streamer
    locations["map_materials"] = map_mats
    # No pockets to fill them: don't cut the holes, keep the painted windows.
    if streamer.kit == null or not streamer.kit.has_pockets():
        for m in map_mats.values():
            if m is ShaderMaterial and (m as ShaderMaterial).shader == BuildingShader:
                (m as ShaderMaterial).set_shader_parameter("cut_dist", 0.0)
    locations["origin_ll"] = PompeyMap.data.get("origin", [50.791, -1.084])


func _surface_key(mesh: Mesh, i: int) -> String:
    var mat := mesh.surface_get_material(i)
    if mat != null and mat.resource_name != "":
        return mat.resource_name
    return (mesh as ArrayMesh).surface_get_name(i) if mesh is ArrayMesh else ""


func _map_materials() -> Dictionary:
    var road := ShaderMaterial.new()
    road.shader = RoadShader
    road.set_shader_parameter("asphalt_albedo", load(_tex_path(TEX_ASPHALT, "diff")))
    road.set_shader_parameter("asphalt_normal", load(_tex_path(TEX_ASPHALT, "nor_gl")))
    road.set_shader_parameter("asphalt_rough", load(_tex_path(TEX_ASPHALT, "rough")))
    road.set_shader_parameter("tile_size", TEX_SIZES[TEX_ASPHALT])
    road.set_shader_parameter("puddle_noise", _noise_texture(0.035))
    road.set_shader_parameter("patch_albedo", _tex(TEX_TARMAC, "diff"))
    road.set_shader_parameter("patch_normal", _tex(TEX_TARMAC, "nor_gl"))
    road.set_shader_parameter("patch_size", TEX_SIZES[TEX_TARMAC])

    var walls := ShaderMaterial.new()
    walls.shader = BuildingShader
    _wall_textures(walls)
    walls.set_shader_parameter("ground", _pave_h)

    var pave := _ground_mat(0)
    var kerb := _ground_mat(1)
    var prom := _ground_mat(2)
    prom.set_shader_parameter("red_x", float(PompeyMap.data.get("seafront", {}).get("red_x", 1.0e9)))
    var roof := ShaderMaterial.new()
    roof.shader = RoofShader
    for pair in [["slate", TEX_ROOF], ["tile", TEX_ROOF_TILES], ["clay", TEX_ROOF_CLAY]]:
        roof.set_shader_parameter(pair[0] + "_albedo", _tex(pair[1], "diff"))
        roof.set_shader_parameter(pair[0] + "_normal", _tex(pair[1], "nor_gl"))
        roof.set_shader_parameter(pair[0] + "_size", TEX_SIZES[pair[1]])

    var modern := ShaderMaterial.new()
    modern.shader = ModernShader
    modern.set_shader_parameter("ground", _pave_h)
    # The industrial estates' sheds (tools/pompey/sheds.py).
    var shed := ShaderMaterial.new()
    shed.shader = ShedShader
    shed.set_shader_parameter("ground", _pave_h)
    var shed_roof := ShaderMaterial.new()
    shed_roof.shader = ShedRoofShader

    var grass := _tex_mat(TEX_GRASS, Color(0.6, 0.85, 0.5), 1.0)
    var water := _mat(Color(0.04, 0.06, 0.07), false, 1.6, 0.05)
    var shingle := _tex_mat(TEX_SHINGLE, Color(0.85, 0.82, 0.78), 1.0)
    (shingle as BaseMaterial3D).vertex_color_use_as_albedo = true    # wet and dark round the waterline (build_map.add_beach)
    var planks := _mat(Color(0.3, 0.22, 0.15), false, 1.6, 0.8)
    return {
        "road": road,
        "pave": pave,
        "kerb": kerb,
        "grass": grass,
        "water": water,
        "rail": _mat(Color(0.2, 0.18, 0.16), false, 1.6, 0.95),
        "beach": shingle,
        "pier": planks,
        "prom": prom,
        "seawall": _weathered(Color(0.55, 0.55, 0.53), TEX_RENDER, 1.0, 1.0),
        "concrete": _weathered(Color(0.6, 0.6, 0.58), TEX_RENDER, 0.95, 1.0),     # flyovers and their ramps
        "brick": _weathered(Color(1.0, 0.84, 0.74), TEX_BRICK3, 0.9, 0.5),         # the streets' bridges, the cutting's walls
        "verge": _tex_mat(TEX_GRASS, Color(0.5, 0.62, 0.36), 1.0),                 # rough grass beside the big roads
        "barrier": _mat(Color(0.44, 0.46, 0.47), false, 1.6, 0.5),                 # galvanised crash barrier
        "cess": _weathered(Color(0.42, 0.4, 0.37), TEX_SHINGLE, 1.0, 1.2),          # the bottom of the railway cutting
        "walls": walls,
        "modern": modern,
        "shed": shed,
        "shed_roof": shed_roof,
        "roof": roof,
        "roof_flat": _weathered(Color(0.14, 0.14, 0.15), "", 0.85, 0.6),
    }


## The bricks and render of shaders/wall.gdshaderinc: the walls, and the sides of
## the house kit's window and door openings, which have to match them.
func _wall_textures(m: ShaderMaterial) -> void:
    m.set_shader_parameter("brick_albedo", load(_tex_path(TEX_BRICK, "diff")))
    m.set_shader_parameter("brick_normal", load(_tex_path(TEX_BRICK, "nor_gl")))
    m.set_shader_parameter("render_albedo", load(_tex_path(TEX_RENDER, "diff")))
    m.set_shader_parameter("render_normal", load(_tex_path(TEX_RENDER, "nor_gl")))
    m.set_shader_parameter("brick_size", TEX_SIZES[TEX_BRICK])
    m.set_shader_parameter("render_size", TEX_SIZES[TEX_RENDER])
    m.set_shader_parameter("brick2_albedo", _tex(TEX_BRICK2, "diff"))
    m.set_shader_parameter("brick2_normal", _tex(TEX_BRICK2, "nor_gl"))
    m.set_shader_parameter("brick2_size", TEX_SIZES[TEX_BRICK2])
    m.set_shader_parameter("brick3_albedo", _tex(TEX_BRICK3, "diff"))
    m.set_shader_parameter("brick3_normal", _tex(TEX_BRICK3, "nor_gl"))
    m.set_shader_parameter("brick3_size", TEX_SIZES[TEX_BRICK3])
    m.set_shader_parameter("dirty_albedo", _tex(TEX_RENDER_DIRTY, "diff"))
    m.set_shader_parameter("dirty_size", TEX_SIZES[TEX_RENDER_DIRTY])


func _tex(id: String, kind: String) -> Texture2D:
    var path := _tex_path(id, kind)
    if ResourceLoader.exists(path):
        return load(path)
    push_warning("Missing texture %s - run tools/fetch_textures.py" % path)
    return null


## Pavements (0) and kerbs (1): shaders/ground.gdshader.
func _ground_mat(kind: int) -> ShaderMaterial:
    var m := ShaderMaterial.new()
    m.shader = GroundShader
    m.set_shader_parameter("kind", kind)
    m.set_shader_parameter("slab_albedo", _tex(TEX_SLABS, "diff"))
    m.set_shader_parameter("slab_normal", _tex(TEX_SLABS, "nor_gl"))
    m.set_shader_parameter("slab_size", TEX_SIZES[TEX_SLABS])
    m.set_shader_parameter("tarmac_albedo", _tex(TEX_TARMAC, "diff"))
    m.set_shader_parameter("tarmac_normal", _tex(TEX_TARMAC, "nor_gl"))
    m.set_shader_parameter("tarmac_size", TEX_SIZES[TEX_TARMAC])
    m.set_shader_parameter("stain_albedo", _tex(TEX_STAINS, "diff"))
    m.set_shader_parameter("stain_size", TEX_SIZES[TEX_STAINS])
    m.set_shader_parameter("kerb_albedo", _tex(TEX_KERB, "diff"))
    m.set_shader_parameter("kerb_normal", _tex(TEX_KERB, "nor_gl"))
    m.set_shader_parameter("kerb_size", TEX_SIZES[TEX_KERB])
    m.set_shader_parameter("puddle_noise", _noise_texture(0.035))
    return m


## Materials for the house kit (tools/kit/make_kit.py names its surfaces with these).
## "stone" and "paint" take each instance's colour: a cream door case here, a white
## one next door, a yellow alarm box, a red one.
func _kit_materials() -> Dictionary:
    var iron := _mat(Color(0.035, 0.035, 0.038), false, 1.6, 0.35).duplicate() as StandardMaterial3D
    iron.metallic = 0.4
    var alu := _mat(Color(0.62, 0.64, 0.66), false, 1.6, 0.4).duplicate() as StandardMaterial3D
    alu.metallic = 0.7
    var lead := _mat(Color(0.27, 0.29, 0.3), false, 1.6, 0.55).duplicate() as StandardMaterial3D
    lead.metallic = 0.2
    var brass := _mat(Color(0.62, 0.47, 0.2), false, 1.6, 0.3).duplicate() as StandardMaterial3D
    brass.metallic = 0.85
    # Window and door pockets (shaders/pocket.gdshaderinc).
    var reveal := ShaderMaterial.new()
    reveal.shader = RevealShader
    _wall_textures(reveal)
    var glass := ShaderMaterial.new()
    glass.shader = WindowShader
    var frame := _weathered(Color.WHITE, "", 0.5, 1.4, true, true)
    frame.set_shader_parameter("nine_slice", true)
    var upvc := _weathered(Color(0.86, 0.86, 0.84), "", 0.35, 1.0)
    upvc.set_shader_parameter("nine_slice", true)
    var foliage := ShaderMaterial.new()
    foliage.shader = FoliageShader
    return {
        # Street clutter (st_ parts).
        "binbody": _weathered(Color.WHITE, "", 0.55, 0.8, true),
        "lid_green": _weathered(Color(0.1, 0.32, 0.12), "", 0.55, 0.8),
        "binbag": _weathered(Color(0.03, 0.03, 0.035), "", 0.28, 0.3),
        "foliage": foliage,
        "wood": _weathered(Color(0.36, 0.26, 0.17), "", 0.85, 1.0, false, true),
        "cone": _weathered(Color(0.95, 0.3, 0.04), "", 0.5, 1.0),
        "reveal": reveal,
        "glass": glass,
        "frame": frame,
        "upvc": upvc,
        "brass": brass,
        "stone": _weathered(Color.WHITE, TEX_RENDER, 0.9, 1.0, true, true),
        "paint": _weathered(Color.WHITE, "", 0.45, 1.2, true, true),
        "white": _weathered(Color(0.82, 0.82, 0.79), "", 0.55, 1.4, false, true),
        "iron": iron,
        "alu": alu,
        "lead": lead,
        "slate": _weathered(Color(0.8, 0.82, 0.88), TEX_ROOF, 0.8, 0.8),
        "tile": _weathered(Color(0.42, 0.2, 0.13), "", 0.8, 0.8),
        "brick": _weathered(Color(0.9, 0.85, 0.82), TEX_BRICK, 0.9, 0.8),
        "rubbed": _weathered(Color(1.0, 0.72, 0.58), TEX_BRICK, 0.9, 0.8),
        "terracotta": _weathered(Color(0.5, 0.25, 0.15), "", 0.8, 0.8),
        "concrete": _weathered(Color(0.62, 0.62, 0.6), TEX_RENDER, 1.0, 1.0),
        "plastic": _weathered(Color(0.82, 0.82, 0.8), "", 0.5, 1.2),
        "mortar": _weathered(Color(0.5, 0.49, 0.46), "", 0.95, 0.6),
    }


## A weathered outdoor material (shaders/weathered.gdshader): gets the area's grime.
func _weathered(c: Color, tex_id := "", rough := 0.8, dirt := 1.0, vcol := false, painted := false) -> ShaderMaterial:
    var m := ShaderMaterial.new()
    m.shader = WeatheredShader
    m.set_shader_parameter("base_color", c)
    m.set_shader_parameter("use_vertex_color", vcol)
    m.set_shader_parameter("roughness_value", rough)
    m.set_shader_parameter("dirt_show", dirt)
    m.set_shader_parameter("painted", painted)
    if tex_id != "":
        var t := _tex(tex_id, "diff")
        if t != null:
            m.set_shader_parameter("use_texture", true)
            m.set_shader_parameter("albedo_tex", t)
            m.set_shader_parameter("tex_size", TEX_SIZES[tex_id])
    return m


## The Solent: one big dark plane, and a floor under it so you can wade in. Both
## leave out the railway cuttings, which run below sea level.
func _sea() -> void:
    var holes := PompeyMap.cuttings()
    var sea := MeshInstance3D.new()
    sea.name = "Sea"
    var pm := PlaneMesh.new()
    pm.size = Vector2(24000.0, 24000.0)
    sea.mesh = pm
    var water := ShaderMaterial.new()
    water.shader = SeaShader
    var packed := PackedVector4Array()
    for r in holes.slice(0, SEA_HOLES):
        packed.append(Vector4(r.position.x, r.position.y, r.end.x, r.end.y))
    while packed.size() < SEA_HOLES:
        packed.append(Vector4(1e9, 1e9, 1e9, 1e9))
    water.set_shader_parameter("holes", packed)
    sea.material_override = water
    sea.position = Vector3(0.0, SEA_LEVEL, 0.0)
    sea.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    root.add_child(sea)

    var b := PompeyMap.bounds().grow(100.0)
    var floor_body := StaticBody3D.new()
    floor_body.name = "SeaBed"
    for r in _rects_minus([b], holes):
        var cs := CollisionShape3D.new()
        var shape := BoxShape3D.new()
        shape.size = Vector3(r.size.x, 2.0, r.size.y)
        cs.shape = shape
        cs.position = Vector3(r.get_center().x, SEA_FLOOR - 1.0, r.get_center().y)
        floor_body.add_child(cs)
    root.add_child(floor_body)


## `rects` with every one of `holes` cut out, as more rectangles.
static func _rects_minus(rects: Array[Rect2], holes: Array[Rect2]) -> Array[Rect2]:
    for h in holes:
        var out: Array[Rect2] = []
        for r in rects:
            var i := r.intersection(h)
            if not r.intersects(h) or i.get_area() <= 0.0:
                out.append(r)
                continue
            # Strips above and below the hole, then left and right of it.
            if i.position.y > r.position.y:
                out.append(Rect2(r.position.x, r.position.y, r.size.x, i.position.y - r.position.y))
            if i.end.y < r.end.y:
                out.append(Rect2(r.position.x, i.end.y, r.size.x, r.end.y - i.end.y))
            if i.position.x > r.position.x:
                out.append(Rect2(r.position.x, i.position.y, i.position.x - r.position.x, i.size.y))
            if i.end.x < r.end.x:
                out.append(Rect2(i.end.x, i.position.y, r.end.x - i.end.x, i.size.y))
        rects = out
    return rects


## Invisible walls where the map stops.
func _map_edges() -> void:
    var b := PompeyMap.bounds()
    var c := b.get_center()
    var h := 60.0
    _collider_box(Vector3(c.x, h * 0.5 - 2.0, b.position.y - 0.5), Vector3(b.size.x + 2.0, h, 1.0))
    _collider_box(Vector3(c.x, h * 0.5 - 2.0, b.end.y + 0.5), Vector3(b.size.x + 2.0, h, 1.0))
    _collider_box(Vector3(b.position.x - 0.5, h * 0.5 - 2.0, c.y), Vector3(1.0, h, b.size.y + 2.0))
    _collider_box(Vector3(b.end.x + 0.5, h * 0.5 - 2.0, c.y), Vector3(1.0, h, b.size.y + 2.0))


# ================================================================ street lamps

## Every lamp is a batched post; only the ones nearest the camera get a real
## light (see lamp_lights.gd), otherwise it's thousands of OmniLights.
func _street_lamps() -> void:
    var steel := _weathered(Color(0.2, 0.21, 0.22), "", 0.5, 1.0, false, true)
    var glow := _mat(Color(1.0, 0.62, 0.28), true, 6.0)
    var body := StaticBody3D.new()
    body.name = "LampPosts"
    root.add_child(body)
    var post_shape := CylinderShape3D.new()
    post_shape.radius = 0.09
    post_shape.height = 5.2
    # The seafront's Victorian lamps: fluted posts in Pompey's seafront blue, two lanterns each.
    var sea_iron := _weathered(Color(0.13, 0.24, 0.3), "", 0.45, 0.6, false, true)
    var heads := PackedVector3Array()
    for l in PompeyMap.data["lamps"]:
        # [4]: height when up on a deck (null on the ground), [5]: 1 for a seafront lamp
        var p := Vector3(l[0], float(l[4]) if l.size() > 4 and l[4] != null else _pave_h, l[1])
        var toward := Vector3(l[2], 0.0, l[3])
        var rot := atan2(toward.x, toward.z)
        var cs := CollisionShape3D.new()
        cs.shape = post_shape
        cs.position = p + Vector3.UP * 2.6
        body.add_child(cs)
        if l.size() > 5 and int(l[5]) == 1:
            heads.append(_victorian_lamp(p, toward, sea_iron, glow))
            continue
        _batch(_unit_cyl, steel, _xf(p + Vector3.UP * 2.6, Vector3(0.16, 5.2, 0.16)), true)
        _batch(_unit_cyl, steel, _xf(p + Vector3.UP * 0.3, Vector3(0.26, 0.6, 0.26)), true)
        var arm_end := p + toward * 0.9 + Vector3.UP * 5.15
        _batch(_unit_box, steel, _xf(p + toward * 0.45 + Vector3.UP * 5.15, Vector3(0.08, 0.08, 0.9), rot), true)
        _batch(_unit_box, steel, _xf(arm_end + Vector3.UP * 0.05, Vector3(0.5, 0.12, 0.5), rot), true)
        _batch(_unit_box, glow, _xf(arm_end - Vector3.UP * 0.04, Vector3(0.4, 0.05, 0.4), rot))
        heads.append(arm_end - Vector3.UP * 0.3)
    var lights = LampLights.new()
    lights.name = "LampLights"
    lights.positions = heads
    root.add_child(lights)
    locations["lamp_lights"] = lights
    locations["lamp_glow"] = glow


## A seafront lamp: a fat base, a fluted column, a cross-arm along the prom with a
## lantern at each end, and a finial. Returns where its light goes.
func _victorian_lamp(p: Vector3, toward: Vector3, iron: Material, glow: Material) -> Vector3:
    var rot := atan2(toward.x, toward.z)
    var along := Vector3(toward.z, 0.0, -toward.x)
    _batch(_unit_cyl, iron, _xf(p + Vector3.UP * 0.45, Vector3(0.42, 0.9, 0.42)), true)
    _batch(_unit_cyl, iron, _xf(p + Vector3.UP * 0.95, Vector3(0.3, 0.12, 0.3)), true)
    _batch(_unit_cyl, iron, _xf(p + Vector3.UP * 2.4, Vector3(0.17, 2.9, 0.17)), true)
    _batch(_unit_cyl, iron, _xf(p + Vector3.UP * 3.0, Vector3(0.24, 0.1, 0.24)), true)
    _batch(_unit_box, iron, _xf(p + Vector3.UP * 3.72, Vector3(1.25, 0.07, 0.07), rot), true)
    _batch(_unit_box, iron, _xf(p + Vector3.UP * 3.55, Vector3(0.9, 0.05, 0.05), rot), true)
    for sd in [-1.0, 1.0]:
        var c: Vector3 = p + along * (0.6 * sd) + Vector3.UP * 3.98
        _batch(_unit_cyl, iron, _xf(c - Vector3.UP * 0.25, Vector3(0.14, 0.08, 0.14)), true)
        _batch(_unit_box, glow, _xf(c, Vector3(0.24, 0.38, 0.24), rot))
        _batch(_unit_cyl, iron, _xf(c + Vector3.UP * 0.24, Vector3(0.34, 0.06, 0.34)), true)
        _batch(_unit_cyl, iron, _xf(c + Vector3.UP * 0.33, Vector3(0.05, 0.14, 0.05)))
    _batch(_unit_cyl, iron, _xf(p + Vector3.UP * 4.15, Vector3(0.07, 0.8, 0.07)), true)
    _batch(_unit_sphere, iron, _xf(p + Vector3.UP * 4.6, Vector3(0.13, 0.13, 0.13)))
    return p + Vector3.UP * 3.9


# ================================================================ landmarks

## The Spinnaker Tower: 170 m, white, shaped like a sail. You can see it from
## everywhere, which is the point.
func _spinnaker(at: Vector2) -> void:
    var t := Node3D.new()
    t.name = "SpinnakerTower"
    t.position = Vector3(at.x, 0.0, at.y)
    t.rotation.y = 0.5
    root.add_child(t)
    var white := _mat(Color(0.92, 0.93, 0.95), false, 1.6, 0.35)
    var steel := _mat(Color(0.75, 0.77, 0.8), false, 1.6, 0.3)
    var glass := _mat(Color(0.25, 0.35, 0.45), true, 0.6, 0.1)
    # Two curved white "booms" meeting at the top, and a straight mast.
    var segs := 24
    for side in [-1.0, 1.0]:
        var prev := Vector3(side * 9.0, 0.0, 0.0)
        for i in range(1, segs + 1):
            var k := float(i) / segs
            var y := k * 150.0
            var bulge := sin(k * PI) * 22.0
            var p := Vector3(side * 9.0 * (1.0 - k) + side * bulge * 0.25, y, bulge)
            _strut(t, prev, p, 2.6 * (1.0 - k * 0.5), white)
            prev = p
    _strut(t, Vector3(0, 0, -4), Vector3(0, 170, 0), 1.4, steel)
    # The sail: horizontal ribs between the booms.
    for i in range(1, segs):
        var k := float(i) / segs
        var y := k * 150.0
        var bulge := sin(k * PI) * 22.0
        var a := Vector3(-9.0 * (1.0 - k) - bulge * 0.25, y, bulge)
        var b := Vector3(9.0 * (1.0 - k) + bulge * 0.25, y, bulge)
        _strut(t, a, b, 0.35, white)
    # Viewing decks around 100-110 m.
    for d in range(3):
        var y := 100.0 + d * 5.5
        _box(Vector3(0, y, 8.0), Vector3(20.0 - d * 3.0, 4.2, 12.0), Color.WHITE, false, false, t, 0.0, glass)
        _box(Vector3(0, y + 2.3, 8.0), Vector3(21.0 - d * 3.0, 0.5, 13.0), Color.WHITE, false, false, t, 0.0, white)
    # Collide with the base only.
    _box(Vector3(0, 6.0, 0), Vector3(20.0, 12.0, 10.0), Color.WHITE, true, false, t, 0.0, white)
    var red := OmniLight3D.new()
    red.position = Vector3(0, 171, 0)
    red.light_color = Color(1.0, 0.1, 0.05)
    red.omni_range = 6.0
    t.add_child(red)
    _box(Vector3(0, 170.5, 0), Vector3(0.8, 0.8, 0.8), Color(1.0, 0.1, 0.05), false, true, t)


func _strut(parent: Node3D, a: Vector3, b: Vector3, thickness: float, mat: Material) -> void:
    var mi := MeshInstance3D.new()
    var bm := BoxMesh.new()
    var length := a.distance_to(b)
    bm.size = Vector3(thickness, length, thickness)
    mi.mesh = bm
    mi.material_override = mat
    mi.position = (a + b) * 0.5
    var dir := (b - a).normalized()
    var side := dir.cross(Vector3.FORWARD if absf(dir.z) < 0.9 else Vector3.RIGHT).normalized()
    mi.basis = Basis(side, dir, side.cross(dir)).orthonormalized()
    parent.add_child(mi)


## The Isle of Wight on the horizon, dark against the sky. Past the fog.
func _isle_of_wight() -> void:
    var mat := ShaderMaterial.new()
    var sh := Shader.new()
    sh.code = "shader_type spatial;\nrender_mode unshaded, fog_disabled;\nvoid fragment() { ALBEDO = vec3(0.07, 0.075, 0.09); }\n"
    mat.shader = sh
    var hills := [[-4300.0, 0.0, 70.0], [-1300.0, 700.0, 110.0], [2000.0, 0.0, 90.0], [5000.0, -500.0, 60.0]]
    for h in hills:
        var mi := MeshInstance3D.new()
        var sm := SphereMesh.new()
        sm.radius = 1.0
        sm.height = 2.0
        mi.mesh = sm
        mi.material_override = mat
        mi.scale = Vector3(2800.0, h[2], 800.0)
        mi.position = Vector3(h[0], SEA_LEVEL - 2.0, 8600.0 + h[1])
        mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
        root.add_child(mi)


# ================================================================ story buildings

## A Node3D sitting on a story plot: origin at the front-centre of the plot on
## the pavement, local -Z faces the road.
func _plot_node(key: String) -> Node3D:
    var n := Node3D.new()
    n.name = key.capitalize().replace(" ", "")
    n.transform = PompeyMap.plot_transform(key)
    root.add_child(n)
    return n


func _kerb(key: String) -> Vector3:
    var k: Array = PompeyMap.plot(key)["kerb"]
    return Vector3(k[0], 0.0, k[1])


func _prism(parent: Node3D, pos: Vector3, size: Vector3, mat: Material) -> void:
    var mi := MeshInstance3D.new()
    var pm := PrismMesh.new()
    pm.size = size
    mi.mesh = pm
    mi.material_override = mat
    mi.position = pos
    parent.add_child(mi)


## The story flats are real houses on the street, built by the kit like their
## neighbours. The flat itself is 20 m underneath, behind the front door
## (scripts/doors.gd). Returns [the flat's transform, the street outside's]:
## both have local +Z running into the house and the front door at (-2.5, 0, 0),
## so the missions' "xf * Vector3(...)" spots mean the same in either.
func _home(key: String, label: String, messy: bool) -> Array:
    var p := PompeyMap.plot(key)
    var rot := float(p["rot"])
    var b := Basis(Vector3.UP, rot)
    var door: Vector3
    if p.has("door"):
        door = Vector3(p["door"][0], maxf(float(p.get("door_y", 0.0)), PompeyMap.pave_h()), p["door"][1])
    else:
        door = PompeyMap.plot_transform(key) * Vector3(-2.5, 0.0, 0.0)   # old map data
    var to_door := b * Vector3(-2.5, 0.0, 0.0)
    var out := Transform3D(b, door - to_door)
    var flat := _flat(Vector3(door.x, INTERIOR_Y, door.z) - to_door, rot, messy)
    # Standing just outside facing the street, and just inside facing in.
    door_links.append([key, label, out * Vector3(-2.5, 0.1, -0.9), rot, flat.transform * Vector3(-2.5, 0.1, 0.9), rot + PI])
    return [flat.transform, out]


func _neil_home() -> void:
    var key := "neil_flat"
    var xfs := _home(key, "Flat 2B", false)
    locations["neil_spawn"] = xfs[0] * Vector3(-1.5, 0.3, 2.0)
    locations["walmer_xf"] = xfs[0]
    locations["walmer_out"] = xfs[1]
    # His car, parked at the kerb out front.
    var kerb := _kerb(key)
    var along := float(PompeyMap.plot(key)["kerb_rot"])
    locations["car_spawn"] = kerb + Vector3.UP * 0.7
    locations["car_rot"] = along
    locations["home_parking"] = kerb


func _kane_home() -> void:
    var key := "kane_flat"
    var xfs := _home(key, "Flat 2B", true)
    locations["kane_spawn"] = xfs[0] * Vector3(-1.5, 0.3, 2.0)
    locations["napier_xf"] = xfs[0]
    locations["napier_out"] = xfs[1]
    var kerb := _kerb(key)
    locations["napier_parking"] = kerb + Vector3.UP * 0.7
    locations["napier_parking_rot"] = float(PompeyMap.plot(key)["kerb_rot"])


func _pub() -> void:
    var n := _plot_node("pub")
    var green := _wall_mat(Color(0.3, 0.5, 0.38), false)
    _box(Vector3(0, 4.0, 6.0), Vector3(16.0, 8.0, 12.0), Color.WHITE, true, false, n, 0.0, green)
    _prism(n, Vector3(0, 9.6, 6.0), Vector3(16.3, 3.2, 12.3), _tex_mat(TEX_ROOF, Color(0.8, 0.82, 0.88), 0.8))
    # Gold fascia board over the windows.
    _box(Vector3(0, 3.2, -0.08), Vector3(15.0, 0.6, 0.12), Color(0.08, 0.12, 0.09), false, false, n)
    for xo in [-5.5, -2.5, 2.5, 5.5]:
        var wpos := Vector3(xo, 1.7, 0.0)
        _box(wpos - Vector3(0, 0, 0.03), Vector3(2.3, 1.7, 0.04), Color(0.7, 0.55, 0.2), false, false, n)
        _box(wpos - Vector3(0, 0, 0.05), Vector3(2.1, 1.5, 0.04), Color(1.0, 0.72, 0.38), false, true, n)
    _box(Vector3(0, 1.15, -0.04), Vector3(1.4, 2.3, 0.08), Color(0.25, 0.12, 0.05), false, false, n)
    _sign("THE ANCHOR", Vector3(0, 3.2, -0.16), PI, Color(0.95, 0.82, 0.45), 64, n)
    # Hanging sign.
    _box(Vector3(7.2, 4.6, -0.6), Vector3(0.06, 0.06, 1.2), IRON, false, false, n)
    _box(Vector3(7.2, 4.0, -1.0), Vector3(0.05, 1.0, 0.8), Color(0.15, 0.2, 0.3), false, false, n)
    var lamp := OmniLight3D.new()
    lamp.position = Vector3(0, 2.5, -1.5)
    lamp.light_color = Color(1.0, 0.75, 0.45)
    lamp.omni_range = 8.0
    lamp.light_energy = 1.2
    n.add_child(lamp)
    _phone_box(n.transform * Vector3(-10.0, 0.0, -1.2), n.rotation.y)
    locations["pub"] = n.transform * Vector3(0, 0.0, -2.0)
    locations["pub_door"] = n.transform * Vector3(0, 0.3, -0.8)
    locations["pub_yaw"] = n.rotation.y
    locations["chippy"] = n.transform * Vector3(-13.0, 0.3, -1.2)
    locations["pub_alley"] = n.transform * Vector3(9.5, 0.3, -0.5)
    locations["pub_parking"] = _kerb("pub") + Vector3.UP * 0.7
    locations["pub_parking_rot"] = float(PompeyMap.plot("pub")["kerb_rot"])
    locations["dave_spawn"] = n.transform * Vector3(3.0, 0.3, -1.0)


func _shop() -> void:
    var n := _plot_node("shop")
    var wall := _wall_mat(RENDERS[1], false)
    # Hollow now: you work nights in here. Front wall with a door gap at x = -3.5.
    _box(Vector3(0, 0.05, 6.0), Vector3(10.0, 0.1, 12.0), Color(0.72, 0.72, 0.68), true, false, n)
    _box(Vector3(0, 3.0, 11.875), Vector3(10.0, 6.0, 0.25), Color.WHITE, true, false, n, 0.0, wall)
    _box(Vector3(-4.875, 3.0, 6.0), Vector3(0.25, 6.0, 12.0), Color.WHITE, true, false, n, 0.0, wall)
    _box(Vector3(4.875, 3.0, 6.0), Vector3(0.25, 6.0, 12.0), Color.WHITE, true, false, n, 0.0, wall)
    _box(Vector3(-4.55, 3.0, 0.125), Vector3(0.9, 6.0, 0.25), Color.WHITE, true, false, n, 0.0, wall)
    _box(Vector3(1.05, 3.0, 0.125), Vector3(7.9, 6.0, 0.25), Color.WHITE, true, false, n, 0.0, wall)
    _box(Vector3(-3.5, 4.2, 0.125), Vector3(1.2, 3.6, 0.25), Color.WHITE, true, false, n, 0.0, wall)
    _box(Vector3(0, 6.05, 6.0), Vector3(10.2, 0.2, 12.2), Color(0.2, 0.2, 0.22), true, false, n)
    _box(Vector3(0, 3.2, 6.0), Vector3(9.5, 0.06, 11.5), Color(0.85, 0.85, 0.82), false, false, n)   # ceiling tiles
    _box(Vector3(1.5, 1.4, -0.04), Vector3(6.0, 1.8, 0.08), Color(0.85, 0.92, 1.0), false, true, n)
    _box(Vector3(1.5, 1.4, 0.29), Vector3(6.0, 1.8, 0.08), Color(0.08, 0.1, 0.14), false, false, n)    # window, inside
    _box(Vector3(0, 3.9, -0.1), Vector3(9.6, 0.9, 0.12), Color(0.05, 0.15, 0.35), false, false, n)
    _sign("HOLLIS LOCAL", Vector3(0, 3.9, -0.18), PI, Color(0.6, 0.85, 1.0), 96, n)
    _post_box(n.transform * Vector3(4.5, 0.0, -1.2))
    # Counter and till, then the aisles.
    _box(Vector3(2.0, 0.5, 3.5), Vector3(4.5, 1.0, 0.7), Color(0.25, 0.3, 0.45), true, false, n)
    _box(Vector3(2.5, 1.15, 3.5), Vector3(0.45, 0.3, 0.4), Color(0.12, 0.12, 0.13), false, false, n)
    _box(Vector3(2.5, 1.35, 3.62), Vector3(0.35, 0.22, 0.04), Color(0.3, 0.9, 0.5), false, true, n)
    _box(Vector3(2.0, 1.6, 4.8), Vector3(4.0, 1.4, 0.4), Color(0.5, 0.4, 0.3), true, false, n)      # fags and booze
    var tins := [Color(0.8, 0.2, 0.15), Color(0.9, 0.75, 0.2), Color(0.2, 0.5, 0.8), Color(0.3, 0.65, 0.3), Color(0.9, 0.9, 0.85)]
    for row in range(3):
        var z := 6.6 + row * 2.0
        _box(Vector3(0.5, 0.8, z), Vector3(6.0, 1.6, 0.6), Color(0.75, 0.75, 0.75), true, false, n)
        for k in range(8):
            _box(Vector3(-2.1 + k * 0.75, 1.0 + (k % 2) * 0.45, z - 0.32), Vector3(0.6, 0.3, 0.05), tins[(k + row) % tins.size()], false, false, n)
    var strip := OmniLight3D.new()
    strip.position = Vector3(0.5, 2.9, 5.0)
    strip.light_color = Color(0.9, 0.95, 1.0)
    strip.omni_range = 11.0
    strip.light_energy = 1.4
    n.add_child(strip)
    locations["shop"] = n.transform * Vector3(0, 0.0, -2.0)
    locations["shop_inside"] = n.transform * Vector3(-3.3, 0.3, 1.6)
    locations["shop_till"] = n.transform * Vector3(2.5, 0.3, 4.2)
    locations["shop_customer"] = n.transform * Vector3(2.5, 0.3, 2.6)
    locations["shop_yaw"] = n.rotation.y
    var kerb := _kerb("shop")
    var shop_along := float(PompeyMap.plot("shop")["kerb_rot"])
    # Along the kerb a bit, not right across the door (you'd come out into the bonnet).
    locations["shop_parking"] = kerb + Basis(Vector3.UP, shop_along) * Vector3(0.0, 0.7, 6.0)
    locations["shop_parking_rot"] = shop_along


func _police_station() -> void:
    var n := _plot_node("police")
    _box(Vector3(0, 3.5, 6.0), Vector3(18.0, 7.0, 12.0), Color.WHITE, true, false, n, 0.0, _wall_mat(Color(1.0, 0.85, 0.62), true))
    for xo in [-6.0, -3.0, 3.0, 6.0]:
        _box(Vector3(xo, 1.6, -0.04), Vector3(1.8, 1.3, 0.08), Color(0.85, 0.9, 1.0), false, true, n)
        _box(Vector3(xo, 4.6, -0.04), Vector3(1.8, 1.3, 0.08), DARK_GLASS, false, false, n)
    _box(Vector3(0, 1.15, -0.04), Vector3(1.8, 2.3, 0.08), Color(0.1, 0.12, 0.2), false, false, n)
    _box(Vector3(0, 2.75, -0.15), Vector3(0.45, 0.45, 0.3), Color(0.2, 0.4, 1.0), false, true, n)  # blue lamp
    var blue := OmniLight3D.new()
    blue.position = Vector3(0, 2.75, -0.8)
    blue.light_color = Color(0.3, 0.5, 1.0)
    blue.omni_range = 6.0
    blue.light_energy = 1.0
    n.add_child(blue)
    _sign("POLICE", Vector3(0, 5.9, -0.1), PI, Color(0.85, 0.9, 1.0), 96, n)
    _post_box(n.transform * Vector3(7.0, 0.0, -1.2))
    locations["station_spawn"] = n.transform * Vector3(2.0, 0.3, -1.0)
    var kerb := _kerb("police")
    var along := float(PompeyMap.plot("police")["kerb_rot"])
    locations["police_car_spawn"] = kerb + Basis(Vector3.UP, along) * Vector3(0, 0.7, 7.0)
    locations["police_car_rot"] = along


func _garages() -> void:
    var n := _plot_node("garages")
    var doors := [Color(0.35, 0.4, 0.45), Color(0.45, 0.42, 0.3), Color(0.3, 0.33, 0.3), Color(0.5, 0.2, 0.15)]
    var concrete := _wall_mat(Color(0.75, 0.75, 0.72), false)
    for i in range(6):
        var x: float = -11.0 + i * 4.4
        _box(Vector3(x, 1.5, 11.0), Vector3(4.4, 3.0, 6.0), Color.WHITE, true, false, n, 0.0, concrete)
        var door_col: Color = doors[i % doors.size()]
        _box(Vector3(x, 1.2, 7.97), Vector3(3.6, 2.4, 0.06), door_col, false, false, n)
        for r in range(4):
            _box(Vector3(x, 0.4 + r * 0.55, 7.93), Vector3(3.5, 0.03, 0.03), door_col.darkened(0.3), false, false, n)
    var brick := _wall_mat(BRICKS[1], true)
    _box(Vector3(-13.8, 0.9, 6.0), Vector3(0.4, 1.8, 12.0), Color.WHITE, true, false, n, 0.0, brick)
    _box(Vector3(13.8, 0.9, 6.0), Vector3(0.4, 1.8, 12.0), Color.WHITE, true, false, n, 0.0, brick)
    _box(Vector3(9.0, 0.75, 3.0), Vector3(2.0, 1.5, 1.4), Color(0.75, 0.6, 0.1), true, false, n)  # skip
    _sign("LOCK-UPS", Vector3(0, 3.6, 7.9), PI, Color(0.9, 0.9, 0.9), 64, n)
    var flood := OmniLight3D.new()
    flood.position = Vector3(0, 3.4, 6.5)
    flood.light_color = Color(0.8, 0.9, 1.0)
    flood.omni_range = 14.0
    flood.light_energy = 1.0
    n.add_child(flood)
    locations["garages"] = n.transform * Vector3(0, 0.0, 4.0)
    locations["garages_xf"] = n.transform
    locations["garages_parking"] = n.transform * Vector3(-6.0, 0.7, 3.0)
    locations["garages_rot"] = n.rotation.y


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


## Batches are split into 250 m cells so the far ones cull: the island has
## thousands of lamp posts.
func _flush_batches() -> void:
    const CELL := 250.0
    for key in _batches:
        var b: Dictionary = _batches[key]
        var cells := {}
        for xf in b["xforms"]:
            var c := Vector2i(floori(xf.origin.x / CELL), floori(xf.origin.z / CELL))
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
            mmi.visibility_range_end = 1200.0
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
    env.fog_density = 0.002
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
    locations["sun"] = sun
    locations["sky_material"] = sky_mat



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
    # The front door, shut (it's the way out: scripts/doors.gd), and the mat.
    var leaf := _box(Vector3(door_x, 1.1, T * 0.7), Vector3(door_w - 0.04, 2.2, 0.06), Color(0.32, 0.12, 0.1), true, false, flat)
    for py in [0.55, 1.5]:
        _box(Vector3(0.0, py, 0.035), Vector3(door_w - 0.5, 0.7, 0.02), Color(0.28, 0.1, 0.08), false, false, leaf)
    _box(Vector3(0.55, 0.0, 0.05), Vector3(0.05, 0.12, 0.06), Color(0.7, 0.62, 0.35), false, false, leaf)   # handle
    _box(Vector3(0.0, 0.25, 0.05), Vector3(0.3, 0.05, 0.03), Color(0.7, 0.62, 0.35), false, false, leaf)   # letterbox
    _box(Vector3(door_x, 0.11, 0.65), Vector3(0.9, 0.012, 0.55), Color(0.3, 0.24, 0.16), false, false, flat)
    # Front window from inside: frame and net curtains.
    _box(Vector3(2.2, 1.6, T + 0.02), Vector3(2.2, 1.4, 0.05), WHITE_PAINT, false, false, flat)
    _box(Vector3(2.2, 1.6, T + 0.05), Vector3(2.0, 1.2, 0.02), Color(0.78, 0.78, 0.74), false, false, flat)

    # Furniture. Identical positions in both flats.
    _box(Vector3(-3.0, 0.35, 5.8), Vector3(1.4, 0.5, 2.0), Color(0.5, 0.5, 0.62), true, false, flat)       # bed
    _box(Vector3(-3.0, 0.65, 6.55), Vector3(1.2, 0.15, 0.4), Color(0.85, 0.85, 0.82), false, false, flat)  # pillow
    var sofa := _box(Vector3(2.0, 0.35, 6.15), Vector3(2.4, 0.5, 0.8), Color(0.35, 0.22, 0.18), true, false, flat)
    _box(Vector3(0.0, 0.45, 0.35), Vector3(2.4, 0.9, 0.2), Color(0.32, 0.2, 0.16), true, false, sofa)      # back
    for arm in [-1.1, 1.1]:
        _box(Vector3(arm, 0.2, 0.0), Vector3(0.2, 0.4, 0.8), Color(0.32, 0.2, 0.16), true, false, sofa)
    var table := _box(Vector3(2.0, 0.33, 4.7), Vector3(1.2, 0.45, 0.7), Color(0.3, 0.22, 0.15), true, false, flat)
    _box(Vector3(2.0, 0.4, 3.3), Vector3(1.6, 0.6, 0.4), Color(0.2, 0.2, 0.2), true, false, flat)          # TV unit
    _box(Vector3(2.0, 1.05, 3.3), Vector3(1.2, 0.7, 0.06), Color(0.25, 0.35, 0.5), false, true, flat)      # TV, on
    _box(Vector3(3.2, 0.55, 0.75), Vector3(2.4, 0.9, 0.6), Color(0.8, 0.8, 0.78), true, false, flat)       # kitchen counter
    _box(Vector3(-0.4, 1.6, D - T - 0.02), Vector3(0.8, 1.1, 0.03), Color(0.85, 0.65, 0.15), false, false, flat)  # the poster
    _box(Vector3(0.6, 0.06, 3.8), Vector3(2.4, 0.02, 1.6), Color(0.35, 0.12, 0.12), false, false, flat)    # rug
    # The stain. Same shape, same place.
    _box(Vector3(-0.5, 0.105, 3.5), Vector3(1.0, 0.005, 0.7), Color(0.22, 0.12, 0.08), false, false, flat, 0.4)

    # The second bedroom, back left. At Walmer Road it's where Neil sleeps, door open.
    # At Napier Road it's locked. "Leave that one."
    var inner := _wall_mat(Color(0.82, 0.8, 0.74), false)
    _box(Vector3(-3.75, H * 0.5, 3.8), Vector3(0.9, H, 0.12), wall, true, false, flat, 0.0, inner)
    _box(Vector3(-1.65, H * 0.5, 3.8), Vector3(1.3, H, 0.12), wall, true, false, flat, 0.0, inner)
    _box(Vector3(-2.8, H - 0.3, 3.8), Vector3(1.0, 0.6, 0.12), wall, true, false, flat, 0.0, inner)
    _box(Vector3(-1.0, H * 0.5, 5.25), Vector3(0.12, H, 2.9), wall, true, false, flat, 0.0, inner)
    if messy:
        var door := _box(Vector3(-2.8, (H - 0.6) * 0.5, 3.8), Vector3(0.98, H - 0.6, 0.08), Color(0.55, 0.42, 0.3), true, false, flat)
        door.name = "LockedDoor"
        _box(Vector3(0.35, 0.0, -0.08), Vector3(0.06, 0.06, 0.08), Color(0.7, 0.65, 0.4), false, false, door)  # handle
        locations["locked_door"] = door

    var mug := _cylinder(Vector3(2.25, 0.6, 4.7), 0.05, 0.11, Color(0.75, 0.1, 0.1), false, flat)
    if messy:
        sofa.rotation.y = 0.3
        locations["sofa_xf_napier"] = sofa.transform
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


