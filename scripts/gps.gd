extends RefCounted
## Sat nav: the shortest way along the roads between two points, for the purple
## (or yellow) line on the radar and the big map. A* over the road graph in
## pompey_map.gd; the route starts and ends where you are on the road, not at the
## nearest junction.

const PompeyMap := preload("res://scripts/pompey_map.gd")

static var _astar: AStar2D = null


static func route(from: Vector2, to: Vector2) -> PackedVector2Array:
    _build()
    var a := _on_road(from)
    var b := _on_road(to)
    if a.is_empty() or b.is_empty():
        return PackedVector2Array()
    # Same stretch of road: straight there.
    if a["edge"] == b["edge"]:
        return _slice(PompeyMap.edges[a["edge"]][4], a["along"], b["along"])

    var best := PackedVector2Array()
    var best_len := INF
    # Leave by either end of your road, arrive by either end of theirs.
    for sa in [0, 1]:
        for eb in [0, 1]:
            var start: int = PompeyMap.edges[a["edge"]][sa]
            var goal: int = PompeyMap.edges[b["edge"]][eb]
            var ids := _astar.get_id_path(start, goal)
            if ids.is_empty() and start != goal:
                continue
            var pts := PackedVector2Array()
            var length := 0.0
            # Your bit of road, from you to the end you leave by.
            var first: PackedVector2Array = PompeyMap.edges[a["edge"]][4]
            var head := _slice(first, a["along"], 0.0 if sa == 0 else INF)
            pts.append_array(head)
            length += _length(head)
            for i in range(ids.size() - 1):
                var seg := _edge_points(ids[i], ids[i + 1])
                pts.append_array(seg)
                length += _length(seg)
            var last: PackedVector2Array = PompeyMap.edges[b["edge"]][4]
            var tail := _slice(last, 0.0 if eb == 0 else INF, b["along"])
            pts.append_array(tail)
            length += _length(tail)
            if length < best_len:
                best_len = length
                best = pts
    return best


static func _build() -> void:
    if _astar != null:
        return
    PompeyMap.load_data()
    _astar = AStar2D.new()
    _astar.reserve_space(PompeyMap.nodes.size())
    for i in range(PompeyMap.nodes.size()):
        _astar.add_point(i, PompeyMap.nodes[i])
    for e in PompeyMap.edges:
        if e[0] != e[1] and not _astar.are_points_connected(e[0], e[1]):
            _astar.connect_points(e[0], e[1])


## Where p is on the road network: {edge, along (metres from the edge's first point)}.
static func _on_road(p: Vector2) -> Dictionary:
    var best := {}
    var best_d := INF
    for radius in [60.0, 200.0, 600.0]:
        for idx in PompeyMap.edges_near(p, radius):
            var pts: PackedVector2Array = PompeyMap.edges[idx][4]
            var run := 0.0
            for i in range(pts.size() - 1):
                var q := Geometry2D.get_closest_point_to_segment(p, pts[i], pts[i + 1])
                var d := q.distance_squared_to(p)
                if d < best_d:
                    best_d = d
                    best = {"edge": idx, "along": run + pts[i].distance_to(q)}
                run += pts[i].distance_to(pts[i + 1])
        if not best.is_empty():
            return best
    return best


## The road between two neighbouring junctions, pointing from a to b (shortest if several).
static func _edge_points(a: int, b: int) -> PackedVector2Array:
    var best := PackedVector2Array()
    var best_len := INF
    for idx in PompeyMap.adjacency[a]:
        var e: Array = PompeyMap.edges[idx]
        if not ((e[0] == a and e[1] == b) or (e[0] == b and e[1] == a)):
            continue
        var pts: PackedVector2Array = e[4]
        var l := _length(pts)
        if l < best_len:
            best_len = l
            best = pts.duplicate() if e[0] == a else _reversed(pts)
    return best


## Part of a polyline between two distances along it, in that direction.
static func _slice(pts: PackedVector2Array, from: float, to: float) -> PackedVector2Array:
    var total := _length(pts)
    from = clampf(from, 0.0, total)
    to = clampf(to, 0.0, total)
    if from > to:
        return _reversed(_slice(pts, to, from))
    var out := PackedVector2Array([_at(pts, from)])
    var run := 0.0
    for i in range(pts.size() - 1):
        run += pts[i].distance_to(pts[i + 1])
        if run > from and run < to:
            out.append(pts[i + 1])
    out.append(_at(pts, to))
    return out


static func _at(pts: PackedVector2Array, d: float) -> Vector2:
    var run := 0.0
    for i in range(pts.size() - 1):
        var l := pts[i].distance_to(pts[i + 1])
        if run + l >= d:
            return pts[i].lerp(pts[i + 1], (d - run) / maxf(l, 0.001))
        run += l
    return pts[pts.size() - 1]


static func _length(pts: PackedVector2Array) -> float:
    var l := 0.0
    for i in range(pts.size() - 1):
        l += pts[i].distance_to(pts[i + 1])
    return l


static func _reversed(pts: PackedVector2Array) -> PackedVector2Array:
    var out := PackedVector2Array()
    for i in range(pts.size() - 1, -1, -1):
        out.append(pts[i])
    return out
