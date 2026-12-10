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


def log(msg):
    unreal.log(f"make_area_level: {msg}")


def make_materials():
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    mel = unreal.MaterialEditingLibrary
    for name, (colour, rough) in MATS.items():
        path = f"{MATERIALS}/M_{name}"
        if unreal.EditorAssetLibrary.does_asset_exist(path):
            continue
        mat = tools.create_asset(f"M_{name}", MATERIALS, unreal.Material, unreal.MaterialFactoryNew())
        c = mel.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -300, 0)
        c.set_editor_property("constant", unreal.LinearColor(*colour, 1.0))
        mel.connect_material_property(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
        r = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -300, 200)
        r.set_editor_property("r", rough)
        mel.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
        mel.recompile_material(mat)
        unreal.EditorAssetLibrary.save_loaded_asset(mat)
        log(f"made {path}")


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
