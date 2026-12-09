extends Node
## One mission. Subclasses set the fields in _init() and write run() as a plain
## script, top to bottom, awaiting the helpers below:
##
##     await go(neil, r.locs["pub"], 6.0, "Walk down to The Anchor.")
##     await line("Dave: \"You scraped my motor.\"")
##     await until(func(): return dave.is_ko, "Sort Dave out.", kane, dave)
##
## The runner shows whatever the current objective is (with "switch to..." if it
## belongs to the other one), puts the yellow beam and the radar route on its
## target, and handles failing (MISSION FAILED, then a retry from the top).
##
## Every helper can be "cheated" (the F8 test harness): each knows how to make its
## own condition true, so the whole story can be run start to finish unattended.

const Npc := preload("res://scripts/npc.gd")
const Car := preload("res://scripts/car.gd")
const Places := preload("res://scripts/missions/places.gd")
const Humanoid := preload("res://scripts/humanoid.gd")
const Doors := preload("res://scripts/doors.gd")
const Voice := preload("res://scripts/voice.gd")

signal _halt          # never emitted: a failed mission's script parks on it and is freed

# --- set these in _init() ---
var title := ""
var who := "neil"     # who has to walk up to the start: "neil", "kane", "either"
var chain := false    # start straight after the previous mission, no blip
var reward := 0
var is_job := false
var letter := ""      # radar blip letter; defaults to the giver's initial
var ko_fails := true  # getting sparked out fails it (otherwise on_ko is called)
var allow_bust := false
var no_police := false           # the law leaves you alone for this one

# --- read by the runner ---
var obj_text := ""
var obj_who = null
var obj_target = null  # Vector3 or Node3D
var aborted := false
var r = null

var _cheat: Callable
var _spawned: Array = []
var _rng := RandomNumberGenerator.new()

# Handy references (filled in by the runner before run()).
var neil = null
var kane = null
var car = null
var hud = null
var sm = null
var story = null
var locs: Dictionary = {}


func start_pos() -> Vector3:
    return Vector3.ZERO


## Make it rain (or whatever) now, and keep it that way for a few hours.
func weather(name: String) -> void:
    var sky = locs.get("sky")
    if sky != null:
        sky.set_weather(name, true, 240.0)


## Override: the mission itself.
func run() -> void:
    pass


## Override: what passing it changes, if anything, so F8 skipping it is the same.
func outcome() -> void:
    pass


## Override (with allow_bust): you've been nicked.
func on_bust() -> void:
    pass


## Override: called when someone's knocked out and ko_fails is false.
func on_ko(_who) -> void:
    pass


func bind(runner) -> void:
    r = runner
    neil = r.neil
    kane = r.kane
    car = r.car
    hud = r.hud
    sm = r.sm
    story = r.story
    locs = r.locs
    _rng.randomize()


# ---------------------------------------------------------------- time

func frame() -> void:
    await get_tree().process_frame
    if aborted:
        await _halt


func wait(seconds: float) -> void:
    var end := _now() + seconds
    while _now() < end:
        await frame()


## Game seconds (so the test harness's fixed fps runs the clock as the game would).
func _now() -> float:
    return r.game_time


## Wait for cond() to be true, showing an objective meanwhile.
## who: the character it belongs to (or null). target: Vector3/Node3D for the beam.
func until(cond: Callable, text := "", who_c = null, target = null, cheat := Callable()) -> void:
    objective(text, who_c, target, cheat)
    while not cond.call():
        await frame()
    objective("")


func objective(text: String, who_c = null, target = null, cheat := Callable()) -> void:
    obj_text = text
    obj_who = who_c
    obj_target = target
    _cheat = cheat


# ---------------------------------------------------------------- the usual objectives

## Get this character within `radius` of a place, on foot or not.
func go(c, where, radius := 3.0, text := "", on_foot := false) -> void:
    await until(func(): return _active_is(c) and _dist(c, where) < radius and (not on_foot or c.vehicle == null),
            text, c, where, func():
                c.teleport(_pos(where) + Vector3.UP * 0.2))


## Drive (as c) to a place, in any car or in `the_car`.
func drive(c, where, radius := 9.0, text := "", the_car = null) -> void:
    await until(func(): return _active_is(c) and c.vehicle != null and (the_car == null or c.vehicle == the_car) \
                    and _dist(c, where) < radius,
            text, c, where, func():
                var v = the_car if the_car != null else (c.vehicle if c.vehicle != null else car)
                if c.vehicle != v:
                    c.teleport(v.global_position + Vector3(2, 0, 0))
                    c.enter_vehicle(v)
                park(v, _pos(where), v.rotation.y))


func get_in(c, the_car, text := "") -> void:
    await until(func(): return c.vehicle == the_car and c.seat == "driver", text, c, the_car, func():
            if c.vehicle != null:
                c.leave_vehicle_quietly()
            c.enter_vehicle(the_car))


func get_out(c, text := "Get out of the car.") -> void:
    await until(func(): return c.vehicle == null, text, c, null, func(): c.exit_vehicle())


## Knock all of these out.
func beat(people: Array, text: String, c = null) -> void:
    await until(func(): return _all_down(people), text, c, _first_up.bind(people), func():
            for p in people:
                if not p.is_ko:
                    p.knock_down_now())


## Look at / pick up something (E). Returns when it's been inspected.
func inspect(item: Node3D, text: String, c = null) -> void:
    await until(func(): return item.get_meta("seen", false), text, c, item, func(): item.inspect(sm.get_active()))


# ---------------------------------------------------------------- talking

## Say something and carry on. Who says it is in the text (`Kane: "..."`); anything
## else is a thought, in the voice of whoever you're playing (see voice.gd).
## `hint` goes under it on screen but is never spoken: keys, buttons, "Press Tab".
func say(text: String, seconds := 4.0, hint := "") -> void:
    Voice.say(text, seconds, hint)


## A line of dialogue, then wait for it to be read (or said, if that takes longer).
func line(text: String, seconds := 3.5, hint := "") -> void:
    var spoken := Voice.say(text, seconds, hint)
    await wait(maxf(seconds * 0.85, spoken + 0.2))


## Controls and how-to: shown, never spoken.
func hint(text: String, seconds := 4.0) -> void:
    hud.show_message(text, seconds)


func fade_out(t := 0.6) -> void:
    await hud.fade_to_black(t)


func fade_in(t := 0.8) -> void:
    await hud.fade_from_black(t)


# ---------------------------------------------------------------- staging

## Make c the one you're playing, straight away (no camera move).
func play_as(c) -> void:
    var i: int = sm.index_of(c)
    if sm.active_index != i or sm.rig.character != c:
        if sm.mode == sm.Mode.MERGED:
            sm._take_over(c, sm.get_active())
        sm._apply(i)
    c.set_present(true)
    sm.rig.snap()
    sm.rig.camera.make_current()


func place(c, at: Vector3, yaw = null) -> void:
    c.set_present(true)
    c.teleport(at + Vector3.UP * 0.1, yaw)
    if c.is_active:
        if yaw != null:
            sm.rig.yaw = yaw
        sm.rig.snap()


## Put a car somewhere, stopped. yaw is the heading (the car faces +Z).
func park(v, at: Vector3, yaw: float) -> void:
    v.linear_velocity = Vector3.ZERO
    v.angular_velocity = Vector3.ZERO
    v.global_transform = Transform3D(Basis(Vector3.UP, yaw), at + Vector3.UP * 0.75)
    v.speed_cap = INF


## Stop a car dead where it is.
func stop_car(v) -> void:
    v.linear_velocity = Vector3.ZERO
    v.angular_velocity = Vector3.ZERO


func seat(c, v, which := "driver") -> void:
    if c.vehicle != null:
        c.leave_vehicle_quietly()
    c.teleport(v.global_position)
    c.enter_vehicle(v, which)
    if c.is_active:
        sm.rig.snap()


func spawn_npc(npc_name: String, at: Vector3, look := {}, stats := {}, yaw := 0.0):
    var n = Npc.new()
    n.setup(npc_name, look, stats)
    n.position = at + Vector3.UP * 0.2
    r.main.add_child(n)
    n.face(yaw)
    _spawned.append(n)
    return n


## One of Dave's mates, or anyone else who wants a fight.
func spawn_thug(npc_name: String, at: Vector3, jacket := Color(0.18, 0.28, 0.6), stats := {}):
    var st := {"max_health": 45.0, "punch_damage": 7.0}
    st.merge(stats, true)
    return spawn_npc(npc_name, at, {"person": "thug", "jacket": jacket, "trousers": jacket.darkened(0.4)}, st)


func spawn_ped(npc_name: String, at: Vector3, female := false, jacket := Color(0.4, 0.38, 0.35), stats := {}):
    var people: Array = Humanoid.people("ped", 0 if female else 1)
    var look := {"jacket": jacket, "trousers": Color(0.2, 0.2, 0.25), "female": female}
    if not people.is_empty():
        look["person"] = people[abs(hash(npc_name)) % people.size()]
    return spawn_npc(npc_name, at, look, stats)


## Tully: runs the lock-ups. Danny owed him. He knows exactly what's going on with Neil.
func spawn_tully(at: Vector3):
    return spawn_npc("Tully", at, {"person": "thug", "jacket": Color(0.08, 0.08, 0.09), "trousers": Color(0.2, 0.18, 0.16),
            "label": true})


## Lou: Neil and Danny's sister. A nurse, so scrubs under her coat.
func spawn_lou(at: Vector3):
    var people: Array = Humanoid.people("ped", 0)
    var look := {"jacket": Color(0.2, 0.35, 0.55), "trousers": Color(0.25, 0.45, 0.55), "female": true, "label": false}
    if not people.is_empty():
        look["person"] = people[1 % people.size()]
    return spawn_npc("Lou", at, look)


## A "puppet" of Neil or Kane for the staged scenes: same body, no brain.
func spawn_double(of_kane: bool, at: Vector3, jacket = null):
    var data: Dictionary = r.Personalities.KANE if of_kane else r.Personalities.NEIL
    var j: Color = data["jacket_color"] if jacket == null else jacket
    return spawn_npc("_double", at, {"person": data["person"], "jacket": j, "trousers": data["trouser_color"]})


func spawn_car(model: String, paint: Color, at: Vector3, yaw: float, plate := ""):
    var v = Car.new()
    v.position = at + Vector3.UP * 0.75
    v.rotation = Vector3(0.0, yaw, 0.0)
    if plate != "":
        v.plate = plate
    v.setup(paint, false, model)
    r.main.add_child(v)
    _spawned.append(v)
    return v


## Something you can look at with E. on_inspect gets whoever looked.
func spawn_item(at: Vector3, size: Vector3, colour: Color, on_inspect := Callable(), glow := false):
    var item = load("res://scripts/missions/item.gd").new()
    item.setup(size, colour, glow)
    item.on_inspect = on_inspect
    item.position = at
    r.main.add_child(item)
    _spawned.append(item)
    return item


## A car fire: flames, smoke and an orange light. Returns the node (free it to put it out).
func spawn_fire(at: Vector3, size := 1.0) -> Node3D:
    var n := Node3D.new()
    n.position = at
    var flames := CPUParticles3D.new()
    flames.amount = 90
    flames.lifetime = 0.9
    flames.emission_shape = CPUParticles3D.EMISSION_SHAPE_BOX
    flames.emission_box_extents = Vector3(0.9, 0.3, 1.8) * size
    flames.direction = Vector3.UP
    flames.spread = 15.0
    flames.gravity = Vector3(0, 3.0, 0)
    flames.initial_velocity_min = 1.0
    flames.initial_velocity_max = 2.5
    flames.scale_amount_min = 0.5 * size
    flames.scale_amount_max = 1.1 * size
    var fm := QuadMesh.new()
    fm.size = Vector2(0.6, 0.6)
    var mat := StandardMaterial3D.new()
    mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
    mat.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
    mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
    mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
    mat.vertex_color_use_as_albedo = true
    mat.albedo_color = Color(1.0, 0.55, 0.15, 0.8)
    fm.material = mat
    flames.mesh = fm
    var ramp := Gradient.new()
    ramp.set_color(0, Color(1.0, 0.85, 0.4, 1.0))
    ramp.set_color(1, Color(0.8, 0.15, 0.05, 0.0))
    flames.color_ramp = ramp
    n.add_child(flames)
    var smoke := CPUParticles3D.new()
    smoke.amount = 40
    smoke.lifetime = 4.0
    smoke.emission_shape = CPUParticles3D.EMISSION_SHAPE_SPHERE
    smoke.emission_sphere_radius = 0.8 * size
    smoke.direction = Vector3.UP
    smoke.spread = 20.0
    smoke.gravity = Vector3(0.4, 1.2, 0)
    smoke.initial_velocity_min = 1.0
    smoke.initial_velocity_max = 2.0
    smoke.scale_amount_min = 1.5 * size
    smoke.scale_amount_max = 3.0 * size
    var sm_mesh := QuadMesh.new()
    var smat := StandardMaterial3D.new()
    smat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
    smat.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
    smat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
    smat.albedo_color = Color(0.08, 0.08, 0.08, 0.35)
    sm_mesh.material = smat
    smoke.mesh = sm_mesh
    smoke.position.y = 1.2
    n.add_child(smoke)
    var light := OmniLight3D.new()
    light.light_color = Color(1.0, 0.5, 0.2)
    light.light_energy = 3.0
    light.omni_range = 12.0 * size
    light.position.y = 1.0
    n.add_child(light)
    r.main.add_child(n)
    _spawned.append(n)
    return n


## Something you hit (the locked door). Calls on_hit(damage) per punch.
func spawn_target(at: Vector3, on_hit: Callable) -> Node3D:
    var t = load("res://scripts/missions/hit_target.gd").new()
    t.on_hit = on_hit
    t.position = at
    r.main.add_child(t)
    _spawned.append(t)
    return t


## A grainy CCTV still of whatever's at `look_at`, seen from `from`. Null if the
## renderer can't do it (the headless tests).
func cctv_still(from: Vector3, look_at: Vector3) -> Texture2D:
    if DisplayServer.get_name() == "headless":
        return null
    var vp := SubViewport.new()
    vp.size = Vector2i(720, 420)
    vp.render_target_update_mode = SubViewport.UPDATE_ONCE
    var cam := Camera3D.new()
    cam.fov = 75.0
    vp.add_child(cam)
    r.main.add_child(vp)
    cam.global_transform = Transform3D(Basis.looking_at(look_at - from, Vector3.UP), from)
    cam.current = true
    var lamp := OmniLight3D.new()
    lamp.light_energy = 2.0
    lamp.omni_range = 14.0
    lamp.position = look_at + Vector3(1.0, 4.0, 1.0)
    r.main.add_child(lamp)
    await get_tree().process_frame
    await get_tree().process_frame
    await RenderingServer.frame_post_draw
    var img := vp.get_texture().get_image()
    vp.queue_free()
    lamp.queue_free()
    if img == null:
        return null
    return ImageTexture.create_from_image(img)


func keep(node: Node) -> void:
    _spawned.append(node)


func fail(reason: String) -> void:
    r.fail(self, reason)


## Tidy up after ourselves (passed, failed or skipped).
func cleanup() -> void:
    for n in _spawned:
        if is_instance_valid(n):
            if n.get("driver") != null:
                var d = n.driver
                if d.get("is_active") != null:
                    d.leave_vehicle_quietly()
            if n.get("passenger") != null:
                var p = n.passenger
                if p.has_method("leave_vehicle_quietly"):
                    p.leave_vehicle_quietly()
            n.queue_free()
    _spawned.clear()
    hud.set_status("")
    hud.show_picture(null)


## F8 in test mode: make the current objective come true.
func cheat() -> void:
    if obj_who != null and sm.get_active() != obj_who and obj_who.present:
        play_as(obj_who)
        return
    if _cheat.is_valid():
        _cheat.call()
    elif obj_target != null:
        var a = sm.get_active()
        var p := _pos(obj_target)
        if a.vehicle != null:
            park(a.vehicle, p, a.vehicle.rotation.y)
        else:
            a.teleport(p + Vector3.UP * 0.2)


# ---------------------------------------------------------------- bits

func _active_is(c) -> bool:
    return sm.get_active() == c


func _pos(where) -> Vector3:
    if where is Vector3:
        return where
    if where is Callable:
        return _pos(where.call())
    if where is Node3D and is_instance_valid(where):
        return (where as Node3D).global_position
    return Vector3.ZERO


func _dist(c, where) -> float:
    var a: Vector3 = c.global_position
    var b := _pos(where)
    if Doors.is_inside(a) != Doors.is_inside(b):
        return INF                 # right under it isn't there: indoors and out
    return Vector2(a.x - b.x, a.z - b.z).length()


func _all_down(people: Array) -> bool:
    for p in people:
        if not p.is_ko:
            return false
    return true


func _first_up(people: Array):
    for p in people:
        if not p.is_ko:
            return p
    return null


func speed_of(v) -> float:
    return (v.linear_velocity as Vector3).length()
