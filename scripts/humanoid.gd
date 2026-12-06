extends RefCounted
## People. Three tiers, best first:
##  1. MakeHuman people from assets/people/ (opts "person": a name from cast.json), made by
##     tools/people/make_people.py. Real faces, hair and clothes.
##  2. The Quaternius Universal Base Characters, dressed by a shader.
##  3. The old greybox person.
## All of them use the Quaternius Universal Animation Library, retargeted bone by bone.
## Everyone faces -Z.
##
## build() returns a Dictionary of parts. Every physics frame, call animate() with the
## horizontal speed. One-shots: punch(), hit(), knock_down(), get_up().
##
## Clothes: the base bodies are basically in their pants, so we dress them in a shader.
## We look at which bone each vertex follows (spine/arms = jacket, legs = trousers,
## feet = shoes, head/hands = skin), bake that into vertex colours once per body, and
## shaders/clothed.gdshader paints the colours on. It's crude, but it's free.

const SKIN := Color(0.87, 0.72, 0.62)
const SHOES := Color(0.07, 0.06, 0.06)
const PUNCH_TIME := 0.22

const USE_MODELS := true
const BASE := "res://assets/characters/Base Characters/"
const BODIES := {
    "male": BASE + "Godot - UE/Superhero_Male_FullBody.gltf",
    "female": BASE + "Godot - UE/Superhero_Female_FullBody.gltf",
}
const LIGHT_SKIN := {
    "male": BASE + "Textures/T_Superhero_Male_Ligh.png",
    "female": BASE + "Textures/T_Superhero_Female_Light_BaseColor.png",
}
const HAIR_DIR := "res://assets/characters/Hairstyles/Rigged to Head Bone/glTF (Godot -Unreal)/"
const MALE_HAIR := ["Hair_SimpleParted", "Hair_Buzzed", "Hair_Long", ""]
const FEMALE_HAIR := ["Hair_Long", "Hair_Buns", "Hair_BuzzedFemale", "Hair_SimpleParted"]
const ANIM_PATH := "res://assets/animations/Unreal-Godot/UAL1_Standard.glb"
## Godot strips the "_Loop" off the end of these on import (and loops them).
const ANIMS := [
    "Idle", "Walk", "Jog_Fwd", "Sprint", "Punch_Jab", "Punch_Cross",
    "Hit_Chest", "Hit_Head", "Death01", "Driving",
]
const LOOPS := ["Idle", "Walk", "Jog_Fwd", "Sprint", "Driving"]
## Speeds the loops were authored at (from the root-motion version of the library), m/s.
## The walk is a stroll and the jog a proper run, with nothing between, so each is only
## sped up or slowed down within limits: a jog slowed to half speed looks like slow motion.
const WALK_SPEED := 0.975
const JOG_SPEED := 5.36
const SPRINT_SPEED := 8.25
const SHADER := preload("res://shaders/clothed.gdshader")
const CLOTH_SHADER := preload("res://shaders/person_cloth.gdshader")
const PEOPLE_DIR := "res://assets/people/"
const HAIR_WORDS := ["afro", "bob0", "braid", "long0", "ponytail", "short0", "eyebrow", "eyelash"]
const CLOTH_WORDS := ["suit", "shoes", "fedora"]

static var _scenes := {}      # path -> PackedScene, or false if it failed to load
static var _libs := {}        # model path -> AnimationLibrary
static var _cast: Array = []  # assets/people/cast.json
static var _dressed := {}     # source Mesh -> ArrayMesh with the cloth mask baked in


## opts (all optional):
##   body: "male" / "female"      hair_style: a file name from HAIR_DIR, "" for bald
##   beard: bool                  shoes: Color
##   skin: Color tint             light_skin: bool (the paler texture)
##   person: a MakeHuman person from assets/people/cast.json. Then the jacket/trousers
##           colours re-dye their clothes as much as cast.json allows, and the rest is ignored.
static func build(parent: Node3D, jacket: Color, trousers: Color, hair := Color(0.2, 0.14, 0.09), opts := {}) -> Dictionary:
    if USE_MODELS and opts.has("person"):
        var p := _build_person(parent, jacket, trousers, opts)
        if not p.is_empty():
            return p
    if USE_MODELS:
        var parts := _build_model(parent, jacket, trousers, hair, opts)
        if not parts.is_empty():
            return parts
    return _build_procedural(parent, jacket, trousers, hair)


static func animate(parts: Dictionary, speed: float, delta: float) -> void:
    if not parts["model"]:
        _animate_procedural(parts, speed, delta)
        return
    if parts["down"]:
        return
    var busy: float = parts["busy"]
    if busy > 0.0:
        parts["busy"] = maxf(busy - delta, 0.0)
        return

    var anim := "Idle"
    var rate := 1.0
    if speed > 0.2:
        if speed < 2.6:
            anim = "Walk"
            rate = clampf(speed / WALK_SPEED, 0.6, 1.9)
        elif speed < 6.8:
            anim = "Jog_Fwd"
            rate = clampf(speed / JOG_SPEED, 0.8, 1.4)
        else:
            anim = "Sprint"
            rate = clampf(speed / SPRINT_SPEED, 0.8, 1.3)
    var ap: AnimationPlayer = parts["anim"]
    if parts["state"] != anim:
        parts["state"] = anim
        ap.play(anim, 0.2)
    ap.speed_scale = rate


static func punch(parts: Dictionary) -> void:
    if not parts["model"]:
        parts["punch"] = PUNCH_TIME
        return
    parts["jab"] = not parts["jab"]
    _one_shot(parts, "Punch_Jab" if parts["jab"] else "Punch_Cross", 1.9, 0.08)


## Flinch. Skipped mid-punch so you can still trade blows.
static func hit(parts: Dictionary) -> void:
    if not parts["model"] or parts["down"] or parts["state"].begins_with("Punch"):
        return
    _one_shot(parts, "Hit_Head" if randf() < 0.5 else "Hit_Chest", 1.2, 0.05)


static func knock_down(parts: Dictionary) -> void:
    var root: Node3D = parts["root"]
    if not parts["model"]:
        var tw := root.create_tween()
        tw.set_parallel(true)
        tw.tween_property(root, "rotation:x", PI * 0.5, 0.3)
        tw.tween_property(root, "position:y", 0.25, 0.3)
        return
    parts["down"] = true
    parts["state"] = "Death01"
    var ap: AnimationPlayer = parts["anim"]
    ap.speed_scale = 1.4
    ap.play("Death01", 0.1)


static func get_up(parts: Dictionary) -> void:
    var root: Node3D = parts["root"]
    if not parts["model"]:
        var tw := root.create_tween()
        tw.set_parallel(true)
        tw.tween_property(root, "rotation:x", 0.0, 0.4)
        tw.tween_property(root, "position:y", 0.0, 0.4)
        return
    parts["down"] = false
    parts["busy"] = 0.7
    parts["state"] = "Idle"
    var ap: AnimationPlayer = parts["anim"]
    ap.speed_scale = 1.0
    ap.play("Idle", 0.7)   # a long blend reads as hauling yourself up


## Sitting in a car (the Driving loop), or back on your feet.
static func sit(parts: Dictionary, on: bool) -> void:
    if not parts["model"]:
        return
    var ap: AnimationPlayer = parts["anim"]
    parts["down"] = false
    parts["busy"] = 0.0
    if on and ap.has_animation("Driving"):
        ap.speed_scale = 1.0
        ap.play("Driving", 0.15)
        parts["state"] = "Driving"
    else:
        ap.play("Idle", 0.2)
        parts["state"] = "Idle"


## Stick something to the head (police helmet). offset is from the base of the skull.
static func attach_to_head(parts: Dictionary, node: Node3D, offset: Vector3) -> void:
    if parts["model"]:
        var skel: Skeleton3D = parts["skeleton"]
        var att := BoneAttachment3D.new()
        att.bone_name = "Head"
        skel.add_child(att)
        node.position = offset
        att.add_child(node)
    else:
        node.position = Vector3(0.0, 1.85, 0.0) + offset
        var root: Node3D = parts["root"]
        root.add_child(node)


# ---------------------------------------------------------------- the real people

static func _build_model(parent: Node3D, jacket: Color, trousers: Color, hair: Color, opts: Dictionary) -> Dictionary:
    var body: String = opts.get("body", "male")
    var scene := _scene(BODIES[body])
    if scene == null:
        return {}
    var root := Node3D.new()
    root.name = "Visual"
    parent.add_child(root)
    var model := scene.instantiate() as Node3D
    model.rotation.y = PI   # glTF people face +Z, ours face -Z
    root.add_child(model)

    var skel := _find(model, "Skeleton3D") as Skeleton3D
    if skel == null:
        push_warning("Humanoid: no Skeleton3D in %s, using greybox" % BODIES[body])
        root.free()
        return {}
    skel.name = "Skeleton3D"

    # Body: the mesh with the most vertices. Eyebrows get the hair colour.
    var body_mi: MeshInstance3D = null
    var most := 0
    for n in model.find_children("*", "MeshInstance3D", true, false):
        var mi: MeshInstance3D = n
        if mi.mesh == null:
            continue
        if String(mi.name).to_lower().contains("eyebrow"):
            _tint_hair(mi, hair)
            continue
        var count := 0
        for s in range(mi.mesh.get_surface_count()):
            count += mi.mesh.surface_get_array_len(s)
        if count > most:
            most = count
            body_mi = mi
    if body_mi != null:
        _dress(body_mi, skel, body, jacket, trousers, opts)

    var styles: Array = MALE_HAIR if body == "male" else FEMALE_HAIR
    var style: String = opts.get("hair_style", styles[0])
    if style != "":
        _add_hair(skel, style, hair)
    if opts.get("beard", false):
        _add_hair(skel, "Hair_Beard", hair)

    var parts := {
        "model": true, "root": root, "skeleton": skel, "anim": null,
        "state": "", "busy": 0.0, "down": false, "jab": false,
    }
    var lib := _library(BODIES[body], model, skel)
    if lib == null:
        return _no_anim(parts)
    var ap := AnimationPlayer.new()
    ap.name = "AnimationPlayer"
    skel.get_parent().add_child(ap)
    ap.add_animation_library("", lib)
    parts["anim"] = ap
    if ap.is_inside_tree():
        ap.play("Idle")    # already in the tree (changing clothes)
    else:
        ap.autoplay = "Idle"   # starts when it enters the tree
    parts["state"] = "Idle"
    return parts


## Names of the people in cast.json with this role ("ped", "copper", "thug", "hero").
## gender: 1 men, 0 women, -1 either.
static func people(role: String, gender := -1) -> Array:
    _load_cast()
    var out := []
    for p in _cast:
        if p["role"] == role and (gender < 0 or int(round(p["gender"])) == gender):
            out.append(p["name"])
    return out


static func _load_cast() -> void:
    if _cast.is_empty() and FileAccess.file_exists(PEOPLE_DIR + "cast.json"):
        _cast = JSON.parse_string(FileAccess.get_file_as_string(PEOPLE_DIR + "cast.json"))


static func _cast_info(person: String) -> Dictionary:
    _load_cast()
    for p in _cast:
        if p["name"] == person:
            return p
    return {}


static func _build_person(parent: Node3D, jacket: Color, trousers: Color, opts: Dictionary) -> Dictionary:
    var path: String = PEOPLE_DIR + String(opts["person"]) + ".gltf"
    var scene := _scene(path)
    if scene == null:
        return {}
    var info := _cast_info(opts["person"])
    var root := Node3D.new()
    root.name = "Visual"
    parent.add_child(root)
    var model := scene.instantiate() as Node3D
    model.rotation.y = PI   # glTF people face +Z, ours face -Z
    root.add_child(model)
    var skel := _find(model, "Skeleton3D") as Skeleton3D
    if skel == null:
        root.free()
        return {}

    for n in model.find_children("*", "MeshInstance3D", true, false):
        var mi: MeshInstance3D = n
        var low := String(mi.name).to_lower()
        var src := mi.mesh.surface_get_material(0) as StandardMaterial3D
        if src == null:
            continue
        if _has_any(low, HAIR_WORDS):
            var m := src.duplicate() as StandardMaterial3D
            m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
            m.alpha_scissor_threshold = 0.35
            m.alpha_antialiasing_mode = BaseMaterial3D.ALPHA_ANTIALIASING_ALPHA_TO_COVERAGE
            m.cull_mode = BaseMaterial3D.CULL_DISABLED
            m.roughness = 0.75
            mi.material_override = m
        elif _has_any(low, CLOTH_WORDS) and low.contains("suit") \
                and (info.get("tint_top", 0.0) > 0.0 or info.get("tint_legs", 0.0) > 0.0):
            mi.mesh = _dressed_mesh(mi, skel, true)
            var cm := ShaderMaterial.new()
            cm.shader = CLOTH_SHADER
            cm.set_shader_parameter("albedo_tex", src.albedo_texture)
            cm.set_shader_parameter("normal_tex", src.normal_texture)
            cm.set_shader_parameter("has_normal", src.normal_texture != null)
            cm.set_shader_parameter("top_col", jacket)
            cm.set_shader_parameter("top_amount", info.get("tint_top", 0.0))
            cm.set_shader_parameter("legs_col", trousers)
            cm.set_shader_parameter("legs_amount", info.get("tint_legs", 0.0))
            mi.material_override = cm
        else:
            var m := src.duplicate() as StandardMaterial3D
            m.transparency = BaseMaterial3D.TRANSPARENCY_DISABLED
            m.roughness = 0.55 if low == "human_x" else 0.85
            mi.material_override = m

    var parts := {
        "model": true, "root": root, "skeleton": skel, "anim": null,
        "state": "", "busy": 0.0, "down": false, "jab": false,
    }
    var lib := _library(path, model, skel)
    if lib == null:
        return _no_anim(parts)
    var ap := AnimationPlayer.new()
    ap.name = "AnimationPlayer"
    skel.get_parent().add_child(ap)
    ap.add_animation_library("", lib)
    parts["anim"] = ap
    if ap.is_inside_tree():
        ap.play("Idle")    # already in the tree (changing clothes)
    else:
        ap.autoplay = "Idle"   # starts when it enters the tree
    parts["state"] = "Idle"
    return parts


static func _has_any(s: String, words: Array) -> bool:
    for w in words:
        if s.contains(w):
            return true
    return false


## No animations, so the model would T-pose about. The greybox is less embarrassing.
static func _no_anim(parts: Dictionary) -> Dictionary:
    push_warning("Humanoid: animation library missing, using greybox")
    var root: Node3D = parts["root"]
    root.free()
    return {}


static func _play(parts: Dictionary, anim: String, rate: float, blend: float) -> void:
    var ap: AnimationPlayer = parts["anim"]
    ap.speed_scale = rate
    ap.play(anim, blend)
    ap.seek(0.0, true)
    parts["state"] = anim


static func _one_shot(parts: Dictionary, anim: String, rate: float, blend: float) -> void:
    if parts["down"]:
        return
    var ap: AnimationPlayer = parts["anim"]
    if not ap.has_animation(anim):
        return
    _play(parts, anim, rate, blend)
    parts["busy"] = ap.get_animation(anim).length / rate * 0.85


static func _scene(path: String) -> PackedScene:
    if not _scenes.has(path):
        var res = load(path) if ResourceLoader.exists(path) else null
        _scenes[path] = res if res is PackedScene else false
        if not (res is PackedScene):
            push_warning("Humanoid: couldn't load %s" % path)
    var s = _scenes[path]
    return s if s is PackedScene else null


static func _find(node: Node, type: String) -> Node:
    var found := node.find_children("*", type, true, false)
    return found[0] if found.size() > 0 else null


static func _tint_hair(mi: MeshInstance3D, colour: Color) -> void:
    for s in range(mi.mesh.get_surface_count()):
        var src := mi.get_active_material(s)
        var m: StandardMaterial3D = src.duplicate() if src is StandardMaterial3D else StandardMaterial3D.new()
        # The hair textures are light grey, made to be tinted.
        m.albedo_color = Color(colour.r * 1.5, colour.g * 1.5, colour.b * 1.5)
        m.roughness = 0.7
        mi.set_surface_override_material(s, m)


## Move a rigged-to-head hair mesh onto our skeleton. Its skin binds by bone name.
static func _add_hair(skel: Skeleton3D, style: String, colour: Color) -> void:
    var scene := _scene(HAIR_DIR + style + ".gltf")
    if scene == null:
        return
    var inst := scene.instantiate()
    for n in inst.find_children("*", "MeshInstance3D", true, false):
        var mi: MeshInstance3D = n
        mi.get_parent().remove_child(mi)
        mi.owner = null
        mi.transform = Transform3D.IDENTITY
        skel.add_child(mi)
        mi.skeleton = NodePath("..")
        _tint_hair(mi, colour)
    inst.free()


static func _dress(mi: MeshInstance3D, skel: Skeleton3D, body: String, jacket: Color, trousers: Color, opts: Dictionary) -> void:
    var src_mat := mi.get_active_material(0)
    mi.mesh = _dressed_mesh(mi, skel)
    var m := ShaderMaterial.new()
    m.shader = SHADER
    if src_mat is StandardMaterial3D:
        var sm: StandardMaterial3D = src_mat
        m.set_shader_parameter("albedo_tex", sm.albedo_texture)
        m.set_shader_parameter("normal_tex", sm.normal_texture)
        m.set_shader_parameter("rough_tex", sm.roughness_texture)
        var ch := Vector4(0, 1, 0, 0)
        match sm.roughness_texture_channel:
            BaseMaterial3D.TEXTURE_CHANNEL_RED: ch = Vector4(1, 0, 0, 0)
            BaseMaterial3D.TEXTURE_CHANNEL_BLUE: ch = Vector4(0, 0, 1, 0)
            BaseMaterial3D.TEXTURE_CHANNEL_ALPHA: ch = Vector4(0, 0, 0, 1)
            BaseMaterial3D.TEXTURE_CHANNEL_GRAYSCALE: ch = Vector4(0.333, 0.333, 0.333, 0)
        m.set_shader_parameter("rough_channel", ch)
    if opts.get("light_skin", false) and ResourceLoader.exists(LIGHT_SKIN[body]):
        m.set_shader_parameter("albedo_tex", load(LIGHT_SKIN[body]))
    m.set_shader_parameter("skin_tint", opts.get("skin", Color.WHITE))
    m.set_shader_parameter("jacket_col", jacket)
    m.set_shader_parameter("trousers_col", trousers)
    m.set_shader_parameter("shoes_col", opts.get("shoes", SHOES))
    mi.material_override = m


## Copy of the body mesh with vertex colours = how much each vertex is jacket (R),
## trousers (G) or shoes (B), from its bone weights. Baked once per body type.
##
## by_piece: colour whole garments, not vertices. The MakeHuman outfits are separate
## pieces (tee, jeans, jacket...) in one mesh, so find the connected pieces and give each
## the region most of it belongs to. Otherwise a tee's hem, which follows the pelvis,
## would count as trousers.
static func _dressed_mesh(mi: MeshInstance3D, skel: Skeleton3D, by_piece := false) -> Mesh:
    var src: Mesh = mi.mesh
    if _dressed.has(src):
        return _dressed[src]

    var skin: Skin = mi.skin
    var region_of_bind: Array[int] = []
    if skin != null:
        for b in range(skin.get_bind_count()):
            var bone_name: String = skin.get_bind_name(b)
            if bone_name == "":
                var bi := skin.get_bind_bone(b)
                bone_name = skel.get_bone_name(bi) if bi >= 0 and bi < skel.get_bone_count() else ""
            region_of_bind.append(_region(bone_name))
    else:
        for b in range(skel.get_bone_count()):
            region_of_bind.append(_region(skel.get_bone_name(b)))

    var out := ArrayMesh.new()
    for s in range(src.get_surface_count()):
        var arrays := src.surface_get_arrays(s)
        var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
        var n := verts.size()
        var colours := PackedColorArray()
        colours.resize(n)
        var bones = arrays[Mesh.ARRAY_BONES]
        var weights = arrays[Mesh.ARRAY_WEIGHTS]
        var per := 0
        if bones != null and n > 0:
            per = bones.size() / n
        for v in range(n):
            var c := Color(0, 0, 0, 1)
            for k in range(per):
                var w: float = weights[v * per + k]
                if w <= 0.0:
                    continue
                var b: int = bones[v * per + k]
                var r: int = region_of_bind[b] if b < region_of_bind.size() else 0
                if r == 1:
                    c.r += w
                elif r == 2:
                    c.g += w
                elif r == 3:
                    c.b += w
            colours[v] = c
        if by_piece:
            _colour_by_piece(colours, verts, arrays[Mesh.ARRAY_INDEX])
        arrays[Mesh.ARRAY_COLOR] = colours
        for custom in [Mesh.ARRAY_CUSTOM0, Mesh.ARRAY_CUSTOM1, Mesh.ARRAY_CUSTOM2, Mesh.ARRAY_CUSTOM3]:
            arrays[custom] = null
        var flags := 0
        if per == 8:
            flags = Mesh.ARRAY_FLAG_USE_8_BONE_WEIGHTS
        out.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays, [], {}, flags)
        out.surface_set_material(s, src.surface_get_material(s))
    _dressed[src] = out
    return out


static func _colour_by_piece(colours: PackedColorArray, verts: PackedVector3Array, indices) -> void:
    var n := verts.size()
    var up := PackedInt32Array()
    up.resize(n)
    for i in range(n):
        up[i] = i
    # Vertices split at UV seams share a position: join those first.
    var at := {}
    for i in range(n):
        var key := Vector3i((verts[i] * 2000.0).round())
        if at.has(key):
            _join(up, i, at[key])
        else:
            at[key] = i
    if indices != null:
        var idx: PackedInt32Array = indices
        for t in range(0, idx.size(), 3):
            _join(up, idx[t], idx[t + 1])
            _join(up, idx[t], idx[t + 2])
    var sums := {}
    for i in range(n):
        var r := _top(up, i)
        sums[r] = sums.get(r, Color(0, 0, 0, 0)) + colours[i]
    for i in range(n):
        var c: Color = sums[_top(up, i)]
        var pick := Color(0, 0, 0, 1)
        if c.r >= c.g and c.r >= c.b and c.r > 0.0:
            pick.r = 1.0
        elif c.g >= c.b and c.g > 0.0:
            pick.g = 1.0
        elif c.b > 0.0:
            pick.b = 1.0
        colours[i] = pick


static func _top(up: PackedInt32Array, i: int) -> int:
    while up[i] != i:
        up[i] = up[up[i]]
        i = up[i]
    return i


static func _join(up: PackedInt32Array, a: int, b: int) -> void:
    var ra := _top(up, a)
    var rb := _top(up, b)
    if ra != rb:
        up[ra] = rb


## 0 skin, 1 jacket, 2 trousers, 3 shoes
static func _region(bone: String) -> int:
    var b := bone.to_lower()
    if b.begins_with("foot") or b.begins_with("ball"):
        return 3
    if b.begins_with("thigh") or b.begins_with("calf") or b == "pelvis" or b == "root":
        return 2
    if b.begins_with("spine") or b.begins_with("clavicle") or b.begins_with("upperarm") or b.begins_with("lowerarm"):
        return 1
    return 0


## The UAL animations, retargeted to this skeleton. Both skeletons are in the same
## T-pose and use the same bone names, but the bones point their axes different ways, so
## each key is converted through world space: for bone b with parent p and world-space
## rest rotations Rs (UAL) and Rt (ours), local rotation q becomes
##     Rt(p)^-1 * Rs(p) * q * Rs(b)^-1 * Rt(b)
## The hips also move: that's scaled by hip height. Cached per model.
static func _library(key: String, model: Node, skel: Skeleton3D) -> AnimationLibrary:
    if _libs.has(key):
        return _libs[key]
    var scene := _scene(ANIM_PATH)
    if scene == null:
        return null
    var ual := scene.instantiate()
    var ap := _find(ual, "AnimationPlayer") as AnimationPlayer
    var ual_skel := _find(ual, "Skeleton3D") as Skeleton3D
    if ap == null or ual_skel == null:
        ual.free()
        return null

    var a_s := _basis_to(ual_skel, ual)
    var a_t := _basis_to(skel, model)
    # Per bone: [left, right] quaternions, and the target bone's index.
    var conv := {}
    for i in range(skel.get_bone_count()):
        var bone := skel.get_bone_name(i)
        var j := ual_skel.find_bone(bone)
        if j < 0:
            continue
        var pt := skel.get_bone_parent(i)
        var ps := ual_skel.get_bone_parent(j)
        var rt := _world_rest(skel, a_t, i)
        var rs := _world_rest(ual_skel, a_s, j)
        var rtp := _world_rest(skel, a_t, pt)
        var rsp := _world_rest(ual_skel, a_s, ps)
        conv[bone] = [rtp.inverse() * rsp, rs.inverse() * rt, i, j]

    var hp := skel.find_bone("pelvis")
    var sp := ual_skel.find_bone("pelvis")
    var hip_scale := 1.0
    if hp >= 0 and sp >= 0:
        hip_scale = skel.get_bone_global_rest(hp).origin.y / maxf(ual_skel.get_bone_global_rest(sp).origin.y, 0.01)

    var lib := AnimationLibrary.new()
    for anim_name in ANIMS:
        var src := _find_anim(ap, anim_name)
        if src == null:
            push_warning("Humanoid: animation %s not found" % anim_name)
            continue
        var a: Animation = src.duplicate(true)
        for t in range(a.get_track_count() - 1, -1, -1):
            var bone := a.track_get_path(t).get_concatenated_subnames()
            var kind := a.track_get_type(t)
            var keep := conv.has(bone)
            if keep and kind == Animation.TYPE_ROTATION_3D:
                var c: Array = conv[bone]
                var left: Quaternion = c[0]
                var right: Quaternion = c[1]
                for k in range(a.track_get_key_count(t)):
                    var q: Quaternion = a.track_get_key_value(t, k)
                    a.track_set_key_value(t, k, (left * q * right).normalized())
            elif keep and kind == Animation.TYPE_POSITION_3D and bone == "pelvis":
                var c: Array = conv[bone]
                var left: Quaternion = c[0]
                var rest_s := ual_skel.get_bone_rest(c[3]).origin
                var rest_t := skel.get_bone_rest(c[2]).origin
                for k in range(a.track_get_key_count(t)):
                    var p: Vector3 = a.track_get_key_value(t, k)
                    a.track_set_key_value(t, k, rest_t + left * (p - rest_s) * hip_scale)
            else:
                keep = false
            if keep:
                a.track_set_path(t, NodePath("Skeleton3D:" + bone))
            else:
                a.remove_track(t)
        a.loop_mode = Animation.LOOP_LINEAR if anim_name in LOOPS else Animation.LOOP_NONE
        lib.add_animation(anim_name, a)
    ual.free()
    if not lib.has_animation("Idle"):
        return null
    _libs[key] = lib
    return lib


## Rotation of node's space relative to top (top's own transform not included).
static func _basis_to(node: Node, top: Node) -> Quaternion:
    var q := Quaternion.IDENTITY
    var n := node
    while n != null and n != top:
        if n is Node3D:
            q = (n as Node3D).transform.basis.get_rotation_quaternion() * q
        n = n.get_parent()
    return q


## World-space (well, model-space) rest rotation of a bone; bone -1 is the skeleton itself.
static func _world_rest(skel: Skeleton3D, base: Quaternion, bone: int) -> Quaternion:
    if bone < 0:
        return base
    return (base * skel.get_bone_global_rest(bone).basis.get_rotation_quaternion()).normalized()


static func _find_anim(ap: AnimationPlayer, anim_name: String) -> Animation:
    if ap.has_animation(anim_name):
        return ap.get_animation(anim_name)
    for lib_name in ap.get_animation_library_list():
        var lib := ap.get_animation_library(lib_name)
        if lib.has_animation(anim_name):
            return lib.get_animation(anim_name)
    return null


# ---------------------------------------------------------------- greybox fallback

static func _build_procedural(parent: Node3D, jacket: Color, trousers: Color, hair: Color) -> Dictionary:
    var root := Node3D.new()
    root.name = "Visual"
    parent.add_child(root)

    var cloth := 0.9
    # Legs hang from hip pivots so they can swing.
    var leg_l := _pivot(root, Vector3(-0.11, 0.9, 0.0))
    var leg_r := _pivot(root, Vector3(0.11, 0.9, 0.0))
    for leg in [leg_l, leg_r]:
        var l: Node3D = leg
        _part(l, _box(Vector3(0.17, 0.82, 0.2)), Vector3(0.0, -0.42, 0.0), trousers, cloth)
        _part(l, _box(Vector3(0.18, 0.1, 0.3)), Vector3(0.0, -0.85, -0.05), SHOES, 0.4)

    var torso := CapsuleMesh.new()
    torso.radius = 0.25
    torso.height = 0.8
    _part(root, torso, Vector3(0.0, 1.27, 0.0), jacket, cloth)
    # Collar, so jackets read as jackets.
    _part(root, _box(Vector3(0.3, 0.08, 0.22)), Vector3(0.0, 1.62, 0.0), jacket.darkened(0.25), cloth)

    var neck := CylinderMesh.new()
    neck.top_radius = 0.06
    neck.bottom_radius = 0.07
    neck.height = 0.12
    _part(root, neck, Vector3(0.0, 1.68, 0.0), SKIN, 0.6)

    var head := SphereMesh.new()
    head.radius = 0.14
    head.height = 0.3
    _part(root, head, Vector3(0.0, 1.85, 0.0), SKIN, 0.6)
    var hair_mesh := SphereMesh.new()
    hair_mesh.radius = 0.15
    hair_mesh.height = 0.2
    _part(root, hair_mesh, Vector3(0.0, 1.93, 0.02), hair, 0.8)
    # Eyes and a nose, so you can tell which way they're facing.
    _part(root, _box(Vector3(0.035, 0.03, 0.02)), Vector3(-0.05, 1.87, -0.133), Color(0.05, 0.05, 0.05), 0.3)
    _part(root, _box(Vector3(0.035, 0.03, 0.02)), Vector3(0.05, 1.87, -0.133), Color(0.05, 0.05, 0.05), 0.3)
    _part(root, _box(Vector3(0.03, 0.05, 0.04)), Vector3(0.0, 1.83, -0.145), SKIN.darkened(0.08), 0.6)

    # Arms hang from shoulder pivots.
    var arm_l := _pivot(root, Vector3(-0.32, 1.55, 0.0))
    var arm_r := _pivot(root, Vector3(0.32, 1.55, 0.0))
    for arm in [arm_l, arm_r]:
        var a: Node3D = arm
        var sleeve := CapsuleMesh.new()
        sleeve.radius = 0.075
        sleeve.height = 0.62
        _part(a, sleeve, Vector3(0.0, -0.3, 0.0), jacket, cloth)
        var hand := SphereMesh.new()
        hand.radius = 0.065
        hand.height = 0.13
        _part(a, hand, Vector3(0.0, -0.64, 0.0), SKIN, 0.6)

    return {
        "model": false, "root": root, "leg_l": leg_l, "leg_r": leg_r, "arm_l": arm_l, "arm_r": arm_r,
        "phase": 0.0, "punch": 0.0,
    }


## Greybox walk cycle: swing arms and legs based on horizontal speed (m/s).
static func _animate_procedural(parts: Dictionary, speed: float, delta: float) -> void:
    var phase: float = parts["phase"]
    var stride := clampf(speed / 4.0, 0.0, 1.0)
    phase += delta * (3.0 + speed * 1.6)
    parts["phase"] = phase
    var swing := sin(phase) * 0.75 * stride
    var blend := 1.0 - exp(-14.0 * delta)

    var leg_l: Node3D = parts["leg_l"]
    var leg_r: Node3D = parts["leg_r"]
    var arm_l: Node3D = parts["arm_l"]
    var arm_r: Node3D = parts["arm_r"]
    leg_l.rotation.x = lerpf(leg_l.rotation.x, swing, blend)
    leg_r.rotation.x = lerpf(leg_r.rotation.x, -swing, blend)
    arm_l.rotation.x = lerpf(arm_l.rotation.x, -swing * 0.8, blend)

    var punch: float = parts["punch"]
    if punch > 0.0:
        punch = maxf(punch - delta, 0.0)
        parts["punch"] = punch
        var t := 1.0 - punch / PUNCH_TIME
        arm_r.rotation.x = sin(t * PI) * PI * 0.5   # straight out in front
    else:
        arm_r.rotation.x = lerpf(arm_r.rotation.x, swing * 0.8, blend)


static func _pivot(root: Node3D, pos: Vector3) -> Node3D:
    var p := Node3D.new()
    p.position = pos
    root.add_child(p)
    return p


static func _box(size: Vector3) -> BoxMesh:
    var b := BoxMesh.new()
    b.size = size
    return b


static func _part(root: Node3D, mesh: Mesh, pos: Vector3, color: Color, rough := 0.85) -> MeshInstance3D:
    var mi := MeshInstance3D.new()
    mi.mesh = mesh
    mi.position = pos
    var m := StandardMaterial3D.new()
    m.albedo_color = color
    m.roughness = rough
    mi.material_override = m
    root.add_child(mi)
    return mi
