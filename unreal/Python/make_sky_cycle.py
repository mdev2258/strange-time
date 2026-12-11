"""Makes /Game/World/M_SkyCycle, the sky the day/night cycle (C++ USkyCycle) paints at run time,
and /Game/World/MPC_World, the switches it throws for everyone else's materials.

    UnrealEditor-Cmd.exe StrangeTime.uproject -ExecutePythonScript="Python/make_sky_cycle.py"

Unlit, marked as sky (the real-time sky light captures it, so it lights the street). A gradient
from Horizon to Zenith with the sun's disc and glow, blended by Cloud into the photographed
overcast sky (the Map's T_Sky cubemap, times Brightness), which is tinted by the gradient over
the overcast day's own (so the same clouds go grey by day and sodium-orange at night). USkyCycle sets every
parameter each frame from sky_cycle.gd's colours; the defaults here are an overcast noon.
"""
import unreal

PATH = "/Game/World"
NAME = "M_SkyCycle"
T_SKY = "/Game/Area/Materials/Textures/T_Sky"

HLSL = """
float3 v = normalize(V);
float3 grad = lerp(Horizon, Zenith, pow(saturate(v.z), 0.6));
float s = saturate(dot(v, normalize(SunDir)));
float3 sun = SunDisc * (step(0.99996, s) * 40.0 + pow(s, 12.0) * 0.35);
float3 day = lerp(float3(2.28, 2.37, 2.49), float3(1.44, 1.56, 1.74), pow(saturate(v.z), 0.6));
return lerp(grad, Hdri * Brightness * grad / day, Cloud) + sun * (1.0 - Cloud);
"""

PARAMS = {  # name: default (scalar or colour)
    "Zenith": (1.44, 1.56, 1.74), "Horizon": (2.28, 2.37, 2.49),
    "SunDir": (0.0, 0.6, 0.27), "SunDisc": (0.0, 0.0, 0.0), "Cloud": 0.92, "Brightness": 3.0,
}

# MPC_World: what USkyCycle sets every frame for the street's materials to read. Defaults: noon.
COLLECTION = {
    "Lamps": 0.0,      # street lamps, 0 off .. 1 on: on at sunset, earlier under heavy cloud
    "Windows": 0.4,    # how many windows are lit, against the usual night share (1): 0.2 .. 1.5
    "Night": 0.0,      # how dark it is, 0 day .. 1 night: lit windows and signs glow by this
    "Daylight": 0.92,  # daylight, dimmer under cloud
    "Shops": 0.75,     # shops open, 0 .. 1
    "Work": 1.0,       # the industrial estates working (shutters up, offices lit), 0 .. 1
}


def make_collection():
    path = f"{PATH}/MPC_World"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        mpc = unreal.load_asset(path)
    else:
        mpc = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            "MPC_World", PATH, unreal.MaterialParameterCollection, unreal.MaterialParameterCollectionFactoryNew())
    params = []
    for n, d in COLLECTION.items():
        p = unreal.CollectionScalarParameter()
        p.set_editor_property("parameter_name", n)
        p.set_editor_property("default_value", d)
        params.append(p)
    mpc.set_editor_property("scalar_parameters", params)
    unreal.EditorAssetLibrary.save_loaded_asset(mpc)
    unreal.log(f"make_sky_cycle: made {path}")


def main():
    mel = unreal.MaterialEditingLibrary
    path = f"{PATH}/{NAME}"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        if any(isinstance(e, unreal.MaterialExpressionCustom) and e.get_editor_property("code") == HLSL
               for e in mel.get_material_expressions(unreal.load_asset(path))):
            return                                       # up to date
        unreal.EditorAssetLibrary.delete_asset(path)    # else remade: it's a few nodes
    mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(NAME, PATH, unreal.Material,
                                                                  unreal.MaterialFactoryNew())
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("is_sky", True)

    code = mel.create_material_expression(mat, unreal.MaterialExpressionCustom, -300, 0)
    code.set_editor_property("code", HLSL)
    code.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    names = ["V", "Hdri", *PARAMS]
    ins = []
    for n in names:
        i = unreal.CustomInput()
        i.set_editor_property("input_name", n)
        ins.append(i)
    code.set_editor_property("inputs", ins)

    cam = mel.create_material_expression(mat, unreal.MaterialExpressionCameraVectorWS, -1100, -300)
    neg = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -950, -300)
    neg.set_editor_property("const_b", -1.0)     # the camera vector points back at the eye
    mel.connect_material_expressions(cam, "", neg, "A")
    mel.connect_material_expressions(neg, "", code, "V")
    tex = mel.create_material_expression(mat, unreal.MaterialExpressionTextureSampleParameterCube, -750, -300)
    tex.set_editor_property("parameter_name", "Sky")
    tex.set_editor_property("texture", unreal.load_asset(T_SKY))
    mel.connect_material_expressions(neg, "", tex, "UVs")
    mel.connect_material_expressions(tex, "RGB", code, "Hdri")

    for i, (n, d) in enumerate(PARAMS.items()):
        if isinstance(d, tuple):
            p = mel.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -750, -100 + 120 * i)
            p.set_editor_property("default_value", unreal.LinearColor(*d, 1.0))
            out = "RGB"
        else:
            p = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -750, -100 + 120 * i)
            p.set_editor_property("default_value", d)
            out = ""
        p.set_editor_property("parameter_name", n)
        mel.connect_material_expressions(p, out, code, n)

    mel.connect_material_property(code, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    unreal.log(f"make_sky_cycle: made {path}")


try:
    main()
    make_collection()
finally:
    unreal.SystemLibrary.quit_editor()
