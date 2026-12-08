extends Node3D
## Pompey has a couple of thousand street lamps. Real OmniLights on all of them
## would melt the GPU, so a small pool of lights hops to whichever lamps are
## nearest the camera. Far lamps still glow (emissive heads), they just don't
## light the street.

const POOL := 32
const CELL := 40.0
const REFRESH := 0.2

var positions := PackedVector3Array()
## 0 off (daytime) .. 1 fully on. Set by sky_cycle.gd: the lamps come on at dusk.
var level := 1.0

var _lights: Array[OmniLight3D] = []
var _grid := {}
var _timer := 0.0


func _ready() -> void:
    for i in range(positions.size()):
        var p := positions[i]
        var c := Vector2i(floori(p.x / CELL), floori(p.z / CELL))
        if not _grid.has(c):
            _grid[c] = PackedInt32Array()
        _grid[c].append(i)
    for i in range(POOL):
        var light := OmniLight3D.new()
        light.light_color = Color(1.0, 0.66, 0.34)
        light.omni_range = 13.0
        light.light_energy = 1.8
        light.light_volumetric_fog_energy = 1.5
        light.visible = false
        add_child(light)
        _lights.append(light)


func _process(delta: float) -> void:
    _timer -= delta
    if _timer > 0.0:
        return
    _timer = REFRESH
    if level < 0.01:
        for light in _lights:
            light.visible = false
        return
    var cam := get_viewport().get_camera_3d()
    if cam == null:
        return
    var at := cam.global_position
    # Look slightly ahead of the camera: that's where the player is.
    at += -cam.global_basis.z * 15.0
    var c := Vector2i(floori(at.x / CELL), floori(at.z / CELL))
    var found: Array = []
    for dx in range(-3, 4):
        for dz in range(-3, 4):
            for i in _grid.get(c + Vector2i(dx, dz), PackedInt32Array()):
                found.append([positions[i].distance_squared_to(at), i])
    found.sort_custom(func(a, b): return a[0] < b[0])
    for k in range(POOL):
        var light := _lights[k]
        if k < found.size():
            light.global_position = positions[found[k][1]]
            light.light_energy = 1.8 * level
            light.visible = true
        else:
            light.visible = false
