"""The parked and driven cars' paint and glass, so they read as cars under the sky.

    UnrealEditor-Cmd StrangeTime.uproject -ExecutePythonScript=".../make_car_paint.py" -nullrhi
    (writes the shared /Game/Area/Materials: hold X:\\agents\\unreal.lock)

Paint: M_carpaint_0..7 (make_area_level.py makes them flat; their names are baked into every level and
StrangeCar swaps them on to a nicked car) are rebuilt in place: clear coat, a UK mix of colours, the pack's
own lamps, grille and trim, made-up number plates, road dirt low down. Glass: M_CarGlass, opaque and glossy (Nanite can't draw translucent glass), put on the glass slot of the
pack's SM_ and SK_ meshes.
"""
import os

import unreal

mel = unreal.MaterialEditingLibrary
tools = unreal.AssetToolsHelpers.get_asset_tools()
AREA = "/Game/Area/Materials"
MINE = "/Game/Vehicles/Strange"
PACK = "/Game/VehicleVarietyPack"

# variant -> (linear base colour, metallic, base roughness). The data's variants are near enough even, so
# this is the mix on the street: two white, two grey, silver, charcoal, red and navy.
PAINTS = [
    ((0.48, 0.50, 0.53), 0.75, 0.36),    # silver
    ((0.045, 0.047, 0.052), 0.55, 0.30),  # charcoal (black would lose the body's shape in shade)
    ((0.72, 0.73, 0.72), 0.0, 0.30),     # white
    ((0.32, 0.012, 0.012), 0.25, 0.28),  # red
    ((0.006, 0.016, 0.062), 0.50, 0.32),  # navy
    ((0.13, 0.14, 0.155), 0.65, 0.36),   # grey
    ((0.68, 0.70, 0.72), 0.0, 0.30),     # white
    ((0.27, 0.28, 0.29), 0.65, 0.36),    # light grey
]

# The four bodies, in the order PAINT_HLSL numbers them: the pack's body texture. Its lamps, grille, bumpers
# and trim are right; only its flat paint colour is swapped for ours.
BODIES = [("Hatchback", "TX_Hatchback_Diffuse_0"), ("SUV", "TX_SUV_Main_Diffuse"),
          ("Pickup", "TX_Pickup_Diffuse"), ("SportsCar", "TX_SportsCar_Exterior_Diffuse")]

# One material per paint serves all four bodies, so it tells them apart by the mesh's size (cm, length x width
# x height as the engine pads them, parked / nicked: hatch 397x186x134/124, SUV 423x199x176/167, pickup 439x199x154/143,
# sports 444x226x135/113).
# P and N: position and normal in the car's own space, x forward, z up. Plates go where the pack left their
# recesses (heights per body: hatch, SUV, pickup, sports). Road dirt is thick on the sills, thinning out below
# the windows, broken up so it isn't a tide mark.
PAINT_HLSL = """
int b = Size.y > 212 ? 3 : Size.z > 160 ? 1 : Size.z > 139 ? 2 : 0;     // fits the SM_ and the smaller SK_ bounds
float3 t = b == 0 ? T0 : b == 1 ? T1 : b == 2 ? T2 : T3;
float3 keys[4] = { float3(47, 154, 196), float3(42, 60, 36), float3(217, 154, 58), float3(162, 46, 46) };
// Keys are as this 2.2 curve sees the sampled texel, not as an image viewer does: in dark channels they differ, and
// the sports car's texture also has saturation 0.95 on it (164,14,14 on the source, this in the material).
float3 k = keys[b] / 255.0;
float3 s = pow(saturate(t), 1.0 / 2.2);
float sum = dot(s, 1), ksum = dot(k, 1);
float hi[4] = { 1.2, 1.2, 1.2, 1.08 };             // the sports car's red lamps are its paint's hue, only brighter
float tol[4] = { 0.12, 0.07, 0.095, 0.07 };     // the blue is far from everything else; the pickup's scratches are pale orange
float paint = (1 - smoothstep(tol[b] - 0.012, tol[b] + 0.012, length(s / max(sum, 0.001) - k / ksum)))
    * smoothstep(0.14, 0.22, sum / ksum) * (1 - smoothstep(hi[b], hi[b] + 0.1, sum / ksum))
    * (b == 2 ? step(0.675 * s.r, s.g) : 1);      // its amber lamps are redder than its paint

float zf[4] = { 46, 53, 47, 32 }, zr[4] = { 67, 83, 40.5, 70 };
bool back = P.x < 0;
float zc = back ? zr[b] : zf[b];
float plate = step(150, abs(P.x)) * step(back ? 0.5 : 0.15, back ? -N.x : N.x) * step(abs(P.y), 26) * step(abs(P.z - zc), 5.5);
float2 uv = float2(0.5 + (back ? P.y : -P.y) / 52.0, 0.5 - (P.z - zc) / 11.0);
// By body and paint: a nicked car is a new skeletal mesh and keeps only those two, so anything per instance changes
// its plate. ponytail: two alike share one; custom primitive data set by StrangeCar if anyone notices.
float row = fmod(Variant + b, 4) * 2 + (back ? 1 : 0);
float3 reg = Texture2DSampleBias(Plates, PlatesSampler, float2(uv.x, (row + clamp(uv.y, 0.02, 0.98)) / 8.0), -0.5).rgb;
paint *= 1 - plate;

float3 q = P * 0.07;
float n = 0.5 + 0.25 * (sin(q.x * 1.7 + 2.0 * sin(q.y * 1.3)) + sin(q.z * 2.9 + q.x * 0.6 + sin(q.y * 3.1)));
float low = saturate((80.0 - P.z) / 52.0);
float dirt = min(0.75, low * low * (0.55 + 0.6 * n) + low * 0.12) * (1 - 0.6 * plate);

// The hatch's rear lamps are mostly white on the pack's texture: redden the clear part, keep the amber.
float red = b == 0 && P.x < -150 && abs(abs(P.y) - 45.5) < 14.5 && abs(P.z - 67.0) < 10.0
    ? step(0.35, s.r) * step(0.75 * s.r, s.b) : 0;
// The hatch's blue bleeds into its trim, lamps and seams, and nothing else on it is blue: take the blue's share out.
float3 kl = pow(keys[0] / 255.0, 2.2);
float bleed = b == 0 ? saturate((t.b - t.r) / (kl.b - kl.r)) : 0;
float3 body = lerp(max(t + bleed * (Paint - kl), 0), Paint, paint);
float3 base = lerp(lerp(lerp(body, t * float3(0.55, 0.04, 0.03), red), reg, plate),
                   float3(0.075, 0.062, 0.046), dirt);
Metal = lerp(Metallic * paint, 0, dirt);
Rough = lerp(lerp(0.35, Roughness, paint), 0.8, dirt);
Coat = lerp(lerp(0.4, 1.0, paint), 0.1, dirt);
CoatRough = lerp(0.05, 0.6, dirt);
return base;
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


def plates_texture():
    """tools/cars/plates.png (make_plates.py) as T_CarPlates."""
    task = unreal.AssetImportTask()
    for k, v in (("filename", os.path.join(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()),
                                           "../tools/cars/plates.png")),
                 ("destination_path", MINE), ("destination_name", "T_CarPlates"),
                 ("automated", True), ("replace_existing", True), ("save", True)):
        task.set_editor_property(k, v)
    tools.import_asset_tasks([task])
    return unreal.load_asset(f"{MINE}/T_CarPlates")


def paint(i, colour, metallic, rough, textures, plates):
    mat = open_material(AREA, f"M_carpaint_{i}")
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_CLEAR_COAT)
    mat.set_editor_property("use_material_attributes", True)      # Python can't reach the clear coat pins otherwise
    inputs = {}

    world = expr(mat, unreal.MaterialExpressionWorldPosition, -1600, -500)
    local = expr(mat, unreal.MaterialExpressionTransformPosition, -1400, -500,
                 transform_source_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_WORLD,
                 transform_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_INSTANCE)
    mel.connect_material_expressions(world, "", local, "")
    inputs["P"] = (local, "")
    normal = expr(mat, unreal.MaterialExpressionVertexNormalWS, -1600, -350)
    local_n = expr(mat, unreal.MaterialExpressionTransform, -1400, -350,
                   transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_WORLD,
                   transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_INSTANCE)
    mel.connect_material_expressions(normal, "", local_n, "")
    inputs["N"] = (local_n, "")
    inputs["Size"] = (expr(mat, unreal.MaterialExpressionPreSkinnedLocalBounds, -1400, -200), "Extents")
    inputs["Variant"] = (expr(mat, unreal.MaterialExpressionConstant, -1400, -100, r=i), "")
    for n, t in enumerate(textures):
        inputs[f"T{n}"] = (expr(mat, unreal.MaterialExpressionTextureSample, -1100, -500 + 260 * n, texture=t), "RGB")
    inputs["Plates"] = (expr(mat, unreal.MaterialExpressionTextureObject, -1100, 560, texture=plates), "")
    inputs["Paint"] = (expr(mat, unreal.MaterialExpressionVectorParameter, -1100, 700,
                            parameter_name="Paint", default_value=unreal.LinearColor(*colour, 1.0)), "")
    for name, value, y in (("Metallic", metallic, 850), ("Roughness", rough, 920)):
        inputs[name] = (expr(mat, unreal.MaterialExpressionConstant, -1100, y, r=value), "")

    pins = []
    for name in inputs:
        pin = unreal.CustomInput()
        pin.set_editor_property("input_name", name)
        pins.append(pin)
    extra = []
    for name in ("Metal", "Rough", "Coat", "CoatRough"):
        o = unreal.CustomOutput()
        o.set_editor_property("output_name", name)
        o.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT1)
        extra.append(o)
    code = expr(mat, unreal.MaterialExpressionCustom, -500, 0, code=PAINT_HLSL,
                output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3, inputs=pins, additional_outputs=extra)
    for name, (node, out_pin) in inputs.items():
        if name == "P":
            continue
        if not mel.connect_material_expressions(node, out_pin, code, name):
            unreal.log_error(f"CARDUMP Failed to compile: no link {name}")
    mel.connect_material_expressions(inputs["P"][0], "", code, "P")

    out = expr(mat, unreal.MaterialExpressionMakeMaterialAttributes, 0, 0)
    for output, name in (("", "BaseColor"), ("Metal", "Metallic"), ("Rough", "Roughness"),
                         ("Coat", "ClearCoat"), ("CoatRough", "ClearCoatRoughness")):
        if not mel.connect_material_expressions(code, output, out, name):
            unreal.log_error(f"CARDUMP Failed to compile: no pin {name}")
    mel.connect_material_property(out, "", unreal.MaterialProperty.MP_MATERIAL_ATTRIBUTES)
    finish(mat)


# body -> the glass slot on its meshes
GLASS = {"Hatchback": "M_Hatchback_Windows", "SUV": "M_Glass", "Pickup": "Pickup_Windows", "SportsCar": "M_Glass"}


def glass():
    """One dark, glossy, opaque glass: the pack's glass sections are all window, so their textures add nothing."""
    if unreal.EditorAssetLibrary.does_asset_exist(f"{MINE}/M_CarGlass"):      # rebuilding it while the meshes hold it
        return unreal.load_asset(f"{MINE}/M_CarGlass")                        # crashes the editor; delete it to remake it
    mat = tools.create_asset("M_CarGlass", MINE, unreal.Material, unreal.MaterialFactoryNew())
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


textures = []
for body, name in BODIES:
    t = unreal.load_asset(f"{PACK}/Textures/{body}/{name}")
    if t.get_editor_property("max_texture_size") != 2048:      # 4K each, and VRAM is 6 GB
        t.set_editor_property("max_texture_size", 2048)
        unreal.EditorAssetLibrary.save_loaded_asset(t, False)
    textures.append(t)
plates = plates_texture()
for i, p in enumerate(PAINTS):
    paint(i, *p, textures, plates)
window = glass()
for body, slot in GLASS.items():
    put_on(body, slot, window)
    old = f"{MINE}/M_CarGlass_{body}"      # an earlier version of this script made one per body
    if unreal.EditorAssetLibrary.does_asset_exist(old):
        unreal.EditorAssetLibrary.delete_asset(old)
unreal.log("CARDUMP done")
