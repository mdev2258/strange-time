"""Makes /Game/World/M_CrowdPed, the plain clothes and skin the pavement crowd's mannequins wear:
ACrowdPed (C++) gives each person a dynamic instance with its own Top, Trousers, Skin, Hair and Shoes.

    UnrealEditor-Cmd.exe StrangeTime.uproject -ExecutePythonScript="Python/make_crowd_material.py"
"""
import unreal

PATH = "/Game/World"
NAME = "M_CrowdPed"

# Which part of a person a pixel is, by where it sits on the mannequin standing in its reference pose (cm: z up,
# +y the way it faces, x across), so one material does the lot and the walk doesn't move the seams.
HLSL = """
float ax = abs(P.x);
if (P.z < 9) return Shoes;
if (ax > 49 && P.z < 107) return Skin;                          // hands: past the wrists, out in the A-pose
if (P.z > 158 || (P.z > 149 && P.y < -3)) return Hair;          // crown and back of the head: hair, or a hat
if (P.z > 146 || (P.z > 141 && ax < 7)) return Skin;            // face and neck
if (P.z > 97 || ax > 22) return Top;                            // body and sleeves
return Trousers;
"""

PARTS = (("Top", (0.03, 0.045, 0.11)), ("Trousers", (0.03, 0.05, 0.1)), ("Skin", (0.45, 0.25, 0.16)),
         ("Hair", (0.03, 0.018, 0.01)), ("Shoes", (0.02, 0.02, 0.02)))


# The far crowd's cylinder (instance-local, -50 to 50 up): legs, coat, and a band of head.
FAR_HLSL = """
if (P.z > 37) return float3(0.12, 0.075, 0.05);
if (P.z > -1) return float3(0.035, 0.04, 0.06);
return float3(0.015, 0.018, 0.028);
"""


def far():
    mel = unreal.MaterialEditingLibrary
    path = f"{PATH}/M_CrowdFar"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        unreal.EditorAssetLibrary.delete_asset(path)
    mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset("M_CrowdFar", PATH, unreal.Material,
                                                                  unreal.MaterialFactoryNew())
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    code = mel.create_material_expression(mat, unreal.MaterialExpressionCustom, -300, 0)
    code.set_editor_property("code", FAR_HLSL)
    code.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    i = unreal.CustomInput()
    i.set_editor_property("input_name", "P")
    code.set_editor_property("inputs", [i])
    pos = mel.create_material_expression(mat, unreal.MaterialExpressionPreSkinnedPosition, -900, 0)
    across = mel.create_material_expression(mat, unreal.MaterialExpressionVertexInterpolator, -650, 0)
    mel.connect_material_expressions(pos, "", across, "")
    mel.connect_material_expressions(across, "", code, "P")
    mel.connect_material_property(code, "", unreal.MaterialProperty.MP_BASE_COLOR)
    rough = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -300, 300)
    rough.set_editor_property("r", 0.85)
    mel.connect_material_property(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    unreal.log(f"make_crowd_material: made {path}")


def main():
    mel = unreal.MaterialEditingLibrary
    if unreal.EditorAssetLibrary.does_asset_exist(f"{PATH}/{NAME}"):
        unreal.EditorAssetLibrary.delete_asset(f"{PATH}/{NAME}")   # remade each run, so changes here land
    mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(NAME, PATH, unreal.Material,
                                                                  unreal.MaterialFactoryNew())
    mat.set_editor_property("used_with_skeletal_mesh", True)   # else the dynamic instances fall back to grey
    code = mel.create_material_expression(mat, unreal.MaterialExpressionCustom, -300, 0)
    code.set_editor_property("code", HLSL)
    code.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    ins = []
    for name in ["P"] + [p for p, _ in PARTS]:
        i = unreal.CustomInput()
        i.set_editor_property("input_name", name)
        ins.append(i)
    code.set_editor_property("inputs", ins)
    # The reference-pose position exists only per vertex: carried to the pixels by an interpolator.
    pos = mel.create_material_expression(mat, unreal.MaterialExpressionPreSkinnedPosition, -900, -200)
    across = mel.create_material_expression(mat, unreal.MaterialExpressionVertexInterpolator, -650, -200)
    mel.connect_material_expressions(pos, "", across, "")
    mel.connect_material_expressions(across, "", code, "P")
    for n, (name, colour) in enumerate(PARTS):
        v = mel.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -650, n * 200)
        v.set_editor_property("parameter_name", name)
        v.set_editor_property("default_value", unreal.LinearColor(*colour, 1.0))
        mel.connect_material_expressions(v, "", code, name)
    mel.connect_material_property(code, "", unreal.MaterialProperty.MP_BASE_COLOR)
    rough = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -300, 300)
    rough.set_editor_property("r", 0.85)
    mel.connect_material_property(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    unreal.log(f"make_crowd_material: made {PATH}/{NAME}")


try:
    main()
    far()
finally:
    unreal.SystemLibrary.quit_editor()
