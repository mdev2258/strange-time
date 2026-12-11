"""Makes the two materials the tyre effects (C++ UStrangeTyreFx) use, in /Game/Vehicles/Strange:

    UnrealEditor-Cmd.exe StrangeTime.uproject -ExecutePythonScript="Python/make_tyre_fx.py"

M_SkidMark: a deferred decal, near-black rubber, soft at the edges so a row of short decals reads as one
streak. M_TyreSmoke: a translucent grey puff for an instanced quad: a soft round fall-off times the
instance's custom data 0 (its opacity), faded where it meets the road or a wall, and dimmed at night
(MPC_World's Daylight). Both are remade only when they're missing.
"""
import unreal

PATH = "/Game/Vehicles/Strange"
mel = unreal.MaterialEditingLibrary


def new_material(name):
    path = f"{PATH}/{name}"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        unreal.log(f"make_tyre_fx: {name} exists")
        return None
    unreal.EditorAssetLibrary.make_directory(PATH)
    return unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, PATH, unreal.Material, unreal.MaterialFactoryNew())


def custom(mat, code, inputs, x, y):
    node = mel.create_material_expression(mat, unreal.MaterialExpressionCustom, x, y)
    node.set_editor_property("code", code)
    node.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT1)
    ins = []
    for n in inputs:
        i = unreal.CustomInput()
        i.set_editor_property("input_name", n)
        ins.append(i)
    node.set_editor_property("inputs", ins)
    return node


def skid_mark():
    mat = new_material("M_SkidMark")
    if not mat:
        return
    mat.set_editor_property("material_domain", unreal.MaterialDomain.MD_DEFERRED_DECAL)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    uv = mel.create_material_expression(mat, unreal.MaterialExpressionTextureCoordinate, -700, 0)
    mask = custom(mat, "float2 e = min(UV, 1.0 - UV);\n"
                       "return smoothstep(0.0, 0.3, e.x) * smoothstep(0.0, 0.18, e.y) * 0.62;", ["UV"], -450, 0)
    mel.connect_material_expressions(uv, "", mask, "UV")
    mel.connect_material_property(mask, "", unreal.MaterialProperty.MP_OPACITY)
    colour = mel.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -450, -200)
    colour.set_editor_property("constant", unreal.LinearColor(0.015, 0.014, 0.013, 1.0))
    mel.connect_material_property(colour, "", unreal.MaterialProperty.MP_BASE_COLOR)
    rough = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -450, -100)
    rough.set_editor_property("r", 0.9)
    mel.connect_material_property(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    unreal.log("make_tyre_fx: made M_SkidMark")


def tyre_smoke():
    mat = new_material("M_TyreSmoke")
    if not mat:
        return
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    uv = mel.create_material_expression(mat, unreal.MaterialExpressionTextureCoordinate, -900, 0)
    puff = custom(mat, "float a = saturate(1.0 - length(UV - 0.5) * 2.0);\nreturn a * a * (3.0 - 2.0 * a);", ["UV"], -650, 0)
    mel.connect_material_expressions(uv, "", puff, "UV")
    life = mel.create_material_expression(mat, unreal.MaterialExpressionPerInstanceCustomData, -650, 150)
    life.set_editor_property("data_index", 0)
    depth = mel.create_material_expression(mat, unreal.MaterialExpressionDepthFade, -650, 300)
    fade = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -900, 300)
    fade.set_editor_property("r", 40.0)
    mel.connect_material_expressions(fade, "", depth, "FadeDistance")
    m1 = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -400, 100)
    mel.connect_material_expressions(puff, "", m1, "A")
    mel.connect_material_expressions(life, "", m1, "B")
    m2 = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -200, 150)
    mel.connect_material_expressions(m1, "", m2, "A")
    mel.connect_material_expressions(depth, "", m2, "B")
    mel.connect_material_property(m2, "", unreal.MaterialProperty.MP_OPACITY)
    # Grey, lit by the day: a night street shouldn't get a glowing white cloud.
    day = mel.create_material_expression(mat, unreal.MaterialExpressionCollectionParameter, -650, 450)
    day.set_editor_property("collection", unreal.load_asset("/Game/World/MPC_World"))
    day.set_editor_property("parameter_name", "Daylight")
    shade = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -400, 450)
    base = mel.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -650, 600)
    base.set_editor_property("constant", unreal.LinearColor(0.55, 0.55, 0.57, 1.0))
    mel.connect_material_expressions(base, "", shade, "A")
    mel.connect_material_expressions(day, "", shade, "B")
    mel.connect_material_property(shade, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    unreal.log("make_tyre_fx: made M_TyreSmoke")


skid_mark()
tyre_smoke()
