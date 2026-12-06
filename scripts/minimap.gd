extends Control
## GTA-style radar, bottom left. A round window onto pompey_minimap.png that
## follows whoever you're playing and turns with the camera. On top: you (arrow),
## the sat-nav route, your own waypoint (purple) or the mission's (yellow), pinned
## to the rim when off the edge, coppers (flashing red/blue) and N for north.
## The big map reads the waypoints and route from here.

const PompeyMap := preload("res://scripts/pompey_map.gd")
const Gps := preload("res://scripts/gps.gd")
const YELLOW := Color(1.0, 0.85, 0.2)
const PURPLE := Color(0.72, 0.38, 0.95)
const ARRIVED := 15.0          # metres: close enough to your own waypoint to clear it
const MAP_TEXTURE := "res://assets/map/pompey_minimap.png"
const RANGE_ON_FOOT := 110.0   # metres from centre to rim
const RANGE_DRIVING := 220.0

var character = null           # set by the HUD
var waypoint = null            # mission waypoint: Vector3 or null
var blips: Array = []          # mission starts and odd jobs: [Vector3, Color, letter, name]
var user_waypoint = null       # set on the big map: Vector3 or null
var route := PackedVector2Array()   # world x/z, to user_waypoint if set, else waypoint
var _route_timer := 0.0
var map_texture: Texture2D     # the whole map picture (the big map uses it too)

var _map: ColorRect
var _mat: ShaderMaterial
var _range := RANGE_ON_FOOT
var _centre := Vector2.ZERO
var _fwd := Vector2(0, -1)
var _blink := 0.0

const SHADER := """
shader_type canvas_item;
uniform sampler2D map_tex : filter_linear_mipmap;
uniform vec2 centre;
uniform vec2 fwd;
uniform float range_m;
uniform vec4 bounds;
const vec3 SEA = vec3(34.0, 52.0, 64.0) / 255.0;
void fragment() {
    vec2 p = UV * 2.0 - 1.0;
    float d = length(p);
    vec2 right = vec2(-fwd.y, fwd.x);
    vec2 w = centre + (p.x * right - p.y * fwd) * range_m;
    vec2 uv = (w - bounds.xy) / bounds.zw;
    vec3 c = texture(map_tex, uv).rgb;
    if (uv.x < 0.0 || uv.y < 0.0 || uv.x > 1.0 || uv.y > 1.0) {
        c = SEA;
    }
    c = mix(c, vec3(0.04), smoothstep(0.92, 0.94, d));
    COLOR = vec4(c, 0.92 * (1.0 - smoothstep(0.985, 1.0, d)));
}
"""


func _ready() -> void:
    mouse_filter = Control.MOUSE_FILTER_IGNORE
    _map = ColorRect.new()
    _map.mouse_filter = Control.MOUSE_FILTER_IGNORE
    _map.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    _mat = ShaderMaterial.new()
    var sh := Shader.new()
    sh.code = SHADER
    _mat.shader = sh
    _map.material = _mat
    add_child(_map)
    # Drawn on top of the map rect.
    _map.show_behind_parent = true

    var tex: Texture2D = load(MAP_TEXTURE)
    if tex == null:
        visible = false
        return
    # Mipmaps, so zooming out to driving range doesn't shimmer.
    var img := tex.get_image()
    if img.is_compressed():
        img.decompress()
    img.generate_mipmaps()
    map_texture = ImageTexture.create_from_image(img)
    _mat.set_shader_parameter("map_tex", map_texture)
    var b := PompeyMap.bounds()
    _mat.set_shader_parameter("bounds", Vector4(b.position.x, b.position.y, b.size.x, b.size.y))


func _process(delta: float) -> void:
    if character == null or not is_instance_valid(character):
        return
    _blink += delta
    var pos: Vector3 = character.global_position
    _centre = Vector2(pos.x, pos.z)
    var cam := get_viewport().get_camera_3d()
    if cam != null:
        var f := -cam.global_basis.z
        var flat := Vector2(f.x, f.z)
        if flat.length() > 0.05:
            _fwd = flat.normalized()
    _update_route(delta)
    var want := RANGE_DRIVING if character.vehicle != null else RANGE_ON_FOOT
    _range = lerpf(_range, want, 1.0 - exp(-2.0 * delta))
    _mat.set_shader_parameter("centre", _centre)
    _mat.set_shader_parameter("fwd", _fwd)
    _mat.set_shader_parameter("range_m", _range)
    queue_redraw()


## Where the sat nav is taking you, or null.
func target():
    return user_waypoint if user_waypoint != null else waypoint


func route_colour() -> Color:
    return PURPLE if user_waypoint != null else YELLOW


func set_user_waypoint(at) -> void:
    user_waypoint = at
    refresh_route()


func refresh_route() -> void:
    _route_timer = 0.0
    _update_route(0.0)


func _update_route(delta: float) -> void:
    if user_waypoint != null:
        var u: Vector3 = user_waypoint
        if Vector2(u.x, u.z).distance_to(_centre) < ARRIVED:
            user_waypoint = null
            _route_timer = 0.0
    _route_timer -= delta
    if _route_timer > 0.0:
        return
    _route_timer = 0.5
    var t = target()
    if t == null or character == null or not is_instance_valid(character):
        route = PackedVector2Array()
        return
    var to: Vector3 = t
    var from: Vector3 = character.global_position
    route = Gps.route(Vector2(from.x, from.z), Vector2(to.x, to.z))


## World x/z -> point on the radar, relative to its centre, in pixels.
func _to_radar(w: Vector2) -> Vector2:
    var rel := w - _centre
    var right := Vector2(-_fwd.y, _fwd.x)
    return Vector2(rel.dot(right), -rel.dot(_fwd)) / _range * (size.x * 0.5)


func _draw() -> void:
    if character == null or not is_instance_valid(character):
        return
    var c := size * 0.5
    var r := size.x * 0.5
    var rim := r * 0.86

    # North.
    var north := _to_radar(_centre + Vector2(0, -1)).normalized() * rim
    var font := get_theme_default_font()
    draw_circle(c + north, 10.0, Color(0.05, 0.05, 0.05, 0.9))
    draw_string(font, c + north + Vector2(-5, 5), "N", HORIZONTAL_ALIGNMENT_LEFT, -1, 14, Color(0.9, 0.9, 0.9))

    # Coppers.
    var flash := int(_blink * 4.0) % 2 == 0
    for p in get_tree().get_nodes_in_group("police"):
        var gp: Vector3 = (p as Node3D).global_position
        var at := _to_radar(Vector2(gp.x, gp.z))
        if at.length() < rim:
            draw_circle(c + at, 4.0, Color(0.95, 0.15, 0.15) if flash else Color(0.25, 0.45, 1.0))

    # Mission and job starts: letters in coloured discs, pinned to the rim if far.
    for b in blips:
        var bp: Vector3 = b[0]
        var at := _to_radar(Vector2(bp.x, bp.z))
        if at.length() > rim:
            at = at.normalized() * rim
        draw_circle(c + at, 9.0, Color(0, 0, 0, 0.85))
        draw_circle(c + at, 7.5, b[1])
        draw_string(font, c + at + Vector2(-4.5, 5), String(b[2]), HORIZONTAL_ALIGNMENT_LEFT, -1, 13, Color(0.05, 0.05, 0.05))

    # Sat-nav route, clipped to the circle.
    if route.size() > 1:
        var col := route_colour()
        var prev := _to_radar(route[0])
        for i in range(1, route.size()):
            var cur := _to_radar(route[i])
            var a := prev
            var b := cur
            prev = cur
            if a.length() > rim and b.length() > rim:
                continue
            if a.length() > rim:
                a = _clip(b, a, rim)
            if b.length() > rim:
                b = _clip(a, b, rim)
            draw_line(c + a, c + b, Color(0, 0, 0, 0.6), 6.0)
            draw_line(c + a, c + b, col, 3.5)

    # Waypoints: on the map if in range, otherwise pinned to the rim.
    for wp_col in [[waypoint, YELLOW], [user_waypoint, PURPLE]]:
        if wp_col[0] == null:
            continue
        var wp: Vector3 = wp_col[0]
        var at := _to_radar(Vector2(wp.x, wp.z))
        var colour: Color = wp_col[1]
        if at.length() > rim:
            at = at.normalized() * rim
            draw_circle(c + at, 7.0, Color(0, 0, 0, 0.8))
            draw_circle(c + at, 5.0, colour)
        else:
            draw_circle(c + at, 7.0, Color(0, 0, 0, 0.8))
            draw_circle(c + at, 5.5, colour)
            draw_circle(c + at, 2.0, Color(0, 0, 0, 0.8))

    # You.
    var f3: Vector3
    if character.vehicle != null:
        f3 = character.vehicle.global_basis.z
    else:
        f3 = -character._visual.global_basis.z
    var d := _to_radar(_centre + Vector2(f3.x, f3.z)).normalized()
    if d == Vector2.ZERO:
        d = Vector2.UP
    var side := Vector2(-d.y, d.x)
    var tip := c + d * 9.0
    var pts := PackedVector2Array([tip, c - d * 6.0 + side * 6.5, c - d * 3.0, c - d * 6.0 - side * 6.5])
    draw_colored_polygon(pts, Color(0, 0, 0, 0.85))
    var inner := PackedVector2Array()
    for p in pts:
        inner.append(c + (p - c) * 0.72)
    draw_colored_polygon(inner, Color(1, 1, 1))


## Point where the segment from inside (|inside| <= r) to outside crosses the circle.
func _clip(inside: Vector2, outside: Vector2, r: float) -> Vector2:
    var d := outside - inside
    var a := d.dot(d)
    var b := 2.0 * inside.dot(d)
    var cc := inside.dot(inside) - r * r
    var t := (-b + sqrt(maxf(b * b - 4.0 * a * cc, 0.0))) / (2.0 * maxf(a, 0.0001))
    return inside + d * clampf(t, 0.0, 1.0)
