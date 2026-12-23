"""The parked and driven cars' paint and glass, so they read as cars under the sky.

    UnrealEditor-Cmd StrangeTime.uproject -ExecutePythonScript=".../make_car_paint.py" -nullrhi
    (writes the shared /Game/Area/Materials: hold X:\\agents\\unreal.lock)

Paint: M_carpaint_0..7 (make_area_level.py makes them flat; their names are baked into every level and
StrangeCar swaps them on to a nicked car) are rebuilt in place: clear coat, a UK mix of colours, road dirt
low down. Glass: M_CarGlass, opaque and glossy (Nanite can't draw translucent glass), put on the glass slot of the
pack's SM_ and SK_ meshes.
"""
import unreal

mel = unreal.MaterialEditingLibrary
tools = unreal.AssetToolsHelpers.get_asset_tools()
AREA = "/Game/Area/Materials"
MINE = "/Game/Vehicles/Strange"
PACK = "/Game/VehicleVarietyPack"

# variant -> (linear base colour, metallic, base roughness). The data's variants are near enough even, so
# this is the mix on the street: two white, two blue, two grey, one black, one red, one silver (0 is silver).
PAINTS = [
    ((0.48, 0.50, 0.53), 0.75, 0.36),    # silver
    ((0.022, 0.023, 0.027), 0.35, 0.28),  # black (not so black the shape goes in shade)
    ((0.72, 0.73, 0.72), 0.0, 0.30),     # white
    ((0.32, 0.012, 0.012), 0.25, 0.28),  # red
    ((0.014, 0.060, 0.24), 0.55, 0.34),  # dark blue
    ((0.13, 0.14, 0.155), 0.65, 0.36),   # grey
    ((0.68, 0.70, 0.72), 0.0, 0.30),     # white
    ((0.040, 0.15, 0.34), 0.55, 0.34),   # mid blue
]

# Road dirt: thick on the sills, thinning out below the windows, broken up so it isn't a tide mark.
# P is the car's own space, cm, z up from the ground.
DIRT_HLSL = """
float3 q = P * 0.07;
float n = 0.5 + 0.25 * (sin(q.x * 1.7 + 2.0 * sin(q.y * 1.3)) + sin(q.z * 2.9 + q.x * 0.6 + sin(q.y * 3.1)));
float low = saturate((80.0 - P.z) / 52.0);
return min(0.75, low * low * (0.55 + 0.6 * n) + low * 0.12);
"""


def expr(mat, cls, x, y, **props):
    e = mel.create_material_expression(mat, cls, x, y)
    for k, v in props.items():
        e.set_editor_property(k, v)
    return e


def open_material(folder, name):
    path = f"{folder}/{name}"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        mat = unreal.load_asset(path)
        mel.delete_all_material_expressions(mat)
        return mat
    return tools.create_asset(name, folder, unreal.Material, unreal.MaterialFactoryNew())


def finish(mat):
    mat.set_editor_property("used_with_nanite", True)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    mat.set_editor_property("used_with_skeletal_mesh", True)
    mel.recompile_material(mat)
    unreal.log(f"CARDUMP saved {mat.get_name()} {unreal.EditorAssetLibrary.save_loaded_asset(mat, False)}")


def lerp(mat, a, b, alpha, x, y):
    n = expr(mat, unreal.MaterialExpressionLinearInterpolate, x, y)
    mel.connect_material_expressions(a, "", n, "A")
    mel.connect_material_expressions(b, "", n, "B")
    mel.connect_material_expressions(alpha[0], alpha[1], n, "Alpha")
    return n


def paint(i, colour, metallic, rough):
    mat = open_material(AREA, f"M_carpaint_{i}")
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_CLEAR_COAT)
    mat.set_editor_property("use_material_attributes", True)      # Python can't reach the clear coat pins otherwise

    def num(v, y):
        return expr(mat, unreal.MaterialExpressionConstant, -700, y, r=v)

    world = expr(mat, unreal.MaterialExpressionWorldPosition, -1500, 700)
    local = expr(mat, unreal.MaterialExpressionTransformPosition, -1300, 700,
                 transform_source_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_WORLD,
                 transform_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_INSTANCE)
    mel.connect_material_expressions(world, "", local, "")
    pin = unreal.CustomInput()
    pin.set_editor_property("input_name", "P")
    dirt = expr(mat, unreal.MaterialExpressionCustom, -1050, 700, code=DIRT_HLSL,
                output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT1, inputs=[pin])
    mel.connect_material_expressions(local, "", dirt, "P")
    d = (dirt, "")

    base = expr(mat, unreal.MaterialExpressionVectorParameter, -700, -200,
                parameter_name="Paint", default_value=unreal.LinearColor(*colour, 1.0))
    mud = expr(mat, unreal.MaterialExpressionConstant3Vector, -700, -50,
               constant=unreal.LinearColor(0.075, 0.062, 0.046, 1.0))
    out = expr(mat, unreal.MaterialExpressionMakeMaterialAttributes, 0, 0)
    for node, name in (
            (lerp(mat, base, mud, d, -400, -150), "BaseColor"),
            (lerp(mat, num(metallic, 50), num(0.0, 120), d, -400, 50), "Metallic"),
            (lerp(mat, num(rough, 200), num(0.8, 270), d, -400, 200), "Roughness"),
            (lerp(mat, num(1.0, 350), num(0.1, 420), d, -400, 350), "ClearCoat"),
            (lerp(mat, num(0.05, 500), num(0.6, 570), d, -400, 500), "ClearCoatRoughness")):
        if not mel.connect_material_expressions(node, "", out, name):
            unreal.log_error(f"CARDUMP Failed to compile: no pin {name}")
    mel.connect_material_property(out, "", unreal.MaterialProperty.MP_MATERIAL_ATTRIBUTES)
    finish(mat)


# body -> the glass slot on its meshes
GLASS = {"Hatchback": "M_Hatchback_Windows", "SUV": "M_Glass", "Pickup": "Pickup_Windows", "SportsCar": "M_Glass"}


def glass():
    """One dark, glossy, opaque glass: the pack's glass sections are all window, so their textures add nothing."""
    mat = open_material(MINE, "M_CarGlass")
    c = expr(mat, unreal.MaterialExpressionConstant3Vector, -350, -100,
             constant=unreal.LinearColor(0.018, 0.024, 0.030, 1.0))
    mel.connect_material_property(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
    for value, prop, y in ((0.04, unreal.MaterialProperty.MP_ROUGHNESS, 100),
                           (1.0, unreal.MaterialProperty.MP_SPECULAR, 200)):
        v = expr(mat, unreal.MaterialExpressionConstant, -350, y, r=value)
        mel.connect_material_property(v, "", prop)
    finish(mat)
    return mat


def put_on(body, slot, mat):
    for path, prop in ((f"{PACK}/Meshes/SM_{body}", "static_materials"), (f"{PACK}/Skeletons/SK_{body}", "materials")):
        mesh = unreal.load_asset(path)
        entries = list(mesh.get_editor_property(prop))
        hit = [e for e in entries if str(e.material_slot_name) == slot]
        if not hit:
            unreal.log_error(f"CARDUMP Failed to compile: {path} has no slot {slot}")
            continue
        for e in hit:
            e.set_editor_property("material_interface", mat)
        mesh.set_editor_property(prop, entries)
        unreal.log(f"CARDUMP glass on {path} {unreal.EditorAssetLibrary.save_loaded_asset(mesh, False)}")


for i, p in enumerate(PAINTS):
    paint(i, *p)
window = glass()
for body, slot in GLASS.items():
    put_on(body, slot, window)
    old = f"{MINE}/M_CarGlass_{body}"      # an earlier version of this script made one per body
    if unreal.EditorAssetLibrary.does_asset_exist(old):
        unreal.EditorAssetLibrary.delete_asset(old)
unreal.log("CARDUMP done")
