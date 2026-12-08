extends Node
## Front doors that lead somewhere else. The story flats are real houses on the
## street, and the flats themselves are built 20 m underneath them (the minimap
## and GPS still put you in the right place). Walk up to the door, press E, a
## quick fade, and you're through. Whoever's tagging along comes too.
##
## Anything below INSIDE_Y is indoors. route() is how objective markers and the
## other brother's walking find their way between the two: via the door.

const INSIDE_Y := -8.0
const REACH := 1.4            # how close to the door you need to be for E

static var current = null

var main = null
var links: Array = []         # {name, label, out, out_yaw, in, in_yaw, tags}
var _busy := false


func _enter_tree() -> void:
    current = self


func _exit_tree() -> void:
    if current == self:
        current = null


func setup(the_main) -> void:
    main = the_main


## out/in: where you stand on each side, just clear of the door; yaws: facing away from it.
func add(link_name: String, label: String, out_pos: Vector3, out_yaw: float, in_pos: Vector3, in_yaw: float) -> void:
    var l := {"name": link_name, "label": label, "out": out_pos, "out_yaw": out_yaw,
              "in": in_pos, "in_yaw": in_yaw, "tags": []}
    for side in [[out_pos, label + "  [E]"], [in_pos, "Out  [E]"]]:
        var tag := Label3D.new()
        tag.text = side[1]
        tag.modulate = Color(1.0, 0.85, 0.3)
        tag.outline_size = 8
        tag.font_size = 32
        tag.pixel_size = 0.005
        tag.billboard = BaseMaterial3D.BILLBOARD_ENABLED
        tag.no_depth_test = true
        tag.visible = false
        add_child(tag)
        tag.global_position = side[0] + Vector3.UP * 1.9
        l["tags"].append(tag)
    links.append(l)


static func is_inside(p: Vector3) -> bool:
    return p.y < INSIDE_Y


## Where to head for to get from `from` to `to`: `to` itself, or the door in between.
func route(from: Vector3, to: Vector3) -> Vector3:
    if is_inside(from) == is_inside(to) or links.is_empty():
        return to
    if is_inside(from):
        return _nearest(from, "in")["in"]
    return _nearest(to, "in")["out"]


func _nearest(p: Vector3, side: String) -> Dictionary:
    var best: Dictionary = links[0]
    var bd := INF
    for l in links:
        var d: float = (l[side] as Vector3).distance_squared_to(p)
        if d < bd:
            best = l
            bd = d
    return best


## The door c is standing at: [link, "out" or "in"], or [].
func at_door(c) -> Array:
    var p: Vector3 = c.global_position
    for l in links:
        for side in ["out", "in"]:
            if p.distance_to(l[side]) < REACH:
                return [l, side]
    return []


## E pressed: go through the door if c is at one. True if so.
func use(c) -> bool:
    if _busy or c.vehicle != null:
        return false
    var hit := at_door(c)
    if hit.is_empty():
        return false
    _go_through(c, hit[0], hit[1] == "out")
    return true


## The other brother, walking himself somewhere: through the door when he gets to it.
func pass_through(c) -> bool:
    var hit := at_door(c)
    if hit.is_empty():
        return false
    _move(c, hit[0], hit[1] == "out")
    return true


func _go_through(c, l: Dictionary, going_in: bool) -> void:
    _busy = true
    var hud = main.hud if main != null else null
    var player: bool = c.is_active and hud != null
    if player:
        await hud.fade_to_black(0.2)
    var from: Vector3 = c.global_position
    _move(c, l, going_in)
    # Whoever's following comes through behind.
    if main != null:
        for o in [main.neil, main.kane]:
            if o != null and o != c and o.present and o.leader == c and o.vehicle == null \
                    and o.global_position.distance_to(from) < 25.0:
                _move(o, l, going_in, 1.0)
    if player:
        main.rig.yaw = l["in_yaw"] if going_in else l["out_yaw"]
        main.rig.snap()
        await hud.fade_from_black(0.3)
    _busy = false


func _move(c, l: Dictionary, going_in: bool, behind := 0.0) -> void:
    var to: Vector3 = l["in"] if going_in else l["out"]
    var yaw: float = l["in_yaw"] if going_in else l["out_yaw"]
    # Facing yaw walks along (-sin, -cos); a follower stands a step behind and to the side.
    var fwd := Vector3(-sin(yaw), 0.0, -cos(yaw))
    var side := Vector3(-fwd.z, 0.0, fwd.x)
    c.teleport(to + Vector3.UP * 0.1 - fwd * behind * 0.3 + side * behind * 0.8, yaw)


func _process(_delta: float) -> void:
    if main == null or main.switcher == null:
        return
    var a = main.switcher.get_active()
    var p: Vector3 = a.global_position if a != null else Vector3.ZERO
    for l in links:
        for i in range(2):
            var spot: Vector3 = l["out"] if i == 0 else l["in"]
            l["tags"][i].visible = a != null and a.vehicle == null and not _busy and p.distance_to(spot) < 4.0
