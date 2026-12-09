extends Node
## Sound and music. One of these lives under main; everyone else calls the static
## helpers, e.g. Audio.play("hit", global_position), so nobody holds a reference.
## All the sounds are made by tools/audio/make_audio.py.
##
## Buses (made here): Music, Ambience, Sfx and Ui. Ambience goes muffled while you're
## sat in a car; a blackout ducks everything but Ui.
##
## The score is one tune three ways: music_neil, music_kane and music_heat are the
## same 48 s, same key, same tempo. All three run all the time, in sync, and only the
## faders move: whoever you're playing gets his version, the wanted level brings in
## the heat layer, and once they're one body (MERGED) the other one's never quite gone.
##
## Most of it is polled rather than hooked: footsteps, the engine, skids and crashes
## come from watching whoever you're playing; rain and wind follow sky_cycle.gd.

const SwitchManager := preload("res://scripts/switch_manager.gd")
const Radio := preload("res://scripts/radio.gd")
const DIR := "res://assets/audio/"
## name -> how many numbered variants (step -> step_1..step_4).
const VARIANTS := {"step": 4, "hit": 3, "gull": 3, "train_joint": 3}
const POOL_3D := 16
const POOL_2D := 6

## Faders, in linear 0..1, before the bus levels.
const MUSIC_ROAM := 0.45
const MUSIC_MISSION := 0.7
const BUS_DB := {"Music": -9.0, "Ambience": -6.0, "Sfx": -2.0, "Ui": -4.0}

# 4-pot engine: firing frequency is rpm / 30. The low loop is 30 Hz, the high 90 Hz.
const ENGINE_LOW_RPM := 900.0
const ENGINE_HIGH_RPM := 2700.0
const IDLE_RPM := 850.0
const REDLINE := 5600.0
const GEARS := [0.0, 7.0, 13.0, 20.0, 28.0, 37.0, 1000.0]    # m/s at each change
## The Desiro's song: as it pulls away the whine climbs, drops back, climbs again,
## the inverter stepping through its modes. m/s at each step.
const DESIRO_STEPS := [0.0, 2.5, 6.0, 10.5, 16.0, 40.0]

static var me = null

var main = null
var music_on := true
var radio = null            # your own tracks, in the car (radio.gd)

var _cache := {}
var _pool3d: Array = []
var _pool2d: Array = []
var _next3d := 0
var _next2d := 0
var _loops := {}              # name -> AudioStreamPlayer, faded by _fade()
var _engine_lo: AudioStreamPlayer3D
var _engine_hi: AudioStreamPlayer3D
var _skid: AudioStreamPlayer3D
var _rpm := IDLE_RPM
var _engine_car = null
var _crash_cool := 0.0
var _car_speed := 0.0
var _step_dist := 0.0
var _air_time := 0.0
var _gull_timer := 20.0
var _heat := 0
var _duck := 0.0              # 0 normal .. 1 ducked for a blackout
var _duck_tween: Tween
var _muffle: AudioEffectLowPassFilter
var _rng := RandomNumberGenerator.new()
var _train_desiro: AudioStreamPlayer3D
var _train_hum: AudioStreamPlayer3D
var _train_roll: AudioStreamPlayer3D
var _train_heard = null
var _train_v := 0.0
var _joint_run := 0.0
var _arc_timer := 4.0


# ---------------------------------------------------------------- static helpers

## Play a one-shot. `at` a Vector3 plays it there in 3D; null plays it flat (UI,
## stings). Names with variants ("step", "hit", "gull") pick one at random.
static func play(sound: String, at = null, db := 0.0, pitch := 1.0) -> void:
    if me != null:
        me._play(sound, at, db, pitch)


## The blackout: ringing ears, a heartbeat, and the world ducked away for a bit.
static func blackout() -> void:
    if me != null:
        me._blackout()


# ---------------------------------------------------------------- setup

func setup(the_main) -> void:
    main = the_main
    me = self
    _rng.randomize()
    _make_buses()
    for i in range(POOL_3D):
        var p := AudioStreamPlayer3D.new()
        p.bus = "Sfx"
        p.unit_size = 5.0
        p.max_distance = 90.0
        p.attenuation_filter_cutoff_hz = 6000.0
        add_child(p)
        _pool3d.append(p)
    for i in range(POOL_2D):
        var p := AudioStreamPlayer.new()
        p.bus = "Ui"
        add_child(p)
        _pool2d.append(p)

    for n in ["amb_rain_light", "amb_rain_heavy", "amb_wind", "amb_town"]:
        _loop(n, "Ambience")
    for n in ["music_neil", "music_kane", "music_heat"]:
        _loop(n, "Music")

    _engine_lo = _loop_3d("car_engine_low")
    _engine_hi = _loop_3d("car_engine_high")
    _skid = _loop_3d("car_skid")
    _train_desiro = _loop_3d("train_desiro")
    _train_hum = _loop_3d("train_hum")
    _train_roll = _loop_3d("train_roll")
    for p in [_train_desiro, _train_hum, _train_roll]:
        p.max_distance = 260.0
        p.unit_size = 14.0

    if main.story != null:
        main.story.money_changed.connect(_on_money)
    radio = Radio.new()
    radio.name = "Radio"
    add_child(radio)
    radio.setup(main)
    # Start every loop in the same frame so the three music layers stay locked.
    for p in _loops.values():
        p.play()


func _exit_tree() -> void:
    if me == self:
        me = null


func _make_buses() -> void:
    for b in ["Music", "Ambience", "Sfx", "Ui"]:
        if AudioServer.get_bus_index(b) >= 0:
            continue
        AudioServer.add_bus()
        var i := AudioServer.bus_count - 1
        AudioServer.set_bus_name(i, b)
        AudioServer.set_bus_send(i, "Master")
        AudioServer.set_bus_volume_db(i, BUS_DB[b])
    _muffle = AudioEffectLowPassFilter.new()
    _muffle.cutoff_hz = 20000.0
    AudioServer.add_bus_effect(AudioServer.get_bus_index("Ambience"), _muffle)


func _stream(sound: String) -> AudioStream:
    if _cache.has(sound):
        return _cache[sound]
    var s: AudioStream = null
    for ext in [".ogg", ".wav"]:
        if ResourceLoader.exists(DIR + sound + ext):
            s = load(DIR + sound + ext)
            break
    if s == null:
        push_warning("No such sound: %s" % sound)
    _cache[sound] = s
    return s


func _looping(sound: String) -> AudioStream:
    var s := _stream(sound)
    if s is AudioStreamOggVorbis:
        s.loop = true
    elif s is AudioStreamWAV:
        s.loop_mode = AudioStreamWAV.LOOP_FORWARD
        s.loop_begin = 0
        s.loop_end = int(round(s.get_length() * s.mix_rate))
    return s


func _loop(sound: String, bus: String) -> AudioStreamPlayer:
    var p := AudioStreamPlayer.new()
    p.name = sound
    p.stream = _looping(sound)
    p.bus = bus
    p.volume_db = -80.0
    add_child(p)
    _loops[sound] = p
    return p


func _loop_3d(sound: String) -> AudioStreamPlayer3D:
    var p := AudioStreamPlayer3D.new()
    p.name = sound
    p.stream = _looping(sound)
    p.bus = "Sfx"
    p.unit_size = 6.0
    p.max_distance = 120.0
    p.volume_db = -80.0
    add_child(p)
    return p


# ---------------------------------------------------------------- one-shots

func _play(sound: String, at, db: float, pitch: float) -> void:
    var key := sound
    if VARIANTS.has(sound):
        key = "%s_%d" % [sound, _rng.randi_range(1, VARIANTS[sound])]
    var s := _stream(key)
    if s == null:
        return
    var jitter := _rng.randf_range(0.94, 1.06) if VARIANTS.has(sound) else 1.0
    if at is Vector3:
        var p: AudioStreamPlayer3D = _pool3d[_next3d]
        _next3d = (_next3d + 1) % _pool3d.size()
        p.stream = s
        p.global_position = at
        p.volume_db = db
        p.pitch_scale = pitch * jitter
        p.play()
    else:
        var p: AudioStreamPlayer = _pool2d[_next2d]
        _next2d = (_next2d + 1) % _pool2d.size()
        p.stream = s
        p.volume_db = db
        p.pitch_scale = pitch
        p.play()


func _blackout() -> void:
    _play("blackout", null, 0.0, 1.0)
    if _duck_tween != null and _duck_tween.is_valid():
        _duck_tween.kill()
    _duck_tween = create_tween()
    _duck_tween.tween_property(self, "_duck", 1.0, 0.35)
    _duck_tween.tween_interval(2.3)
    _duck_tween.tween_property(self, "_duck", 0.0, 1.6)


func _on_money(_amount, change) -> void:
    if change > 0:
        _play("cash", null, -3.0, 1.0)


# ---------------------------------------------------------------- every frame

func _unhandled_input(event: InputEvent) -> void:
    if event.is_action_pressed("toggle_music"):
        music_on = not music_on
        if main.hud != null:
            main.hud.show_message("Music: %s" % ("on" if music_on else "off"), 1.5)


func _process(delta: float) -> void:
    if main == null or main.switcher == null:
        return
    var active = main.switcher.get_active()
    _crash_cool = maxf(_crash_cool - delta, 0.0)

    for b in ["Music", "Ambience", "Sfx"]:
        AudioServer.set_bus_volume_db(AudioServer.get_bus_index(b), BUS_DB[b] - 40.0 * _duck)

    _ambience(active, delta)
    _music(active, delta)
    _wanted()
    _feet(active, delta)
    _car(active, delta)
    _trains(active, delta)


func _fade(sound: String, target: float, delta: float, rate := 1.5) -> void:
    var p: AudioStreamPlayer = _loops.get(sound)
    if p == null:
        return
    var now := db_to_linear(p.volume_db) if p.volume_db > -79.0 else 0.0
    now = move_toward(now, clampf(target, 0.0, 1.0), rate * delta)
    p.volume_db = linear_to_db(now) if now > 0.0005 else -80.0


func _ambience(active, delta: float) -> void:
    var sky = main.sky
    var rain: float = sky.rain if sky != null else 0.2
    var fog: float = sky.fog if sky != null else 0.3
    var sun: float = sky.sun_elevation if sky != null else 0.0
    var heavy := smoothstep(0.35, 0.9, rain)
    _fade("amb_rain_light", smoothstep(0.02, 0.22, rain) * (1.0 - 0.6 * heavy) * 0.8, delta, 0.3)
    _fade("amb_rain_heavy", heavy * 0.9, delta, 0.3)
    _fade("amb_wind", (0.25 + 0.5 * rain) * (1.0 - 0.5 * fog), delta, 0.3)
    # The town's louder by day; at 3am it's just the hum.
    var day := smoothstep(-8.0, 2.0, sun)
    _fade("amb_town", lerpf(0.35, 0.7, day), delta, 0.3)

    # Sat in a car: everything outside goes dull.
    var inside: bool = active != null and (active.vehicle != null or active.riding != null)
    _muffle.cutoff_hz = move_toward(_muffle.cutoff_hz, 900.0 if inside else 20000.0, 60000.0 * delta)

    # Gulls, by day, unless it's chucking it down. It's Pompey.
    _gull_timer -= delta
    if _gull_timer <= 0.0:
        _gull_timer = _rng.randf_range(14.0, 45.0)
        if sun > -3.0 and rain < 0.5 and active != null:
            var a := _rng.randf() * TAU
            var r := _rng.randf_range(15.0, 45.0)
            var at: Vector3 = active.global_position + Vector3(cos(a) * r, _rng.randf_range(8.0, 20.0), sin(a) * r)
            _play("gull", at, -4.0 if not inside else -12.0, 1.0)


func _music(active, delta: float) -> void:
    var on_mission: bool = main.missions != null and main.missions.current != null
    var level := (MUSIC_MISSION if on_mission else MUSIC_ROAM) if music_on else 0.0
    if radio != null and radio.playing():
        level *= 0.1        # the radio's on: the score gets out of the way
    var is_kane: bool = active != null and active == main.kane
    var merged: bool = main.switcher.mode == SwitchManager.Mode.MERGED
    var other := 0.35 if merged else 0.0
    _fade("music_neil", level * (other if is_kane else 1.0), delta, 0.8)
    _fade("music_kane", level * (1.0 if is_kane else other), delta, 0.8)
    var heat: int = main.wanted.heat if main.wanted != null else 0
    _fade("music_heat", level * [0.0, 0.55, 0.8, 1.0][clampi(heat, 0, 3)] * 1.2, delta, 0.5)


## A bobby's whistle every time the wanted level goes up.
func _wanted() -> void:
    if main.wanted == null:
        return
    var heat: int = main.wanted.heat
    if heat > _heat:
        _play("whistle", null, -6.0, 1.0)
    _heat = heat


func _feet(active, delta: float) -> void:
    if active == null or active.vehicle != null or not active.present:
        _step_dist = 0.0
        return
    if not active.is_on_floor():
        _air_time += delta
        return
    var wet: float = main.sky.wetness if main.sky != null else 0.8
    if _air_time > 0.35:
        _play("step", active.global_position, 2.0, 0.85)     # landing
        _step_dist = 0.0
    _air_time = 0.0
    var v: Vector3 = active.velocity
    var speed := Vector2(v.x, v.z).length()
    if speed < 0.6:
        _step_dist = minf(_step_dist, 0.4)
        return
    _step_dist += speed * delta
    var stride := 0.55 + 0.22 * speed
    if _step_dist >= stride:
        _step_dist -= stride
        var db := -9.0 + 3.0 * clampf((speed - 3.0) / 3.0, 0.0, 1.0) + 2.0 * wet
        _play("step", active.global_position, db, 1.0)


## Engine, skid and crashes for the car you're in (or, on foot, the nearest one
## somebody's driving).
func _car(active, delta: float) -> void:
    var car = null
    if active != null and active.vehicle != null:
        car = active.vehicle
    elif active != null:
        var best := 45.0
        for c in get_tree().get_nodes_in_group("vehicles"):
            if c.driver == null and c.autopilot.size() < 2:
                continue
            var d: float = (c as Node3D).global_position.distance_to(active.global_position)
            if d < best:
                best = d
                car = c
    if car != _engine_car:
        _engine_car = car
        _car_speed = 0.0
        _rpm = IDLE_RPM
    if car == null or not is_instance_valid(car):
        for p in [_engine_lo, _engine_hi, _skid]:
            p.volume_db = move_toward(p.volume_db, -80.0, 120.0 * delta)
            if p.volume_db <= -79.0 and p.playing:
                p.stop()
        return

    var pos: Vector3 = car.global_position
    for p in [_engine_lo, _engine_hi, _skid]:
        p.global_position = pos
        if not p.playing:
            p.play()

    # Fake a gearbox: rpm climbs through each gear, drops at the change.
    var mine: bool = car.driver != null and car.driver == active and active.controls_enabled
    var throttle := 0.0
    if mine:
        throttle = maxf(Input.get_axis("move_back", "move_forward"), 0.0)
    elif car.autopilot.size() > 1 or car.driver != null:
        throttle = 0.4
    var v: float = absf(car.forward_speed)
    var target := IDLE_RPM + throttle * 1400.0
    if v > 0.8:
        var g := 1
        while g < GEARS.size() - 1 and v > GEARS[g]:
            g += 1
        var lo: float = GEARS[g - 1]
        var hi: float = minf(GEARS[g], 46.0)
        var frac := clampf((v - lo) / maxf(hi - lo, 0.1), 0.0, 1.0)
        var base := 1300.0 if g > 1 else IDLE_RPM
        target = lerpf(base, REDLINE * 0.85, frac) + throttle * 350.0
    _rpm = lerpf(_rpm, minf(target, REDLINE), clampf(delta * (9.0 if target > _rpm else 5.0), 0.0, 1.0))
    var high := smoothstep(1500.0, 3600.0, _rpm)
    var load := 0.55 + 0.45 * throttle
    _engine_lo.pitch_scale = clampf(_rpm / ENGINE_LOW_RPM, 0.5, 4.0)
    _engine_hi.pitch_scale = clampf(_rpm / ENGINE_HIGH_RPM, 0.3, 2.5)
    _engine_lo.volume_db = linear_to_db(maxf((1.0 - high) * load, 0.001)) - 4.0
    _engine_hi.volume_db = linear_to_db(maxf(high * load, 0.001)) - 6.0

    # Tyres: a squeal on a dry road, more of a hiss when it's wet.
    var wet: float = main.sky.wetness if main.sky != null else 0.8
    var slide: float = car.slip * smoothstep(3.0, 9.0, v)
    _skid.volume_db = linear_to_db(maxf(slide, 0.001)) - 2.0 - 4.0 * wet
    _skid.pitch_scale = lerpf(1.0, 0.85, wet) * (0.95 + 0.1 * clampf(v / 30.0, 0.0, 1.0))

    # Crashes: a big jolt when we were actually going somewhere.
    var jolt: float = car.jolt
    var was := _car_speed
    _car_speed = car.linear_velocity.length()
    if _crash_cool <= 0.0 and was > 3.0 and (mine or car.driver != null):
        if jolt > 220.0:
            _play("crash_big", pos, 2.0, _rng.randf_range(0.9, 1.05))
            _crash_cool = 0.5
        elif jolt > 75.0:
            _play("crash_small", pos, linear_to_db(clampf(jolt / 220.0, 0.3, 1.0)), _rng.randf_range(0.9, 1.1))
            _crash_cool = 0.35


## The nearest train (or the one you're on): its motor, the roll of the wheels,
## the rail joints going by and, on a wet night, the shoes arcing.
func _trains(active, delta: float) -> void:
    var ts = main.trains
    var best = null
    var at := Vector3.ZERO
    var best_d := 260.0
    var ear: Vector3 = get_viewport().get_camera_3d().global_position if get_viewport().get_camera_3d() != null else Vector3.ZERO
    if ts != null:
        if active != null and active.riding != null:
            best = active.riding
            at = active.global_position
            best_d = 0.0
        else:
            for r in ts.runs:
                if r.node == null or not r.shown:
                    continue
                var front: Vector3 = r.pos()
                if front.distance_to(ear) > r.length + best_d:
                    continue
                for car: Node3D in r.node.get_children():
                    var d := car.global_position.distance_to(ear)
                    if d < best_d:
                        best_d = d
                        best = r
                        at = car.global_position + Vector3.UP * 1.0
    var players := [_train_desiro, _train_hum, _train_roll]
    if best == null:
        for p in players:
            p.volume_db = move_toward(p.volume_db, -80.0, 80.0 * delta)
            if p.volume_db <= -79.0 and p.playing:
                p.stop()
        _train_heard = null
        return
    if best != _train_heard:
        _train_heard = best
        _train_v = best.v
    for p in players:
        p.global_position = at
        if not p.playing:
            p.play()
    var v: float = best.v
    var accel := clampf((v - _train_v) / maxf(delta, 0.001), -1.5, 1.5)
    _train_v = v
    var aboard: bool = best_d == 0.0
    var inside_db := -6.0 if aboard else 0.0
    var effort := clampf(0.35 + absf(accel) * 0.9, 0.0, 1.0) * smoothstep(0.1, 1.5, v + absf(accel) * 2.0)
    var desiro: bool = best.cls != "377"
    var motor: AudioStreamPlayer3D = _train_desiro if desiro else _train_hum
    var other: AudioStreamPlayer3D = _train_hum if desiro else _train_desiro
    other.volume_db = -80.0
    if desiro:
        var g := 1
        while g < DESIRO_STEPS.size() - 1 and v > DESIRO_STEPS[g]:
            g += 1
        var lo: float = DESIRO_STEPS[g - 1]
        var hi: float = DESIRO_STEPS[g]
        var frac := clampf((v - lo) / (hi - lo), 0.0, 1.0)
        motor.pitch_scale = clampf(lerpf(0.55 + 0.06 * g, 0.95 + 0.1 * g, frac) if g < 5 else 0.9 + v / 40.0, 0.3, 2.5)
    else:
        motor.pitch_scale = clampf(0.45 + v / 22.0, 0.3, 2.2)
    motor.volume_db = linear_to_db(maxf(effort * 0.9 + 0.05, 0.001)) - 3.0 + inside_db
    _train_roll.pitch_scale = clampf(0.6 + v / 35.0, 0.5, 1.6)
    _train_roll.volume_db = linear_to_db(maxf(smoothstep(0.5, 22.0, v), 0.001)) + 2.0 + inside_db

    # Rail joints: da-dum every half a car length or so.
    if v > 2.0:
        _joint_run += v * delta
        if _joint_run > 11.0:
            _joint_run = 0.0
            _play("train_joint", at + Vector3.DOWN * 0.8, -4.0 + inside_db + 6.0 * smoothstep(5.0, 25.0, v), clampf(0.8 + v / 60.0, 0.8, 1.3))
    # Cold and wet at night: the shoes crackle off the conductor rail.
    var wet: float = main.sky.wetness if main.sky != null else 0.0
    var night: bool = main.sky != null and main.sky.sun_elevation < -2.0
    _arc_timer -= delta
    if _arc_timer <= 0.0:
        _arc_timer = _rng.randf_range(2.0, 7.0)
        if v > 4.0 and wet > 0.5 and night:
            _play("train_arc", at + Vector3.DOWN * 0.9, -2.0 + inside_db, _rng.randf_range(0.85, 1.15))
