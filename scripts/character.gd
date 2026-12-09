extends CharacterBody3D
## One of the two playable personalities. Both use this exact script and body;
## only the stats from personalities.gd differ.
##
## When you're not playing one of them he isn't idle:
##  - leader set (Act 1, the buddy phase): he walks beside whoever you're playing,
##    piles into any fight they're in, and hops in the passenger seat of their car.
##  - spar_with set: he squares up to them behind the lock-ups.
##  - goal set: he walks there (missions use it to walk people off).
## present = false takes him out of the world altogether.

const Humanoid := preload("res://scripts/humanoid.gd")
const Props := preload("res://scripts/props.gd")
const Doors := preload("res://scripts/doors.gd")
const Audio := preload("res://scripts/audio.gd")
const Railway := preload("res://scripts/railway.gd")
const TrainService := preload("res://scripts/train_service.gd")

signal knocked_out(who)
signal hurt(who, amount)
signal arrived(who)

# --- personality (overwritten by setup) ---
var display_name := "Nobody"
var walk_speed := 3.5
var sprint_speed := 6.0
var jump_velocity := 4.5
var punch_damage := 10.0
var punch_cooldown := 0.6
var punch_range := 1.9
var drive_power := 1.0
var top_speed := 30.0
var can_climb := false          # over the railway's palisade fence (Kane)
var max_health := 100.0
var jacket_color := Color.GRAY
var trouser_color := Color.DIM_GRAY
var person := ""                 # MakeHuman model in assets/people/

# --- runtime ---
var health := 100.0
var is_active := false
var controls_enabled := true
var camera_rig = null
var vehicle = null
var seat := ""                   # "driver" or "passenger" while in a vehicle
var spawn_point := Vector3.ZERO
var present := true
var leader = null                # follow and back up this character
var spar_with = null             # square up to this character (sparring)
var goal = null                  # Vector3: walk here when not under your control
var goal_run := false
var asleep := false              # slumped against the passenger window
var min_health := 0.0            # missions: never drop below this (scripted fights)
var spar_hits := 0               # punches taken while sparring
var sit_xf = null                # Transform3D: sat down on something (the sofa)
var riding = null                # the train we're sat on (train_service.gd's Run)
var ride_body: Node3D = null     # the car body we're in, and our seat in its space
var ride_seat := Transform3D()

var _gravity: float = ProjectSettings.get_setting("physics/3d/default_gravity")
var _punch_timer := 0.0
var _visual: Node3D
var _parts: Dictionary = {}
var _collision: CollisionShape3D
var _settle_frames := 0          # physics frames to wait before re-enabling collision
var _last_car = null             # car we just got out of
var _car_ignore_time := 0.0      # keep ignoring that car for a moment after exiting
var _ai_punch := 0.0
var _spar_side := 1.0
var _spar_turn := 0.0
var _vaulting := false
var _shock_cool := 0.0


func setup(data: Dictionary) -> void:
    for key in data:
        set(key, data[key])
    health = max_health
    add_to_group("player_chars")
    collision_layer = 1
    collision_mask = 1 | 2 | 4   # world + NPCs + vehicles (see npc_util.gd)

    _collision = CollisionShape3D.new()
    var capsule := CapsuleShape3D.new()
    capsule.radius = 0.35
    capsule.height = 1.8
    _collision.shape = capsule
    _collision.position.y = 0.9
    add_child(_collision)
    _build_visual()


func _build_visual() -> void:
    # Same face, same hair, same everything. Only the clothes differ.
    _parts = Humanoid.build(self, jacket_color, trouser_color, Color(0.2, 0.14, 0.09),
            {"hair_style": "Hair_SimpleParted", "person": person})
    _visual = _parts["root"]


## Change clothes (Act 4: the red jacket goes on over the Hollis Local polo).
func set_outfit(jacket: Color, trousers: Color) -> void:
    jacket_color = jacket
    trouser_color = trousers
    var facing := _visual.rotation.y
    var was_visible := _visual.visible
    _visual.free()
    _build_visual()
    _visual.rotation.y = facing
    _visual.visible = was_visible
    if vehicle != null:
        Humanoid.sit(_parts, true)


## In or out of the world entirely (Kane before he turns up; Kane after the merge).
func set_present(on: bool) -> void:
    if vehicle != null and not on:
        leave_vehicle_quietly()
    if ride_body != null and not on:
        if TrainService.me != null:
            TrainService.me.leave_quietly(self)
        _stand_up()
    present = on
    visible = on
    _collision.disabled = not on
    if on:
        _settle_frames = 2
        _collision.disabled = true
    leader = null if not on else leader
    spar_with = null if not on else spar_with


## Sit down at xf (hips, facing its -Z), or get up with null.
func sit_down(xf) -> void:
    sit_xf = xf
    Humanoid.sit(_parts, xf != null)
    if xf == null:
        _visual.transform = Transform3D(Basis(Vector3.UP, _visual.global_rotation.y), Vector3.ZERO)
    else:
        global_position = (xf as Transform3D).origin + Vector3.UP * 0.1
        velocity = Vector3.ZERO


func facing() -> float:
    return _visual.rotation.y


func face(yaw: float) -> void:
    _visual.rotation.y = yaw


func face_towards(p: Vector3) -> void:
    var to := p - global_position
    _visual.rotation.y = atan2(-to.x, -to.z)


func _physics_process(delta: float) -> void:
    if not present:
        return
    _punch_timer = maxf(_punch_timer - delta, 0.0)
    var can_control := is_active and controls_enabled

    if can_control and Input.is_action_just_pressed("interact"):
        _interact()

    if ride_body != null:
        if not is_instance_valid(ride_body):
            off_train(global_position, facing())
        else:
            var xf: Transform3D = ride_body.global_transform * ride_seat
            global_position = xf.origin
            _visual.global_transform = Transform3D(xf.basis * Basis(Vector3.UP, PI), xf.origin)
            if _parts.get("model") and _parts.get("state") != "Driving":
                Humanoid.sit(_parts, true)
            return

    if vehicle != null:
        # Ride along so distance checks and switching know where we are.
        global_position = vehicle.global_position
        if _parts.get("model") and _parts.get("state") != "Driving":
            Humanoid.sit(_parts, true)     # belt and braces: never stand up in a car
        _place_in_seat()
        # Tagging along and they've got out: so do we.
        if not is_active and leader != null and leader.vehicle != vehicle and vehicle.linear_velocity.length() < 2.0:
            exit_vehicle()
        return

    if sit_xf != null:
        _visual.global_transform = sit_xf
        return
    if _vaulting:
        return

    if _car_ignore_time > 0.0:
        _car_ignore_time -= delta
        if _car_ignore_time <= 0.0 and _last_car != null:
            remove_collision_exception_with(_last_car)
            _last_car = null

    # Just got out: let the physics server catch up with the teleport before we
    # turn the capsule back on (see exit_vehicle).
    if _settle_frames > 0:
        _settle_frames -= 1
        if _settle_frames == 0:
            _collision.disabled = false
        return

    if not is_on_floor():
        velocity.y -= _gravity * delta

    var dir := Vector3.ZERO
    var speed := walk_speed
    if can_control:
        var input := Input.get_vector("move_left", "move_right", "move_forward", "move_back")
        if Input.is_action_pressed("sprint"):
            speed = sprint_speed
        if Input.is_action_just_pressed("jump") and is_on_floor() and not _try_climb():
            velocity.y = jump_velocity
        if Input.is_action_just_pressed("punch") and _punch_timer <= 0.0:
            _punch()
        if input.length() > 0.05 and camera_rig != null:
            var yaw: float = camera_rig.yaw
            dir = Basis(Vector3.UP, yaw) * Vector3(input.x, 0.0, input.y)
            if dir.length() > 1.0:
                dir = dir.normalized()
    elif not is_active:
        var ai := _think(delta)
        if vehicle != null:
            return      # just hopped in: don't run the walking animation over the sitting one
        dir = ai[0]
        speed = ai[1]

    var grip := 10.0 if is_on_floor() else 2.0
    var blend := 1.0 - exp(-grip * delta)
    velocity.x = lerpf(velocity.x, dir.x * speed, blend)
    velocity.z = lerpf(velocity.z, dir.z * speed, blend)

    if dir.length() > 0.1:
        var face_yaw := atan2(-dir.x, -dir.z)
        _visual.rotation.y = lerp_angle(_visual.rotation.y, face_yaw, 1.0 - exp(-12.0 * delta))

    move_and_slide()
    Humanoid.animate(_parts, Vector2(velocity.x, velocity.z).length(), delta)

    if global_position.y < -30.0:
        global_position = spawn_point
        velocity = Vector3.ZERO

    # 750 V DC in the conductor rail. You don't walk that off.
    _shock_cool = maxf(_shock_cool - delta, 0.0)
    if _shock_cool <= 0.0 and Railway.on_conductor(global_position):
        _shock_cool = 3.0
        Audio.play("hit", global_position + Vector3.UP, 4.0)
        var hud = get_tree().get_first_node_in_group("hud")
        if hud != null and is_active:
            hud.damage_flash()
        take_hit(max_health * 3.0, Vector3.UP)


## Jumping at the railway fence: Kane's up and over, Neil won't.
## Returns true if the jump was used up on the fence.
func _try_climb() -> bool:
    var fwd := Basis(Vector3.UP, _visual.rotation.y) * Vector3(0, 0, -1)
    var from := global_position + Vector3.UP * 1.0
    var q := PhysicsRayQueryParameters3D.create(from, from + fwd * 1.3, 1)
    q.exclude = [get_rid()]
    var hit := get_world_3d().direct_space_state.intersect_ray(q)
    if hit.is_empty() or not Railway.is_fence(hit["collider"]):
        return false
    if not can_climb:
        var hud = get_tree().get_first_node_in_group("hud")
        if hud != null:
            hud.show_message("%s: I'm not climbing that." % display_name, 2.0)
        return true
    # Up, over the pales, and down the other side.
    var p: Vector3 = hit["position"]
    var over := Vector3(p.x, global_position.y, p.z) + fwd * 0.8
    _vaulting = true
    _collision.disabled = true
    velocity = Vector3.ZERO
    var tw := create_tween()
    tw.tween_property(self, "global_position", Vector3(p.x, global_position.y + 2.7, p.z) - fwd * 0.25, 0.35).set_ease(Tween.EASE_OUT)
    tw.tween_property(self, "global_position", over + Vector3.UP * 0.1, 0.3).set_ease(Tween.EASE_IN)
    tw.tween_callback(func():
        _vaulting = false
        _collision.disabled = false)
    return true


# ---------------------------------------------------------------- the other one

## What he does while you're playing the other one. Returns [direction, speed].
func _think(delta: float) -> Array:
    _ai_punch = maxf(_ai_punch - delta, 0.0)
    if goal != null:
        var to: Vector3 = goal - global_position
        # Indoors and out are different places: through the front door first.
        if Doors.current != null and Doors.is_inside(goal) != Doors.is_inside(global_position):
            var via: Vector3 = Doors.current.route(global_position, goal)
            if global_position.distance_to(via) < 0.9 and Doors.current.pass_through(self):
                return [Vector3.ZERO, 0.0]
            to = via - global_position
            to.y = 0.0
            return [to.normalized(), sprint_speed if goal_run else walk_speed * 1.2]
        to.y = 0.0
        if to.length() < 0.6:
            goal = null
            arrived.emit(self)
            return [Vector3.ZERO, 0.0]
        return [to.normalized(), sprint_speed if goal_run else walk_speed * 1.2]
    if spar_with != null:
        return _spar(delta)
    if leader == null or not is_instance_valid(leader):
        return [Vector3.ZERO, 0.0]

    var lead_pos: Vector3 = leader.global_position
    # They've got in a car: hop in the passenger side.
    if leader.vehicle != null:
        var car = leader.vehicle
        var d := _flat(car.global_position - global_position)
        if car.passenger == null and (d.length() < 3.0 or d.length() > 45.0):
            enter_vehicle(car, "passenger")
            return [Vector3.ZERO, 0.0]
        return [d.normalized(), sprint_speed]

    # A fight going on round them: join in. Nobody swings back at us, mind.
    var enemy = _nearest_enemy(lead_pos, 9.0)
    if enemy != null:
        var to := _flat(enemy.global_position - global_position)
        if to.length() > 1.3:
            return [to.normalized(), sprint_speed]
        face_towards(enemy.global_position)
        if _ai_punch <= 0.0:
            _ai_punch = punch_cooldown * 1.6
            _punch()
        return [Vector3.ZERO, 0.0]

    # Otherwise walk alongside, on their right.
    var right: Vector3 = leader._visual.global_basis.x
    var spot := lead_pos + _flat(right).normalized() * 1.3
    var to_spot := _flat(spot - global_position)
    var far := to_spot.length()
    if far > 60.0 or Doors.is_inside(lead_pos) != Doors.is_inside(global_position):
        teleport(lead_pos - _flat(leader._visual.global_basis.z).normalized() * -2.5)
        return [Vector3.ZERO, 0.0]
    if far < 0.8:
        _visual.rotation.y = lerp_angle(_visual.rotation.y, leader.facing(), 1.0 - exp(-4.0 * delta))
        return [Vector3.ZERO, 0.0]
    var lead_speed := _flat(leader.velocity).length()
    var speed := clampf(maxf(lead_speed, far * 1.5), walk_speed, sprint_speed)
    return [to_spot / far, speed]


## Circle them at arm's length, guard up, and throw the odd slow jab.
func _spar(delta: float) -> Array:
    var other = spar_with
    var to := _flat(other.global_position - global_position)
    var d := to.length()
    face_towards(other.global_position)
    _spar_turn -= delta
    if _spar_turn <= 0.0:
        _spar_turn = randf_range(1.5, 3.0)
        _spar_side = -_spar_side
    if d > 0.01 and d < 1.7 and _ai_punch <= 0.0:
        _ai_punch = randf_range(1.6, 2.6)
        Humanoid.punch(_parts)
        Audio.play("swing", global_position + Vector3.UP, -6.0)
        if other.vehicle == null:
            other.take_hit(2.0, to / d)
    if d < 0.01:
        return [Vector3.ZERO, 0.0]
    var radial := to / d * clampf(d - 1.5, -1.0, 1.0)
    var around := Vector3(-to.z, 0.0, to.x) / d * 0.5 * _spar_side
    var dir := radial + around
    return [dir.normalized() if dir.length() > 0.05 else Vector3.ZERO, 1.6]


func _nearest_enemy(around: Vector3, radius: float):
    var best = null
    var best_d := radius
    for e in get_tree().get_nodes_in_group("hostiles"):
        if e.is_ko:
            continue
        var d := _flat(e.global_position - around).length()
        if d < best_d:
            best = e
            best_d = d
    return best


func _flat(v: Vector3) -> Vector3:
    return Vector3(v.x, 0.0, v.z)


# ---------------------------------------------------------------- fighting

func _punch() -> void:
    _punch_timer = punch_cooldown
    Humanoid.punch(_parts)
    Audio.play("swing", global_position + Vector3.UP, -6.0)

    var forward: Vector3 = -_visual.global_transform.basis.z
    forward.y = 0.0
    forward = forward.normalized()
    var targets := get_tree().get_nodes_in_group("damageable")
    if spar_with == null:
        for c in get_tree().get_nodes_in_group("player_chars"):
            if c.spar_with == self:
                targets.append(c)        # sparring partner
    for target in targets:
        if target == self or not (target is Node3D):
            continue
        var to: Vector3 = target.global_position - global_position
        to.y = 0.0
        var d := to.length()
        if d < punch_range and (d < 0.3 or forward.dot(to / d) > 0.35):
            target.take_hit(punch_damage, forward)


func take_hit(damage: float, from_dir: Vector3) -> void:
    if vehicle != null or ride_body != null or not present:
        return
    Audio.play("hit", global_position + Vector3.UP, -6.0 if spar_with != null else 0.0)
    if spar_with != null:
        spar_hits += 1          # he's only sparring: flinch, don't fall over
        Humanoid.hit(_parts)
        velocity += from_dir * 2.0
        return
    health = maxf(health - damage, min_health)
    velocity += from_dir * 5.0 + Vector3.UP * 2.0
    Humanoid.hit(_parts)
    hurt.emit(self, damage)
    if health <= 0.0:
        health = max_health
        knocked_out.emit(self)


## Move somewhere instantly without upsetting the physics (see exit_vehicle).
func teleport(pos: Vector3, yaw = null) -> void:
    if vehicle != null:
        leave_vehicle_quietly()
    if ride_body != null:
        if TrainService.me != null:
            TrainService.me.leave_quietly(self)
        _stand_up()
    _collision.disabled = true
    global_position = pos
    velocity = Vector3.ZERO
    _settle_frames = 2
    if yaw != null:
        _visual.rotation.y = yaw


# ---------------------------------------------------------------- cars and things

func _interact() -> void:
    if vehicle != null:
        exit_vehicle()
        return
    if ride_body != null:
        if TrainService.me != null:
            TrainService.me.try_alight(self)
        return
    # Something to look at or pick up takes priority over nicking a car.
    var thing = null
    var thing_d := 2.0
    for t in get_tree().get_nodes_in_group("inspectables"):
        if not t.visible or absf(t.global_position.y - global_position.y) > 4.0:
            continue
        var d := _flat(t.global_position - global_position).length()
        if d < thing_d:
            thing = t
            thing_d = d
    if thing != null:
        thing.inspect(self)
        return
    if Doors.current != null and Doors.current.use(self):
        return
    if TrainService.me != null and TrainService.me.try_board(self):
        return
    var best = null
    var best_d := 3.8
    for v in get_tree().get_nodes_in_group("vehicles"):
        var d: float = global_position.distance_to(v.global_position)
        if d < best_d and (v.driver == null or v.passenger == null) and v.get_meta("locked", false) == false:
            best = v
            best_d = d
    if best == null and Props.current != null:
        # Nothing running nearby: nick a parked one.
        best = Props.current.wake_parked_near(global_position, 3.2)
    if best != null:
        enter_vehicle(best)


func enter_vehicle(car, want := "driver") -> void:
    if _last_car != null and _last_car != car:
        remove_collision_exception_with(_last_car)
    _last_car = null
    _car_ignore_time = 0.0
    _settle_frames = 0
    var which := want
    if which == "driver" and car.driver != null:
        which = "passenger"
    if which == "passenger" and car.passenger != null:
        which = "driver"
    if which == "driver":
        # Someone else's buddy in the driver's seat (you got in first as the passenger
        # and switched): they budge over.
        car.driver = self
    else:
        car.passenger = self
    vehicle = car
    seat = which
    Audio.play("door_close", car.global_position, -3.0)
    add_collision_exception_with(car)
    _collision.disabled = true
    velocity = Vector3.ZERO
    Humanoid.sit(_parts, true)
    _place_in_seat()


## Swap seats with whoever's next to us (buddy switch in a car).
func swap_seats() -> void:
    if vehicle == null:
        return
    var car = vehicle
    var other = car.passenger if seat == "driver" else car.driver
    car.driver = other if seat == "driver" else self
    car.passenger = self if seat == "driver" else other
    var mine := seat
    seat = "passenger" if mine == "driver" else "driver"
    if other != null:
        other.seat = mine


func _place_in_seat() -> void:
    var xf: Transform3D = vehicle.global_transform * vehicle.seat_transform(seat)
    if asleep and seat == "passenger":
        xf.basis = xf.basis * Basis(Vector3(0, 0, 1), -0.22)   # head on the window
    # The visual faces -Z; seats face the car's +Z.
    _visual.global_transform = Transform3D(xf.basis * Basis(Vector3.UP, PI), xf.origin)


func exit_vehicle() -> void:
    if vehicle == null:
        return
    var car = vehicle
    _leave_seat()
    Audio.play("door_open", car.global_position, -3.0)
    # Car faces +Z, so its right-hand side is -X. British car, driver's door on the right.
    var side: Vector3 = -car.global_transform.basis.x
    if seat == "passenger":
        side = -side
    var car_pos: Vector3 = car.global_position
    global_position = car_pos + side * 2.0 + Vector3.UP * 0.5
    seat = ""
    velocity = Vector3.ZERO
    # Why the car used to go flying: a CharacterBody3D is kinematic, so a teleport
    # only lands on the next physics step, and the body is given whatever speed
    # covers that jump (2 m in 1/60 s = 120 m/s). If the capsule is re-enabled
    # straight away it spends that step back inside the car at 120 m/s and
    # launches it. So: keep the collision off for a couple of frames, and ignore
    # this car for a second anyway in case it's still rolling.
    _settle_frames = 2
    _last_car = car
    _car_ignore_time = 1.0


## Out of the car without the getting-out bit (teleports, vanishing).
func leave_vehicle_quietly() -> void:
    if vehicle == null:
        return
    var car = vehicle
    _leave_seat()
    seat = ""
    _last_car = car
    _car_ignore_time = 1.0


func _leave_seat() -> void:
    var car = vehicle
    if car.driver == self:
        car.driver = null
    if car.passenger == self:
        car.passenger = null
    vehicle = null
    asleep = false
    Humanoid.sit(_parts, false)
    _visual.transform = Transform3D(Basis(Vector3.UP, _visual.global_rotation.y), Vector3.ZERO)


# ---------------------------------------------------------------- trains

## Sat down on a train (train_service.gd does the choosing): seat is in body space,
## facing its +Z, with the origin where the feet go.
func sit_on_train(train, body: Node3D, seat_xf: Transform3D) -> void:
    if vehicle != null:
        leave_vehicle_quietly()
    sit_xf = null
    riding = train
    ride_body = body
    ride_seat = seat_xf
    _collision.disabled = true
    velocity = Vector3.ZERO
    Humanoid.sit(_parts, true)


## Off the train, stood at `at` facing yaw.
func off_train(at: Vector3, yaw: float) -> void:
    _stand_up()
    teleport(at, yaw)


func _stand_up() -> void:
    riding = null
    ride_body = null
    Humanoid.sit(_parts, false)
    _visual.transform = Transform3D(Basis(Vector3.UP, _visual.global_rotation.y), Vector3.ZERO)
