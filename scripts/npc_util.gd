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


## Returns the vehicle about to hit `body`, or null.
static func incoming_car(body: Node3D):
    for v in body.get_tree().get_nodes_in_group("vehicles"):
        var vel: Vector3 = v.linear_velocity
        vel.y = 0.0
        var speed := vel.length()
        if speed < 5.0:
            continue
        var car_pos: Vector3 = v.global_position
        var rel := body.global_position - car_pos
        rel.y = 0.0
        if rel.length() < 2.3 + speed * 0.06 and rel.dot(vel) > 0.0:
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
