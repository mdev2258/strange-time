extends RefCounted
## Shared bits for on-foot NPCs (pedestrians, police).
##
## Collision layers used across the project:
##   1 = world + player characters
##   2 = NPCs        (mask 1: walls, floor, players; they pass through each other)
##   3 = vehicles    (layer value 4, mask 1)
## Cars and NPCs don't physically collide, otherwise a kinematic pedestrian is a
## brick wall to a car. Instead NPCs check for incoming cars and get knocked flying.

const LAYER_WORLD := 1
const LAYER_NPC := 2
const LAYER_VEHICLE := 4

const PALETTE := [
    Color(0.2, 0.2, 0.22), Color(0.35, 0.3, 0.25), Color(0.15, 0.2, 0.3),
    Color(0.45, 0.15, 0.2), Color(0.25, 0.35, 0.25), Color(0.5, 0.45, 0.4),
    Color(0.3, 0.3, 0.4), Color(0.55, 0.35, 0.15),
]


const HAIR := [
    Color(0.2, 0.14, 0.09), Color(0.08, 0.06, 0.05), Color(0.55, 0.42, 0.25),
    Color(0.6, 0.6, 0.6), Color(0.45, 0.2, 0.1), Color(0.75, 0.65, 0.45),
]


## Returns the vehicle about to hit `body`, or null. Uses the car's footprint, not a
## circle round its middle: a circle wide enough for the bumper also took out everyone
## on the pavement you drove past.
static func incoming_car(body: Node3D):
    return _car_in_path(body, 5.0, 0.0, 0.15)


## A car that'll be on top of `body` within `seconds` (so they can jump out of the way).
static func car_coming(body: Node3D, seconds := 0.9):
    return _car_in_path(body, 3.0, seconds, 1.0)


static func _car_in_path(body: Node3D, min_speed: float, seconds: float, margin: float):
    for v in body.get_tree().get_nodes_in_group("vehicles"):
        var vel: Vector3 = v.linear_velocity
        vel.y = 0.0
        var speed := vel.length()
        if speed < min_speed:
            continue
        var xf: Transform3D = v.global_transform
        var rel := body.global_position - xf.origin
        rel.y = 0.0
        if rel.dot(vel) <= 0.0:
            continue
        var fwd := Vector3(xf.basis.z.x, 0.0, xf.basis.z.z).normalized()
        var right := Vector3(xf.basis.x.x, 0.0, xf.basis.x.z).normalized()
        var he: Vector2 = v.half_extents if "half_extents" in v else Vector2(0.9, 2.15)
        var along := rel.dot(fwd)
        if vel.dot(fwd) < 0.0:
            along = -along                       # reversing: the back's the front
        var side := absf(rel.dot(right))
        var reach := he.y + 0.3 + speed * (0.025 + seconds)
        if side < he.x + margin and along > -he.y and along < reach:
            return v
    return null


static func report_crime(body: Node, severity: int, where: Vector3) -> void:
    var wanted = body.get_tree().get_first_node_in_group("wanted")
    if wanted != null:
        wanted.report_crime(severity, where)


static func panic_nearby(body: Node, where: Vector3, radius := 14.0) -> void:
    for p in body.get_tree().get_nodes_in_group("pedestrians"):
        var pos: Vector3 = p.global_position
        if pos.distance_to(where) < radius:
            p.panic(where)
