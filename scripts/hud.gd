extends CanvasLayer
## On-screen stuff: who you are, the clock, objective, messages, health,
## speedo, plus the fade / glitch used by blackouts.

const GLITCH_WORDS := ["NEIL", "KANE", "N E I L", "K A N E", "WHO", "2B", "????", "KANEIL"]

var clock_minutes := 17.0 * 60.0 + 42.0

var _character = null
var _root: Control
var _name_label: Label
var _clock_label: Label
var _objective_label: Label
var _message_label: Label
var _speed_label: Label
var _health_bar: ProgressBar
var _fade: ColorRect
var _flash: ColorRect
var _glitch_label: Label
var _glitching := false
var _glitch_tick := 0.0
var _message_tween: Tween
var _heat := 0
var _heat_pips: Array[ColorRect] = []
var _heat_label: Label
var _minimap: Control
var _heat_blink := 0.0


func _ready() -> void:
    layer = 10
    _root = Control.new()
    _root.mouse_filter = Control.MOUSE_FILTER_IGNORE
    add_child(_root)
    _root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)

    _name_label = _label(34)
    _place(_name_label, Vector4(0, 0, 0, 0), Vector4(24, 14, 600, 60))

    var help := _label(15, Color(0.8, 0.8, 0.8))
    help.text = "Tab switch  ·  E car  ·  LMB punch  ·  Shift sprint  ·  Space jump/handbrake  ·  M map  ·  Esc mouse  ·  F3 graphics"
    _place(help, Vector4(0, 0, 0, 0), Vector4(24, 58, 1000, 84))

    _clock_label = _label(30)
    _clock_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    _place(_clock_label, Vector4(1, 0, 1, 0), Vector4(-220, 14, -24, 60))

    _objective_label = _label(22, Color(1.0, 0.92, 0.6))
    _objective_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    _objective_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _place(_objective_label, Vector4(0, 1, 1, 1), Vector4(80, -130, -80, -50))

    _message_label = _label(24)
    _message_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    _message_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _place(_message_label, Vector4(0, 0, 1, 0), Vector4(80, 120, -80, 260))

    _speed_label = _label(30)
    _speed_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    _place(_speed_label, Vector4(1, 1, 1, 1), Vector4(-300, -90, -24, -24))
    _speed_label.visible = false

    _health_bar = ProgressBar.new()
    _health_bar.show_percentage = false
    _health_bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
    var bg := StyleBoxFlat.new()
    bg.bg_color = Color(0.0, 0.0, 0.0, 0.5)
    var fill := StyleBoxFlat.new()
    fill.bg_color = Color(0.75, 0.15, 0.12)
    _health_bar.add_theme_stylebox_override("background", bg)
    _health_bar.add_theme_stylebox_override("fill", fill)
    _root.add_child(_health_bar)
    _place(_health_bar, Vector4(0, 1, 0, 1), Vector4(24, -40, 244, -26))

    _minimap = preload("res://scripts/minimap.gd").new()
    _minimap.name = "Minimap"
    _root.add_child(_minimap)
    _place(_minimap, Vector4(0, 1, 0, 1), Vector4(24, -280, 244, -60))

    _heat_label = _label(18, Color(0.9, 0.9, 0.9))
    _heat_label.text = "WANTED"
    _heat_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    _place(_heat_label, Vector4(1, 0, 1, 0), Vector4(-300, 62, -110, 88))
    for i in range(3):
        var pip := ColorRect.new()
        pip.mouse_filter = Control.MOUSE_FILTER_IGNORE
        pip.size = Vector2(18, 18)
        pip.pivot_offset = Vector2(9, 9)
        pip.rotation = PI * 0.25
        _root.add_child(pip)
        _place(pip, Vector4(1, 0, 1, 0), Vector4(-96 + i * 26, 66, -78 + i * 26, 84))
        _heat_pips.append(pip)
    set_heat(0)

    _flash = _rect(Color(0.8, 0.0, 0.0, 0.0))
    _fade = _rect(Color(0.0, 0.0, 0.0, 0.0))

    _glitch_label = _label(72, Color(0.9, 0.15, 0.15))
    _glitch_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    _glitch_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
    _place(_glitch_label, Vector4(0, 0, 1, 1), Vector4(0, 0, 0, 0))
    _glitch_label.visible = false

    # The big map (M) goes on top of everything.
    var big = preload("res://scripts/map_view.gd").new()
    big.name = "MapView"
    big.texture = _minimap.map_texture
    big.minimap = _minimap
    _root.add_child(big)
    _place(big, Vector4(0, 0, 1, 1), Vector4(0, 0, 0, 0))


func _process(delta: float) -> void:
    clock_minutes += delta  # one real second = one in-game minute
    var total := int(clock_minutes)
    _clock_label.text = "%02d:%02d" % [(total / 60) % 24, total % 60]

    if _character != null:
        _health_bar.max_value = _character.max_health
        _health_bar.value = _character.health
        if _character.vehicle != null:
            var vel: Vector3 = _character.vehicle.linear_velocity
            var txt := "%d mph" % int(vel.length() * 2.237)
            if _character.top_speed < 20.0:
                txt += "\nlimiter on"
            _speed_label.text = txt
            _speed_label.visible = true
        else:
            _speed_label.visible = false

    if _heat > 0:
        _heat_blink += delta
        var blue := int(_heat_blink * 4.0) % 2 == 0
        for i in range(_heat_pips.size()):
            if i < _heat:
                _heat_pips[i].color = Color(0.2, 0.4, 1.0) if blue else Color(1.0, 0.2, 0.2)

    if _glitching:
        _glitch_tick -= delta
        if _glitch_tick <= 0.0:
            _glitch_tick = 0.08
            _glitch_label.text = GLITCH_WORDS[randi() % GLITCH_WORDS.size()]
            _glitch_label.modulate.a = randf_range(0.3, 1.0)


func set_character(c) -> void:
    _minimap.character = c
    _character = c
    _name_label.text = c.display_name
    var col: Color = c.jacket_color
    _name_label.add_theme_color_override("font_color", col.lightened(0.35))


## Mission waypoint for the minimap (Vector3), or null for none.
func set_waypoint(at) -> void:
    _minimap.waypoint = at


func set_heat(level: int) -> void:
    _heat = level
    _heat_label.visible = level > 0
    for i in range(_heat_pips.size()):
        _heat_pips[i].visible = level > 0
        _heat_pips[i].color = Color(1.0, 0.85, 0.2) if i < level else Color(0.2, 0.2, 0.2, 0.6)


func set_objective(text: String) -> void:
    _objective_label.text = text


func show_message(text: String, duration := 4.0) -> void:
    if _message_tween != null and _message_tween.is_valid():
        _message_tween.kill()
    _message_label.text = text
    _message_label.modulate.a = 1.0
    _message_tween = create_tween()
    _message_tween.tween_interval(duration)
    _message_tween.tween_property(_message_label, "modulate:a", 0.0, 0.8)


func advance_clock(minutes: float) -> void:
    clock_minutes += minutes


func damage_flash() -> void:
    _pulse(Color(0.8, 0.0, 0.0), 0.35, 0.4)


func switch_flash() -> void:
    _pulse(Color(1.0, 1.0, 1.0), 0.25, 0.3)


func set_glitch(on: bool) -> void:
    _glitching = on
    _glitch_label.visible = on


func fade_to_black(duration: float) -> void:
    var tw := create_tween()
    tw.tween_property(_fade, "color:a", 1.0, duration)
    await tw.finished


func fade_from_black(duration: float) -> void:
    var tw := create_tween()
    tw.tween_property(_fade, "color:a", 0.0, duration)
    await tw.finished


# ---------------------------------------------------------------- helpers

func _pulse(colour: Color, strength: float, duration: float) -> void:
    _flash.color = Color(colour.r, colour.g, colour.b, strength)
    var tw := create_tween()
    tw.tween_property(_flash, "color:a", 0.0, duration)


func _label(size: int, colour := Color.WHITE) -> Label:
    var l := Label.new()
    l.add_theme_font_size_override("font_size", size)
    l.add_theme_color_override("font_color", colour)
    l.add_theme_color_override("font_outline_color", Color.BLACK)
    l.add_theme_constant_override("outline_size", 6)
    l.mouse_filter = Control.MOUSE_FILTER_IGNORE
    _root.add_child(l)
    return l


func _rect(colour: Color) -> ColorRect:
    var r := ColorRect.new()
    r.color = colour
    r.mouse_filter = Control.MOUSE_FILTER_IGNORE
    _root.add_child(r)
    r.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    return r


## anchors / offsets as (left, top, right, bottom)
func _place(c: Control, anchors: Vector4, offsets: Vector4) -> void:
    c.anchor_left = anchors.x
    c.anchor_top = anchors.y
    c.anchor_right = anchors.z
    c.anchor_bottom = anchors.w
    c.offset_left = offsets.x
    c.offset_top = offsets.y
    c.offset_right = offsets.z
    c.offset_bottom = offsets.w
