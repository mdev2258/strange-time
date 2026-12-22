"""Makes /Game/World/M_CrowdPed, the plain tinted cloth the pavement crowd's mannequins wear:
ACrowdPed (C++) gives each person a dynamic instance with its own Tint.

    UnrealEditor-Cmd.exe StrangeTime.uproject -ExecutePythonScript="Python/make_crowd_material.py"
"""
import unreal

PATH = "/Game/World"
NAME = "M_CrowdPed"


def main():
    mel = unreal.MaterialEditingLibrary
    if unreal.EditorAssetLibrary.does_asset_exist(f"{PATH}/{NAME}"):
        unreal.EditorAssetLibrary.delete_asset(f"{PATH}/{NAME}")   # remade each run, so changes here land
    mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(NAME, PATH, unreal.Material,
                                                                  unreal.MaterialFactoryNew())
    mat.set_editor_property("used_with_skeletal_mesh", True)   # else the dynamic instances fall back to grey
    tint = mel.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -500, 0)
    tint.set_editor_property("parameter_name", "Tint")
    tint.set_editor_property("default_value", unreal.LinearColor(0.12, 0.14, 0.2, 1.0))
    mel.connect_material_property(tint, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    rough = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -500, 200)
    rough.set_editor_property("r", 0.85)
    mel.connect_material_property(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    unreal.log(f"make_crowd_material: made {PATH}/{NAME}")


try:
    main()
finally:
    unreal.SystemLibrary.quit_editor()
