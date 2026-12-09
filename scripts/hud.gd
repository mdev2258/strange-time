extends CanvasLayer
const Audio := preload("res://scripts/audio.gd")
## On-screen stuff, kept out of the way like GTA's: the radar and health bar stay;
## your name and the time show when you switch and then fade; objectives show when
## they change and then fade (the big map keeps them); wanted level is stars.
## The controls are a help box at the start and on F1. Plus the fade / glitch used
## by blackouts.

const GLITCH_WORDS := ["NEIL", "KANE", "N E I L", "K A N E", "WHO", "2B", "????", "KANEIL"]

var clock_minutes := 17.0 * 60.0 + 42.0
## Shown after the time ("Drizzle"); sky_cycle.gd keeps it up to date.
var weather_word := ""

var _character = null
var _root: Control
var _name_label: Label
var _clock_label: Label
var _objective_label: Label
var _message_label: Label
var _help_box: PanelContainer
var _objective := ""
var _who_tween: Tween
var _objective_tween: Tween
var _help_tween: Tween
var _health_bar: ProgressBar
var _fade: ColorRect
var _flash: ColorRect
var _glitch_label: Label
var _glitching := false
var _glitch_tick := 0.0
var _message_tween: Tween
var _heat := 0
var _stars: Control
var _minimap: Control
var _heat_blink := 0.0
var _money_label: Label
var _money_tween: Tween
var _status_label: Label
var _title_label: Label
var _sub_label: Label
var _title_tween: Tween
var _picture: TextureRect
var _picture_caption: Label
var name_override := ""           # the ending: one name


func _ready() -> void:
    add_to_group("hud")
    layer = 10
    _root = Control.new()
    _root.mouse_filter = Control.MOUSE_FILTER_IGNORE
    add_child(_root)
    _root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)

    # Who and when: bottom right, shown on a switch, then gone.
    _name_label = _label(40)
    _name_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    _place(_name_label, Vector4(1, 1, 1, 1), Vector4(-500, -120, -32, -68))
    _clock_label = _label(24, Color(0.9, 0.9, 0.9))
    _clock_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    _place(_clock_label, Vector4(1, 1, 1, 1), Vector4(-500, -70, -32, -36))
    _name_label.modulate.a = 0.0
    _clock_label.modulate.a = 0.0

    _help_box = _make_help()

    _objective_label = _label(22, Color(1.0, 0.92, 0.6))
    _objective_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    _objective_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _place(_objective_label, Vector4(0, 1, 1, 1), Vector4(80, -130, -80, -50))

    _message_label = _label(24)
    _message_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    _message_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _place(_message_label, Vector4(0, 0, 1, 0), Vector4(80, 120, -80, 260))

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
    _place(_health_bar, Vector4(0, 1, 0, 1), Vector4(30, -50, 238, -42))

    _minimap = preload("res://scripts/minimap.gd").new()
    _minimap.name = "Minimap"
    _root.add_child(_minimap)
    _place(_minimap, Vector4(0, 1, 0, 1), Vector4(24, -280, 244, -60))

    _stars = Control.new()
    _stars.mouse_filter = Control.MOUSE_FILTER_IGNORE
    _stars.draw.connect(_draw_stars)
    _root.add_child(_stars)
    _place(_stars, Vector4(1, 0, 1, 0), Vector4(-200, 24, -32, 64))
    set_heat(0)

    # The shared wallet, GTA-style under the stars. Neil earns it, Kane spends it.
    _money_label = _label(30, Color(0.45, 0.85, 0.45))
    _money_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    _place(_money_label, Vector4(1, 0, 1, 0), Vector4(-300, 66, -32, 104))
    _money_label.modulate.a = 0.0

    # Timers and meters for the mission at hand.
    _status_label = _label(24, Color(1.0, 1.0, 1.0))
    _status_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    _place(_status_label, Vector4(1, 0, 1, 0), Vector4(-420, 110, -32, 190))

    # Mission titles and MISSION PASSED.
    _title_label = _label(54, Color(1.0, 0.85, 0.3))
    _title_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    _place(_title_label, Vector4(0, 0.5, 1, 0.5), Vector4(40, -140, -40, -70))
    _title_label.modulate.a = 0.0
    _sub_label = _label(26, Color(0.95, 0.95, 0.95))
    _sub_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    _sub_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _place(_sub_label, Vector4(0, 0.5, 1, 0.5), Vector4(80, -70, -80, -10))
    _sub_label.modulate.a = 0.0

    # A picture on the screen (the CCTV still).
    _picture = TextureRect.new()
    _picture.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
    _picture.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
    _picture.mouse_filter = Control.MOUSE_FILTER_IGNORE
    _picture.visible = false
    var pm := ShaderMaterial.new()
    var sh := Shader.new()
    sh.code = """
shader_type canvas_item;
uniform float time_s;
void fragment() {
    vec2 uv = UV;
    float line = step(0.5, fract(uv.y * 160.0 + time_s * 2.0));
    vec3 c = texture(TEXTURE, uv).rgb;
    float l = dot(c, vec3(0.3, 0.59, 0.11)) * 1.4;
    float n = fract(sin(dot(uv * 431.0 + time_s, vec2(12.9898, 78.233))) * 43758.5453);
    l = l * (0.85 + 0.15 * line) + (n - 0.5) * 0.12;
    COLOR = vec4(vec3(l * 0.8, l, l * 0.75), 1.0);
}
"""
    pm.shader = sh
    _picture.material = pm
    _root.add_child(_picture)
    _place(_picture, Vector4(0.5, 0.5, 0.5, 0.5), Vector4(-360, -250, 360, 170))
    _picture_caption = _label(20, Color(0.8, 1.0, 0.8))
    _picture_caption.horizontal_alignment = HORIZONTAL_ALIGNMENT_LEFT
    _place(_picture_caption, Vector4(0.5, 0.5, 0.5, 0.5), Vector4(-350, -245, 350, -215))
    _picture_caption.visible = false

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
    big.hud = self
    _root.add_child(big)
    _place(big, Vector4(0, 0, 1, 1), Vector4(0, 0, 0, 0))


func _process(delta: float) -> void:
    clock_minutes += delta  # one real second = one in-game minute
    _clock_label.text = clock_text() + ("   " + weather_word if weather_word != "" else "")

    if _character != null:
        _health_bar.max_value = _character.max_health
        _health_bar.value = _character.health

    if _heat > 0:
        _heat_blink += delta
        _stars.queue_redraw()

    if _picture.visible:
        (_picture.material as ShaderMaterial).set_shader_parameter("time_s", Time.get_ticks_msec() / 1000.0)

    if _glitching:
        _glitch_tick -= delta
        if _glitch_tick <= 0.0:
            _glitch_tick = 0.08
            _glitch_label.text = GLITCH_WORDS[randi() % GLITCH_WORDS.size()]
            _glitch_label.modulate.a = randf_range(0.3, 1.0)


func set_character(c) -> void:
    _minimap.character = c
    _minimap.refresh_route()
    _character = c
    _name_label.text = name_override if name_override != "" else c.display_name
    var col: Color = c.jacket_color
    _name_label.add_theme_color_override("font_color", col.lightened(0.35))
    show_who()


## Name and time, bottom right, for a few seconds.
func show_who(duration := 4.0) -> void:
    if _who_tween != null and _who_tween.is_valid():
        _who_tween.kill()
    _name_label.modulate.a = 1.0
    _clock_label.modulate.a = 1.0
    _who_tween = create_tween()
    _who_tween.tween_interval(duration)
    _who_tween.set_parallel(true)
    _who_tween.tween_property(_name_label, "modulate:a", 0.0, 1.0)
    _who_tween.tween_property(_clock_label, "modulate:a", 0.0, 1.0)


func clock_text() -> String:
    var total := int(clock_minutes)
    return "%02d:%02d" % [(total / 60) % 24, total % 60]


func objective_text() -> String:
    return _objective


func _unhandled_input(event: InputEvent) -> void:
    if event.is_action_pressed("show_help"):
        _show_help(not (_help_box.visible and _help_box.modulate.a > 0.5), 0.0)


## Mission waypoint for the minimap (Vector3), or null for none.
func set_waypoint(at) -> void:
    _minimap.waypoint = at


func set_heat(level: int) -> void:
    _heat = level
    _heat_blink = 0.0
    _stars.visible = level > 0
    _stars.queue_redraw()


## Wanted stars, right-aligned, like GTA's: lit ones white, the rest faint.
## They flash for the first couple of seconds after the level changes.
func _draw_stars() -> void:
    var count := 3
    var r := 15.0
    var flashing := _heat_blink < 2.5 and int(_heat_blink * 6.0) % 2 == 1
    for i in range(count):
        var c := Vector2(_stars.size.x - r - 4.0 - (count - 1 - i) * (r * 2.4), _stars.size.y * 0.5)
        var pts := PackedVector2Array()
        for k in range(10):
            var a := -PI * 0.5 + k * PI / 5.0
            pts.append(c + Vector2(cos(a), sin(a)) * (r if k % 2 == 0 else r * 0.45))
        var lit := i < _heat and not flashing
        var outline := pts.duplicate()
        outline.append(pts[0])
        _stars.draw_colored_polygon(pts, Color(1, 1, 1, 0.95) if lit else Color(0, 0, 0, 0.35))
        _stars.draw_polyline(outline, Color(0, 0, 0, 0.85), 2.5, true)


func set_objective(text: String) -> void:
    if text == _objective:
        return
    _objective = text
    _objective_label.text = text
    if _objective_tween != null and _objective_tween.is_valid():
        _objective_tween.kill()
    _objective_label.modulate.a = 1.0 if text != "" else 0.0
    if text != "":
        Audio.play("blip", null, -8.0)
        _objective_tween = create_tween()
        _objective_tween.tween_interval(8.0)
        _objective_tween.tween_property(_objective_label, "modulate:a", 0.0, 1.0)


func show_message(text: String, duration := 4.0) -> void:
    if _message_tween != null and _message_tween.is_valid():
        _message_tween.kill()
    _message_label.text = text
    _message_label.modulate.a = 1.0
    _message_tween = create_tween()
    _message_tween.tween_interval(duration)
    _message_tween.tween_property(_message_label, "modulate:a", 0.0, 0.8)


## The wallet: shown when it changes, then fades. Pass the change to flash +/-.
func set_money(amount: int, change := 0) -> void:
    var txt := "£%d" % amount
    if change != 0:
        txt = ("+£%d   " % change if change > 0 else "-£%d   " % -change) + txt
    _money_label.text = txt
    _money_label.add_theme_color_override("font_color", Color(0.45, 0.85, 0.45) if change >= 0 else Color(0.9, 0.4, 0.35))
    if _money_tween != null and _money_tween.is_valid():
        _money_tween.kill()
    _money_label.modulate.a = 1.0
    _money_tween = create_tween()
    _money_tween.tween_interval(5.0)
    _money_tween.tween_property(_money_label, "modulate:a", 0.0, 1.0)


## Timer / meter text, top right. "" to clear.
func set_status(text: String) -> void:
    _status_label.text = text


## Big centred title, e.g. the mission name, or MISSION PASSED.
func show_title(title: String, sub := "", duration := 4.0, colour := Color(1.0, 0.85, 0.3)) -> void:
    if _title_tween != null and _title_tween.is_valid():
        _title_tween.kill()
    _title_label.text = title
    _title_label.add_theme_color_override("font_color", colour)
    _sub_label.text = sub
    _title_label.modulate.a = 1.0
    _sub_label.modulate.a = 1.0
    _title_tween = create_tween()
    _title_tween.tween_interval(duration)
    _title_tween.set_parallel(true)
    _title_tween.tween_property(_title_label, "modulate:a", 0.0, 0.8)
    _title_tween.tween_property(_sub_label, "modulate:a", 0.0, 0.8)


func show_picture(tex: Texture2D, caption := "") -> void:
    _picture.texture = tex
    _picture.visible = tex != null
    _picture_caption.text = caption
    _picture_caption.visible = tex != null and caption != ""


func set_blips(blips: Array) -> void:
    _minimap.blips = blips


func advance_clock(minutes: float) -> void:
    clock_minutes += minutes
    show_who(6.0)    # make them notice the time


func damage_flash() -> void:
    _pulse(Color(0.8, 0.0, 0.0), 0.35, 0.4)


func switch_flash() -> void:
    Audio.play("switch", null, -3.0)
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

## GTA-style help box, top left: the controls. Shown at the start, then on F1.
func _make_help() -> PanelContainer:
    var box := PanelContainer.new()
    box.mouse_filter = Control.MOUSE_FILTER_IGNORE
    var sb := StyleBoxFlat.new()
    sb.bg_color = Color(0, 0, 0, 0.75)
    sb.content_margin_left = 16
    sb.content_margin_right = 16
    sb.content_margin_top = 12
    sb.content_margin_bottom = 12
    box.add_theme_stylebox_override("panel", sb)
    var grid := GridContainer.new()
    grid.columns = 4
    grid.add_theme_constant_override("h_separation", 12)
    grid.add_theme_constant_override("v_separation", 4)
    var rows := [["WASD", "move", "Shift", "run"], ["Mouse", "look", "Click", "punch"],
            ["E", "get in / out", "Space", "jump / handbrake"], ["Tab", "switch", "M", "map"],
            ["Esc", "free the mouse", "F3", "graphics"], ["F1", "this help", "E", "look at / pick up"],
            ["F8", "skip mission (cheat)", "F7 (hold)", "restart story"], ["F4", "music on / off", "R", "radio: next track"],
            ["E", "train: on / off", "Space (hold)", "train: skip a stop"], ["V", "train: window seat", "", ""]]
    for row in rows:
        for i in row.size():
            var l := Label.new()
            l.text = row[i]
            l.add_theme_font_size_override("font_size", 16)
            if i % 2 == 0:
                l.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
                l.add_theme_color_override("font_color", Color(1.0, 0.85, 0.3))
            else:
                l.custom_minimum_size.x = 120
            grid.add_child(l)
    box.add_child(grid)
    _root.add_child(box)
    _place(box, Vector4(0, 0, 0, 0), Vector4(24, 24, 24, 24))
    box.modulate.a = 0.0
    box.visible = false
    _show_help.call_deferred(true, 12.0)
    return box


## Show the help box; hide it again after `hold` seconds (0: until F1 again).
func _show_help(on: bool, hold: float) -> void:
    if _help_tween != null and _help_tween.is_valid():
        _help_tween.kill()
    _help_box.visible = true
    _help_tween = create_tween()
    _help_tween.tween_property(_help_box, "modulate:a", 1.0 if on else 0.0, 0.25)
    if on and hold > 0.0:
        _help_tween.tween_interval(hold)
        _help_tween.tween_property(_help_box, "modulate:a", 0.0, 0.6)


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
