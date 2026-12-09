extends CharacterBody3D
## Someone out walking. Follows the pavements of the real street graph, picking
## a turning at each junction, legs it if anything kicks off nearby, grasses you
## up if you hit them. main.gd spawns them around the player and bins far ones.

const Humanoid := preload("res://scripts/humanoid.gd")
const NpcUtil := preload("res://scripts/npc_util.gd")
const Audio := preload("res://scripts/audio.gd")
const PompeyMap := preload("res://scripts/pompey_map.gd")
const Voice := preload("res://scripts/voice.gd")

enum State { WALK, FLEE, DOWN }

const PAVE_OFFSET := 0.9   # from the kerb into the middle of the pavement
const AVOID := ["trunk", "motorway", "primary"]

var side := 1.0            # which pavement: +1 right of the direction of travel
var walk_speed := 1.4
var max_health := 30.0
var health := 30.0
var state := State.WALK

var _gravity: float = ProjectSettings.get_setting("physics/3d/default_gravity")
var _rng := RandomNumberGenerator.new()
var _edge := -1
var _from := -1            # node we entered the edge from
var _pts := PackedVector2Array()
var _seg := 0
var _state_time := 0.0
var _flee_from := Vector3.ZERO
var _stuck_time := 0.0
var _visual: Node3D
var _parts: Dictionary = {}


## spot = [point, edge, segment] from PompeyMap.random_road_spot().
func setup(spot: Array, rng: RandomNumberGenerator) -> void:
    add_to_group("damageable")
    add_to_group("pedestrians")
    collision_layer = NpcUtil.LAYER_NPC
    collision_mask = NpcUtil.LAYER_WORLD

    _rng.seed = rng.randi()
    side = 1.0 if rng.randf() < 0.5 else -1.0
    walk_speed = rng.randf_range(1.1, 1.7)

    var cs := CollisionShape3D.new()
    var capsule := CapsuleShape3D.new()
    capsule.radius = 0.3
    capsule.height = 1.8
    cs.shape = capsule
    cs.position.y = 0.9
    add_child(cs)

    var coat: Color = NpcUtil.PALETTE[rng.randi() % NpcUtil.PALETTE.size()]
    var legs: Color = NpcUtil.PALETTE[rng.randi() % NpcUtil.PALETTE.size()]
    var hair: Color = NpcUtil.HAIR[rng.randi() % NpcUtil.HAIR.size()]
    var female := rng.randf() < 0.5
    # Which voice they shout in (barks.json): one of two per sex.
    set_meta("voice", ("ped_f%d" if female else "ped_m%d") % (1 + _rng.randi() % 2))
    var styles: Array = Humanoid.FEMALE_HAIR if female else Humanoid.MALE_HAIR
    var shoes: Color = [Color(0.06, 0.05, 0.05), Color(0.3, 0.2, 0.12), Color(0.85, 0.85, 0.82)][rng.randi() % 3]
    var opts := {
        "body": "female" if female else "male",
        "hair_style": styles[rng.randi() % styles.size()],
        "beard": not female and rng.randf() < 0.25,
        "light_skin": rng.randf() < 0.6,
        "skin": Color.WHITE.darkened(rng.randf_range(0.0, 0.25)),
        "shoes": shoes,
    }
    var who := Humanoid.people("ped", 0 if female else 1)
    if not who.is_empty():
        opts["person"] = who[rng.randi() % who.size()]
    _parts = Humanoid.build(self, coat, legs.darkened(0.3), hair, opts)
    _visual = _parts["root"]

    # Start on the pavement at the spot, heading towards a random end.
    _edge = spot[1]
    var e: Array = PompeyMap.edges[_edge]
    _from = e[0] if rng.randf() < 0.5 else e[1]
    _pts = PompeyMap.edge_points_from(_edge, _from)
    var seg: int = spot[2]
    if _from != int(e[0]):
        seg = _pts.size() - 2 - seg
    _seg = clampi(seg, 0, _pts.size() - 2)
    var start: Vector2 = spot[0]
    var off := _offset_at(_seg)
    position = Vector3(start.x + off.x, PompeyMap.pave_h() + 0.2, start.y + off.y)


func _physics_process(delta: float) -> void:
    if not is_on_floor():
        velocity.y -= _gravity * delta
    _state_time -= delta

    if state != State.DOWN:
        var car = NpcUtil.incoming_car(self)
        if car != null:
            _hit_by_car(car)
        elif state != State.FLEE:
            # Seen it coming: jump out of the way (sideways, off its line).
            var coming = NpcUtil.car_coming(self)
            if coming != null:
                var xf: Transform3D = coming.global_transform
                var fwd := Vector3(xf.basis.z.x, 0.0, xf.basis.z.z).normalized()
                var on_line: Vector3 = xf.origin + fwd * (global_position - xf.origin).dot(fwd)
                _flee(on_line, 1.2)
                if coming.get("driver") != null:
                    Voice.bark("ped_dodge", self)

    var dir := Vector3.ZERO
    var speed := walk_speed
    match state:
        State.WALK:
            var to := _target() - global_position
            to.y = 0.0
            if to.length() < 0.7:
                _advance()
            else:
                dir = to.normalized()
            # Wedged on something? Turn round and try the other way.
            var flat_speed := Vector2(velocity.x, velocity.z).length()
            _stuck_time = _stuck_time + delta if flat_speed < 0.2 else 0.0
            if _stuck_time > 3.0:
                _stuck_time = 0.0
                _turn_round()
        State.FLEE:
            var away := global_position - _flee_from
            away.y = 0.0
            if away.length() < 0.1:
                away = Vector3.RIGHT
            dir = away.normalized()
            speed = 5.0
            if _state_time <= 0.0:
                state = State.WALK
                _rejoin()
        State.DOWN:
            if _state_time <= 0.0:
                _get_up()

    var blend := 1.0 - exp(-8.0 * delta)
    if state == State.DOWN:
        blend = 1.0 - exp(-2.0 * delta)  # slide to a stop
    velocity.x = lerpf(velocity.x, dir.x * speed, blend)
    velocity.z = lerpf(velocity.z, dir.z * speed, blend)
    if dir.length() > 0.1:
        _visual.rotation.y = lerp_angle(_visual.rotation.y, atan2(-dir.x, -dir.z), 1.0 - exp(-10.0 * delta))
    move_and_slide()
    if state != State.DOWN:
        Humanoid.animate(_parts, Vector2(velocity.x, velocity.z).length(), delta)


func take_hit(damage: float, from_dir: Vector3) -> void:
    if state == State.DOWN:
        return
    health -= damage
    velocity += from_dir * 5.0 + Vector3.UP * 2.0
    Humanoid.hit(_parts)
    Audio.play("hit", global_position + Vector3.UP)
    # One assault, however many punches it takes.
    if not has_meta("assaulted"):
        set_meta("assaulted", true)
        NpcUtil.report_crime(self, 1, global_position)
        Voice.bark("ped_hit", self)
    NpcUtil.panic_nearby(self, global_position)
    if health <= 0.0:
        _knock_down(15.0)
    else:
        _flee(global_position - from_dir * 3.0, 8.0)


func panic(from: Vector3) -> void:
    if state == State.WALK:
        _flee(from, 6.0)
        if _rng.randf() < 0.35:
            Voice.bark("ped_panic", self)


func _hit_by_car(car) -> void:
    var car_vel: Vector3 = car.linear_velocity
    Audio.play("crash_small", global_position, -4.0, 1.2)
    velocity = car_vel * 0.7 + Vector3.UP * 4.0
    _knock_down(18.0)
    if car.driver != null:
        NpcUtil.report_crime(self, 2, global_position)
        NpcUtil.panic_nearby(self, global_position, 20.0)


func _flee(from: Vector3, seconds: float) -> void:
    state = State.FLEE
    _flee_from = from
    _state_time = seconds


func _knock_down(seconds: float) -> void:
    state = State.DOWN
    _state_time = seconds
    remove_from_group("damageable")
    Humanoid.knock_down(_parts)
    Audio.play("fall", global_position)


func _get_up() -> void:
    health = max_health
    add_to_group("damageable")
    Humanoid.get_up(_parts)
    _flee(global_position + Vector3(randf_range(-1.0, 1.0), 0.0, randf_range(-1.0, 1.0)), 4.0)


## Where we're walking to: the end of this segment, out on the pavement.
func _target() -> Vector3:
    var p := _pts[_seg + 1] + _offset_at(_seg)
    return Vector3(p.x, global_position.y if is_inside_tree() else 0.0, p.y)


## Sideways offset from the road centreline to our pavement along segment i.
func _offset_at(i: int) -> Vector2:
    var d := (_pts[i + 1] - _pts[i]).normalized()
    var right := Vector2(-d.y, d.x)
    var w: float = PompeyMap.edges[_edge][2]
    var dist := w * 0.5 + PAVE_OFFSET
    if String(PompeyMap.edges[_edge][3]) == "pedestrian":
        dist = 1.2   # pedestrianised: just keep to one side
    return right * dist * side


func _advance() -> void:
    if _seg < _pts.size() - 2:
        _seg += 1
        return
    # End of the street: pick a turning (not straight back, unless it's a dead end).
    var node := PompeyMap.other_end(_edge, _from)
    var options: Array = []
    for idx in PompeyMap.adjacency[node]:
        if idx != _edge and not String(PompeyMap.edges[idx][3]) in AVOID:
            options.append(idx)
    var next: int = _edge if options.is_empty() else options[_rng.randi() % options.size()]
    if next == _edge:
        side = -side  # turn round onto the other pavement... well, cross over
    _edge = next
    _from = node
    _pts = PompeyMap.edge_points_from(_edge, _from)
    _seg = 0


func _turn_round() -> void:
    var node := PompeyMap.other_end(_edge, _from)
    _pts = PompeyMap.edge_points_from(_edge, node)
    _seg = clampi(_pts.size() - 2 - _seg, 0, _pts.size() - 2)
    _from = node
    side = -side


## After running off, find the nearest bit of street and carry on from there.
func _rejoin() -> void:
    var here := Vector2(global_position.x, global_position.z)
    var best_d := INF
    for idx in PompeyMap.edges_near(here, 60.0):
        var pts: PackedVector2Array = PompeyMap.edges[idx][4]
        for i in range(pts.size() - 1):
            var q := Geometry2D.get_closest_point_to_segment(here, pts[i], pts[i + 1])
            var d := q.distance_squared_to(here)
            if d < best_d:
                best_d = d
                _edge = idx
                _from = PompeyMap.edges[idx][0]
                _pts = pts
                _seg = i
                var dir := (pts[i + 1] - pts[i]).normalized()
                var rel := here - q
                side = 1.0 if Vector2(-dir.y, dir.x).dot(rel) >= 0.0 else -1.0
