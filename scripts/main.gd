extends Node3D
## strange-time: vertical slice bootstrap.
## Everything is built in code for now so it's easy to read and diff.
## Once real art arrives, bits can move into proper .tscn scenes.

const InputSetup := preload("res://scripts/input_setup.gd")
const WorldBuilder := preload("res://scripts/world_builder.gd")
const Personalities := preload("res://scripts/personalities.gd")
const Character := preload("res://scripts/character.gd")
const Car := preload("res://scripts/car.gd")
const Thug := preload("res://scripts/npc_thug.gd")
const CameraRig := preload("res://scripts/camera_rig.gd")
const Hud := preload("res://scripts/hud.gd")
const SwitchManager := preload("res://scripts/switch_manager.gd")
const MissionManager := preload("res://scripts/mission_manager.gd")
const WantedManager := preload("res://scripts/wanted_manager.gd")
const Pedestrian := preload("res://scripts/pedestrian.gd")

const PEDS_PER_BLOCK := 3

var neil = null
var kane = null
var car = null
var dave = null
var rig = null
var hud = null
var switcher = null
var missions = null
var police_car = null
var wanted = null
var environment: Environment
var high_graphics := true


func _ready() -> void:
    InputSetup.setup()
    var locs: Dictionary = WorldBuilder.new().build(self)
    environment = locs["environment"]

    neil = _spawn_character(Personalities.NEIL, locs["neil_spawn"])
    kane = _spawn_character(Personalities.KANE, locs["kane_spawn"])

    car = Car.new()
    car.name = "Hatchback"
    car.position = locs["car_spawn"]
    car.rotation = Vector3(0.0, PI * 0.5, 0.0)
    car.setup(Color(0.66, 0.68, 0.7))
    add_child(car)

    # A panda car outside the station. Go on then.
    police_car = Car.new()
    police_car.name = "PoliceCar"
    police_car.position = locs["police_car_spawn"]
    police_car.rotation = Vector3(0.0, PI * 0.5, 0.0)
    police_car.plate = "HN07 PLC"
    police_car.setup(Color(0.9, 0.9, 0.92), true)
    add_child(police_car)

    _spawn_pedestrians(locs["ped_blocks"])

    dave = Thug.new()
    dave.name = "DodgyDave"
    dave.position = locs["dave_spawn"]
    dave.setup()
    add_child(dave)

    hud = Hud.new()
    add_child(hud)

    rig = CameraRig.new()
    rig.name = "CameraRig"
    add_child(rig)
    _add_rain(rig)

    switcher = SwitchManager.new()
    switcher.name = "SwitchManager"
    add_child(switcher)
    switcher.start([neil, kane], rig, hud, 0)
    dave.get_target = Callable(switcher, "get_active")

    neil.hurt.connect(_on_hurt)
    kane.hurt.connect(_on_hurt)

    missions = MissionManager.new()
    missions.name = "MissionManager"
    add_child(missions)
    missions.start(switcher, hud, neil, kane, car, dave, locs)

    wanted = WantedManager.new()
    wanted.name = "WantedManager"
    add_child(wanted)
    wanted.start(switcher, hud, neil, police_car, locs)

    Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


func _unhandled_input(event: InputEvent) -> void:
    if event.is_action_pressed("toggle_graphics"):
        _set_graphics(not high_graphics)
    elif event.is_action_pressed("toggle_mouse"):
        if Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
            Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
        else:
            Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
    elif event is InputEventMouseButton and event.pressed and Input.mouse_mode != Input.MOUSE_MODE_CAPTURED:
        Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


## F3: drop the expensive stuff (volumetric fog, reflections, AO) for weaker PCs.
func _set_graphics(high: bool) -> void:
    high_graphics = high
    environment.volumetric_fog_enabled = high
    environment.ssr_enabled = high
    environment.ssao_enabled = high
    hud.show_message("Graphics: %s" % ("high" if high else "low"), 1.5)


func _spawn_character(data: Dictionary, at: Vector3):
    var c = Character.new()
    c.name = data["display_name"]
    c.setup(data)
    c.position = at
    c.spawn_point = at
    add_child(c)
    return c


func _spawn_pedestrians(blocks: Array) -> void:
    var rng := RandomNumberGenerator.new()
    rng.seed = 2602
    for centre in blocks:
        var c: Vector3 = centre
        for i in range(PEDS_PER_BLOCK):
            var ped = Pedestrian.new()
            ped.setup(c, rng)
            add_child(ped)


func _on_hurt(who, _amount) -> void:
    if who == switcher.get_active():
        hud.damage_flash()


## It's England. It's raining.
func _add_rain(parent: Node3D) -> void:
    var rain := CPUParticles3D.new()
    rain.name = "Rain"
    rain.amount = 1200
    rain.lifetime = 1.2
    rain.local_coords = false
    rain.position = Vector3(0.0, 12.0, 0.0)
    rain.emission_shape = CPUParticles3D.EMISSION_SHAPE_BOX
    rain.emission_box_extents = Vector3(18.0, 1.0, 18.0)
    rain.direction = Vector3(0.1, -1.0, 0.0)
    rain.spread = 3.0
    rain.initial_velocity_min = 18.0
    rain.initial_velocity_max = 22.0
    rain.gravity = Vector3(0.0, -9.8, 0.0)
    var drop := BoxMesh.new()
    drop.size = Vector3(0.015, 0.45, 0.015)
    var m := StandardMaterial3D.new()
    m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
    m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
    m.albedo_color = Color(0.7, 0.75, 0.8, 0.35)
    drop.material = m
    rain.mesh = drop
    parent.add_child(rain)
