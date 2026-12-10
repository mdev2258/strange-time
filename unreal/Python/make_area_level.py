"""Builds /Game/Maps/<Area> (e.g. WalmerRoad) from the area's meshes, made from the map data.

Run by Scripts/make_area.ps1, after tools/ue/build_area.py has written
Saved/Area/<area>.mesh.json:
    UnrealEditor-Cmd.exe StrangeTime.uproject -ExecutePythonScript="Python/make_area_level.py --area walmer_road"

Nothing in the level is placed by hand: delete it (and /Game/Area/<area>) and this makes it
again from the JSON. The lighting is the bench level's, less the volumetric clouds.
Axes: X east, Y south, Z up, centimetres.
"""
import json
import os
import sys

import unreal

ARGS = sys.argv[1:]
AREA = ARGS[ARGS.index("--area") + 1] if "--area" in ARGS else "walmer_road"
MAP_NAME = "".join(w.title() for w in AREA.split("_"))
MAP = f"/Game/Maps/{MAP_NAME}"
MESHES = f"/Game/Area/{AREA}"
MATERIALS = "/Game/Area/Materials"
PROJECT = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())
MESH_JSON = os.path.join(PROJECT, "Saved", "Area", f"{AREA}.mesh.json")
KIT = "/Game/Area/Kit"
KIT_JSON = os.path.join(PROJECT, "Saved", "Area", "kit.mesh.json")
SUN_ELEVATION = 16.0           # degrees, Portsmouth at noon in late December

# Flat stand-ins until the Megascans materials go in: linear base colour, roughness.
MATS = {
    "brick": ((0.20, 0.07, 0.045), 0.85),
    "render": ((0.55, 0.53, 0.48), 0.8),
    "slate": ((0.05, 0.055, 0.065), 0.6),
    "roof_flat": ((0.08, 0.08, 0.08), 0.9),
    "fascia": ((0.6, 0.6, 0.58), 0.5),
    "road": ((0.04, 0.04, 0.042), 0.8),
    "pavement": ((0.2, 0.195, 0.185), 0.85),
    "kerb": ((0.3, 0.29, 0.27), 0.8),
    "yard": ((0.13, 0.12, 0.1), 0.9),
}
# The house kit's materials (tools/kit/make_kit.py's preview colours, which are sRGB).
KIT_SRGB = {
    "stone": (0.78, 0.76, 0.70), "paint": (0.42, 0.06, 0.06), "white": (0.85, 0.85, 0.82),
    "iron": (0.04, 0.04, 0.045), "lead": (0.27, 0.29, 0.3), "tile": (0.45, 0.2, 0.13),
    "rubbed": (0.62, 0.28, 0.17), "terracotta": (0.55, 0.27, 0.16), "concrete": (0.58, 0.58, 0.56),
    "plastic": (0.85, 0.85, 0.83), "alu": (0.7, 0.72, 0.74), "mortar": (0.55, 0.54, 0.5),
    "reveal": (0.5, 0.25, 0.18), "frame": (0.86, 0.85, 0.8), "upvc": (0.88, 0.88, 0.86),
    "brass": (0.62, 0.47, 0.2), "wood": (0.35, 0.24, 0.15),
}
MATS.update({k: (tuple(c ** 2.2 for c in v), 0.6) for k, v in KIT_SRGB.items()})
MATS["glass"] = ((0.005, 0.006, 0.008), 0.05)
# Front door colours (build_area.py's DOOR_PAINT), sRGB like the kit's.
DOOR_PAINT = {"maroon": (0.4, 0.05, 0.05), "navy": (0.07, 0.13, 0.3), "green": (0.07, 0.2, 0.12),
              "black": (0.05, 0.05, 0.05), "white": (0.85, 0.85, 0.83), "wood": (0.45, 0.3, 0.12)}
MATS.update({f"paint_{k}": (tuple(c ** 2.2 for c in v), 0.35) for k, v in DOOR_PAINT.items()})

# Real surfaces from Fab (Megascans), where we have them: area material -> (material instance,
# its texture's size in metres, parameter tweaks). Each becomes MI_<name>, which the meshes use
# over M_<name>.
# Still to come: brick, pavement slabs.
FAB = "/Game/Fab/Megascans/Surfaces"
SURFACES = {
    "road": (f"{FAB}/Asphalt_Road_tiggcjdo/Raw/tiggcjdo_tier_0/Materials/MI_tiggcjdo", 2.0, {}),
    "render": (f"{FAB}/Chipped_Painted_Plaster_uljkcbpew/Raw/uljkcbpew_tier_0/Materials/MI_uljkcbpew", 2.0,
               # Pompey's render is kept painted: calm the chips and their blue undercoat.
               {"Contrast": 0.45, "Saturation": 0.25, "Normal Intensity": 0.5}),
    "slate": (f"{FAB}/Slate_Roof_td1pcivr/Raw/td1pcivr_tier_0/Materials/MI_td1pcivr", 2.0, {}),
}
MAX_TEXTURE = 2048      # Megascans come at 8K: 2K over 2 m is still 10 px a centimetre, and VRAM is 6 GB


def log(msg):
    unreal.log(f"make_area_level: {msg}")


def make_materials():
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    mel = unreal.MaterialEditingLibrary
    for name, (colour, rough) in MATS.items():
        path = f"{MATERIALS}/M_{name}"
        if unreal.EditorAssetLibrary.does_asset_exist(path):
            mat = unreal.load_asset(path)
        else:
            mat = tools.create_asset(f"M_{name}", MATERIALS, unreal.Material, unreal.MaterialFactoryNew())
            c = mel.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -300, 0)
            c.set_editor_property("constant", unreal.LinearColor(*colour, 1.0))
            mel.connect_material_property(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
            r = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -300, 200)
            r.set_editor_property("r", rough)
            mel.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
            log(f"made {path}")
        # Without these flags the game quietly draws Nanite meshes with their low-poly fallback
        # (and the kit's instances with the default material).
        if mat.get_editor_property("used_with_nanite") and mat.get_editor_property("used_with_instanced_static_meshes"):
            continue
        mat.set_editor_property("used_with_nanite", True)
        mat.set_editor_property("used_with_instanced_static_meshes", True)
        mel.recompile_material(mat)
        unreal.EditorAssetLibrary.save_loaded_asset(mat)


def make_surfaces():
    """MI_<name> for each of SURFACES: the Megascans instance, tiled to its real size (the area
    meshes' UVs are in metres). Flags the Megascans master for Nanite and instancing, and caps
    the textures at MAX_TEXTURE."""
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    mel = unreal.MaterialEditingLibrary
    masters = set()
    for name, (src, metres, params) in SURFACES.items():
        parent = unreal.load_asset(src)
        if parent is None:
            unreal.log_warning(f"make_area_level: no {src}: {name} stays flat")
            continue
        for t in mel.get_texture_parameter_names(parent):
            tex = mel.get_material_instance_texture_parameter_value(parent, t)
            if tex and "/Fab/Megascans/" in tex.get_path_name() and tex.get_editor_property("max_texture_size") != MAX_TEXTURE:
                tex.set_editor_property("max_texture_size", MAX_TEXTURE)
                unreal.EditorAssetLibrary.save_loaded_asset(tex)
        m = parent
        while isinstance(m, unreal.MaterialInstance):
            m = m.get_editor_property("parent")
        masters.add(m)
        path = f"{MATERIALS}/MI_{name}"
        mi = unreal.load_asset(path) if unreal.EditorAssetLibrary.does_asset_exist(path) else \
            tools.create_asset(f"MI_{name}", MATERIALS, unreal.MaterialInstanceConstant,
                               unreal.MaterialInstanceConstantFactoryNew())
        mel.set_material_instance_parent(mi, parent)
        for k, v in {"Tiling": 1.0 / metres, **params}.items():
            mel.set_material_instance_scalar_parameter_value(mi, k, v)
        mel.update_material_instance(mi)
        unreal.EditorAssetLibrary.save_loaded_asset(mi)
    for m in masters:
        if not (m.get_editor_property("used_with_nanite") and m.get_editor_property("used_with_instanced_static_meshes")):
            m.set_editor_property("used_with_nanite", True)
            m.set_editor_property("used_with_instanced_static_meshes", True)
            mel.recompile_material(m)
            unreal.EditorAssetLibrary.save_loaded_asset(m)

def spawn(cls, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), label=None):
    """Spawn an actor at loc (cm) with rot (pitch, yaw, roll in degrees)."""
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    actor = actors.spawn_actor_from_class(cls, unreal.Vector(*loc), unreal.Rotator(pitch=rot[0], yaw=rot[1], roll=rot[2]))
    if label:
        actor.set_actor_label(label)
    return actor


def main():
    if not os.path.exists(MESH_JSON):
        unreal.log_error(f"make_area_level: {MESH_JSON} is missing: run tools/ue/build_area.py --area {AREA}")
        return
    with open(MESH_JSON) as f:
        view = json.load(f)["view"]

    make_materials()
    make_surfaces()

    # The level: emptied if it's there (deleting a map in use fails), else made.
    levels = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    if unreal.EditorAssetLibrary.does_asset_exist(MAP):
        if not levels.load_level(MAP):
            unreal.log_error(f"make_area_level: couldn't open {MAP}")
            return
        actors.destroy_actors(actors.get_all_level_actors())
    elif not levels.new_level(MAP):
        unreal.log_error(f"make_area_level: couldn't create {MAP}")
        return

    # The meshes: always rebuilt, so they match the data.
    if unreal.EditorAssetLibrary.does_directory_exist(MESHES):
        unreal.EditorAssetLibrary.delete_directory(MESHES)
    meshes = unreal.AreaMeshLibrary.build_area_meshes(MESH_JSON, MESHES, MATERIALS)
    if not meshes:
        unreal.log_error("make_area_level: no meshes built")
        return
    for m in meshes:
        unreal.EditorAssetLibrary.save_loaded_asset(m)
    log(f"{len(meshes)} meshes in {MESHES}")

    # The house kit's parts, rebuilt the same way.
    if unreal.EditorAssetLibrary.does_directory_exist(KIT):
        unreal.EditorAssetLibrary.delete_directory(KIT)
    for m in unreal.AreaMeshLibrary.build_area_meshes(KIT_JSON, KIT, MATERIALS):
        unreal.EditorAssetLibrary.save_loaded_asset(m)

    # Sky and light, as in make_bench_level.py.
    sun = spawn(unreal.DirectionalLight, (0, 0, 5000), (-SUN_ELEVATION, -90.0, 0.0), "Sun")
    sun_c = sun.get_component_by_class(unreal.DirectionalLightComponent)
    sun_c.set_mobility(unreal.ComponentMobility.MOVABLE)
    sun_c.set_editor_property("atmosphere_sun_light", True)
    spawn(unreal.SkyAtmosphere, label="Sky")
    sky = spawn(unreal.SkyLight, (0, 0, 2000), label="SkyLight")
    sky_c = sky.get_component_by_class(unreal.SkyLightComponent)
    sky_c.set_mobility(unreal.ComponentMobility.MOVABLE)
    sky_c.set_editor_property("real_time_capture", True)
    spawn(unreal.ExponentialHeightFog, label="Fog")
    # No volumetric clouds: 1.4 ms on the 2060. The overcast sky comes with the lighting step.

    for m in meshes:
        actor = spawn(unreal.StaticMeshActor, label=m.get_name())
        actor.static_mesh_component.set_static_mesh(m)
    kit = spawn(unreal.StaticMeshActor, label="Kit")
    log(f"{unreal.AreaMeshLibrary.add_kit_instances(kit, MESH_JSON, KIT)} kit parts")

    spawn(unreal.PlayerStart, tuple(view["pos"]), (0.0, view["yaw"], 0.0), "BenchView")

    if levels.save_current_level():
        log(f"saved {MAP}")
    else:
        unreal.log_error(f"make_area_level: couldn't save {MAP}")


try:
    main()
finally:
    if "--stay" not in ARGS:
        unreal.SystemLibrary.quit_editor()
