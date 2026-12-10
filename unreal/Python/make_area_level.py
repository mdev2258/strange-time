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
    "brass": (0.62, 0.47, 0.2), "wood": (0.35, 0.24, 0.15), "foliage": (0.12, 0.22, 0.08),
    "binbody": (0.08, 0.08, 0.08), "lid_green": (0.1, 0.35, 0.12), "binbag": (0.02, 0.02, 0.02),
}
MATS.update({k: (tuple(c ** 2.2 for c in v), 0.6) for k, v in KIT_SRGB.items()})
MATS["glass"] = ((0.005, 0.006, 0.008), 0.05)
# Front door colours (build_area.py's DOOR_PAINT), sRGB like the kit's.
DOOR_PAINT = {"maroon": (0.4, 0.05, 0.05), "navy": (0.07, 0.13, 0.3), "green": (0.07, 0.2, 0.12),
              "black": (0.05, 0.05, 0.05), "white": (0.85, 0.85, 0.83), "wood": (0.45, 0.3, 0.12)}
MATS.update({f"paint_{k}": (tuple(c ** 2.2 for c in v), 0.35) for k, v in DOOR_PAINT.items()})
# Parked cars' paints (the Godot game's props.gd PAINTS, sRGB) and lamps.
CAR_PAINT = [(0.62, 0.63, 0.65), (0.08, 0.08, 0.09), (0.85, 0.85, 0.84), (0.35, 0.05, 0.06),
             (0.08, 0.14, 0.32), (0.32, 0.34, 0.36), (0.15, 0.25, 0.18), (0.55, 0.42, 0.18)]
MATS.update({f"carpaint_{i}": (tuple(c ** 2.2 for c in v), 0.25) for i, v in enumerate(CAR_PAINT)})
MATS.update({"taillamp": ((0.35, 0.01, 0.01), 0.1), "indicator": ((0.6, 0.2, 0.01), 0.1),
             "tyre": ((0.012, 0.012, 0.012), 0.9),
             "lamp_steel": ((0.033, 0.036, 0.04), 0.5), "lamp_glow": ((0.9, 0.85, 0.75), 0.2)})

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

# Overcast, the default for the M2 gate (Pompey in December): a grey sky dome that lights the
# scene through the real-time sky light, and a dim sun whose shadows are soft. Linear colours.
SKY_HORIZON = (0.76, 0.79, 0.83)
SKY_ZENITH = (0.48, 0.52, 0.58)
SKY_BRIGHTNESS = 3.0
SUN_LUX = 1.5
SUN_ANGLE = 12.0               # degrees across: shadows as soft as under thin cloud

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


def cap_textures(mi):
    """Megascans textures come at 8K: cap a Fab material instance's at MAX_TEXTURE."""
    mel = unreal.MaterialEditingLibrary
    for t in mel.get_texture_parameter_names(mi):
        tex = mel.get_material_instance_texture_parameter_value(mi, t)
        if tex and "/Fab/Megascans/" in tex.get_path_name() and tex.get_editor_property("max_texture_size") != MAX_TEXTURE:
            tex.set_editor_property("max_texture_size", MAX_TEXTURE)
            unreal.EditorAssetLibrary.save_loaded_asset(tex)

def flag_master(material):
    """Flag the master material under an instance for Nanite and instancing (see make_materials)."""
    m = material
    while isinstance(m, unreal.MaterialInstance):
        m = m.get_editor_property("parent")
    if m and not (m.get_editor_property("used_with_nanite") and m.get_editor_property("used_with_instanced_static_meshes")):
        m.set_editor_property("used_with_nanite", True)
        m.set_editor_property("used_with_instanced_static_meshes", True)
        unreal.MaterialEditingLibrary.recompile_material(m)
        unreal.EditorAssetLibrary.save_loaded_asset(m)


def flag_instance_meshes():
    """The instances that name a mesh of their own (Megascans kerbs): flag their materials."""
    with open(MESH_JSON) as f:
        paths = {i["part"] for i in json.load(f)["instances"] if i["part"].startswith("/")}
    for p in paths:
        mesh = unreal.load_asset(p)
        if mesh is None:
            unreal.log_warning(f"make_area_level: no {p}")
            continue
        for sm in mesh.get_editor_property("static_materials"):
            if sm.material_interface:
                flag_master(sm.material_interface)
                if isinstance(sm.material_interface, unreal.MaterialInstance):
                    cap_textures(sm.material_interface)

def make_surfaces():
    """MI_<name> for each of SURFACES: the Megascans instance, tiled to its real size (the area
    meshes' UVs are in metres). Flags the Megascans master for Nanite and instancing, and caps
    the textures at MAX_TEXTURE."""
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    mel = unreal.MaterialEditingLibrary
    for name, (src, metres, params) in SURFACES.items():
        parent = unreal.load_asset(src)
        if parent is None:
            unreal.log_warning(f"make_area_level: no {src}: {name} stays flat")
            continue
        cap_textures(parent)

        flag_master(parent)

        path = f"{MATERIALS}/MI_{name}"
        mi = unreal.load_asset(path) if unreal.EditorAssetLibrary.does_asset_exist(path) else \
            tools.create_asset(f"MI_{name}", MATERIALS, unreal.MaterialInstanceConstant,
                               unreal.MaterialInstanceConstantFactoryNew())
        mel.set_material_instance_parent(mi, parent)
        for k, v in {"Tiling": 1.0 / metres, **params}.items():
            mel.set_material_instance_scalar_parameter_value(mi, k, v)
        mel.update_material_instance(mi)
        unreal.EditorAssetLibrary.save_loaded_asset(mi)


def make_sky_material():
    """M_OvercastSky: unlit, marked as sky (so the real-time sky light captures it), horizon to
    zenith; MI_OvercastSky sets the colours, so they can change without rebuilding the graph."""
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    mel = unreal.MaterialEditingLibrary
    path = f"{MATERIALS}/M_OvercastSky"
    if not unreal.EditorAssetLibrary.does_asset_exist(path):
        mat = tools.create_asset("M_OvercastSky", MATERIALS, unreal.Material, unreal.MaterialFactoryNew())
        mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
        mat.set_editor_property("two_sided", True)
        mat.set_editor_property("is_sky", True)
        cam = mel.create_material_expression(mat, unreal.MaterialExpressionCameraVectorWS, -900, 0)
        up = mel.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -750, 0)
        up.set_editor_property("b", True)
        mel.connect_material_expressions(cam, "", up, "")
        neg = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -600, 0)
        neg.set_editor_property("const_b", -1.0)     # the camera vector points back at the eye
        mel.connect_material_expressions(up, "", neg, "A")
        sat = mel.create_material_expression(mat, unreal.MaterialExpressionSaturate, -450, 0)
        mel.connect_material_expressions(neg, "", sat, "")
        pw = mel.create_material_expression(mat, unreal.MaterialExpressionPower, -300, 0)
        pw.set_editor_property("const_exponent", 0.6)
        mel.connect_material_expressions(sat, "", pw, "Base")
        lerp = mel.create_material_expression(mat, unreal.MaterialExpressionLinearInterpolate, -150, 0)
        for name, pin, y in (("Horizon", "A", -200), ("Zenith", "B", 200)):
            v = mel.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -450, y)
            v.set_editor_property("parameter_name", name)
            mel.connect_material_expressions(v, "", lerp, pin)
        mel.connect_material_expressions(pw, "", lerp, "Alpha")
        b = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -150, 200)
        b.set_editor_property("parameter_name", "Brightness")
        out = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, 0, 0)
        mel.connect_material_expressions(lerp, "", out, "A")
        mel.connect_material_expressions(b, "", out, "B")
        mel.connect_material_property(out, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
        mel.recompile_material(mat)
        unreal.EditorAssetLibrary.save_loaded_asset(mat)
    mpath = f"{MATERIALS}/MI_OvercastSky"
    mi = unreal.load_asset(mpath) if unreal.EditorAssetLibrary.does_asset_exist(mpath) else \
        tools.create_asset("MI_OvercastSky", MATERIALS, unreal.MaterialInstanceConstant,
                           unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, unreal.load_asset(path))
    mel.set_material_instance_vector_parameter_value(mi, "Horizon", unreal.LinearColor(*SKY_HORIZON, 1.0))
    mel.set_material_instance_vector_parameter_value(mi, "Zenith", unreal.LinearColor(*SKY_ZENITH, 1.0))
    mel.set_material_instance_scalar_parameter_value(mi, "Brightness", SKY_BRIGHTNESS)
    mel.update_material_instance(mi)
    unreal.EditorAssetLibrary.save_loaded_asset(mi)
    return mi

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
    sky_mat = make_sky_material()
    flag_instance_meshes()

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

    # Overcast: the sky dome lights the scene through the sky light; the sun only adds a little
    # soft modelling. No SkyAtmosphere or volumetric clouds (the clouds cost 1.4 ms on the 2060).
    sun = spawn(unreal.DirectionalLight, (0, 0, 5000), (-SUN_ELEVATION, -90.0, 0.0), "Sun")
    sun_c = sun.get_component_by_class(unreal.DirectionalLightComponent)
    sun_c.set_mobility(unreal.ComponentMobility.MOVABLE)
    sun_c.set_editor_property("intensity", SUN_LUX)
    sun_c.set_editor_property("light_source_angle", SUN_ANGLE)
    dome = spawn(unreal.StaticMeshActor, label="SkyDome")
    dome_c = dome.static_mesh_component
    dome_c.set_static_mesh(unreal.load_asset("/Engine/EngineSky/SM_SkySphere"))
    dome_c.set_material(0, sky_mat)
    dome_c.set_editor_property("cast_shadow", False)
    r = dome_c.static_mesh.get_bounds().sphere_radius
    k = 300000.0 / r     # 3 km
    dome.set_actor_scale3d(unreal.Vector(k, k, k))
    sky = spawn(unreal.SkyLight, (0, 0, 2000), label="SkyLight")
    sky_c = sky.get_component_by_class(unreal.SkyLightComponent)
    sky_c.set_mobility(unreal.ComponentMobility.MOVABLE)
    sky_c.set_editor_property("real_time_capture", True)
    fog = spawn(unreal.ExponentialHeightFog, label="Fog")
    fog_c = fog.get_component_by_class(unreal.ExponentialHeightFogComponent)
    fog_c.set_editor_property("fog_inscattering_luminance", unreal.LinearColor(*(c * SKY_BRIGHTNESS * 0.3 for c in SKY_HORIZON), 1.0))
    fog_c.set_editor_property("fog_density", 0.03)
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
