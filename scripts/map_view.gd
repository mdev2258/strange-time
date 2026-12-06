extends Control
## The big map (M). Pauses the game and shows the whole of Pompey north-up:
## where you are, the mission waypoint, coppers, the story places and the
## landmarks. Scroll (or +/-) to zoom in on yourself, M again to close.

const PompeyMap := preload("res://scripts/pompey_map.gd")

const PLACES := {
    "neil_flat": "Flat 2B", "kane_flat": "Flat 2B", "pub": "The Anchor",
    "shop": "Hollis Local", "police": "Police", "garages": "Lock-ups",
}
const LANDMARKS := {
    "spinnaker": "Spinnaker Tower", "fratton_park": "Fratton Park", "southsea_castle": "Southsea Castle",
    "south_parade_pier": "South Parade Pier", "clarence_pier": "Clarence Pier", "fratton_station": "Fratton Station",
}
const ZOOMS := [1.0, 2.0, 4.0, 8.0]

var texture: Texture2D            # the minimap picture, shared with the radar
var minimap = null                # for the character + waypoint

var _zoom := 0
var _bounds: Rect2
var _view := Rect2()              # world rect currently shown
var _panel := Rect2()             # where on screen it's drawn
var _blink := 0.0


func _ready() -> void:
    process_mode = Node.PROCESS_MODE_ALWAYS
    mouse_filter = Control.MOUSE_FILTER_IGNORE
    visible = false
    _bounds = PompeyMap.bounds()


func _unhandled_input(event: InputEvent) -> void:
    if event.is_action_pressed("toggle_map"):
        _set_open(not visible)
        get_viewport().set_input_as_handled()
        return
    if not visible:
        return
    var zoom_in := false
    var zoom_out := false
    if event is InputEventMouseButton and event.pressed:
        zoom_in = event.button_index == MOUSE_BUTTON_WHEEL_UP
        zoom_out = event.button_index == MOUSE_BUTTON_WHEEL_DOWN
    elif event is InputEventKey and event.pressed:
        zoom_in = event.keycode in [KEY_EQUAL, KEY_KP_ADD]
        zoom_out = event.keycode in [KEY_MINUS, KEY_KP_SUBTRACT]
    if zoom_in or zoom_out:
        _zoom = clampi(_zoom + (1 if zoom_in else -1), 0, ZOOMS.size() - 1)
        get_viewport().set_input_as_handled()
        queue_redraw()


func _set_open(open: bool) -> void:
    visible = open
    get_tree().paused = open
    queue_redraw()


func _process(delta: float) -> void:
    if visible:
        _blink += delta
        queue_redraw()


func _to_screen(w: Vector2) -> Vector2:
    return _panel.position + (w - _view.position) / _view.size * _panel.size


func _draw() -> void:
    if texture == null or minimap == null:
        return
    var vp := get_viewport_rect().size
    draw_rect(Rect2(Vector2.ZERO, vp), Color(0, 0, 0, 0.75))

    # Fit the map into 86% of the screen, keeping its shape.
    var aspect := _bounds.size.x / _bounds.size.y
    var h := vp.y * 0.86
    var w := h * aspect
    if w > vp.x * 0.92:
        w = vp.x * 0.92
        h = w / aspect
    _panel = Rect2((vp - Vector2(w, h)) * 0.5, Vector2(w, h))

    # What part of Pompey to show: all of it, or a window round you.
    var character = minimap.character
    var me := _bounds.get_center()
    if character != null and is_instance_valid(character):
        me = Vector2(character.global_position.x, character.global_position.z)
    var size: Vector2 = _bounds.size / float(ZOOMS[_zoom])
    var origin: Vector2 = me - size * 0.5
    origin.x = clampf(origin.x, _bounds.position.x, _bounds.end.x - size.x)
    origin.y = clampf(origin.y, _bounds.position.y, _bounds.end.y - size.y)
    _view = Rect2(origin, size)

    var tex_size := texture.get_size()
    var src := Rect2((_view.position - _bounds.position) / _bounds.size * tex_size, _view.size / _bounds.size * tex_size)
    draw_texture_rect_region(texture, _panel, src)
    draw_rect(_panel, Color(0.9, 0.9, 0.9, 0.8), false, 2.0)

    var font := get_theme_default_font()
    var label_size := 15 if _zoom == 0 else 17

    # Landmarks.
    var lm: Dictionary = PompeyMap.data.get("landmarks", {})
    for key in LANDMARKS:
        if lm.has(key):
            _label(font, PompeyMap.v2(lm[key]), LANDMARKS[key], Color(0.75, 0.8, 0.85), label_size, Color(0.75, 0.8, 0.85, 0.9), 3.0)

    # Story places.
    for key in PLACES:
        var plot := PompeyMap.plot(key)
        if not plot.is_empty():
            _label(font, Vector2(plot["x"], plot["z"]), PLACES[key], Color(1.0, 0.95, 0.8), label_size, Color(0.95, 0.5, 0.2), 5.0)

    # Coppers.
    var flash := int(_blink * 4.0) % 2 == 0
    for p in get_tree().get_nodes_in_group("police"):
        var gp: Vector3 = (p as Node3D).global_position
        var at := _to_screen(Vector2(gp.x, gp.z))
        if _panel.has_point(at):
            draw_circle(at, 5.0, Color(0.95, 0.15, 0.15) if flash else Color(0.25, 0.45, 1.0))

    # Waypoint.
    if minimap.waypoint != null:
        var wp: Vector3 = minimap.waypoint
        var at := _to_screen(Vector2(wp.x, wp.z))
        at = at.clamp(_panel.position + Vector2(8, 8), _panel.end - Vector2(8, 8))
        draw_circle(at, 9.0, Color(0, 0, 0, 0.8))
        draw_circle(at, 7.0, Color(1.0, 0.85, 0.2))
        draw_circle(at, 2.5, Color(0, 0, 0, 0.8))

    # You, pulsing so you can find yourself.
    if character != null and is_instance_valid(character):
        var at := _to_screen(me)
        var pulse := 10.0 + 6.0 * (0.5 + 0.5 * sin(_blink * 5.0))
        draw_arc(at, pulse, 0.0, TAU, 24, Color(1, 1, 1, 0.6), 2.0)
        var f3: Vector3
        if character.vehicle != null:
            f3 = character.vehicle.global_basis.z
        else:
            f3 = -character._visual.global_basis.z
        var d := Vector2(f3.x, f3.z).normalized()
        if d == Vector2.ZERO:
            d = Vector2.UP
        var side := Vector2(-d.y, d.x)
        var pts := PackedVector2Array([at + d * 11.0, at - d * 7.0 + side * 8.0, at - d * 3.5, at - d * 7.0 - side * 8.0])
        draw_colored_polygon(pts, Color(0, 0, 0, 0.9))
        var inner := PackedVector2Array()
        for q in pts:
            inner.append(at + (q - at) * 0.72)
        draw_colored_polygon(inner, Color(1, 1, 1))

    # North arrow, title, help.
    var n_at := _panel.position + Vector2(_panel.size.x - 30, 34)
    draw_colored_polygon(PackedVector2Array([n_at + Vector2(0, -16), n_at + Vector2(9, 8), n_at + Vector2(-9, 8)]), Color(0.9, 0.9, 0.9))
    draw_string(font, n_at + Vector2(-6, 30), "N", HORIZONTAL_ALIGNMENT_LEFT, -1, 18, Color(0.9, 0.9, 0.9))
    draw_string(font, _panel.position + Vector2(0, -12), "PORTSMOUTH", HORIZONTAL_ALIGNMENT_LEFT, -1, 26, Color(1, 1, 1))
    var help := "M close  ·  scroll or +/- zoom (%dx)" % int(ZOOMS[_zoom])
    draw_string(font, Vector2(_panel.position.x, _panel.end.y + 26), help, HORIZONTAL_ALIGNMENT_LEFT, -1, 16, Color(0.8, 0.8, 0.8))


func _label(font: Font, w: Vector2, text: String, colour: Color, size: int, dot: Color, r: float) -> void:
    var at := _to_screen(w)
    if not _panel.grow(-4).has_point(at):
        return
    draw_circle(at, r + 1.5, Color(0, 0, 0, 0.8))
    draw_circle(at, r, dot)
    var pos := at + Vector2(r + 5, 5)
    var width := font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, size).x
    if pos.x + width > _panel.end.x - 4:
        pos.x = at.x - r - 5 - width  # no room on the right: put it on the left
    draw_string_outline(font, pos, text, HORIZONTAL_ALIGNMENT_LEFT, -1, size, 4, Color(0, 0, 0, 0.85))
    draw_string(font, pos, text, HORIZONTAL_ALIGNMENT_LEFT, -1, size, colour)
