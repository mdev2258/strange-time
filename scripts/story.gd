extends Node
## What the body remembers, whoever's driving it: how far through the story you
## are, the shared wallet (Neil earns it, Kane spends it), grudges (anyone Kane
## decks remembers the face, and has a go at Neil later), how hard Neil can punch
## now, and a few flags. Saved to user://story.json after every mission.

const SAVE_PATH := "user://story.json"
const NpcScript := preload("res://scripts/npc.gd")

static var current = null

signal money_changed(amount, change)

var mission_index := 0
var money := 40
var neil_punch := 6.0
var grudges: Array = []          # names, oldest first
var flags := {}
var ending := ""                 # "", "A" (let him go) or "B" (keep him)
var jobs_done := {}

var hud = null
var runner = null
var _grudge_timer := 120.0
var _rng := RandomNumberGenerator.new()


func _ready() -> void:
    current = self
    _rng.randomize()


func add_money(amount: int, quiet := false) -> void:
    var before := money
    money = maxi(money + amount, 0)
    if hud != null and not quiet:
        hud.set_money(money, money - before)
    money_changed.emit(money, money - before)


func flag(key: String, default = false):
    return flags.get(key, default)


func set_flag(key: String, value = true) -> void:
    flags[key] = value


func note_grudge(who: String) -> void:
    if who == "" or who.begins_with("_"):
        return
    grudges.erase(who)
    grudges.append(who)
    if grudges.size() > 12:
        grudges.pop_front()


func holds_grudge(who: String) -> bool:
    return grudges.has(who)


# ---------------------------------------------------------------- grudges in free roam

## Every few minutes, if Kane's been handing out hidings and you're Neil, one of them
## spots you. They're not after Kane. They've never been after Kane.
func _process(delta: float) -> void:
    if runner == null or runner.current != null or grudges.is_empty():
        return
    var active = runner.sm.get_active()
    if active != runner.neil or active.vehicle != null:
        return
    _grudge_timer -= delta
    if _grudge_timer > 0.0:
        return
    _grudge_timer = _rng.randf_range(150.0, 260.0)
    var who: String = grudges[_rng.randi() % grudges.size()]
    var at: Vector3 = active.global_position
    var p: Vector3 = runner.Places.pavement(runner.Places.random_spot(at, 18.0, 30.0, _rng), 4.5)
    var n = NpcScript.new()
    n.setup(who, {"person": "thug", "jacket": Color(0.2, 0.22, 0.3).lerp(Color(_rng.randf(), _rng.randf(), _rng.randf()), 0.3),
            "trousers": Color(0.12, 0.12, 0.14), "label": false},
            {"max_health": 45.0, "punch_damage": 7.0, "stay_down": false})
    n.position = p + Vector3.UP * 0.3
    runner.main.add_child(n)
    n.fight()
    runner.add_free_npc(n, 90.0)
    var lines := ["Oi! You! Remember me?", "That's him. That's the one.", "Not so hard now, are you?",
            "You owe me a tooth, mate.", "Thought I wouldn't recognise you?"]
    hud.show_message("%s: \"%s\"" % [who, lines[_rng.randi() % lines.size()]], 4.0)


# ---------------------------------------------------------------- saving

func save() -> void:
    var f := FileAccess.open(SAVE_PATH, FileAccess.WRITE)
    if f == null:
        return
    f.store_string(JSON.stringify({
        "mission_index": mission_index, "money": money, "neil_punch": neil_punch,
        "grudges": grudges, "flags": flags, "ending": ending, "jobs_done": jobs_done,
        "clock": hud.clock_minutes if hud != null else 0.0,
    }, "  "))


func load_save() -> bool:
    if not FileAccess.file_exists(SAVE_PATH):
        return false
    var d = JSON.parse_string(FileAccess.get_file_as_string(SAVE_PATH))
    if typeof(d) != TYPE_DICTIONARY:
        return false
    mission_index = int(d.get("mission_index", 0))
    money = int(d.get("money", 40))
    neil_punch = float(d.get("neil_punch", 6.0))
    grudges = d.get("grudges", [])
    flags = d.get("flags", {})
    ending = String(d.get("ending", ""))
    jobs_done = d.get("jobs_done", {})
    if hud != null and d.has("clock"):
        hud.clock_minutes = float(d["clock"])
    return true


func wipe() -> void:
    if FileAccess.file_exists(SAVE_PATH):
        DirAccess.remove_absolute(ProjectSettings.globalize_path(SAVE_PATH))
