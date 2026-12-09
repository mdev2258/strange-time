extends Node
## Runs the story: one mission at a time from scripts/missions/mNN_*.gd, plus the
## odd jobs (job_*.gd) in free roam between them.
##
## Free roam: the next story mission and any odd jobs show as lettered blips on the
## radar. Walk (or drive) up to one as the right person and it starts. Some missions
## "chain" straight on from the last one instead (all of Act 1 does).
## During a mission: shows its objective, the yellow beam and the sat-nav route,
## and handles MISSION FAILED (retry from the top) and MISSION PASSED (pay, save).
##
## The world changes act by act (apply_world_state): in Act 1 Kane walks beside
## you; in Acts 2-3 he's off on his own and Tab is the sky cam; in Act 4 there's
## one body and he only comes back in blackouts.
##
## F8 skips the current mission (or takes you to the next one). Hold F7 to start
## the story again from scratch.

const Places := preload("res://scripts/missions/places.gd")
const PompeyMap := preload("res://scripts/pompey_map.gd")
const Personalities := preload("res://scripts/personalities.gd")
const Npc := preload("res://scripts/npc.gd")
const Humanoid := preload("res://scripts/humanoid.gd")
const Doors := preload("res://scripts/doors.gd")
const Audio := preload("res://scripts/audio.gd")
const Voice := preload("res://scripts/voice.gd")

const MISSIONS := [
    preload("res://scripts/missions/m01_late_shift.gd"),
    preload("res://scripts/missions/m02_the_anchor.gd"),
    preload("res://scripts/missions/m03_lessons.gd"),
    preload("res://scripts/missions/m04_sparring.gd"),
    preload("res://scripts/missions/m05_two_on_three.gd"),
    preload("res://scripts/missions/m06_home.gd"),
    preload("res://scripts/missions/m07_flood.gd"),
    preload("res://scripts/missions/m08_napier_road.gd"),
    preload("res://scripts/missions/m09_errands.gd"),
    preload("res://scripts/missions/m10_delivery_boy.gd"),
    preload("res://scripts/missions/m11_matchday.gd"),
    preload("res://scripts/missions/m12_afters.gd"),
    preload("res://scripts/missions/m13_tail.gd"),
    preload("res://scripts/missions/m14_night_shift.gd"),
    preload("res://scripts/missions/m15_the_till.gd"),
    preload("res://scripts/missions/m16_the_overlap.gd"),
    preload("res://scripts/missions/m17_gunwharf.gd"),
    preload("res://scripts/missions/m18_custody.gd"),
    preload("res://scripts/missions/m19_walk_home.gd"),
    preload("res://scripts/missions/m20_the_sofa.gd"),
    preload("res://scripts/missions/m21_the_locked_room.gd"),
    preload("res://scripts/missions/m22_dave_talks.gd"),
    preload("res://scripts/missions/m23_lift_home.gd"),
    preload("res://scripts/missions/m24_last_job.gd"),
    preload("res://scripts/missions/m25_clarence_esplanade.gd"),
]

## Odd jobs: [script, available from mission index, until index]
const JOBS := [
    [preload("res://scripts/missions/job_sparring.gd"), 8, 20],
    [preload("res://scripts/missions/job_deliveries.gd"), 8, 99],
    [preload("res://scripts/missions/job_collections.gd"), 9, 99],
    [preload("res://scripts/missions/job_seafront.gd"), 8, 99],
    [preload("res://scripts/missions/job_kev.gd"), 6, 99],
]

const STORY_YELLOW := Color(1.0, 0.82, 0.2)
const JOB_BLUE := Color(0.45, 0.75, 1.0)

var main = null
var neil = null
var kane = null
var car = null
var police_car = null
var hud = null
var sm = null
var rig = null
var wanted = null
var story = null
var dave = null
var locs: Dictionary = {}

var current = null              # the mission running, or null
var current_index := -1         # its index in MISSIONS (-1 for a job)
var game_time := 0.0
var auto_play := false          # test harness: cheat through everything

var _pending = null             # next story mission (not started), for its blip
var _jobs: Array = []           # job instances (not started), for their blips
## Where the last mission/job ended, and which one it was: that one doesn't start
## again round here until you've walked off, or finishing Kev's cat (at Kev) would
## start it all over again. Anything else (the next story mission) starts as normal.
var _ended_at = null
var _ended_script = null
var _marker: Node3D
var _start_beam: Node3D
var _free_npcs: Array = []      # [npc, expires_at]
var _cheat_timer := 0.0
var _f7_held := 0.0
var _busy := false


func start(the_main, the_story) -> void:
    main = the_main
    story = the_story
    neil = main.neil
    kane = main.kane
    car = main.car
    police_car = main.police_car
    hud = main.hud
    sm = main.switcher
    rig = main.rig
    wanted = main.wanted
    locs = main.locs
    story.hud = hud
    story.runner = self
    Npc.active_getter = Callable(sm, "get_active")
    Npc.grudge_hook = Callable(story, "note_grudge")
    sm.ko.connect(_on_ko)
    wanted.bust_handler = _on_bust
    _marker = _beam(Color(1.0, 0.82, 0.2, 0.22), 1.2)
    _start_beam = _beam(Color(1.0, 0.82, 0.2, 0.16), 0.8)
    _make_dave()

    story.load_save()
    hud.set_money(story.money)
    if story.mission_index > 0 and story.mission_index < MISSIONS.size():
        hud.show_title("Continuing", "Mission %d of %d" % [story.mission_index + 1, MISSIONS.size()], 3.0)
    _after_mission()


# ---------------------------------------------------------------- the loop

func _process(delta: float) -> void:
    game_time += delta
    _tick_free_npcs()
    _hold_f7(delta)
    if _busy:
        return
    if Input.is_action_just_pressed("skip_mission"):
        skip()
        return
    if auto_play:
        _cheat_timer -= delta
        if _cheat_timer <= 0.0:
            _cheat_timer = 0.5
            if current != null:
                current.cheat()
            elif _pending != null:
                _go_to_start(_pending)
    if current != null:
        _show_objective()
    else:
        _free_roam()


func _show_objective() -> void:
    var m = current
    var active = sm.get_active()
    var target = _resolve(m.obj_target)
    # Inside and out: point at the front door first.
    if target != null and Doors.current != null:
        target = Doors.current.route(_follow_pos(active), target)
    if m.obj_who != null and active != m.obj_who:
        var can: bool = sm.can_switch and (sm.mode == sm.Mode.BUDDY or sm.mode == sm.Mode.SKY) and m.obj_who.present
        hud.set_objective("Switch to %s  [Tab]" % m.obj_who.display_name if can else m.obj_text)
        _marker.visible = false
        hud.set_waypoint(null)
        return
    var text: String = m.obj_text
    if target != null and text != "":
        var d := _flat_dist(_follow_pos(active), target)
        if d > 12.0:
            text += "\n%d m" % (int(d / 5.0) * 5)
        _marker.visible = true
        _marker.global_position = Vector3(target.x, Doors.INSIDE_Y - 12.0 if Doors.is_inside(target) else 0.0, target.z)
        hud.set_waypoint(target)
    else:
        _marker.visible = false
        hud.set_waypoint(null)
    hud.set_objective(text)


func _resolve(t):
    if t is Callable:
        t = t.call()
    if t is Vector3:
        return t
    if t is Node3D and is_instance_valid(t):
        return (t as Node3D).global_position
    return null


# ---------------------------------------------------------------- free roam

func _free_roam() -> void:
    var active = sm.get_active()
    var here := _follow_pos(active)
    var blips := []
    var nearest = null
    var nearest_d := 80.0
    if _ended_at != null and _flat_dist(here, _ended_at) > 14.0:
        _ended_at = null
    var starts := []
    if _pending != null:
        starts.append(_pending)
    for j in _jobs:
        starts.append(j)
    for m in starts:
        if not _who_ok(m, active) and not _can_reach(m):
            continue
        var at: Vector3 = m.start_pos()
        var col := JOB_BLUE if m.is_job else STORY_YELLOW
        var name_text: String = m.title if not m.is_job else "Odd job: " + m.title
        blips.append([at, col, m.letter, name_text])
        var d := _flat_dist(here, at)
        if Doors.is_inside(here) != Doors.is_inside(at):
            d = INF                # it's outside the front door, not under your feet
        if d < nearest_d:
            nearest = m
            nearest_d = d
        # Near where the last one ended, only the next story mission starts by itself:
        # not the same one again, and no job ambushing you on the way out.
        var fresh: bool = _ended_at == null or _flat_dist(at, _ended_at) > 14.0 \
                or (not m.is_job and m.get_script() != _ended_script)
        if fresh and _who_ok(m, active) and d < (7.0 if active.vehicle != null else 3.2):
            _start(m)
            return
        if d < 12.0 and not _who_ok(m, active):
            hud.set_objective("This one's for %s." % _who_name(m))
    hud.set_blips(blips)
    _marker.visible = false
    if nearest != null:
        var at: Vector3 = nearest.start_pos()
        _start_beam.visible = true
        _start_beam.global_position = Vector3(at.x, 0.0, at.z)
        var mat := (_start_beam.get_child(0) as MeshInstance3D).material_override as StandardMaterial3D
        var col: Color = JOB_BLUE if nearest.is_job else STORY_YELLOW
        mat.albedo_color = Color(col.r, col.g, col.b, 0.18)
    else:
        _start_beam.visible = false


func _who_ok(m, active) -> bool:
    match m.who:
        "neil":
            return active == neil
        "kane":
            return active == kane
    return true


## Could you switch to the right person for it?
func _can_reach(_m) -> bool:
    return sm.mode == sm.Mode.SKY or sm.mode == sm.Mode.BUDDY


func _who_name(m) -> String:
    return "Neil" if m.who == "neil" else "Kane"


func _go_to_start(m) -> void:
    var want = neil if m.who == "neil" else (kane if m.who == "kane" else sm.get_active())
    if sm.get_active() != want and want.present:
        sm._apply(sm.index_of(want))
    var a = sm.get_active()
    a.teleport(m.start_pos() + Vector3.UP * 0.3)
    rig.snap()


# ---------------------------------------------------------------- starting and ending

func _start(m) -> void:
    if current != null:
        return
    if m == _pending:
        _pending = null
        current_index = story.mission_index
    else:
        _jobs.erase(m)
        current_index = -1
    _run(m)


func start_story_mission(index: int) -> void:
    var m = MISSIONS[index].new()
    m.bind(self)
    current_index = index
    _pending = null
    _run(m)


func _run(m) -> void:
    current = m
    hud.set_blips([])
    _start_beam.visible = false
    sm.blackouts_enabled = false
    sm.can_switch = true
    sm.tab_override = false
    _reset_dave()
    _reset_people()
    wanted.suppressed = m.no_police
    if m.no_police:
        wanted.clear()
    add_child(m)
    Audio.play("sting_start", null, -4.0)
    hud.show_title(m.title, "" if m.is_job else _act_name(current_index), 3.5)
    await m.run()
    if m.aborted or current != m:
        return
    _passed(m)


func _passed(m) -> void:
    var was_index := current_index
    wanted.suppressed = false
    _ended_at = _follow_pos(sm.get_active())
    _ended_script = m.get_script()
    m.outcome()
    m.cleanup()
    current = null
    _reset_people()
    _marker.visible = false
    hud.set_waypoint(null)
    hud.set_objective("")
    if m.reward != 0:
        story.add_money(m.reward)
    var sub := ("£%d" % m.reward) if m.reward > 0 else ""
    Audio.play("sting_pass", null, -2.0)
    hud.show_title("MISSION PASSED" if not m.is_job else "JOB DONE", sub, 3.5)
    if was_index >= 0:
        story.mission_index = was_index + 1
    else:
        story.jobs_done[m.title] = int(story.jobs_done.get(m.title, 0)) + 1
    m.queue_free()
    story.save()
    _after_mission(was_index >= 0)


## Back to free roam, or straight into the next one if it chains on.
func _after_mission(pause := false) -> void:
    var idx: int = story.mission_index
    if idx < MISSIONS.size():
        var next = MISSIONS[idx].new()
        next.bind(self)
        if next.chain:
            if pause:
                _busy = true
                await _game_wait(3.0)
                _busy = false
            next.queue_free()
            start_story_mission(idx)
            return
        _pending = next
    else:
        _pending = null
    apply_world_state()
    _refresh_jobs()


func fail(m, reason: String) -> void:
    if m != current or m.aborted:
        return
    m.aborted = true
    _busy = true
    print("Mission failed: %s (%s)" % [m.title, reason])
    wanted.suppressed = false
    _ended_at = _follow_pos(sm.get_active())
    _ended_script = m.get_script()
    Audio.play("sting_fail", null, -2.0)
    if Voice.me != null:
        Voice.me.stop()                  # nobody finishes their sentence over MISSION FAILED
    hud.show_title("MISSION FAILED" if not m.is_job else "JOB FAILED", reason, 3.0, Color(0.9, 0.25, 0.2))
    hud.set_objective("")
    _marker.visible = false
    hud.set_waypoint(null)
    await _game_wait(2.2)
    await hud.fade_to_black(0.5)
    sm.busy = false
    hud.set_glitch(false)
    if current_index >= 0:
        _back_to_start(m)       # before cleanup: you might be sat in one of its cars
    m.cleanup()
    current = null
    m.queue_free()
    wanted.clear()
    for c in [neil, kane]:
        c.health = c.max_health
        c.controls_enabled = true
    await _game_wait(0.4)
    _busy = false
    if current_index >= 0:
        start_story_mission(current_index)      # straight back in from the top
    else:
        _after_mission()
    await hud.fade_from_black(0.6)


## A retry starts where the mission does, not wherever it went wrong: out of any
## car, at the start, with your own car parked up nearby if it's far off or upside down.
func _back_to_start(m) -> void:
    for c in [neil, kane]:
        if c.vehicle != null:
            c.leave_vehicle_quietly()
    var start_at: Vector3 = m.start_pos()
    _go_to_start(m)
    var other = sm.get_other()
    if other.present:
        other.teleport(start_at + Vector3(1.5, 0.3, 0.0))
    if _flat_dist(car.global_position, start_at) > 40.0 or car.global_transform.basis.y.y < 0.5:
        var here := Vector2(start_at.x, start_at.z)
        var spot := PompeyMap.nearest_road_point(here)
        var dir := Vector2.RIGHT
        var best := INF
        for idx in PompeyMap.edges_near(spot, 30.0):
            var pts: PackedVector2Array = PompeyMap.edges[idx][4]
            for i in range(pts.size() - 1):
                var q := Geometry2D.get_closest_point_to_segment(spot, pts[i], pts[i + 1])
                if q.distance_squared_to(spot) < best:
                    best = q.distance_squared_to(spot)
                    dir = (pts[i + 1] - pts[i]).normalized()
        # Kerbside, and a few metres up the road so it isn't parked on top of you.
        var kerbside := spot + Vector2(-dir.y, dir.x) * 2.0 + dir * 7.0
        car.linear_velocity = Vector3.ZERO
        car.angular_velocity = Vector3.ZERO
        car.global_transform = Transform3D(Basis(Vector3.UP, atan2(dir.x, dir.y)), Vector3(kerbside.x, 1.05, kerbside.y))
    rig.snap()


## F8: pass the current mission without playing it, or go to the next one's start.
func skip() -> void:
    if current == null:
        if _pending != null:
            _go_to_start(_pending)
        return
    var m = current
    m.aborted = true
    if Voice.me != null:
        Voice.me.stop()
    sm.busy = false
    hud.set_glitch(false)
    hud.fade_from_black(0.2)
    for c in [neil, kane]:
        c.controls_enabled = true
    _passed(m)


func _act_name(index: int) -> String:
    if index < 0:
        return ""
    if index < 6:
        return "Act One: The Meeting"
    if index < 16:
        return "Act Two: The Drift"
    if index < 20:
        return "Act Three: \"Why do people think I'm you?\""
    if index < 24:
        return "Act Four: Danny"
    return "Finale"


func _refresh_jobs() -> void:
    for j in _jobs:
        j.free()
    _jobs.clear()
    for entry in JOBS:
        if story.mission_index >= entry[1] and story.mission_index < entry[2]:
            var j = entry[0].new()
            j.bind(self)
            # Kane's jobs need Kane about.
            if j.who == "kane" and not (kane.present or sm.mode == sm.Mode.MERGED):
                j.free()
                continue
            _jobs.append(j)


# ---------------------------------------------------------------- the world, act by act

func apply_world_state() -> void:
    var idx: int = story.mission_index
    neil.punch_damage = story.neil_punch
    neil.top_speed = Personalities.NEIL["top_speed"]
    neil.drive_power = Personalities.NEIL["drive_power"]
    neil.sprint_speed = Personalities.NEIL["sprint_speed"]
    sm.blackout_scale = 1.0
    hud.name_override = ""
    if story.ending == "A":
        # Let him go. One name, no Tab, no limiter.
        sm.set_mode(sm.Mode.SOLO)
        sm.blackouts_enabled = false
        _make_active(neil)
        kane.set_present(false)
        hud.name_override = "NEIL KANE"
        neil.top_speed = Personalities.KANE["top_speed"]
        neil.drive_power = 1.0
        neil.punch_damage = Personalities.KANE["punch_damage"]
        hud.set_character(neil)
        return
    if story.ending == "B":
        # Keep him. Tab still works, and the blackouts never stop.
        _both_present()
        sm.set_mode(sm.Mode.SKY)
        sm.blackouts_enabled = true
        neil.punch_damage = Personalities.KANE["punch_damage"]
        return
    if idx < 6:
        sm.set_mode(sm.Mode.BUDDY)       # (Act 1 chains, so this is just a fallback)
        sm.blackouts_enabled = false
    elif idx < 8:
        # After the slice: Kane's gone home. Tab does nothing.
        _make_active(neil)
        kane.set_present(false)
        sm.set_mode(sm.Mode.SOLO)
        sm.blackouts_enabled = false
    elif idx < 20:
        # Act 2-3: he's off doing his own thing. Sky cam, and the blackouts start.
        _both_present()
        sm.set_mode(sm.Mode.SKY)
        sm.blackouts_enabled = true
    else:
        # Act 4: one body, in the red jacket. Kane only comes back in a blackout.
        var keep = sm.get_active()
        var other = neil if keep == kane else kane
        keep.set_present(true)
        other.set_present(false)
        sm.set_mode(sm.Mode.MERGED)
        sm.blackouts_enabled = true
        sm.blackout_scale = 0.6
        neil.punch_damage = Personalities.KANE["punch_damage"]
        neil.sprint_speed = 7.0
        wear_the_jacket()
    if idx >= 8:
        neil.spawn_point = locs["kane_spawn"]


## Act 4: Neil wears the red jacket over the Hollis Local polo.
func wear_the_jacket() -> void:
    if neil.jacket_color != Personalities.KANE["jacket_color"]:
        neil.set_outfit(Personalities.KANE["jacket_color"], Personalities.NEIL["trouser_color"])


func _both_present() -> void:
    for c in [neil, kane]:
        if not c.present:
            c.set_present(true)
            c.teleport(locs["kane_spawn"] if c == kane else locs["neil_spawn"])
    if neil.jacket_color != Personalities.NEIL["jacket_color"]:
        neil.set_outfit(Personalities.NEIL["jacket_color"], Personalities.NEIL["trouser_color"])


func _make_active(c) -> void:
    c.set_present(true)
    if sm.get_active() != c:
        var old = sm.get_active()
        if sm.mode == sm.Mode.MERGED and old.present:
            sm._take_over(c, old)
        sm._apply(sm.index_of(c))
        rig.snap()


# ---------------------------------------------------------------- knocks and nicks

func _on_ko(who) -> void:
    if current != null:
        if current.ko_fails and who == sm.get_active():
            fail(current, "%s got sparked out." % who.display_name)
        else:
            current.on_ko(who)
        return
    if who != sm.get_active():
        return
    match sm.mode:
        sm.Mode.SKY, sm.Mode.MERGED:
            sm.blackout()       # sparked out as one of them = waking up as the other
        sm.Mode.BUDDY:
            sm.whip_switch()
        _:
            _come_round(who)


func _come_round(who) -> void:
    _busy = true
    who.controls_enabled = false
    await hud.fade_to_black(0.4)
    hud.advance_clock(20)
    await _game_wait(1.0)
    who.health = who.max_health
    await hud.fade_from_black(0.8)
    Voice.say("You come round on the pavement. Everything hurts.", 4.0)
    who.controls_enabled = true
    _busy = false


## Wanted asks before running its NICKED routine. True = we've dealt with it.
func _on_bust(_target) -> bool:
    if current == null:
        return false
    if current.allow_bust:
        current.on_bust()
        return true
    fail(current, "You got nicked.")
    return true


# ---------------------------------------------------------------- people

## Undo whatever the last mission did to the two of them.
func _reset_people() -> void:
    for c in [neil, kane]:
        c.min_health = 0.0
        c.spar_with = null
        c.goal = null
        c.asleep = false
        c._visual.visible = true
        if c.sit_xf != null:
            c.sit_down(null)
    for v in [car]:
        v.speed_cap = INF
        v.stop_autopilot()
    sm.tab_override = false
    sm.can_switch = true
    set_door_open(story.flag("room_open"))


## The locked bedroom at Napier Road (Act 4 kicks it in).
func set_door_open(open: bool) -> void:
    var door = locs.get("locked_door")
    if door == null:
        return
    door.visible = not open
    for cs in door.find_children("*", "CollisionShape3D", true, false):
        cs.set_deferred("disabled", open)


func _make_dave() -> void:
    dave = Npc.new()
    dave.setup("Dodgy Dave", {"person": "thug", "jacket": Color(0.18, 0.28, 0.6), "trousers": Color(0.18, 0.28, 0.6),
            "label": true}, {"max_health": 60.0, "punch_damage": 9.0, "stay_down": false})
    dave.set_meta("fights_back", true)
    dave.position = locs["dave_spawn"]
    main.add_child(dave)
    dave.knocked_out.connect(func(_d):
        if current == null:
            story.set_flag("dave_nasty", int(story.flag("dave_nasty", 0)) + 1))


## Dave back outside The Anchor, minding his own business.
func _reset_dave() -> void:
    if dave.vehicle != null:
        dave.exit_vehicle()
    dave.revive()
    dave.set_mode(Npc.Mode.IDLE)
    dave.stay_down = false
    dave.get_target = Callable()
    dave.global_position = locs["dave_spawn"]
    dave.visible = true


func add_free_npc(n, lifetime: float) -> void:
    _free_npcs.append([n, game_time + lifetime])


func _tick_free_npcs() -> void:
    for e in _free_npcs.duplicate():
        var n = e[0]
        if not is_instance_valid(n):
            _free_npcs.erase(e)
            continue
        var far := _flat_dist(n.global_position, _follow_pos(sm.get_active())) > 130.0
        if far or (game_time > e[1] and n.is_ko) or game_time > e[1] + 120.0:
            n.queue_free()
            _free_npcs.erase(e)


# ---------------------------------------------------------------- bits

func _hold_f7(delta: float) -> void:
    if Input.is_action_pressed("restart_story"):
        _f7_held += delta
        if _f7_held > 2.0:
            _f7_held = -100.0
            story.wipe()
            get_tree().reload_current_scene()
        elif _f7_held > 0.3:
            hud.show_message("Keep holding F7 to start the story again...", 0.5)
    else:
        _f7_held = 0.0


func _game_wait(seconds: float) -> void:
    var end := game_time + seconds
    while game_time < end:
        await get_tree().process_frame


func _follow_pos(c) -> Vector3:
    if c.vehicle != null:
        return c.vehicle.global_position
    return c.global_position


func _flat_dist(a: Vector3, b: Vector3) -> float:
    return Vector2(a.x - b.x, a.z - b.z).length()


func _beam(colour: Color, radius: float) -> Node3D:
    var n := Node3D.new()
    var beam := MeshInstance3D.new()
    var cyl := CylinderMesh.new()
    cyl.top_radius = radius
    cyl.bottom_radius = radius
    cyl.height = 40.0
    beam.mesh = cyl
    beam.position.y = 20.0
    var m := StandardMaterial3D.new()
    m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
    m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
    m.cull_mode = BaseMaterial3D.CULL_DISABLED
    m.albedo_color = colour
    beam.material_override = m
    beam.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    n.add_child(beam)
    n.visible = false
    main.add_child(n)
    return n
