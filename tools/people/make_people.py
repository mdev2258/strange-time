"""Build the cast of strange-time with MakeHuman (MPFB2) in headless Blender.

Run with the bpy module (pip install bpy) and MPFB2 + the CC0 makehuman_system_assets
pack installed (see tools/people/README.md):

    python -I tools/people/make_people.py <repo> [name ...]

For each person in cast.json this builds a MakeHuman body from its sliders, dresses it,
gives it MPFB's game_engine rig (UE-style bone names, so it matches the Quaternius
Universal Animation Library), then turns the rest pose from MakeHuman's A-pose into the
UAL mannequin's T-pose so Godot can retarget the animations bone for bone. Writes
assets/people/<name>.gltf (+ .bin, textures shared in assets/people/textures).
"""
import importlib
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

REPO = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
ONLY = set(sys.argv[2:])
HERE = os.path.dirname(os.path.abspath(__file__))
UAL = os.path.join(REPO, "assets/animations/Unreal-Godot/UAL1_Standard.glb")
OUT = os.path.join(REPO, "assets/people")
TEX_SIZE = 1024   # textures are 2048 or 4096; nobody gets that close


def mpfb(module, key):
    """Blender extensions live at an unknown package path, so find MPFB by suffix."""
    for name in list(sys.modules):
        if name.endswith(module):
            return getattr(importlib.import_module(name), key)
    raise ImportError(module)


def ensure_mpfb():
    import addon_utils
    addon_utils.enable("bl_ext.user_default.mpfb", default_set=True)


HumanService = AssetService = ExportService = ObjectService = None


def load_services():
    global HumanService, AssetService, ExportService, ObjectService
    HumanService = mpfb("mpfb.services.humanservice", "HumanService")
    AssetService = mpfb("mpfb.services.assetservice", "AssetService")
    ExportService = mpfb("mpfb.services.exportservice", "ExportService")
    ObjectService = mpfb("mpfb.services.objectservice", "ObjectService")


def clear_scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.armatures, bpy.data.materials, bpy.data.images, bpy.data.actions):
        for block in list(coll):
            if block.users == 0:
                coll.remove(block)


def ual_directions():
    """World-space direction of each bone in the UAL mannequin's T-pose."""
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=UAL)
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    dirs = {}
    for b in arm.data.bones:
        h = arm.matrix_world @ b.head_local
        t = arm.matrix_world @ b.tail_local
        dirs[b.name.lower()] = (t - h).normalized()
    # Its feet point down-forward; the hands are flat. Fine for us.
    clear_scene()
    return dirs


def find(subdir, name):
    path = AssetService.find_asset_absolute_path(name, asset_subdir=subdir)
    if path is None:
        raise FileNotFoundError(f"{subdir}/{name}")
    return path


def build(spec):
    macros = {
        "gender": spec.get("gender", 1.0),
        "age": age_slider(spec.get("age", 30)),
        "muscle": spec.get("muscle", 0.5),
        "weight": spec.get("weight", 0.5),
        "proportions": spec.get("proportions", 0.5),
        "height": spec.get("height", 0.5),
        "cupsize": spec.get("cupsize", 0.5),
        "firmness": spec.get("firmness", 0.5),
        "race": spec.get("race", {"caucasian": 1.0, "african": 0.0, "asian": 0.0}),
    }
    human = HumanService.create_human(macro_detail_dict=macros)
    HumanService.set_character_skin(find("skins", spec["skin"] + ".mhmat"), human, skin_type="GAMEENGINE")
    HumanService.add_builtin_rig(human, "game_engine")
    parts = [
        ("eyes", "low-poly.mhclo", "Eyes"),
        ("eyebrows", spec.get("eyebrows", "eyebrow001") + ".mhclo", "Eyebrows"),
        ("eyelashes", "eyelashes01.mhclo", "Eyelashes"),
    ]
    if spec.get("hair"):
        parts.append(("hair", spec["hair"] + ".mhclo", "Hair"))
    for c in spec.get("clothes", []):
        parts.append(("clothes", c + ".mhclo", "Clothes"))
    for subdir, fname, kind in parts:
        HumanService.add_mhclo_asset(find(subdir, fname), human, asset_type=kind,
                                     material_type="GAMEENGINE", subdiv_levels=0)
    root = ExportService.create_character_copy(human, name_suffix="_x")
    body = ObjectService.find_object_of_type_amongst_nearest_relatives(root, "Basemesh")
    ExportService.bake_modifiers_remove_helpers(body, bake_masks=True, bake_subdiv=True,
                                                remove_helpers=True, also_proxy=True)
    return root


def age_slider(years):
    """MakeHuman's age slider: 0 = 1 yr, 0.1875 = 11, 0.5 = 25, 1 = 90."""
    if years < 25:
        return 0.1875 + (years - 11) / (25 - 11) * (0.5 - 0.1875)
    return 0.5 + (years - 25) / (90 - 25) * 0.5


def meshes_of(arm):
    return [o for o in bpy.data.objects if o.type == "MESH" and o.parent == arm]


def t_pose(arm, dirs):
    """Rotate each bone to point the way the UAL mannequin's does, then make that the rest pose."""
    bpy.context.view_layer.objects.active = arm
    for o in bpy.context.selected_objects:
        o.select_set(False)
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="POSE")
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"

    def depth(pb):
        d = 0
        while pb.parent:
            pb = pb.parent
            d += 1
        return d

    for pb in sorted(arm.pose.bones, key=depth):
        want = dirs.get(pb.name.lower())
        if want is None:
            continue
        bpy.context.view_layer.update()
        m = arm.matrix_world @ pb.matrix
        head = m.translation
        cur = (m.to_3x3() @ Vector((0, 1, 0))).normalized()
        rot = cur.rotation_difference(want).to_matrix().to_4x4()
        world = Matrix.Translation(head) @ rot @ Matrix.Translation(-head) @ m
        pb.matrix = arm.matrix_world.inverted() @ world
    bpy.context.view_layer.update()
    bpy.ops.object.mode_set(mode="OBJECT")

    # Bake the pose into the meshes, then make it the rest pose.
    for mo in meshes_of(arm):
        bpy.context.view_layer.objects.active = mo
        if mo.data.shape_keys:
            mo.shape_key_add(name="mix", from_mix=True)
            keys = mo.data.shape_keys.key_blocks
            for k in list(keys)[:-1]:
                mo.shape_key_remove(k)
            mo.shape_key_remove(mo.data.shape_keys.key_blocks[0])
        for mod in list(mo.modifiers):
            if mod.type == "ARMATURE":
                bpy.ops.object.modifier_apply(modifier=mod.name)
            else:
                mo.modifiers.remove(mod)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")
    bpy.ops.pose.armature_apply(selected=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    for mo in meshes_of(arm):
        mod = mo.modifiers.new("Armature", "ARMATURE")
        mod.object = arm


def rename_bones(arm):
    # Match the UAL / Quaternius names the game already uses.
    for b in arm.data.bones:
        if b.name == "head":
            b.name = "Head"
        elif b.name == "Root":
            b.name = "root"


def shrink_textures():
    for img in bpy.data.images:
        if img.size[0] > TEX_SIZE:
            img.scale(TEX_SIZE, TEX_SIZE * img.size[1] // img.size[0])


def export(arm, path):
    for o in bpy.data.objects:
        o.select_set(False)
    arm.select_set(True)
    for mo in meshes_of(arm):
        mo.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.gltf(
        filepath=path, export_format="GLTF_SEPARATE", export_texture_dir="textures", use_selection=True,
        export_animations=False, export_skins=True, export_morph=False,
        export_image_format="JPEG", export_jpeg_quality=82,
        export_yup=True, export_apply=False)


# The plain white tee has a MakeHuman logo front, back and on one sleeve. We dye that
# tee, so the logo would show through: paint it out. Boxes are fractions of the texture.
LOGOS = {"male_casualsuit06_diffuse": [(0.19, 0.11, 0.30, 0.17), (0.44, 0.11, 0.63, 0.20), (0.72, 0.14, 0.76, 0.18)]}


def remove_logos(path, boxes):
    import numpy as np
    from PIL import Image, ImageFilter
    im = Image.open(path).convert("RGB")
    a = np.asarray(im).astype(np.float32)
    w, h = im.size
    lum = a.mean(axis=2)
    sat = a.max(axis=2) - a.min(axis=2)
    mask = np.zeros((h, w), np.float32)
    for x0, y0, x1, y1 in boxes:
        ys, xs = slice(int(y0 * h), int(y1 * h)), slice(int(x0 * w), int(x1 * w))
        local = np.median(lum[ys, xs])
        mask[ys, xs] = ((sat[ys, xs] > 30) | (lum[ys, xs] < local - 18)).astype(np.float32)
    mask = np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))) / 255.0
    keep = 1.0 - mask

    def box(x, r, axis):
        c = np.cumsum(np.pad(x, [(r + 1, r) if i == axis else (0, 0) for i in range(2)], mode="edge"), axis=axis)
        n = x.shape[axis]
        hi = np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), axis=axis)
        lo = np.take(c, np.arange(0, n), axis=axis)
        return (hi - lo) / (2 * r + 1)

    def blur(x):   # three box blurs ~ a Gaussian
        for _ in range(3):
            x = box(box(x, 8, 0), 8, 1)
        return x
    k = blur(keep)
    fill = np.stack([blur(a[..., c] * keep) for c in range(3)], axis=2) / np.maximum(k, 1e-3)[..., None]
    out = a * keep[..., None] + fill * mask[..., None]
    Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).save(path)


def compact_textures():
    """Opaque textures become JPEGs, see-through ones (hair, brows, lashes) stay PNG at
    half size, and identical files are shared. Then fix up the .gltf references."""
    import glob
    import hashlib
    from PIL import Image
    tex_dir = os.path.join(OUT, "textures")
    renamed = {}
    by_hash = {}
    for path in sorted(glob.glob(os.path.join(tex_dir, "*"))):
        name = os.path.basename(path)
        if name.endswith(".import"):
            continue
        stem = os.path.splitext(name)[0]
        if stem in LOGOS:
            remove_logos(path, LOGOS[stem])
        im = Image.open(path)
        im.load()
        opaque = im.mode != "RGBA" or im.getchannel("A").getextrema()[0] > 250
        if opaque and not name.endswith(".jpg"):
            new = os.path.splitext(name)[0] + ".jpg"
            im.convert("RGB").save(os.path.join(tex_dir, new), quality=85)
            os.remove(path)
        elif not opaque and im.size[0] > 512:
            im = im.resize((512, 512 * im.size[1] // im.size[0]), Image.LANCZOS)
            im.save(path, optimize=True)
            new = name
        else:
            new = name
        digest = hashlib.md5(open(os.path.join(tex_dir, new), "rb").read()).hexdigest()
        if digest in by_hash and by_hash[digest] != new:
            os.remove(os.path.join(tex_dir, new))
            new = by_hash[digest]
        else:
            by_hash[digest] = new
        renamed[name] = new
    for gl in glob.glob(os.path.join(OUT, "*.gltf")):
        doc = json.load(open(gl))
        for img in doc.get("images", []):
            old = os.path.basename(img["uri"])
            if old in renamed:
                img["uri"] = "textures/" + renamed[old]
                img["mimeType"] = "image/jpeg" if renamed[old].endswith(".jpg") else "image/png"
        json.dump(doc, open(gl, "w"), separators=(",", ":"))


def main():
    ensure_mpfb()
    load_services()
    cast = json.load(open(os.path.join(HERE, "cast.json")))
    dirs = ual_directions()
    os.makedirs(OUT, exist_ok=True)
    for spec in cast:
        if ONLY and spec["name"] not in ONLY:
            continue
        clear_scene()
        root = build(spec)
        arm = root if root.type == "ARMATURE" else next(o for o in bpy.data.objects if o.type == "ARMATURE" and o.name.endswith("_x"))
        # Remove everything that isn't the export copy.
        keep = {arm} | set(meshes_of(arm))
        for o in list(bpy.data.objects):
            if o not in keep:
                bpy.data.objects.remove(o, do_unlink=True)
        t_pose(arm, dirs)
        rename_bones(arm)
        shrink_textures()
        path = os.path.join(OUT, spec["name"] + ".gltf")
        export(arm, path)
        verts = sum(len(m.data.vertices) for m in meshes_of(arm))
        print(f"PERSON {spec['name']}: {verts} verts, {os.path.getsize(path.replace('.gltf', '.bin')) // 1024} KB")
    compact_textures()
    # What the game needs to know about each person.
    index = [{k: spec.get(k, d) for k, d in
              (("name", ""), ("role", "ped"), ("gender", 1.0), ("tint_top", 0.0), ("tint_legs", 0.0))}
             for spec in cast]
    with open(os.path.join(OUT, "cast.json"), "w") as f:
        json.dump(index, f, indent=1)


main()
