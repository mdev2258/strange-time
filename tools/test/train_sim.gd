extends SceneTree
## Runs the timetable on its own for a while and reports what the trains did:
## stops made, turnarounds, the closest any two trains got, and anything stuck.
##   godot --headless --path . --script res://tools/test/train_sim.gd [-- SECONDS]
const TrainService := preload("res://scripts/train_service.gd")

func _initialize() -> void:
    var secs := 3600.0
    var a := OS.get_cmdline_user_args()
    if a.size() > 0:
        secs = float(a[0])
    var ts = TrainService.new()
    root.add_child(ts)
    var t0 := Time.get_ticks_msec()
    ts.setup(null)
    print("setup %d ms, %d trains" % [Time.get_ticks_msec() - t0, ts.runs.size()])
    var stops := {}
    var stuck := {}
    var closest := INF
    var worst := ""
    var was := {}
    var t := 0.0
    t0 = Time.get_ticks_msec()
    while t < secs:
        ts._tick(0.5, false)
        t += 0.5
        for r in ts.runs:
            var key := "%d" % r.id
            if r.dwelling and not was.get(key, false):
                var c: Dictionary = r.at_call()
                var k := "%s %s %s" % [c.get("station", "?"), c.get("platform", ""), "in" if r.inbound else "out"]
                stops[k] = stops.get(k, 0) + 1
            was[key] = r.dwelling
            if not r.dwelling and r.v < 0.05:
                stuck[key] = stuck.get(key, 0.0) + 0.5
            else:
                stuck[key] = 0.0
            if stuck[key] > 240.0:
                print("STUCK %s %s at %.0f %s block %.0f" % [r.cls, r.route["name"], r.s, r.pos(), r.block])
                stuck[key] = -1e9
        # Closest approach between any two trains' cars (centres, same level).
        if fmod(t, 2.0) < 0.01:
            var cars := []
            for r in ts.runs:
                for i in range(0, int(r.length), 10):
                    cars.append([r, r.route["pts"], Trains_at(r, r.s - i)])
            for i in cars.size():
                for j in range(i + 1, cars.size()):
                    if cars[i][0] == cars[j][0]:
                        continue
                    var d: float = (cars[i][2] as Vector3).distance_to(cars[j][2])
                    if d < closest:
                        closest = d
                        worst = "%s/%s at %s t=%.0f" % [cars[i][0].route["name"], cars[j][0].route["name"], cars[i][2], t]
    print("sim %.0f s in %d ms, %d trains now" % [secs, Time.get_ticks_msec() - t0, ts.runs.size()])
    var keys := stops.keys()
    keys.sort()
    for k in keys:
        print("  %-30s %d" % [k, stops[k]])
    print("spawn fails ", ts.spawn_fails, " ", ts.fail_why)
    print("closest %.2f m: %s" % [closest, worst])
    for st in ["harbour", "pns", "fratton", "hilsea", "cosham"]:
        print(st, ": ", ts.departures(st).slice(0, 4))
    quit()

func Trains_at(r, s: float) -> Vector3:
    return preload("res://scripts/trains.gd")._at(r.route["pts"], r.route["cum"], s)
