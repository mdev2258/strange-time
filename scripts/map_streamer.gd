extends Node3D
## Streams Portsea Island in 400 m tiles around the camera.
##
## tools/pompey/build_map.py writes one gzipped glTF binary per tile (assets/map/tiles/X_Z.tile)
## plus floor.tile, the whole island's ground as one flat collision mesh. The floor is
## loaded at the start and never dropped, so anything away from you (a parked car, the
## character you're not playing) has ground under it while its tile isn't loaded.
##
## decks.tile (the flyovers, bridges and ramps, tools/pompey/heights.py) is loaded the
## same way: always there, solid, so nothing on the M275 drops through it.
##
## Tiles are parsed on worker threads and added to the tree on the main thread, a couple
## at a time, so driving across the island doesn't hitch. Each tile's house kit
## (X_Z.kit) is read alongside it and handed to the kit streamer, which builds the
## 3D window and door dressing for the bits of it near you.

const TILE_DIR := "res://assets/map/tiles/"
const KitStreamer := preload("res://scripts/kit_streamer.gd")
const LOAD_R := 750.0         # load tiles whose nearest edge is within this
const DROP_R := 1000.0        # free tiles further than this (gap stops flicker at the edge)
const MAX_JOBS := 2
const CHECK_EVERY := 0.25

var materials := {}           # surface name -> Material (from world_builder)
var shadowless := []          # surface names that shouldn't cast shadows
var tile_size := 400.0
var origin := Vector2.ZERO
var available := {}           # Vector2i -> true, the tiles that exist

var _loaded := {}             # Vector2i -> Node3D
var _jobs := {}               # Vector2i -> WorkerThreadPool task id
var _ready_tiles := []        # [Vector2i, parsed] parsed by workers, waiting to be built and added
var _mutex := Mutex.new()
var _timer := 0.0
var _focus := Vector3.ZERO
var kit: Node3D = null        # kit_streamer.gd, if the kit is there


func setup(info: Dictionary, mats: Dictionary, no_shadow: Array, kit_mats := {}) -> void:
    if not kit_mats.is_empty():
        kit = KitStreamer.new()
        kit.name = "HouseKit"
        if kit.setup(kit_mats):
            add_child(kit)
        else:
            kit.free()
            kit = null
    materials = mats
    shadowless = no_shadow
    tile_size = float(info.get("size", 400.0))
    origin = Vector2(float(info.get("x0", 0.0)), float(info.get("z0", 0.0)))
    for t in info.get("list", []):
        available[Vector2i(int(t[0]), int(t[1]))] = true
    var floor_node := _build("floor")
    if floor_node != null:
        floor_node.name = "IslandFloor"
        add_child(floor_node)
    var decks := _build("decks")
    if decks != null:
        decks.name = "Decks"
        add_child(decks)
        for mi in decks.find_children("*", "MeshInstance3D", true, false):
            (mi as MeshInstance3D).visibility_range_end = 0.0     # a flyover's visible from miles off


## Load everything near `pos` right now, before the first frame, so nobody starts in mid-air.
func load_around(pos: Vector3, radius := 450.0) -> void:
    _focus = pos
    for key in _wanted(pos, radius):
        if not _loaded.has(key):
            var n := _build("%d_%d" % [key.x, key.y])
            if n != null:
                _add_tile(key, n)
    if kit != null:
        kit.build_around(pos)


func is_loaded_at(pos: Vector3) -> bool:
    return _loaded.has(_key_of(pos))


func loaded_count() -> int:
    return _loaded.size()


func _process(delta: float) -> void:
    # Parsed tiles become meshes here, on the main thread: Vulkan crashes if worker
    # threads create meshes. A few milliseconds' worth a frame so driving stays smooth.
    var t0 := Time.get_ticks_usec()
    while Time.get_ticks_usec() - t0 < 6000:
        _mutex.lock()
        var item = _ready_tiles.pop_front() if not _ready_tiles.is_empty() else null
        _mutex.unlock()
        if item == null:
            break
        var n := _finish(item[1])
        if n != null:
            _add_tile(item[0], n)

    _timer -= delta
    if _timer > 0.0:
        return
    _timer = CHECK_EVERY
    var cam := get_viewport().get_camera_3d()
    if cam != null:
        _focus = cam.global_position
    # Finished jobs: collect so the pool can reuse them.
    for key in _jobs.keys():
        if WorkerThreadPool.is_task_completed(_jobs[key]):
            WorkerThreadPool.wait_for_task_completion(_jobs[key])
            _jobs.erase(key)
    # Start the nearest missing tiles first.
    var want := _wanted(_focus, LOAD_R)
    want.sort_custom(func(a, b): return _dist_to(a, _focus) < _dist_to(b, _focus))
    for key in want:
        if _jobs.size() >= MAX_JOBS:
            break
        if not _loaded.has(key) and not _jobs.has(key) and not _queued(key):
            _jobs[key] = WorkerThreadPool.add_task(_job.bind(key), false, "map tile")
    # Drop the far ones.
    for key in _loaded.keys():
        if _dist_to(key, _focus) > DROP_R:
            _loaded[key].queue_free()
            _loaded.erase(key)
            if kit != null:
                kit.drop_tile(key)


func _exit_tree() -> void:
    for key in _jobs:
        WorkerThreadPool.wait_for_task_completion(_jobs[key])
    _jobs.clear()


func _queued(key: Vector2i) -> bool:
    _mutex.lock()
    var q := false
    for item in _ready_tiles:
        if item[0] == key:
            q = true
    _mutex.unlock()
    return q


func _job(key: Vector2i) -> void:
    var parsed := _parse("%d_%d" % [key.x, key.y])
    if parsed.is_empty():
        return
    _mutex.lock()
    _ready_tiles.append([key, parsed])
    _mutex.unlock()


func _add_tile(key: Vector2i, n: Node3D) -> void:
    if _loaded.has(key):
        n.queue_free()
        return
    if _dist_to(key, _focus) > DROP_R:
        n.queue_free()          # we've driven off since it was asked for
        return
    n.name = "Tile_%d_%d" % [key.x, key.y]
    add_child(n)
    _loaded[key] = n
    if kit != null and n.has_meta("kit"):
        kit.add_tile(key, origin + Vector2(key) * tile_size, n.get_meta("kit"))
        n.remove_meta("kit")


## Parse one tile: file reading, unzipping and glTF parsing only, no meshes, so it's
## safe on a worker thread. _finish() turns it into nodes on the main thread.
func _parse(stem: String) -> Dictionary:
    var path := TILE_DIR + stem + ".tile"
    var bytes := FileAccess.get_file_as_bytes(path)
    if bytes.is_empty():
        return {}
    bytes = bytes.decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP)     # tiles are gzipped glTF
    var doc := GLTFDocument.new()
    var state := GLTFState.new()
    if bytes.is_empty() or doc.append_from_buffer(bytes, "", state) != OK:
        push_warning("Couldn't read map tile %s (is Git LFS installed?)" % path)
        return {}
    var out := {"doc": doc, "state": state}
    if kit != null:
        var kb := FileAccess.get_file_as_bytes(TILE_DIR + stem + ".kit")
        if not kb.is_empty():
            kb = kb.decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP)
            if kb.size() > 4:
                var hl := kb.decode_u32(0)
                var head = JSON.parse_string(kb.slice(4, 4 + hl).get_string_from_utf8())
                if head is Dictionary:
                    out["kit"] = {"head": head, "data": kb.slice(4 + hl).to_int32_array()}
    return out


func _finish(parsed: Dictionary) -> Node3D:
    var scene := (parsed["doc"] as GLTFDocument).generate_scene(parsed["state"]) as Node3D
    if scene == null:
        return null
    for mi in scene.find_children("*", "MeshInstance3D", true, false):
        _dress(mi as MeshInstance3D)
    if parsed.has("kit"):
        scene.set_meta("kit", parsed["kit"])
    return scene


## The whole thing in one go, on whatever thread you're on (tests, warm-up).
func _build(stem: String) -> Node3D:
    var parsed := _parse(stem)
    return null if parsed.is_empty() else _finish(parsed)


func _dress(m: MeshInstance3D) -> void:
    var name := String(m.name)
    var collide := name.contains("col")
    var only_collide := name.contains("colonly")
    if collide and m.mesh != null:
        var body := StaticBody3D.new()
        body.name = name.get_slice("-", 0) + "_body"
        var cs := CollisionShape3D.new()
        cs.shape = m.mesh.create_trimesh_shape()
        body.add_child(cs)
        m.add_child(body)
    if only_collide:
        m.visible = false
        return
    var ground := true
    for i in range(m.mesh.get_surface_count()):
        var mat := m.mesh.surface_get_material(i)
        var key := mat.resource_name if mat != null else ""
        if materials.has(key):
            m.set_surface_override_material(i, materials[key])
        if not key in shadowless:
            ground = false
    if ground:
        m.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    m.visibility_range_end = DROP_R


func _key_of(p: Vector3) -> Vector2i:
    return Vector2i(floori((p.x - origin.x) / tile_size), floori((p.z - origin.y) / tile_size))


func _dist_to(key: Vector2i, p: Vector3) -> float:
    var r := Rect2(origin + Vector2(key) * tile_size, Vector2(tile_size, tile_size))
    var q := Vector2(clampf(p.x, r.position.x, r.end.x), clampf(p.z, r.position.y, r.end.y))
    return q.distance_to(Vector2(p.x, p.z))


func _wanted(p: Vector3, radius: float) -> Array:
    var out := []
    var c := _key_of(p)
    var n := ceili(radius / tile_size) + 1
    for dx in range(-n, n + 1):
        for dz in range(-n, n + 1):
            var k := c + Vector2i(dx, dz)
            if available.has(k) and _dist_to(k, p) <= radius:
                out.append(k)
    return out
