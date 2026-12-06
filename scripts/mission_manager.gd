extends Node
## The slice's story: two missions that turn out to be the same event.
##   Kane: collect from Dodgy Dave, he's skint, so nick a car off Walmer Road and dump it.
##   Neil: someone's nicked your car from outside your flat on Walmer Road.
## Each step belongs to one of them. Play as the wrong one and you're told to switch.

const STEPS := [
    {"id": "intro", "owner": "neil",
        "text": "Another quiet night in. Nothing ever happens to you.\nPress Tab to check in on Kane."},
    {"id": "find_dave", "owner": "kane",
        "text": "Dodgy Dave owes you £200. He'll be outside The Anchor."},
    {"id": "sort_dave", "owner": "kane",
        "text": "Dave says he's skint. Sort him out."},
    {"id": "take_car", "owner": "kane",
        "text": "Dave's got nothing. Take the silver hatchback on Walmer Road instead."},
    {"id": "dump_car", "owner": "kane",
        "text": "Dump it at the lock-ups."},
    {"id": "find_car", "owner": "neil",
        "text": "Your car's gone from outside the flat. Kev next door saw it heading for the lock-ups."},
    {"id": "drive_home", "owner": "neil",
        "text": "Drive it home. Carefully."},
    {"id": "end", "owner": "neil",
        "text": "End of the vertical slice. Cheers for playing. Free roam's open."},
]

var sm = null
var hud = null
var neil = null
var kane = null
var car = null
var dave = null
var locs: Dictionary = {}
var index := 0

var _busy := false
var _marker: Node3D


func start(switcher, the_hud, n, k, the_car, the_dave, locations: Dictionary) -> void:
    sm = switcher
    hud = the_hud
    neil = n
    kane = k
    car = the_car
    dave = the_dave
    locs = locations
    _build_marker()
    index = 0
    _on_enter(STEPS[0]["id"])


func _process(_delta: float) -> void:
    if index >= STEPS.size():
        return
    var step: Dictionary = STEPS[index]
    var id: String = step["id"]
    var owner_char = neil if step["owner"] == "neil" else kane
    var active = sm.get_active()
    var target = _target(id)

    if active != owner_char:
        hud.set_objective("Switch to %s  [Tab]" % owner_char.display_name)
        _marker.visible = false
        hud.set_waypoint(null)
    else:
        var text: String = step["text"]
        if target != null:
            var here: Vector3 = active.global_position
            var there: Vector3 = target
            text += "\n%d m" % int(_flat_dist(here, there))
            _marker.visible = true
            _marker.global_position = Vector3(there.x, 0.0, there.z)
            hud.set_waypoint(there)
        else:
            _marker.visible = false
            hud.set_waypoint(null)
        hud.set_objective(text)

    if not _busy and _check(id):
        _advance()


func _advance() -> void:
    _busy = true
    await _on_complete(STEPS[index]["id"])
    index += 1
    if index < STEPS.size():
        _on_enter(STEPS[index]["id"])
    _busy = false


func _target(id: String):
    match id:
        "find_dave":
            return locs["pub"]
        "sort_dave":
            return dave.global_position
        "take_car", "find_car":
            return car.global_position
        "dump_car":
            return locs["garages"]
        "drive_home":
            return locs["home_parking"]
    return null


func _check(id: String) -> bool:
    match id:
        "intro":
            return sm.get_active() == kane
        "find_dave":
            return _flat_dist(kane.global_position, locs["pub"]) < 7.0
        "sort_dave":
            return dave.is_ko
        "take_car":
            return kane.vehicle == car
        "dump_car":
            return kane.vehicle == car and _flat_dist(car.global_position, locs["garages"]) < 9.0
        "find_car":
            return neil.vehicle == car
        "drive_home":
            return neil.vehicle == car and _flat_dist(car.global_position, locs["home_parking"]) < 7.0
    return false


func _on_enter(id: String) -> void:
    match id:
        "intro":
            hud.show_message("Neil. Flat 2B. Another Tuesday.", 5.0)
        "find_dave":
            hud.show_message("Kane. Nobody tells him what to do.", 4.0)
        "sort_dave":
            dave.hostile = true
            hud.show_message("Dave: \"I ain't got it, mate. Honest.\"", 4.0)
        "take_car":
            hud.show_message("Dave: \"Leave it out... there's a motor on Walmer Road, keys always in it...\"", 5.0)
        "find_car":
            hud.show_message("Kev: \"Some nutter in a red jacket had it away. Built just like you, he was.\"", 6.0)
        "end":
            hud.show_message("Your knuckles are split and bleeding.\nYou don't remember hitting anything.", 9.0)


func _on_complete(id: String) -> void:
    match id:
        "dump_car":
            # Kane walks away from the car... and Neil wakes up at home.
            if kane.vehicle != null:
                kane.exit_vehicle()
            neil.teleport(locs["neil_spawn"])
            await sm.blackout(sm.index_of(neil))
            sm.blackouts_enabled = true


func _flat_dist(a: Vector3, b: Vector3) -> float:
    return Vector2(a.x - b.x, a.z - b.z).length()


func _build_marker() -> void:
    _marker = Node3D.new()
    _marker.name = "ObjectiveMarker"
    var beam := MeshInstance3D.new()
    var cyl := CylinderMesh.new()
    cyl.top_radius = 1.2
    cyl.bottom_radius = 1.2
    cyl.height = 40.0
    beam.mesh = cyl
    beam.position.y = 20.0
    var m := StandardMaterial3D.new()
    m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
    m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
    m.cull_mode = BaseMaterial3D.CULL_DISABLED
    m.albedo_color = Color(1.0, 0.82, 0.2, 0.22)
    beam.material_override = m
    beam.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    _marker.add_child(beam)
    get_parent().add_child(_marker)
