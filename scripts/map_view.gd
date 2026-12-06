extends Control
## The big map (M), GTA-style. Pauses the game and fills the screen with Pompey,
## north up, starting on you.
##   Pan: drag with the mouse, or WASD / arrows / left stick.
##   Zoom: mouse wheel (towards the cursor), +/-, or the triggers.
##   Waypoint: right-click, double-click, Enter or (A) drops one where the cursor
##   is, snapped to the nearest road; do it again on it to remove it. The sat nav
##   then draws the way there, here and on the radar.
##   Hover over a blip for its name. M, Esc or (B) to go back.

const PompeyMap := preload("res://scripts/pompey_map.gd")

const PLACES := {
    "neil_flat": "Flat 2B", "kane_flat": "Flat 2B", "pub": "The Anchor",
    "shop": "Hollis Local", "police": "Police Station", "garages": "Lock-ups",
}
const LANDMARKS := {
    "spinnaker": "Spinnaker Tower", "fratton_park": "Fratton Park", "southsea_castle": "Southsea Castle",
    "south_parade_pier": "South Parade Pier", "clarence_pier": "Clarence Pier", "fratton_station": "Fratton Station",
}
const SEA := Color(0.13, 0.2, 0.25)
const ORANGE := Color(0.95, 0.55, 0.15)
const GREY := Color(0.8, 0.83, 0.86)
const BAR := Color(0.0, 0.0, 0.0, 0.72)
const PAN_SPEED := 900.0        # screen pixels a second, keys / stick
const ZOOM_STEP := 1.3
const DOUBLE_CLICK := 0.3

var texture: Texture2D            # the minimap picture, shared with the radar
var minimap = null                # character, waypoints and route live there
var hud = null                    # for the clock and objective

var _bounds: Rect2
var _centre := Vector2.ZERO       # world point in the middle of the screen
var _scale := 0.0                 # screen pixels per metre
var _want_scale := 0.0
var _zoom_anchor := Vector2.ZERO  # screen point that stays put while zooming
var _cursor := Vector2.ZERO
var _dragging := false
var _drag_moved := 0.0
var _last_click := -1.0
var _mouse_before := Input.MOUSE_MODE_CAPTURED
var _blink := 0.0
var _hover := ""


func _ready() -> void:
    process_mode = Node.PROCESS_MODE_ALWAYS
    mouse_filter = Control.MOUSE_FILTER_IGNORE
    texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
    visible = false
    _bounds = PompeyMap.bounds()


func is_open() -> bool:
    return visible


func _set_open(open: bool) -> void:
    if open == visible:
        return
    visible = open
    get_tree().paused = open
    if open:
        _mouse_before = Input.mouse_mode
        Input.mouse_mode = Input.MOUSE_MODE_HIDDEN   # we draw our own cursor
        var vp := get_viewport_rect().size
        _cursor = vp * 0.5
        var me = _me()
        _centre = me if me != null else _bounds.get_center()
        if _scale <= 0.0:
            _scale = vp.y / 900.0      # about 900 m top to bottom
        _want_scale = _scale
        _dragging = false
        if minimap != null:
            minimap.refresh_route()
    else:
        Input.mouse_mode = _mouse_before
    queue_redraw()


func _unhandled_input(event: InputEvent) -> void:
    if not visible:
        if event.is_action_pressed("toggle_map"):
            _set_open(true)
            get_viewport().set_input_as_handled()
        return
    get_viewport().set_input_as_handled()   # nothing gets past the map
    if event.is_action_pressed("toggle_map") or event.is_action_pressed("toggle_mouse") \
            or (event is InputEventJoypadButton and event.pressed and event.button_index == JOY_BUTTON_B):
        _set_open(false)
        return

    if event is InputEventMouseMotion:
        _cursor = event.position
        if _dragging:
            _centre -= event.relative / _scale
            _drag_moved += event.relative.length()
    elif event is InputEventMouseButton:
        _cursor = event.position
        match event.button_index:
            MOUSE_BUTTON_WHEEL_UP:
                if event.pressed:
                    _zoom(ZOOM_STEP, event.position)
            MOUSE_BUTTON_WHEEL_DOWN:
                if event.pressed:
                    _zoom(1.0 / ZOOM_STEP, event.position)
            MOUSE_BUTTON_RIGHT:
                if event.pressed:
                    _toggle_waypoint()
            MOUSE_BUTTON_LEFT:
                if event.pressed:
                    var now := Time.get_ticks_msec() / 1000.0
                    if now - _last_click < DOUBLE_CLICK and _drag_moved < 6.0:
                        _toggle_waypoint()
                        _last_click = -1.0
                    else:
                        _last_click = now
                    _dragging = true
                    _drag_moved = 0.0
                else:
                    _dragging = false
    elif event is InputEventKey and event.pressed and not event.echo:
        match event.keycode:
            KEY_ENTER, KEY_KP_ENTER:
                _toggle_waypoint()
            KEY_EQUAL, KEY_KP_ADD:
                _zoom(ZOOM_STEP, get_viewport_rect().size * 0.5)
            KEY_MINUS, KEY_KP_SUBTRACT:
                _zoom(1.0 / ZOOM_STEP, get_viewport_rect().size * 0.5)
    elif event is InputEventJoypadButton and event.pressed and event.button_index == JOY_BUTTON_A:
        _toggle_waypoint()


func _zoom(factor: float, anchor: Vector2) -> void:
    _want_scale = clampf(_want_scale * factor, _min_scale(), _max_scale())
    _zoom_anchor = anchor


func _min_scale() -> float:
    var vp := get_viewport_rect().size
    return minf(vp.x / _bounds.size.x, vp.y / _bounds.size.y) * 0.95


func _max_scale() -> float:
    return get_viewport_rect().size.y / 100.0     # 100 m top to bottom


func _process(delta: float) -> void:
    if not visible:
        return
    _blink += delta
    var vp := get_viewport_rect().size

    # Keys / stick pan, with the cursor parked in the middle like a pad.
    var pan := Input.get_vector("move_left", "move_right", "move_forward", "move_back")
    if pan.length() > 0.1:
        _centre += pan * PAN_SPEED * delta / _scale
        _cursor = vp * 0.5
    # Triggers zoom.
    var trig := Input.get_joy_axis(0, JOY_AXIS_TRIGGER_RIGHT) - Input.get_joy_axis(0, JOY_AXIS_TRIGGER_LEFT)
    if absf(trig) > 0.15:
        _want_scale = clampf(_want_scale * pow(3.0, trig * delta), _min_scale(), _max_scale())
        _zoom_anchor = _cursor

    # Smooth zoom, keeping the world point under the anchor still.
    if absf(_want_scale - _scale) > 0.0001:
        var w := _to_world(_zoom_anchor)
        _scale = lerpf(_scale, _want_scale, 1.0 - exp(-14.0 * delta))
        _centre += w - _to_world(_zoom_anchor)

    # Don't let the map wander off the screen.
    var half := vp * 0.5 / _scale
    var lo := _bounds.position + half * 0.2
    var hi := _bounds.end - half * 0.2
    _centre = Vector2(clampf(_centre.x, minf(lo.x, hi.x), maxf(lo.x, hi.x)),
            clampf(_centre.y, minf(lo.y, hi.y), maxf(lo.y, hi.y)))
    queue_redraw()


func _to_screen(w: Vector2) -> Vector2:
    return get_viewport_rect().size * 0.5 + (w - _centre) * _scale


func _to_world(s: Vector2) -> Vector2:
    return _centre + (s - get_viewport_rect().size * 0.5) / _scale


func _me():
    if minimap == null or minimap.character == null or not is_instance_valid(minimap.character):
        return null
    var p: Vector3 = minimap.character.global_position
    return Vector2(p.x, p.z)


func _toggle_waypoint() -> void:
    if minimap == null:
        return
    if minimap.user_waypoint != null:
        var u: Vector3 = minimap.user_waypoint
        if _to_screen(Vector2(u.x, u.z)).distance_to(_cursor) < 24.0:
            minimap.set_user_waypoint(null)
            return
    var w := PompeyMap.nearest_road_point(_to_world(_cursor))
    minimap.set_user_waypoint(Vector3(w.x, 0.0, w.y))


# ---------------------------------------------------------------- drawing

func _draw() -> void:
    if texture == null or minimap == null:
        return
    var vp := get_viewport_rect().size
    draw_rect(Rect2(Vector2.ZERO, vp), SEA)

    # The part of the map picture that's on screen.
    var view := Rect2(_to_world(Vector2.ZERO), vp / _scale).intersection(_bounds)
    if view.size.x > 0.0 and view.size.y > 0.0:
        var tex_size := texture.get_size()
        var src := Rect2((view.position - _bounds.position) / _bounds.size * tex_size, view.size / _bounds.size * tex_size)
        draw_texture_rect_region(texture, Rect2(_to_screen(view.position), view.size * _scale), src)

    # Sat-nav route.
    var route: PackedVector2Array = minimap.route
    if route.size() > 1:
        var pts := PackedVector2Array()
        for p in route:
            pts.append(_to_screen(p))
        draw_polyline(pts, Color(0, 0, 0, 0.55), 9.0, true)
        draw_polyline(pts, minimap.route_colour(), 5.0, true)

    var font := get_theme_default_font()
    var blips := []    # [screen pos, name] for hover

    # Landmarks: small grey diamonds.
    var lm: Dictionary = PompeyMap.data.get("landmarks", {})
    for key in LANDMARKS:
        if lm.has(key):
            var at := _to_screen(PompeyMap.v2(lm[key]))
            _diamond(at, 6.0, GREY)
            blips.append([at, LANDMARKS[key]])

    # Story places: orange discs.
    for key in PLACES:
        var plot := PompeyMap.plot(key)
        if not plot.is_empty():
            var at := _to_screen(Vector2(plot["x"], plot["z"]))
            draw_circle(at, 8.5, Color(0, 0, 0, 0.85))
            draw_circle(at, 6.5, ORANGE)
            draw_circle(at, 2.2, Color(1, 1, 1, 0.9))
            blips.append([at, PLACES[key]])

    # Coppers.
    var flash := int(_blink * 4.0) % 2 == 0
    for p in get_tree().get_nodes_in_group("police"):
        var gp: Vector3 = (p as Node3D).global_position
        var at := _to_screen(Vector2(gp.x, gp.z))
        draw_circle(at, 6.5, Color(0, 0, 0, 0.8))
        draw_circle(at, 5.0, Color(0.95, 0.15, 0.15) if flash else Color(0.25, 0.45, 1.0))
        blips.append([at, "Police"])

    # Mission and job starts.
    for b in minimap.blips:
        var bp: Vector3 = b[0]
        var at := _to_screen(Vector2(bp.x, bp.z))
        draw_circle(at, 11.0, Color(0, 0, 0, 0.85))
        draw_circle(at, 9.0, b[1])
        draw_string(font, at + Vector2(-5, 5), String(b[2]), HORIZONTAL_ALIGNMENT_LEFT, -1, 15, Color(0.05, 0.05, 0.05))
        blips.append([at, String(b[3])])

    # Waypoints.
    if minimap.waypoint != null:
        var wp: Vector3 = minimap.waypoint
        var at := _to_screen(Vector2(wp.x, wp.z))
        draw_circle(at, 10.0, Color(0, 0, 0, 0.85))
        draw_circle(at, 8.0, minimap.YELLOW)
        draw_circle(at, 3.0, Color(0, 0, 0, 0.85))
        blips.append([at, "Mission"])
    if minimap.user_waypoint != null:
        var uw: Vector3 = minimap.user_waypoint
        var at := _to_screen(Vector2(uw.x, uw.z))
        _flag(at, minimap.PURPLE)
        blips.append([at, "Waypoint"])

    # You.
    var me = _me()
    if me != null:
        var at := _to_screen(me)
        var c = minimap.character
        var f3: Vector3 = c.vehicle.global_basis.z if c.vehicle != null else -c._visual.global_basis.z
        _arrow(at, Vector2(f3.x, f3.z), 1.0 + 0.12 * sin(_blink * 6.0))
        blips.append([at, String(c.display_name)])

    _draw_cursor(font, blips)
    _draw_chrome(font, vp)


func _diamond(at: Vector2, r: float, col: Color) -> void:
    var o := PackedVector2Array([at + Vector2(0, -r - 2), at + Vector2(r + 2, 0), at + Vector2(0, r + 2), at + Vector2(-r - 2, 0)])
    draw_colored_polygon(o, Color(0, 0, 0, 0.85))
    var i := PackedVector2Array([at + Vector2(0, -r), at + Vector2(r, 0), at + Vector2(0, r), at + Vector2(-r, 0)])
    draw_colored_polygon(i, col)


func _flag(at: Vector2, col: Color) -> void:
    draw_line(at, at + Vector2(0, -26), Color(0, 0, 0, 0.9), 4.0)
    draw_line(at, at + Vector2(0, -26), Color(0.95, 0.95, 0.95), 2.0)
    var flag := PackedVector2Array([at + Vector2(1, -26), at + Vector2(17, -20), at + Vector2(1, -14)])
    draw_colored_polygon(flag, col)
    draw_polyline(PackedVector2Array([flag[0], flag[1], flag[2]]), Color(0, 0, 0, 0.9), 1.5)
    draw_circle(at, 3.5, Color(0, 0, 0, 0.9))
    draw_circle(at, 2.0, col)


func _arrow(at: Vector2, dir: Vector2, s: float) -> void:
    var d := dir.normalized() if dir.length() > 0.01 else Vector2.UP
    var side := Vector2(-d.y, d.x)
    var pts := PackedVector2Array([at + d * 13.0 * s, at - d * 8.0 * s + side * 9.5 * s, at - d * 4.0 * s, at - d * 8.0 * s - side * 9.5 * s])
    draw_colored_polygon(pts, Color(0, 0, 0, 0.9))
    var inner := PackedVector2Array()
    for q in pts:
        inner.append(at + (q - at) * 0.72)
    draw_colored_polygon(inner, Color(1, 1, 1))


## Crosshair cursor, and the name of whatever's under it.
func _draw_cursor(font: Font, blips: Array) -> void:
    var best := 18.0
    _hover = ""
    for b in blips:
        var d: float = (b[0] as Vector2).distance_to(_cursor)
        if d < best:
            best = d
            _hover = b[1]
    var c := _cursor
    var col := Color(1, 1, 1, 0.95)
    for dir in [Vector2.UP, Vector2.DOWN, Vector2.LEFT, Vector2.RIGHT]:
        draw_line(c + dir * 6.0, c + dir * 16.0, Color(0, 0, 0, 0.7), 4.0)
        draw_line(c + dir * 6.0, c + dir * 16.0, col, 2.0)
    draw_arc(c, 10.0, 0.0, TAU, 24, Color(0, 0, 0, 0.6), 3.5)
    draw_arc(c, 10.0, 0.0, TAU, 24, col, 1.5)
    if _hover != "":
        var size := font.get_string_size(_hover, HORIZONTAL_ALIGNMENT_LEFT, -1, 18)
        var box := Rect2(c + Vector2(20, -34), size + Vector2(20, 14))
        draw_rect(box, Color(0, 0, 0, 0.8))
        draw_rect(Rect2(box.position, Vector2(4, box.size.y)), Color(1, 1, 1, 0.9))
        draw_string(font, box.position + Vector2(12, 7 + size.y * 0.78), _hover, HORIZONTAL_ALIGNMENT_LEFT, -1, 18, Color.WHITE)


## Top bar, legend, objective, button prompts.
func _draw_chrome(font: Font, vp: Vector2) -> void:
    # Top bar: where, who, when.
    draw_rect(Rect2(0, 0, vp.x, 64), BAR)
    draw_string(font, Vector2(36, 43), "PORTSMOUTH", HORIZONTAL_ALIGNMENT_LEFT, -1, 30, Color.WHITE)
    var who := ""
    if minimap.character != null and is_instance_valid(minimap.character):
        who = String(minimap.character.display_name).to_upper()
    var when: String = hud.clock_text() if hud != null else ""
    var right := "%s    %s" % [who, when]
    var rw := font.get_string_size(right, HORIZONTAL_ALIGNMENT_LEFT, -1, 22).x
    draw_string(font, Vector2(vp.x - 36 - rw, 40), right, HORIZONTAL_ALIGNMENT_LEFT, -1, 22, Color(0.92, 0.92, 0.92))

    # Legend.
    var items := [["you", "You"], ["waypoint", "Waypoint"], ["mission", "Mission"],
            ["place", "Places"], ["landmark", "Landmarks"], ["police", "Police"]]
    var lx := vp.x - 220.0
    var ly := 90.0
    draw_rect(Rect2(lx, ly, 190, 22 + items.size() * 30), BAR)
    for i in items.size():
        var at := Vector2(lx + 24, ly + 26 + i * 30)
        match items[i][0]:
            "you": _arrow(at, Vector2.UP, 0.8)
            "waypoint": _flag(at + Vector2(-4, 10), minimap.PURPLE)
            "mission":
                draw_circle(at, 8.0, Color(0, 0, 0, 0.85))
                draw_circle(at, 6.0, minimap.YELLOW)
            "place":
                draw_circle(at, 8.0, Color(0, 0, 0, 0.85))
                draw_circle(at, 6.0, ORANGE)
            "landmark": _diamond(at, 5.0, GREY)
            "police":
                draw_circle(at, 6.5, Color(0, 0, 0, 0.8))
                draw_circle(at, 5.0, Color(0.95, 0.15, 0.15))
        draw_string(font, at + Vector2(24, 6), items[i][1], HORIZONTAL_ALIGNMENT_LEFT, -1, 17, Color(0.92, 0.92, 0.92))

    # Current objective, bottom left.
    var obj: String = hud.objective_text() if hud != null else ""
    if obj != "":
        var lines := obj.split("\n")
        var h := 30.0 + 24.0 * lines.size()
        var w := 0.0
        for l in lines:
            w = maxf(w, font.get_string_size(l, HORIZONTAL_ALIGNMENT_LEFT, -1, 18).x)
        var box := Rect2(36, vp.y - 60 - h, w + 40, h)
        draw_rect(box, BAR)
        draw_rect(Rect2(box.position, Vector2(4, box.size.y)), minimap.YELLOW)
        for i in lines.size():
            draw_string(font, box.position + Vector2(20, 34 + i * 24), lines[i], HORIZONTAL_ALIGNMENT_LEFT, -1, 18, Color.WHITE)

    # Button prompts, bottom right, like GTA's.
    var prompts := [["Enter", "Waypoint" if minimap.user_waypoint == null else "Remove waypoint"],
            ["Scroll", "Zoom"], ["Drag", "Move"], ["M", "Back"]]
    var x := vp.x - 36.0
    for i in range(prompts.size() - 1, -1, -1):
        var key: String = prompts[i][0]
        var label: String = prompts[i][1]
        var lw := font.get_string_size(label, HORIZONTAL_ALIGNMENT_LEFT, -1, 17).x
        var kw := font.get_string_size(key, HORIZONTAL_ALIGNMENT_LEFT, -1, 15).x + 14.0
        x -= lw
        draw_string(font, Vector2(x, vp.y - 30), label, HORIZONTAL_ALIGNMENT_LEFT, -1, 17, Color(0.95, 0.95, 0.95))
        x -= kw + 8.0
        var kb := Rect2(x, vp.y - 50, kw, 26)
        draw_rect(kb, Color(0.95, 0.95, 0.95))
        draw_string(font, Vector2(x + 7, vp.y - 31), key, HORIZONTAL_ALIGNMENT_LEFT, -1, 15, Color(0.05, 0.05, 0.05))
        x -= 26.0
