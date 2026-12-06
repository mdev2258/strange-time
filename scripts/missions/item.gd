extends Node3D
## Something you can walk up to and look at, or pick up, with E: the letter on the
## mat, the photo, the petrol can. A small glowing tag floats over it so you can
## find it. Sets meta "seen" once looked at.

var on_inspect: Callable
var once := true
var prompt := "E"
var _tag: Label3D


func setup(size: Vector3, colour: Color, glow := false) -> void:
    add_to_group("inspectables")
    var mi := MeshInstance3D.new()
    var bm := BoxMesh.new()
    bm.size = size
    mi.mesh = bm
    var m := StandardMaterial3D.new()
    m.albedo_color = colour
    m.roughness = 0.7
    if glow:
        m.emission_enabled = true
        m.emission = colour
        m.emission_energy_multiplier = 0.8
    mi.material_override = m
    add_child(mi)
    _tag = Label3D.new()
    _tag.text = "▼"
    _tag.modulate = Color(1.0, 0.85, 0.3)
    _tag.outline_size = 8
    _tag.font_size = 40
    _tag.pixel_size = 0.006
    _tag.billboard = BaseMaterial3D.BILLBOARD_ENABLED
    _tag.no_depth_test = true
    _tag.position = Vector3(0, size.y * 0.5 + 0.35, 0)
    add_child(_tag)


func _process(delta: float) -> void:
    _tag.position.y += sin(Time.get_ticks_msec() / 250.0) * delta * 0.15


func inspect(who) -> void:
    if once and get_meta("seen", false):
        return
    set_meta("seen", true)
    if once:
        _tag.visible = false
        remove_from_group("inspectables")
    if on_inspect.is_valid():
        on_inspect.call(who)
