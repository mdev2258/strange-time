extends RefCounted
## Read-only access to data/pompey.json (made by tools/pompey/build_map.py):
## roads, the walkable road graph, lamps, story plots and landmarks, and the decks
## (flyovers, bridges and their ramps: tools/pompey/heights.py) that are off the ground.
## Loaded once and shared, so pedestrians and police can all ask it questions.
##
## Coordinates: x = east, z = south, metres, squashed to 60% horizontally.

const PATH := "res://data/pompey.json"

static var data: Dictionary = {}
static var nodes: PackedVector2Array = PackedVector2Array()
static var edges: Array = []            # [a, b, road_width, type, PackedVector2Array, heights]
                                        # heights: PackedFloat32Array per point, empty on the ground
static var decks: Array = []            # [half width, PackedVector3Array] along each deck's middle
static var _deck_grid: Dictionary = {}  # Vector2i cell -> Array of deck indices
static var adjacency: Array = []        # node index -> Array of edge indices
static var _grid: Dictionary = {}       # Vector2i cell -> Array of edge indices
const CELL := 50.0


static func load_data() -> Dictionary:
    if not data.is_empty():
        return data
    var f := FileAccess.open(PATH, FileAccess.READ)
    if f == null:
        push_error("Missing %s - run tools/pompey/build_map.py" % PATH)
        return data
    var text := f.get_as_text()
    if text.begins_with("version https://git-lfs"):
        push_error("%s is a Git LFS pointer, not the map. Install Git LFS (git-lfs.com), then run: git lfs install && git lfs pull" % PATH)
        OS.alert("The map files haven't been downloaded (Git LFS).\n\nInstall Git LFS from git-lfs.com, then in the strange-time folder run:\n  git lfs install\n  git lfs pull", "Map missing")
        return data
    var parsed = JSON.parse_string(text)
    if not parsed is Dictionary:
        push_error("Couldn't read %s - rebuild it with tools/pompey/build_map.py" % PATH)
        return data
    data = parsed
    var g: Dictionary = data["graph"]
    for n in g["nodes"]:
        nodes.append(Vector2(n[0], n[1]))
    adjacency.resize(nodes.size())
    for i in range(nodes.size()):
        adjacency[i] = []
    for e in g["edges"]:
        var flat: Array = e[4]
        var pts := PackedVector2Array()
        for i in range(0, flat.size(), 2):
            pts.append(Vector2(flat[i], flat[i + 1]))
        var idx := edges.size()
        var ys := PackedFloat32Array(e[5]) if e.size() > 5 else PackedFloat32Array()
        edges.append([int(e[0]), int(e[1]), float(e[2]), String(e[3]), pts, ys])
        adjacency[int(e[0])].append(idx)
        adjacency[int(e[1])].append(idx)
        for p in pts:
            var c := Vector2i(floori(p.x / CELL), floori(p.y / CELL))
            if not _grid.has(c):
                _grid[c] = []
            if not (_grid[c] as Array).has(idx):
                _grid[c].append(idx)
    for d in data.get("decks", []):
        var line := PackedVector3Array()
        for i in range(1, d.size() - 2, 3):
            line.append(Vector3(d[i], d[i + 2], d[i + 1]))
        var k := decks.size()
        decks.append([float(d[0]) * 0.5, line])
        for p in line:
            var c := Vector2i(floori(p.x / CELL), floori(p.z / CELL))
            if not _deck_grid.has(c):
                _deck_grid[c] = []
            if not (_deck_grid[c] as Array).has(k):
                _deck_grid[c].append(k)
    return data


static func bounds() -> Rect2:
    var b: Array = load_data()["bounds"]
    return Rect2(b[0], b[1], b[2] - b[0], b[3] - b[1])


## The railway cuttings' boxes: the line runs below sea level in them.
static func cuttings() -> Array[Rect2]:
    var out: Array[Rect2] = []
    for c in load_data().get("cuttings", []):
        out.append(Rect2(c[0], c[1], c[2] - c[0], c[3] - c[1]))
    return out


static func pave_h() -> float:
    return float(load_data().get("pave_h", 0.12))


## Edges with a point within roughly `radius` of p.
static func edges_near(p: Vector2, radius: float) -> Array:
    load_data()
    var out := []
    var r := ceili(radius / CELL)
    var c := Vector2i(floori(p.x / CELL), floori(p.y / CELL))
    for dx in range(-r, r + 1):
        for dz in range(-r, r + 1):
            for idx in _grid.get(c + Vector2i(dx, dz), []):
                if not out.has(idx):
                    out.append(idx)
    return out


## Closest point on any road centreline to p (within 150 m), or p itself.
static func nearest_road_point(p: Vector2) -> Vector2:
    var best := p
    var best_d := INF
    for idx in edges_near(p, 150.0):
        var pts: PackedVector2Array = edges[idx][4]
        for i in range(pts.size() - 1):
            var q := Geometry2D.get_closest_point_to_segment(p, pts[i], pts[i + 1])
            var d := q.distance_squared_to(p)
            if d < best_d:
                best_d = d
                best = q
    return best


## A random spot on a road centreline between min_d and max_d from p.
## Returns [point, edge index, segment index] or [] if nothing fits.
static func random_road_spot(p: Vector2, min_d: float, max_d: float, rng: RandomNumberGenerator, walkable_only := false) -> Array:
    var cands := edges_near(p, max_d)
    if cands.is_empty():
        return []
    for attempt in range(30):
        var idx: int = cands[rng.randi() % cands.size()]
        var e: Array = edges[idx]
        if walkable_only and (String(e[3]) in ["trunk", "motorway", "primary"] or is_raised(idx)):
            continue
        var pts: PackedVector2Array = e[4]
        var seg := rng.randi() % (pts.size() - 1)
        var q := pts[seg].lerp(pts[seg + 1], rng.randf())
        var d := q.distance_to(p)
        if d >= min_d and d <= max_d:
            return [q, idx, seg]
    return []


## Is any of edge `idx` up on a deck?
static func is_raised(idx: int) -> bool:
    return not (edges[idx][5] as PackedFloat32Array).is_empty()


## Height of the road at a random_road_spot() result (0 on the ground).
static func spot_y(spot: Array) -> float:
    var e: Array = edges[spot[1]]
    var ys: PackedFloat32Array = e[5]
    if ys.is_empty():
        return 0.0
    var pts: PackedVector2Array = e[4]
    var i: int = spot[2]
    var seg := pts[i + 1] - pts[i]
    var t := clampf((spot[0] - pts[i]).dot(seg) / maxf(seg.length_squared(), 1e-6), 0.0, 1.0)
    return lerpf(ys[i], ys[i + 1], t)


## Height of whatever you'd stand on at p: a deck if p is on one, else the ground.
## Under a flyover there are two answers; you get the one nearest `near_y`.
static func ground_y(p: Vector2, near_y := 0.0) -> float:
    load_data()
    var best := 0.0
    var c := Vector2i(floori(p.x / CELL), floori(p.y / CELL))
    var seen := {}
    for dx in range(-1, 2):
        for dz in range(-1, 2):
            for k in _deck_grid.get(c + Vector2i(dx, dz), []):
                if seen.has(k):
                    continue
                seen[k] = true
                var hw: float = decks[k][0]
                var line: PackedVector3Array = decks[k][1]
                for i in range(line.size() - 1):
                    var a := Vector2(line[i].x, line[i].z)
                    var b := Vector2(line[i + 1].x, line[i + 1].z)
                    var q := Geometry2D.get_closest_point_to_segment(p, a, b)
                    if q.distance_to(p) > hw:
                        continue
                    var t := clampf(a.distance_to(q) / maxf(a.distance_to(b), 1e-6), 0.0, 1.0)
                    var y := lerpf(line[i].y, line[i + 1].y, t)
                    if absf(y - near_y) < absf(best - near_y):
                        best = y
    return best


## nearest_road_point() with a height, on whichever level is nearest p's.
static func nearest_road_point3(p: Vector3) -> Vector3:
    var q := nearest_road_point(Vector2(p.x, p.z))
    return Vector3(q.x, ground_y(q, p.y), q.y)


## The far end node of edge `idx` when arriving from `from_node`.
static func other_end(idx: int, from_node: int) -> int:
    var e: Array = edges[idx]
    return e[1] if int(e[0]) == from_node else e[0]


## Edge points ordered starting from node `from_node`.
static func edge_points_from(idx: int, from_node: int) -> PackedVector2Array:
    var e: Array = edges[idx]
    var pts: PackedVector2Array = e[4]
    if int(e[0]) == from_node:
        return pts
    var rev := PackedVector2Array()
    for i in range(pts.size() - 1, -1, -1):
        rev.append(pts[i])
    return rev


static func plot(key: String) -> Dictionary:
    return load_data()["plots"].get(key, {})


## A plot's local -> world transform: origin is the front-centre of the plot at
## pavement height, local +Z runs away from the road (into the plot).
static func plot_transform(key: String) -> Transform3D:
    var p := plot(key)
    return Transform3D(Basis(Vector3.UP, float(p["rot"])), Vector3(p["x"], pave_h(), p["z"]))


static func v2(a: Array) -> Vector2:
    return Vector2(a[0], a[1])
