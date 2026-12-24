"""Builds /Game/Maps/<Area> (e.g. WalmerRoad) from the area's meshes, made from the map data.

Run by Scripts/make_area.ps1, after tools/ue/build_area.py has written
Saved/Area/<area>.mesh.json:
    UnrealEditor-Cmd.exe StrangeTime.uproject -ExecutePythonScript="Python/make_area_level.py --area walmer_road"

Nothing in the level is placed by hand: delete it (and /Game/Area/<area>) and this makes it
again from the JSON. The lighting is the bench level's, less the volumetric clouds.
Axes: X east, Y south, Z up, centimetres.
"""
import json
import math
import os
import sys

import unreal

ARGS = sys.argv[1:]
AREA = ARGS[ARGS.index("--area") + 1] if "--area" in ARGS else "walmer_road"
MAP_NAME = "".join(w.title() for w in AREA.split("_"))
MAP = f"/Game/Maps/{MAP_NAME}"
MESHES = f"/Game/Area/{AREA}"
# --variant <x>: a copy of the level (/Game/Maps/<Area>_<x>, /Game/Area/<area>_<x>) to try a rule
# on without touching the one others bench on.
VARIANT = ARGS[ARGS.index("--variant") + 1] if "--variant" in ARGS else ""
if VARIANT:
    MAP += f"_{VARIANT}"
    MESHES += f"_{VARIANT}"
MATERIALS = "/Game/Area/Materials"
PROJECT = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())
MESH_JSON = os.path.join(PROJECT, "Saved", "Area", f"{AREA}.mesh.json")
KIT = "/Game/Area/Kit"
KIT_JSON = os.path.join(PROJECT, "Saved", "Area", "kit.mesh.json")
with open(os.path.join(PROJECT, "Data", f"{AREA}.json")) as _f:
    AREA_DATA = json.load(_f)
# A box area (export_area.py's "box_cm") is a World Partition level, built a streaming cell at a
# time (build_area.py's split_grid), with its own kit and sign atlas so the other levels' stay put.
BOX = "box_cm" in AREA_DATA
if BOX:
    KIT = f"{MESHES}_kit"
    KIT_JSON = os.path.join(PROJECT, "Saved", "Area", f"{AREA}.kit.mesh.json")
SIGNS = f"signs_{AREA}" if BOX else "signs"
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
    "rubbed": (0.47, 0.26, 0.19), "terracotta": (0.55, 0.27, 0.16), "concrete": (0.58, 0.58, 0.56),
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
# Street furniture (build_area.py's street_furniture).
MATS.update({"pole_wood": ((0.075, 0.06, 0.045), 0.85), "postbox_red": ((0.45, 0.012, 0.01), 0.35),
             "cabinet_green": ((0.025, 0.06, 0.035), 0.5)})
MATS.update({"taillamp": ((0.35, 0.01, 0.01), 0.1), "indicator": ((0.6, 0.2, 0.01), 0.1),
             "tyre": ((0.012, 0.012, 0.012), 0.9), "plate_yellow": ((0.9, 0.55, 0.005), 0.4),
             "lamp_steel": ((0.033, 0.036, 0.04), 0.5), "lamp_glow": ((0.9, 0.85, 0.75), 0.2),
             # Road paint and ironwork (build_area.py's road_markings).
             "line_white": ((0.6, 0.6, 0.57), 0.6), "line_yellow": ((0.62, 0.36, 0.02), 0.6),
             "gully": ((0.015, 0.015, 0.015), 0.5), "manhole": ((0.05, 0.05, 0.048), 0.45)})

# Real surfaces from Fab (Megascans), where we have them: area material -> (material instance,
# its texture's size in metres, parameter tweaks). Each becomes MI_<name>, which the meshes use
# over M_<name>.
# (Brick and render are make_scans'.)
FAB = "/Game/Fab/Megascans/Surfaces"
SURFACES = {
    "road": (f"{FAB}/Asphalt_Road_tiggcjdo/Raw/tiggcjdo_tier_0/Materials/MI_tiggcjdo", 2.0, {}),
    "slate": (f"{FAB}/Slate_Roof_td1pcivr/Raw/td1pcivr_tier_0/Materials/MI_td1pcivr", 2.0, {}),
    "pavement": (f"{FAB}/Concrete_Pavement_wjvnbdv/Raw/wjvnbdv_tier_0/Materials/MI_wjvnbdv", 2.0, {}),
}
MAX_TEXTURE = 2048      # Megascans come at 8K: 2K over 2 m is still 10 px a centimetre, and VRAM is 6 GB

# Overcast, the default for the M2 gate (Pompey in December): a grey sky dome that lights the
# scene through the real-time sky light, and a dim sun whose shadows are soft. Linear colours.
SKY_HORIZON = (0.76, 0.79, 0.83)
SKY_ZENITH = (0.48, 0.52, 0.58)
SKY_BRIGHTNESS = 3.0
SUN_LUX = 1.5
SUN_ANGLE = 12.0               # degrees across: shadows as soft as under thin cloud

# Night (--night makes /Game/Maps/<Area>Night from the same meshes): a dark sky with the town's
# sodium glow low down, a faint moon, and the street lamps lit: LED heads, 4000 K.
NIGHT = "--night" in ARGS
if NIGHT:
    MAP_NAME += "Night"
    MAP += "Night"
    SKY_HORIZON, SKY_ZENITH, SKY_BRIGHTNESS = (0.5, 0.33, 0.2), (0.06, 0.06, 0.07), 1.5
    SUN_LUX, SUN_ANGLE, SUN_ELEVATION = 0.03, 1.0, 35.0

# Wet: MI_<name>_wet, a child of each surface's MI_<name> that overrides what rain changes.
# Ground and roofs go dark and glossy (water in the texture's pores), walls only a little. Every
# level gets a Weather actor (C++) that blends between the two live; --rain (with or without
# --night) makes <Area>[Night]Rain, soaked, with the wet ones in its slots and denser haze.
RAIN = "--rain" in ARGS
if RAIN:
    MAP_NAME += "Rain"
    MAP += "Rain"
WET_SURFACES = {"road": {"Brightness": 0.5, "Min Roughness": 0.03, "Max Roughness": 0.18, "Normal Intensity": 0.5},
                "slate": {"Brightness": 0.6, "Min Roughness": 0.05, "Max Roughness": 0.3},
                "pavement": {"Brightness": 0.6, "Min Roughness": 0.08, "Max Roughness": 0.3},
                "render": {"Brightness": 0.85, "Roughness Scale": 0.75},
                "brick": {"Brightness": 0.7, "Roughness Scale": 0.5},
                "puddle": {"Water": 1.0}}
# Flat stand-ins that get wet: MI_<name> of M_Flat (so their colour and roughness can blend).
WET_FLAT = {"pavement": (0.55, 0.1), "kerb": (0.55, 0.15), "yard": (0.5, 0.12), "roof_flat": (0.6, 0.08),
            "fascia": (0.9, 0.3)}                                  # colour scale, roughness
LAMP_LUMENS = 4000.0
LAMP_KELVIN = 4000.0
LAMP_GLOW = 60.0               # the lens's emissive, against night exposure
WINDOWS_LIT = 0.35             # share of windows lit at night
WINDOW_GLOW = 3.0              # their emissive (warm, behind curtains)
NIGHT_EV = 3.0                 # night exposure, EV100: a lamp-lit street, exposed like a photo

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
        # Car paint also goes on the skeletal car when a parked one is nicked (StrangeCar swaps it over).
        skel = name.startswith("carpaint_")
        if (mat.get_editor_property("used_with_nanite") and mat.get_editor_property("used_with_instanced_static_meshes")
                and (not skel or mat.get_editor_property("used_with_skeletal_mesh"))):
            continue
        mat.set_editor_property("used_with_nanite", True)
        mat.set_editor_property("used_with_instanced_static_meshes", True)
        if skel:
            mat.set_editor_property("used_with_skeletal_mesh", True)
        mel.recompile_material(mat)
        unreal.EditorAssetLibrary.save_loaded_asset(mat)


def clear_spot(pos, yaw):
    """The nearest bit of ground to pos with nothing within a metre and a half (bins, poles, hedges, walls,
    trees, cars): the door's step has the neighbours' wheelie bins and a lamp post right by it, and a
    player standing between them has the camera against a bin (and 2.5 m behind, where the follow camera
    sits, must be clear too). Looks along yaw (out from the door)."""
    pts = [(o["pos"][0], o["pos"][1], 150.0) for k in ("lamps", "trees", "furniture", "garden_walls") for o in AREA_DATA.get(k, [])]
    pts += [(o["pos"][0], o["pos"][1], 280.0) for o in AREA_DATA.get("parked", [])]
    if os.path.exists(MESH_JSON):       # the wheelie bins and hedges are kit parts, not in the data
        with open(MESH_JSON) as f:
            index = json.load(f)
        pts += [(x, y, 150.0) for x, y in index.get("poles", [])]
        pts += [(l["pos"][0], l["pos"][1], 150.0) for l in index.get("lamps", [])]     # the generated ones too
        for g in index.get("grids", []):
            with open(os.path.join(os.path.dirname(MESH_JSON), g)) as f:
                for i in json.load(f)["instances"]:
                    if i["part"].startswith(("st_bin", "st_hedge", "st_pier", "st_railing")) and math.dist(i["t"][:2], pos[:2]) < 800:
                        pts.append((i["t"][0], i["t"][1], 150.0))
    # Not in the road, and as near the kerb as it can be: the follow camera sits behind the player and
    # backs into the house wall if there's no room, so the more pavement behind him the better.
    roads = [(r["points"], r["width_cm"] / 2.0 + 20.0) for r in AREA_DATA.get("roads", [])
             if any(math.dist(q, pos[:2]) < 3000 for q in r["points"])]

    def beyond_kerb(x, y):
        """How far (cm) outside the nearest road's kerb; negative in the road."""
        best = 1e9
        for pl, half in roads:
            for (ax, ay), (bx, by) in zip(pl, pl[1:]):
                dx, dy = bx - ax, by - ay
                t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / ((dx * dx + dy * dy) or 1.0)))
                best = min(best, math.dist((x, y), (ax + t * dx, ay + t * dy)) - half)
        return best

    fx, fy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    best = None
    for a in range(0, 301, 25):           # out from the door
        for s in range(-500, 501, 25):    # along the street
            x, y = pos[0] + fx * a - fy * s, pos[1] + fy * a + fx * s
            kerb = beyond_kerb(x, y)
            cx, cy = x - fx * 250.0, y - fy * 250.0      # where the camera sits behind the player
            if (kerb >= 0.0 and all(math.dist((x, y), (px, py)) >= r for px, py, r in pts)
                    and all(math.dist((cx, cy), (px, py)) >= 120.0 for px, py, r in pts)):
                score = kerb + 0.3 * math.hypot(a, s)
                if best is None or score < best[0]:
                    best = (score, x, y, math.hypot(a, s), kerb)
    if best is None:
        return pos
    log(f"start moved {best[3] / 100:.1f} m to clear ground, {best[4]:.0f} cm from the kerb")
    return [round(best[1], 1), round(best[2], 1), pos[2]]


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


def localise(mi):
    """A Fab import's instance whose master is engine content without our flags (the glTF
    importer's M_Default): point it at a copy in /Game/Fab/Materials, which flag_master can save."""
    parent = mi.get_editor_property("parent")
    if not isinstance(parent, unreal.Material) or parent.get_path_name().startswith("/Game/") or \
            (parent.get_editor_property("used_with_nanite") and parent.get_editor_property("used_with_instanced_static_meshes")):
        return
    path = f"/Game/Fab/Materials/{parent.get_name()}_flagged"
    copy = unreal.load_asset(path) if unreal.EditorAssetLibrary.does_asset_exist(path) else \
        unreal.EditorAssetLibrary.duplicate_asset(parent.get_path_name(), path)
    unreal.MaterialEditingLibrary.set_material_instance_parent(mi, copy)
    unreal.EditorAssetLibrary.save_loaded_asset(mi)


def flag_instance_meshes():
    """The instances that name a mesh of their own (Megascans kerbs, Fab cars): Nanite on, and
    their materials flagged."""
    with open(MESH_JSON) as f:
        data = json.load(f)
    paths = {p.split("__")[0] if "=" in p else p
             for p in data.get("parts") or [i["part"] for i in data["instances"]] if p.startswith("/")}
    for p in paths:
        mesh = unreal.load_asset(p)
        if mesh is None:
            unreal.log_warning(f"make_area_level: no {p}")
            continue
        meshes = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
        nanite = meshes.get_nanite_settings(mesh)
        if not nanite.enabled:
            nanite.enabled = True
            meshes.set_nanite_settings(mesh, nanite, True)
            log(f"Nanite on for {p}: {'saved' if unreal.EditorAssetLibrary.save_loaded_asset(mesh, False) else 'NOT SAVED'}")
        for sm in mesh.get_editor_property("static_materials"):
            if sm.material_interface:
                if isinstance(sm.material_interface, unreal.MaterialInstance):
                    localise(sm.material_interface)
                    cap_textures(sm.material_interface)
                flag_master(sm.material_interface)

def make_surfaces():
    """MI_<name> for each of SURFACES: the Megascans instance, tiled to its real size (the area
    meshes' UVs are in metres). Flags the Megascans master for Nanite and instancing, and caps
    the textures at MAX_TEXTURE. Road and pavement go on M_Ground instead, with the Megascans
    textures and the Fab instance's settings."""
    ground = make_ground_material()
    mel = unreal.MaterialEditingLibrary
    for name, (src, metres, params) in SURFACES.items():
        parent = unreal.load_asset(src)
        if parent is None:
            unreal.log_warning(f"make_area_level: no {src}: {name} stays flat")
            continue
        cap_textures(parent)
        flag_master(parent)
        if name in GROUND_MODES:
            fab = {p: mel.get_material_instance_scalar_parameter_value(parent, p) for p in GROUND_FAB_PARAMS}
            log(f"{name}: Fab settings {fab}")
            instance(f"MI_{name}", ground, {"Tiling": 1.0 / metres, "Mode": GROUND_MODES[name], **fab, **params},
                     textures=scan_textures(src.replace("/Materials/MI_", "/Textures/T_") + "_8K"))
        else:
            instance(f"MI_{name}", parent, {"Tiling": 1.0 / metres, **params})


# Road and pavement (M_Ground): the Megascans asphalt or concrete, sampled in the meshes' road
# frame (build_area.py's along_roads: U along the road, V across, metres), and drawn over it:
# Mode 1, the pavement's flags, by the road's pattern (V's hundreds: 600 x 600, 450 x 450,
# 600 x 450 half-bond) from the kerb out, each a shade different, now and then a newer one or a
# block of them dug up and tarmacked over, with dark joints and worn arrises; Mode 0, the road's
# patching, saw-cut squares and trench reinstatements square to the road, each sealed round
# with bitumen. Out picks what's returned: 0 colour, 1 tangent-space normal, 2 (roughness, AO).
GROUND_MODES = {"road": 0.0, "pavement": 1.0}
GROUND_FAB_PARAMS = ("Brightness", "Min Roughness", "Max Roughness", "Normal Intensity")
GROUND_HLSL = """
struct G {
    // Not the usual frac(sin()) hash: on the GPU it came out nearly constant for these inputs.
    float h(float2 i) { float3 p = frac(i.xyx * 0.1031); p += dot(p, p.yzx + 33.33); return frac((p.x + p.y) * p.z); }
    float n(float2 p) {
        float2 i = floor(p);
        float2 f = frac(p);
        f = f * f * (3 - 2 * f);
        return lerp(lerp(h(i), h(i + float2(1, 0)), f.x), lerp(h(i + float2(0, 1)), h(i + float2(1, 1)), f.x), f.y);
    }
    // A road patch in cell i of a run along the road (cells of Len m): (box SDF, its hash), or 1e3 if none.
    float2 cut(float2 uv, float len, float odds, float2 hx, float2 hy, float spread, float salt) {
        float i = floor(uv.x / len);
        if (h(float2(i, salt)) > odds) return float2(1e3, 0);
        float2 c = float2((i + 0.2 + 0.6 * h(float2(i, salt + 1))) * len, (h(float2(i, salt + 2)) - 0.5) * spread);
        float2 r = float2(lerp(hx.x, hx.y, h(float2(i, salt + 3))), lerp(hy.x, hy.y, h(float2(i, salt + 4))));
        float2 q = abs(uv - c) - r;
        return float2(max(q.x, q.y), h(float2(i, salt + 5)));
    }
};
G g;
float3 c = C * Bright * (Mode > 0.5 ? 0.85 : 0.55);        // the scan's asphalt is paler than our streets'
float3 nt = lerp(float3(0, 0, 1), T, NInt);
float rough = lerp(RMin, RMax, R.g);
float ao = R.r;
float w = max(fwidth(UV.x) + fwidth(UV.y), 1e-4);
if (Mode > 0.5) {
    float k = round(UV.y / 100);
    float2 p = float2(UV.x, UV.y - 100 * k);
    float2 size = k < 0.5 ? float2(0.6, 0.6) : k < 1.5 ? float2(0.45, 0.45) : float2(0.6, 0.45);
    float row = floor(p.y / size.y);
    p.x += k > 1.5 ? frac(row * 0.5) * size.x : 0;
    float2 id = floor(p / size);
    float2 f = p - id * size;
    float2 e = min(f, size - f);
    float edge = min(e.x, e.y);
    float joint = 1 - smoothstep(0.004 - 0.5 * w, 0.004 + 0.5 * w, edge);
    float hs = g.h(id + k * 17.3);
    float hn = g.h(id * 1.7 + 3.1);
    c = lerp(dot(c, float3(0.3, 0.59, 0.11)).xxx, c, 0.35) * (0.93 + 0.12 * hs);
    if (hn > 0.95) c = c * 1.15 + 0.01;
    if (g.h(floor(id / float2(3, 2)) + k + 9.1) > 0.985) {
        c = float3(0.075, 0.073, 0.07) * (0.8 + 0.4 * g.n(p * 3)) * Bright;
        rough = lerp(0.7, RMax, 0.3);
        joint = 0;
    } else {
        float bevel = (1 - smoothstep(0, 0.015, edge)) * 0.6;
        float2 out2 = e.x < e.y ? float2(sign(f.x - 0.5 * size.x), 0) : float2(0, sign(f.y - 0.5 * size.y));
        nt.xy += out2 * bevel + (float2(hs, hn) - 0.5) * 0.05;
    }
    c *= 1 - 0.12 * saturate(1 - p.y / 0.35) * g.n(p * 2 + 5);
    c *= 1 - 0.6 * joint;
    ao *= 1 - 0.5 * joint;
    rough = lerp(rough, 1, joint);
} else {
    float2 a = g.cut(UV, 9, 0.45, float2(0.5, 1.6), float2(0.4, 1.1), 5, 1.3);
    float2 b = g.cut(UV + float2(4.5, 0), 23, 0.3, float2(1.5, 4), float2(0.7, 1.8), 4, 7.7);
    float2 t = g.cut(UV, 60, 0.35, float2(6, 18), float2(0.25, 0.35), 5, 3.3);
    float2 d = a.x < b.x ? a : b;
    d = d.x < t.x ? d : t;
    float lum = dot(c, float3(0.3, 0.59, 0.11));
    float v = abs(abs(UV.y) - 1.5);                       // from the middle of each lane
    c *= 1 + 0.07 * (1 - smoothstep(0.1, 0.35, abs(v - 0.8))) - 0.08 * (1 - smoothstep(0.15, 0.5, v)) * g.n(UV * float2(0.5, 4));
    if (d.x < 0) {                                         // newer and blacker, or old and washed out
        c = d.y > 0.4 ? lerp(lum.xxx, c, 0.6) * 0.55 : lerp(lum.xxx, c, 0.4) * 1.12;
        rough = lerp(rough, d.y > 0.4 ? 0.5 : 0.85, 0.5);
    }
    float seal = 1 - smoothstep(0.06 - w, 0.06 + w, abs(d.x + 0.03 * (g.n(UV * 6) - 0.5)));
    c = lerp(c, float3(0.01, 0.01, 0.01) * Bright, seal * 0.85);
    rough = lerp(rough, 0.65, seal);
}
return Out < 0.5 ? c : Out < 1.5 ? normalize(nt) : float3(rough, ao, 0);
"""


def sampler(mat, name, tex, x, y):
    """A texture sample parameter of tex, with the sampler type its compression wants."""
    s = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionTextureSampleParameter2D, x, y)
    s.set_editor_property("parameter_name", name)
    s.set_editor_property("texture", tex)
    cs = tex.get_editor_property("compression_settings")
    s.set_editor_property("sampler_type",
        unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL if cs == unreal.TextureCompressionSettings.TC_NORMALMAP else
        unreal.MaterialSamplerType.SAMPLERTYPE_MASKS if cs == unreal.TextureCompressionSettings.TC_MASKS else
        unreal.MaterialSamplerType.SAMPLERTYPE_COLOR if tex.get_editor_property("srgb") else
        unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
    return s


def make_ground_material():
    """M_Ground (see GROUND_HLSL), its graph made afresh each time."""
    path = f"{MATERIALS}/M_Ground"
    mel = unreal.MaterialEditingLibrary
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        mat = unreal.load_asset(path)
        mel.delete_all_material_expressions(mat)
    else:
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset("M_Ground", MATERIALS, unreal.Material,
                                                                      unreal.MaterialFactoryNew())

    def scalar(name, default, x, y):
        p = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, x, y)
        p.set_editor_property("parameter_name", name)
        p.set_editor_property("default_value", default)
        return p

    uv = mel.create_material_expression(mat, unreal.MaterialExpressionTextureCoordinate, -1500, 0)
    tiled = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -1300, 0)
    mel.connect_material_expressions(uv, "", tiled, "A")
    mel.connect_material_expressions(scalar("Tiling", 0.5, -1500, 100), "", tiled, "B")
    tex = scan_textures(f"{FAB}/Asphalt_Road_tiggcjdo/Raw/tiggcjdo_tier_0/Textures/T_tiggcjdo_8K")
    samples = {}
    for i, (k, t) in enumerate(tex.items()):
        samples[k] = sampler(mat, k, t, -1100, -300 + 300 * i)
        mel.connect_material_expressions(tiled, "", samples[k], "UVs")
    pins = {"Mode": scalar("Mode", 0.0, -900, 400), "Bright": scalar("Brightness", 1.0, -900, 450),
            "RMin": scalar("Min Roughness", 0.0, -900, 500), "RMax": scalar("Max Roughness", 1.0, -900, 550),
            "NInt": scalar("Normal Intensity", 1.0, -900, 600)}
    outs = []
    for j, prop in enumerate((unreal.MaterialProperty.MP_BASE_COLOR, unreal.MaterialProperty.MP_NORMAL, None)):
        code = custom(mat, GROUND_HLSL, unreal.CustomMaterialOutputType.CMOT_FLOAT3,
                      ("UV", "C", "T", "R", *pins, "Out"), -600, -300 + 350 * j)
        mel.connect_material_expressions(uv, "", code, "UV")
        mel.connect_material_expressions(samples["B"], "RGB", code, "C")
        mel.connect_material_expressions(samples["N"], "RGB", code, "T")
        mel.connect_material_expressions(samples["ORM"], "RGB", code, "R")
        for pin, p in pins.items():
            mel.connect_material_expressions(p, "", code, pin)
        out = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -800, -300 + 350 * j)
        out.set_editor_property("r", float(j))
        mel.connect_material_expressions(out, "", code, "Out")
        if prop:
            mel.connect_material_property(code, "", prop)
        outs.append(code)
    mask = mel.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -300, 400)
    mask.set_editor_property("r", True)
    mask.set_editor_property("g", False)
    mask.set_editor_property("b", False)
    mask.set_editor_property("a", False)
    mel.connect_material_expressions(outs[2], "", mask, "")
    mel.connect_material_property(mask, "", unreal.MaterialProperty.MP_ROUGHNESS)
    ao = mel.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -300, 500)
    for ch, on in zip("rgba", (False, True, False, False)):
        ao.set_editor_property(ch, on)
    mel.connect_material_expressions(outs[2], "", ao, "")
    mel.connect_material_property(ao, "", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    mat.set_editor_property("used_with_nanite", True)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def make_sky_material():
    """M_OvercastSky: unlit, marked as sky (so the real-time sky light captures it), horizon to
    zenith; MI_OvercastSky sets the colours, so they can change without rebuilding the graph."""
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    mel = unreal.MaterialEditingLibrary
    path = f"{MATERIALS}/M_OvercastSky"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        # Made before the mask was fixed (it passed x and y too, tinting the sky by direction).
        if any(isinstance(e, unreal.MaterialExpressionComponentMask) and e.get_editor_property("r")
               for e in mel.get_material_expressions(unreal.load_asset(path))):
            unreal.EditorAssetLibrary.delete_asset(path)
    if not unreal.EditorAssetLibrary.does_asset_exist(path):
        mat = tools.create_asset("M_OvercastSky", MATERIALS, unreal.Material, unreal.MaterialFactoryNew())
        mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
        mat.set_editor_property("two_sided", True)
        mat.set_editor_property("is_sky", True)
        cam = mel.create_material_expression(mat, unreal.MaterialExpressionCameraVectorWS, -900, 0)
        up = mel.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -750, 0)
        for ch in "rga":
            up.set_editor_property(ch, False)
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
    name = "MI_NightSky" if NIGHT else "MI_OvercastSky"
    mpath = f"{MATERIALS}/{name}"
    mi = unreal.load_asset(mpath) if unreal.EditorAssetLibrary.does_asset_exist(mpath) else \
        tools.create_asset(name, MATERIALS, unreal.MaterialInstanceConstant,
                           unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, unreal.load_asset(path))
    mel.set_material_instance_vector_parameter_value(mi, "Horizon", unreal.LinearColor(*SKY_HORIZON, 1.0))
    mel.set_material_instance_vector_parameter_value(mi, "Zenith", unreal.LinearColor(*SKY_ZENITH, 1.0))
    mel.set_material_instance_scalar_parameter_value(mi, "Brightness", SKY_BRIGHTNESS)
    mel.update_material_instance(mi)
    unreal.EditorAssetLibrary.save_loaded_asset(mi)
    return mi

def make_hdri_sky():
    """M_HdriSky with MI_HdriSky: the day's overcast sky photographed (tools/ue/fetch_sky.py's
    HDRI, imported as the cubemap T_Sky), unlit and marked as sky like M_OvercastSky, at the
    brightness that lights the street as the old gradient did. None if it hasn't been fetched."""
    meta = os.path.join(PROJECT, "Saved", "Sky", "sky.json")
    if not os.path.exists(meta):
        unreal.log_warning("make_area_level: no HDRI sky (run tools/ue/fetch_sky.py): using the gradient")
        return None
    with open(meta) as f:
        sky = json.load(f)
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    mel = unreal.MaterialEditingLibrary
    tex_path = f"{MATERIALS}/Textures/T_Sky"
    if not unreal.EditorAssetLibrary.does_asset_exist(tex_path):
        task = unreal.AssetImportTask()
        task.set_editor_property("filename", os.path.join(PROJECT, "Saved", "Sky", sky["file"]))
        task.set_editor_property("destination_path", f"{MATERIALS}/Textures")
        task.set_editor_property("destination_name", "T_Sky")
        task.set_editor_property("automated", True)
        task.set_editor_property("save", True)
        tools.import_asset_tasks([task])
    path = f"{MATERIALS}/M_HdriSky"
    if not unreal.EditorAssetLibrary.does_asset_exist(path):
        mat = tools.create_asset("M_HdriSky", MATERIALS, unreal.Material, unreal.MaterialFactoryNew())
        mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
        mat.set_editor_property("two_sided", True)
        mat.set_editor_property("is_sky", True)
        cam = mel.create_material_expression(mat, unreal.MaterialExpressionCameraVectorWS, -900, 0)
        neg = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -750, 0)
        neg.set_editor_property("const_b", -1.0)     # the camera vector points back at the eye
        mel.connect_material_expressions(cam, "", neg, "A")
        tex = mel.create_material_expression(mat, unreal.MaterialExpressionTextureSampleParameterCube, -550, 0)
        tex.set_editor_property("parameter_name", "Sky")
        tex.set_editor_property("texture", unreal.load_asset(tex_path))
        mel.connect_material_expressions(neg, "", tex, "UVs")
        b = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -300, 200)
        b.set_editor_property("parameter_name", "Brightness")
        out = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -100, 0)
        mel.connect_material_expressions(tex, "RGB", out, "A")
        mel.connect_material_expressions(b, "", out, "B")
        mel.connect_material_property(out, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
        mel.recompile_material(mat)
        unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return instance("MI_HdriSky", unreal.load_asset(path), {"Brightness": sky["brightness"]})


WORLD_MPC = "/Game/World/MPC_World"     # the World agent's: Lamps, Windows, Night (Source/StrangeTime/World/SkyCycle.cpp)


def world_param(mat, name, x, y):
    """A node reading MPC_World's scalar `name`, which the sky cycle sets live."""
    node = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionCollectionParameter, x, y)
    node.set_editor_property("collection", unreal.load_asset(WORLD_MPC))
    node.set_editor_property("parameter_name", name)
    return node


def fresh_material(name):
    """MATERIALS/<name>: made, or emptied so its graph is made again from here."""
    path = f"{MATERIALS}/{name}"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        mat = unreal.load_asset(path)
        unreal.MaterialEditingLibrary.delete_all_material_expressions(mat)
        return mat
    return unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, MATERIALS, unreal.Material, unreal.MaterialFactoryNew())


def make_glow_material():
    """M_lamp_glow_on: the lamp lens, as lit as MPC_World's Lamps says (0 by day, 1 at night), so it
    can be in every level: the sky cycle switches it with the lamps' lights."""
    mel = unreal.MaterialEditingLibrary
    mat = fresh_material("M_lamp_glow_on")
    c = mel.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -500, 0)
    c.set_editor_property("constant", unreal.LinearColor(1.0, 0.9, 0.78, 1.0))
    k = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -300, 0)
    k.set_editor_property("const_b", LAMP_GLOW)
    mel.connect_material_expressions(c, "", k, "A")
    on = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -100, 0)
    mel.connect_material_expressions(k, "", on, "A")
    mel.connect_material_expressions(world_param(mat, "Lamps", -300, 150), "", on, "B")
    mel.connect_material_property(on, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mat.set_editor_property("used_with_nanite", True)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def make_signs_material():
    """M_<SIGNS>: the sign atlas build_area.py draws from the road data (Saved/Area/<SIGNS>.png),
    imported afresh each time as T_<SIGNS>."""
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", os.path.join(PROJECT, "Saved", "Area", f"{SIGNS}.png"))
    task.set_editor_property("destination_path", f"{MATERIALS}/Textures")
    task.set_editor_property("destination_name", f"T_{SIGNS}")
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("automated", True)
    task.set_editor_property("save", True)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    tex = unreal.load_asset(f"{MATERIALS}/Textures/T_{SIGNS}")
    tex.set_editor_property("never_stream", True)       # else the lettering comes and goes with the texture pool
    unreal.EditorAssetLibrary.save_loaded_asset(tex)
    path = f"{MATERIALS}/M_{SIGNS}"
    mel = unreal.MaterialEditingLibrary
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        mat = unreal.load_asset(path)
        mel.delete_all_material_expressions(mat)
    else:
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(f"M_{SIGNS}", MATERIALS, unreal.Material,
                                                                      unreal.MaterialFactoryNew())
    s = mel.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -400, 0)
    s.set_editor_property("texture", tex)
    mel.connect_material_property(s, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    r = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -400, 300)
    r.set_editor_property("r", 0.4)
    mel.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mat.set_editor_property("used_with_nanite", True)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)


def instance(name, parent, scalars={}, vectors={}, textures={}):
    """MATERIALS/<name>, a material instance of parent with these parameters (made or updated)."""
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    mel = unreal.MaterialEditingLibrary
    path = f"{MATERIALS}/{name}"
    mi = unreal.load_asset(path) if unreal.EditorAssetLibrary.does_asset_exist(path) else \
        tools.create_asset(name, MATERIALS, unreal.MaterialInstanceConstant,
                           unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, parent)
    mel.clear_all_material_instance_parameters(mi)     # none left over from an older parent
    for k, v in scalars.items():
        mel.set_material_instance_scalar_parameter_value(mi, k, v)
    for k, v in vectors.items():
        mel.set_material_instance_vector_parameter_value(mi, k, unreal.LinearColor(*v, 1.0))
    for k, v in textures.items():
        mel.set_material_instance_texture_parameter_value(mi, k, v)
    mel.update_material_instance(mi)
    unreal.EditorAssetLibrary.save_loaded_asset(mi)
    return mi


def sync_code(path, hlsl):
    """Load a material made earlier and bring its Custom node's HLSL up to date with the script's."""
    mat = unreal.load_asset(path)
    for e in unreal.MaterialEditingLibrary.get_material_expressions(mat):
        if isinstance(e, unreal.MaterialExpressionCustom) and e.get_editor_property("code") != hlsl:
            e.set_editor_property("code", hlsl)
            unreal.MaterialEditingLibrary.recompile_material(mat)
            unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def make_flat_surfaces():
    """M_Flat (a colour and a roughness, as parameters) and MI_<name> of it for WET_FLAT, which
    the meshes use over M_<name>, so the weather can blend them."""
    path = f"{MATERIALS}/M_Flat"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        mat = unreal.load_asset(path)
    else:
        mel = unreal.MaterialEditingLibrary
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset("M_Flat", MATERIALS, unreal.Material,
                                                                      unreal.MaterialFactoryNew())
        c = mel.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -300, 0)
        c.set_editor_property("parameter_name", "Colour")
        mel.connect_material_property(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
        r = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -300, 200)
        r.set_editor_property("parameter_name", "Roughness")
        mel.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
        mat.set_editor_property("used_with_nanite", True)
        mat.set_editor_property("used_with_instanced_static_meshes", True)
        mel.recompile_material(mat)
        unreal.EditorAssetLibrary.save_loaded_asset(mat)
    for k in WET_FLAT:
        if k not in SURFACES:       # a real surface's MI_<name> is make_surfaces'
            colour, rough = MATS[k]
            instance(f"MI_{k}", mat, {"Roughness": rough}, {"Colour": colour})


# Walls from Megascans scans, on one master (M_Scan): laid from world position (cm) along the
# face, so courses stay level from house to house and the kit's parts (which have no UVs) get
# it too; the normal map is turned to world space with the same axes. Brick is Max's Brick Wall
# Worn (2 x 1 m) at UK size (75 mm courses, so 2.5 x 1.25 m); render is the chipped plaster,
# calmed (Pompey's is kept painted), in the house paints build_area.py picks (render_<n>).
# The street's grime is in the material too: damp at the foot with a ragged top, streaks run
# down from up high, and big faint blotches. "Brightness" and "Roughness Scale" are what rain
# changes.
SCAN_TEX = {"brick": f"{FAB}/Brick_Wall_Worn_sexkaitb/Raw/sexkaitb_tier_0/Textures/T_sexkaitb_8K",
            "render": f"{FAB}/Chipped_Painted_Plaster_uljkcbpew/Raw/uljkcbpew_tier_0/Textures/T_uljkcbpew_8K"}
SCANS = {"brick": (250.0, {}),
         "render": (200.0, {"Saturation": 0.25, "Contrast": 0.45, "Mean": 0.62, "Grime": 1.35, "Runs": 1.0})}   # width (cm), params
# build_area.py's RENDER_PAINTS, in order: white, cream, magnolia, pale grey, pale blue, sage, primrose.
RENDER_PAINTS = [(0.64, 0.63, 0.6), (0.65, 0.55, 0.36), (0.6, 0.47, 0.39), (0.4, 0.42, 0.45),
                 (0.36, 0.47, 0.62), (0.39, 0.51, 0.35), (0.68, 0.56, 0.24)]     # all well under white, or noon burns them out
SCAN_UV_HLSL = """
float2 a = normalize(float2(-N.y, N.x) + float2(1e-4, 0));
float2 w = abs(N.z) > 0.7 ? Pos.xy : float2(dot(Pos.xy, a), -Pos.z);
return w / Size;
"""
SCAN_NORMAL_HLSL = """
float2 a = normalize(float2(-N.y, N.x) + float2(1e-4, 0));
float3 t = abs(N.z) > 0.7 ? float3(1, 0, 0) : float3(a, 0);
float3 b = abs(N.z) > 0.7 ? float3(0, 1, 0) : float3(0, 0, -1);
return normalize(t * T.x + b * T.y + N * T.z);
"""
SCAN_COLOUR_HLSL = """
struct G {
    float h(float2 i) { return frac(sin(dot(i, float2(127.1, 311.7))) * 43758.5453); }
    float n(float2 p) {
        float2 i = floor(p);
        float2 f = frac(p);
        f = f * f * (3 - 2 * f);
        return lerp(lerp(h(i), h(i + float2(1, 0)), f.x), lerp(h(i + float2(0, 1)), h(i + float2(1, 1)), f.x), f.y);
    }
};
G g;
float3 c = C;
c = lerp(dot(c, float3(0.3, 0.59, 0.11)).xxx, c, Sat);
c = lerp(Mean.xxx, c, Contrast) * Tint * Bright;
float2 a = normalize(float2(-N.y, N.x) + float2(1e-4, 0));
float s = abs(N.z) > 0.7 ? Pos.x : dot(Pos.xy, a);
float z = Pos.z - Ground;
float damp = saturate(1.3 - z / (45 + 50 * g.n(float2(s / 70, 3.7))));
float streak = smoothstep(0.6, 0.95, g.n(float2(s / 30, z / 450))) * g.n(float2(s / 300, 7.1)) * saturate(z / 200);
float blot = g.n(float2(s, z) / 380 + 11.3);
c *= 1 - Grime * saturate(0.45 * damp + 0.35 * streak + 0.3 * blot);
// Rain's dirty runs under the sills: build_area.py's sit 99 cm up and every storey (about 285) above that.
float under = saturate((frac((z - 90) / 285) - 0.78) / 0.22);
c *= 1 - Runs * 0.35 * under * smoothstep(0.5, 0.8, g.n(float2(s / 6, z / 90)));
return lerp(c, c * float3(0.8, 0.86, 0.72), Grime * damp * 0.6);
"""


# Paintwork and stone trim, on their flat colours: weathered from world position like the walls, so no two
# doors or shopfronts are the same flat colour. Sun-bleached here and there, street dirt splashed up from the
# foot, runs down from above, chips along the bottom; dirt is rough, clean gloss isn't. RGB, and A the roughness.
WORN = [f"paint_{k}" for k in DOOR_PAINT] + ["stone"]
WORN_HLSL = """
struct G {
    float h(float2 i) { float3 p = frac(i.xyx * 0.1031); p += dot(p, p.yzx + 33.33); return frac((p.x + p.y) * p.z); }
    float n(float2 p) {
        float2 i = floor(p);
        float2 f = frac(p);
        f = f * f * (3 - 2 * f);
        return lerp(lerp(h(i), h(i + float2(1, 0)), f.x), lerp(h(i + float2(0, 1)), h(i + float2(1, 1)), f.x), f.y);
    }
};
G g;
float2 a = normalize(float2(-N.y, N.x) + float2(1e-4, 0));
bool flat_ = abs(N.z) > 0.7;
float s = (flat_ ? Pos.x : dot(Pos.xy, a)) + 5000;
float z = flat_ ? Pos.y + 5000 : Pos.z - Ground;
float lum = dot(C, float3(0.3, 0.59, 0.11));
float fade = g.n(float2(s, z) / 140) * 0.6 + g.n(float2(s, z) / 23) * 0.4;
float3 c = lerp(C, lerp(lum.xxx, C, 0.7) * 1.25 + 0.012, saturate(fade * 1.5 - 0.4));
c *= 0.9 + 0.2 * g.n(float2(s / 1.6, z / 40));                                 // brush marks
float foot = flat_ ? 0 : saturate(1.15 - z / (25 + 45 * g.n(float2(s / 25, 3.7))));
float run = smoothstep(0.55, 0.9, g.n(float2(s / 7, z / 260))) * (0.4 + 0.6 * g.n(float2(s / 90, 7.1)));
float dirt = saturate(0.65 * foot + 0.4 * run + 0.25 * g.n(float2(s, z) / 60 + 11.3) + (N.z > 0.7 ? 0.35 : 0) + (N.z < -0.7 ? 0.3 : 0));
c = lerp(c, float3(0.055, 0.05, 0.043), dirt * 0.62);
float chip = step(0.87 - 0.13 * foot, g.n(float2(s, z) / 2.3) * 0.6 + g.n(float2(s, z) / 9 + 3) * 0.4);
c = lerp(c, float3(0.2, 0.17, 0.13), chip * 0.7);
return float4(c, lerp(Rough, 0.85, saturate(dirt + 0.35 * fade + chip)));
"""


def make_worn_paint(ground):
    """M_<name> for each of WORN: WORN_HLSL over its MATS colour and roughness."""
    mel = unreal.MaterialEditingLibrary
    for name in WORN:
        colour, rough = MATS[name]
        mat = fresh_material(f"M_{name}")
        code = custom(mat, WORN_HLSL, unreal.CustomMaterialOutputType.CMOT_FLOAT4, ("Pos", "N", "C", "Rough", "Ground"), -500, 0)
        for cls, pin, y in ((unreal.MaterialExpressionWorldPosition, "Pos", 0), (unreal.MaterialExpressionVertexNormalWS, "N", 100)):
            mel.connect_material_expressions(mel.create_material_expression(mat, cls, -800, y), "", code, pin)
        c = mel.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -800, 200)
        c.set_editor_property("constant", unreal.LinearColor(*colour, 1.0))
        mel.connect_material_expressions(c, "", code, "C")
        for pin, v, y in (("Rough", rough, 300), ("Ground", ground, 400)):
            r = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -800, y)
            r.set_editor_property("r", v)
            mel.connect_material_expressions(r, "", code, pin)
        for prop, channels, y in ((unreal.MaterialProperty.MP_BASE_COLOR, "rgb", 0), (unreal.MaterialProperty.MP_ROUGHNESS, "a", 200)):
            mask = mel.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -200, y)
            for ch in "rgba":
                mask.set_editor_property(ch, ch in channels)
            mel.connect_material_expressions(code, "", mask, "")
            mel.connect_material_property(mask, "", prop)
        mat.set_editor_property("used_with_nanite", True)
        mat.set_editor_property("used_with_instanced_static_meshes", True)
        mel.recompile_material(mat)
        log(f"{name}: {'saved' if unreal.EditorAssetLibrary.save_loaded_asset(mat) else 'NOT SAVED'}")


def custom(mat, hlsl, out, names, x, y):
    mel = unreal.MaterialEditingLibrary
    code = mel.create_material_expression(mat, unreal.MaterialExpressionCustom, x, y)
    code.set_editor_property("code", hlsl)
    code.set_editor_property("output_type", out)
    ins = []
    for n in names:
        i = unreal.CustomInput()
        i.set_editor_property("input_name", n)
        ins.append(i)
    code.set_editor_property("inputs", ins)
    return code


def scan_textures(base):
    """A Megascans surface's B, N and ORM textures (base: their path up to _B), capped at MAX_TEXTURE."""
    out = {}
    for k in ("B", "N", "ORM"):
        tex = unreal.load_asset(f"{base}_{k}")
        if tex.get_editor_property("max_texture_size") != MAX_TEXTURE:
            tex.set_editor_property("max_texture_size", MAX_TEXTURE)
            unreal.EditorAssetLibrary.save_loaded_asset(tex)
        out[k] = tex
    return out


def make_scan_material():
    path = f"{MATERIALS}/M_Scan"
    mel = unreal.MaterialEditingLibrary
    if unreal.EditorAssetLibrary.does_asset_exist(path):      # its graph is made afresh each time
        mat = unreal.load_asset(path)
        mel.delete_all_material_expressions(mat)
    else:
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset("M_Scan", MATERIALS, unreal.Material,
                                                                      unreal.MaterialFactoryNew())
    mat.set_editor_property("tangent_space_normal", False)

    def param(cls, name, default, x, y):
        p = mel.create_material_expression(mat, cls, x, y)
        p.set_editor_property("parameter_name", name)
        p.set_editor_property("default_value", default)
        return p

    def scalar(name, default, x, y):
        return param(unreal.MaterialExpressionScalarParameter, name, default, x, y)

    pos = mel.create_material_expression(mat, unreal.MaterialExpressionWorldPosition, -1500, 0)
    nrm = mel.create_material_expression(mat, unreal.MaterialExpressionVertexNormalWS, -1500, 100)
    size = mel.create_material_expression(mat, unreal.MaterialExpressionAppendVector, -1300, 250)
    mel.connect_material_expressions(scalar("Size X", 200.0, -1500, 200), "", size, "A")
    mel.connect_material_expressions(scalar("Size Y", 200.0, -1500, 300), "", size, "B")
    uv = custom(mat, SCAN_UV_HLSL, unreal.CustomMaterialOutputType.CMOT_FLOAT2, ("Pos", "N", "Size"), -1100, 100)
    mel.connect_material_expressions(pos, "", uv, "Pos")
    mel.connect_material_expressions(nrm, "", uv, "N")
    mel.connect_material_expressions(size, "", uv, "Size")
    samples = {}
    for i, (k, tex) in enumerate(scan_textures(SCAN_TEX["brick"]).items()):
        s = sampler(mat, k, tex, -800, -300 + 300 * i)
        mel.connect_material_expressions(uv, "", s, "UVs")
        samples[k] = s
    colour = custom(mat, SCAN_COLOUR_HLSL, unreal.CustomMaterialOutputType.CMOT_FLOAT3,
                    ("C", "Pos", "N", "Tint", "Sat", "Contrast", "Mean", "Bright", "Ground", "Grime", "Runs"), -400, -300)
    mel.connect_material_expressions(samples["B"], "RGB", colour, "C")
    mel.connect_material_expressions(pos, "", colour, "Pos")
    mel.connect_material_expressions(nrm, "", colour, "N")
    mel.connect_material_expressions(param(unreal.MaterialExpressionVectorParameter, "Tint",
                                           unreal.LinearColor(1, 1, 1, 1), -700, -700), "", colour, "Tint")
    for j, (pin, name, default) in enumerate((("Sat", "Saturation", 1.0), ("Contrast", "Contrast", 1.0),
                                              ("Mean", "Mean", 0.5), ("Bright", "Brightness", 1.0),
                                              ("Ground", "Ground", 0.0), ("Grime", "Grime", 1.0),
                                              ("Runs", "Runs", 0.0))):
        mel.connect_material_expressions(scalar(name, default, -700, -650 + 50 * j), "", colour, pin)
    mel.connect_material_property(colour, "", unreal.MaterialProperty.MP_BASE_COLOR)
    wn = custom(mat, SCAN_NORMAL_HLSL, unreal.CustomMaterialOutputType.CMOT_FLOAT3, ("N", "T"), -400, 0)
    mel.connect_material_expressions(nrm, "", wn, "N")
    mel.connect_material_expressions(samples["N"], "RGB", wn, "T")
    mel.connect_material_property(wn, "", unreal.MaterialProperty.MP_NORMAL)
    rough = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -300, 300)
    mel.connect_material_expressions(samples["ORM"], "G", rough, "A")
    mel.connect_material_expressions(scalar("Roughness Scale", 1.0, -500, 400), "", rough, "B")
    mel.connect_material_property(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.connect_material_property(samples["ORM"], "R", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    mat.set_editor_property("used_with_nanite", True)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def make_scans(ground):
    """MI_brick, MI_render and MI_render_<n> (one per house paint) of M_Scan."""
    mat = make_scan_material()
    for name, (width, params) in SCANS.items():
        tex = scan_textures(SCAN_TEX[name])
        b = tex["B"]
        height = width * b.blueprint_get_size_y() / b.blueprint_get_size_x()
        scalars = {"Size X": width, "Size Y": height, "Ground": ground, "Brightness": 1.0,
                   "Roughness Scale": 1.0, **params}
        variants = [(name, (1.0, 1.0, 1.0))]
        if name == "render":
            variants += [(f"render_{i}", c) for i, c in enumerate(RENDER_PAINTS)]
        for v, tint in variants:
            instance(f"MI_{v}", mat, scalars, {"Tint": tint}, tex)


# Up-and-over garage doors (build_area.py's garage_door_<n>): painted steel with vertical ribs
# every 8 cm (in the normal, from world position along the face) and rust creeping up from the
# bottom edge. GARAGE_PAINTS are sRGB, in build_area.py's order.
GARAGE_PAINTS = [(0.85, 0.85, 0.82), (0.16, 0.3, 0.2), (0.35, 0.22, 0.13), (0.2, 0.28, 0.42), (0.5, 0.51, 0.5)]
GARAGE_HLSL = """
struct G {
    float h(float2 i) { return frac(sin(dot(i, float2(127.1, 311.7))) * 43758.5453); }
    float n(float2 p) {
        float2 i = floor(p);
        float2 f = frac(p);
        f = f * f * (3 - 2 * f);
        return lerp(lerp(h(i), h(i + float2(1, 0)), f.x), lerp(h(i + float2(0, 1)), h(i + float2(1, 1)), f.x), f.y);
    }
};
G g;
float2 a = normalize(float2(-N.y, N.x) + float2(1e-4, 0));
float s = dot(Pos.xy, a);
float z = Pos.z - Ground;
float rib = frac(s / 8);
if (Out > 0.5) return normalize(N + float3(a, 0) * (rib < 0.5 ? 0.35 : -0.35));
float rust = saturate((0.5 - z / 70) + g.n(float2(s / 15, z / 15)) * 0.8 - 0.4) * 1.5;
float3 c = Colour * (0.9 + 0.1 * g.n(float2(s, z) / 40));
return lerp(c, float3(0.14, 0.05, 0.02), saturate(rust));
"""


def make_garage_doors(ground):
    path = f"{MATERIALS}/M_GarageDoor"
    mel = unreal.MaterialEditingLibrary
    if unreal.EditorAssetLibrary.does_asset_exist(path):      # its graph is made afresh each time
        mat = unreal.load_asset(path)
        mel.delete_all_material_expressions(mat)
    else:
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset("M_GarageDoor", MATERIALS, unreal.Material,
                                                                      unreal.MaterialFactoryNew())
    mat.set_editor_property("tangent_space_normal", False)
    pos = mel.create_material_expression(mat, unreal.MaterialExpressionWorldPosition, -900, 0)
    nrm = mel.create_material_expression(mat, unreal.MaterialExpressionVertexNormalWS, -900, 100)
    col = mel.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -900, 200)
    col.set_editor_property("parameter_name", "Colour")
    for i, prop in enumerate((unreal.MaterialProperty.MP_BASE_COLOR, unreal.MaterialProperty.MP_NORMAL)):
        code = custom(mat, GARAGE_HLSL, unreal.CustomMaterialOutputType.CMOT_FLOAT3,
                      ("Pos", "N", "Colour", "Ground", "Out"), -400, 300 * i)
        mel.connect_material_expressions(pos, "", code, "Pos")
        mel.connect_material_expressions(nrm, "", code, "N")
        mel.connect_material_expressions(col, "", code, "Colour")
        for j, (k, v) in enumerate((("Ground", ground), ("Out", float(i)))):
            e = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -700, 300 + 300 * i + 50 * j)
            e.set_editor_property("r", v)
            mel.connect_material_expressions(e, "", code, k)
        if prop == unreal.MaterialProperty.MP_EMISSIVE_COLOR:
            gain = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -300, 900)
            gain.set_editor_property("r", WINDOW_SPILL)
            emit_with_spill(mat, code, gain)
        else:
            mel.connect_material_property(code, "", prop)
    r = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -400, 700)
    r.set_editor_property("r", 0.45)
    mel.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mat.set_editor_property("used_with_nanite", True)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    for i, c in enumerate(GARAGE_PAINTS):
        instance(f"MI_garage_door_{i}", mat, {}, {"Colour": tuple(v ** 2.2 for v in c)})


# Puddles (build_area.py lays them in the gutters): smooth value noise on the ground, 90 cm
# across; a puddle shows where the noise is under its "Water" (0 dry, 1 full), so it grows from
# ragged middles as the street gets wet.
PUDDLE_HLSL = """
float2 p = Pos.xy / 90.0;
float2 i = floor(p);
float2 f = frac(p);
f = f * f * (3 - 2 * f);
float a = frac(sin(dot(i, float2(127.1, 311.7))) * 43758.5453);
float b = frac(sin(dot(i + float2(1, 0), float2(127.1, 311.7))) * 43758.5453);
float c = frac(sin(dot(i + float2(0, 1), float2(127.1, 311.7))) * 43758.5453);
float d = frac(sin(dot(i + float2(1, 1), float2(127.1, 311.7))) * 43758.5453);
return lerp(lerp(a, b, f.x), lerp(c, d, f.x), f.y);
"""


def make_puddle_material():
    """M_Puddle (masked water: dark, mirror-smooth) and MI_puddle, dry, which the meshes use."""
    path = f"{MATERIALS}/M_Puddle"
    mel = unreal.MaterialEditingLibrary
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        mat = sync_code(path, PUDDLE_HLSL)
    else:
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset("M_Puddle", MATERIALS, unreal.Material,
                                                                      unreal.MaterialFactoryNew())
        mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
        c = mel.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -300, -200)
        c.set_editor_property("constant", unreal.LinearColor(0.01, 0.01, 0.011, 1.0))
        mel.connect_material_property(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
        r = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -300, -100)
        r.set_editor_property("r", 0.03)
        mel.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
        code = mel.create_material_expression(mat, unreal.MaterialExpressionCustom, -600, 100)
        code.set_editor_property("code", PUDDLE_HLSL)
        code.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT1)
        pin = unreal.CustomInput()
        pin.set_editor_property("input_name", "Pos")
        code.set_editor_property("inputs", [pin])
        wp = mel.create_material_expression(mat, unreal.MaterialExpressionWorldPosition, -800, 100)
        mel.connect_material_expressions(wp, "", code, "Pos")
        water = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -600, 250)
        water.set_editor_property("parameter_name", "Water")
        full = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -400, 250)
        full.set_editor_property("const_b", 1.25)              # 1: nearly all of the oval
        mel.connect_material_expressions(water, "", full, "A")
        mask = mel.create_material_expression(mat, unreal.MaterialExpressionSubtract, -200, 150)
        mel.connect_material_expressions(full, "", mask, "A")
        mel.connect_material_expressions(code, "", mask, "B")
        mel.connect_material_property(mask, "", unreal.MaterialProperty.MP_OPACITY_MASK)
        mat.set_editor_property("used_with_nanite", True)
        mat.set_editor_property("used_with_instanced_static_meshes", True)
        mel.recompile_material(mat)
        unreal.EditorAssetLibrary.save_loaded_asset(mat)
    instance("MI_puddle", mat, {"Water": 0.0})


def make_wet():
    """MI_<name>_wet for every surface that gets wet: slot name -> wet instance."""
    wet = {}
    paints = {f"render_{i}": WET_SURFACES["render"] for i in range(len(RENDER_PAINTS))}
    for name, params in {**WET_SURFACES, **paints}.items():
        parent = unreal.load_asset(f"{MATERIALS}/MI_{name}") \
            if unreal.EditorAssetLibrary.does_asset_exist(f"{MATERIALS}/MI_{name}") else None
        if parent:
            wet[name] = instance(f"MI_{name}_wet", parent, params)
    for name, (s, rough) in WET_FLAT.items():
        if name not in SURFACES:
            wet[name] = instance(f"MI_{name}_wet", unreal.load_asset(f"{MATERIALS}/MI_{name}"),
                                 {"Roughness": rough}, {"Colour": tuple(c * s for c in MATS[name][0])})
    return wet


# Falling rain's streaks, on the Weather actor's cylinders (UV x round, y down; 20 m tall):
# three layers of columns, each column a drop of random phase falling at 9 m/s.
RAIN_HLSL = """
float r = 0;
for (int i = 0; i < 3; i++) {
    float2 s = float2(90 + 60 * i, 8 + 4 * i);           // columns round, rows down
    float2 p = UV * s;
    float col = floor(p.x);
    float h = frac(sin(col * 12.9898 + i * 78.233) * 43758.5453);
    float y = frac(p.y - Time * 900 * s.y / 2000 + h * 7);
    float x = abs(frac(p.x) - 0.5);
    r += smoothstep(0.04, 0, x) * smoothstep(0, 0.03, y) * smoothstep(0.18, 0.04, y) * (0.5 + 0.5 * h);
}
return saturate(r);
"""
RAIN_OPACITY = 0.35


def make_rain_material():
    """M_Rain: lit translucent streaks (so they catch the lamps and vanish in the dark), their
    opacity times the "Rain" parameter."""
    path = f"{MATERIALS}/M_Rain"
    mel = unreal.MaterialEditingLibrary
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        return sync_code(path, RAIN_HLSL)
    mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset("M_Rain", MATERIALS, unreal.Material,
                                                                  unreal.MaterialFactoryNew())
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    mat.set_editor_property("two_sided", True)
    c = mel.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -300, -200)
    c.set_editor_property("constant", unreal.LinearColor(0.7, 0.72, 0.75, 1.0))
    mel.connect_material_property(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
    code = mel.create_material_expression(mat, unreal.MaterialExpressionCustom, -500, 100)
    code.set_editor_property("code", RAIN_HLSL)
    code.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT1)
    ins = [unreal.CustomInput(), unreal.CustomInput()]
    for i, n in zip(ins, ("UV", "Time")):
        i.set_editor_property("input_name", n)
    code.set_editor_property("inputs", ins)
    uv = mel.create_material_expression(mat, unreal.MaterialExpressionTextureCoordinate, -800, 50)
    tm = mel.create_material_expression(mat, unreal.MaterialExpressionTime, -800, 150)
    mel.connect_material_expressions(uv, "", code, "UV")
    mel.connect_material_expressions(tm, "", code, "Time")
    rain = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -500, 250)
    rain.set_editor_property("parameter_name", "Rain")
    k = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -300, 100)
    mel.connect_material_expressions(code, "", k, "A")
    mel.connect_material_expressions(rain, "", k, "B")
    o = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -150, 100)
    o.set_editor_property("const_b", RAIN_OPACITY)
    mel.connect_material_expressions(k, "", o, "A")
    mel.connect_material_property(o, "", unreal.MaterialProperty.MP_OPACITY)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def wet_level(cells, wet):
    """Put the wet surfaces in the cells' slots (the Weather actor soaks the game; this shows it
    soaked in the editor too)."""
    n = 0
    for actor in cells:
        comp = actor.static_mesh_component
        for slot in [str(s) for s in comp.get_material_slot_names()]:
            if slot in wet:
                comp.set_material_by_name(slot, wet[slot])
                n += 1
    log(f"{n} wet surfaces")


def make_night_glass():
    """M_glass_night: the kit's door glass with some of the rooms lit behind it, warm and a bit
    uneven (picked per instance, so the same door stays lit): MPC_World's Windows says how many,
    its Night how brightly, so it's dark by day."""
    mel = unreal.MaterialEditingLibrary
    mat = fresh_material("M_glass_night")
    base, rough = MATS["glass"]
    c = mel.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -400, -200)
    c.set_editor_property("constant", unreal.LinearColor(*base, 1.0))
    mel.connect_material_property(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
    r = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -400, -100)
    r.set_editor_property("r", rough)
    mel.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
    rnd = mel.create_material_expression(mat, unreal.MaterialExpressionPerInstanceRandom, -700, 100)
    add = mel.create_material_expression(mat, unreal.MaterialExpressionAdd, -550, 100)
    share = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -700, 200)
    share.set_editor_property("const_b", WINDOWS_LIT)
    mel.connect_material_expressions(world_param(mat, "Windows", -900, 200), "", share, "A")
    mel.connect_material_expressions(rnd, "", add, "A")
    mel.connect_material_expressions(share, "", add, "B")
    lit = mel.create_material_expression(mat, unreal.MaterialExpressionFloor, -400, 100)   # 1 for the lit ones
    mel.connect_material_expressions(add, "", lit, "")
    warm = mel.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -400, 250)
    warm.set_editor_property("constant", unreal.LinearColor(1.0, 0.55, 0.25, 1.0))
    k = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -250, 100)
    mel.connect_material_expressions(lit, "", k, "A")
    mel.connect_material_expressions(warm, "", k, "B")
    # Brightness 1.3..2x WINDOW_GLOW by the same random, so the lit ones differ.
    var = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -250, 250)
    var.set_editor_property("const_b", 2.0 * WINDOW_GLOW)
    mel.connect_material_expressions(rnd, "", var, "A")
    out = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -100, 150)
    mel.connect_material_expressions(k, "", out, "A")
    mel.connect_material_expressions(var, "", out, "B")
    glow = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -50, 150)
    mel.connect_material_expressions(out, "", glow, "A")
    mel.connect_material_expressions(world_param(mat, "Night", -250, 400), "", glow, "B")
    mel.connect_material_property(glow, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mat.set_editor_property("used_with_nanite", True)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def light_windows(kits):
    """Windows get M_Window (what's behind them: curtains, nets, blinds), doors M_glass_night's
    lit rooms; both glow as MPC_World's Night and Windows say, so by day they don't."""
    door_glass = make_night_glass()
    if BOX:     # the Walmer Road build's (see main)
        window = unreal.load_asset(f"{MATERIALS}/MI_window")
    else:
        window = instance("MI_window_night" if NIGHT else "MI_window", make_window_material(),
                          {})
    n = 0
    for comp in [c for kit in kits for c in kit.get_components_by_class(unreal.InstancedStaticMeshComponent)]:
        mesh = comp.get_editor_property("static_mesh")
        if not mesh or not mesh.get_name().startswith("Kit_pk_") or \
                "glass" not in [str(s) for s in comp.get_material_slot_names()]:
            continue
        glass = door_glass if "_door_" in mesh.get_name() else window
        if glass:
            comp.set_material_by_name("glass", glass)
            n += comp.get_instance_count()
    log(f"{n} windows and doors with their glass")


# What's behind each window, drawn on its glass (the glass is opaque: a mesh behind it wouldn't
# show), from the kit part's local position (cm: x across, -55..55; z up from the hole's bottom,
# 7..147) and a random per instance: nets, curtains open at the sides (some with nets between),
# a roller blind part way down, vertical blinds, or a dark room. Seen through glass, so dimmed.
# At night the lit ones (the same pick as M_glass_night) glow warm through the fabric.
WINDOW_HLSL = """
float x = abs(P.x) / 55.0;
float z = P.z / 154.0;
float t = frac(R * 91.7);
float h = frac(R * 7.31);
float h2 = frac(R * 13.7);
float fold = 0.8 + 0.2 * sin(P.x * 0.9);
float3 cloth = h < 0.2 ? float3(0.3, 0.04, 0.04) : h < 0.4 ? float3(0.07, 0.13, 0.07) :
               h < 0.6 ? float3(0.42, 0.35, 0.25) : h < 0.8 ? float3(0.08, 0.1, 0.22) : float3(0.25, 0.25, 0.25);
float3 net = float3(0.7, 0.7, 0.67) * (0.85 + 0.15 * sin(P.x * 1.6));
float c = 0;
float3 col = 0;
if (t < 0.25) { c = 1; col = net; }
else if (t < 0.5) {
    if (x > 0.45 + 0.35 * h2) { c = 1; col = cloth * fold; }
    else if (h2 > 0.5) { c = 0.85; col = net; }
}
else if (t < 0.65) { if (z > 1 - (0.15 + 0.7 * h2)) { c = 1; col = float3(0.6, 0.55, 0.45) * (h < 0.5 ? 1 : 0.55); } }
else if (t < 0.75) { c = frac(P.x / 9 + 0.5) < 0.88 ? 1 : 0.3; col = float3(0.6, 0.6, 0.58); }
float lit = Night * floor(R + Lit) * (2 * Glow * R);
// A lamp somewhere up in the room: brighter near the top, dimmer in the corners, a little different each window.
float fall = lerp(0.35, 1.25, saturate(z + 0.25 * h2 - 0.1)) * (1 - 0.4 * saturate(x * x));
float3 glow = lit * fall * float3(1, 0.55, 0.25) * lerp(float3(1, 1, 1), col * 1.4, c);
return Out < 0.5 ? lerp(Base, col * Through, c) : glow;
"""
WINDOW_THROUGH = 0.4           # how much of what's behind shows through the glass by day


def make_window_material():
    mel = unreal.MaterialEditingLibrary
    mat = fresh_material("M_Window")                          # its graph is made afresh each time
    pos = mel.create_material_expression(mat, unreal.MaterialExpressionLocalPosition, -900, 0)
    rnd = mel.create_material_expression(mat, unreal.MaterialExpressionPerInstanceRandom, -900, 100)
    night = world_param(mat, "Night", -900, 200)               # how dark it is: lit rooms glow by this
    lit_share = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -700, 200)
    lit_share.set_editor_property("const_b", WINDOWS_LIT)      # the usual night share, times Windows
    mel.connect_material_expressions(world_param(mat, "Windows", -900, 260), "", lit_share, "A")
    base, rough = MATS["glass"]
    consts = {"Glow": WINDOW_GLOW, "Through": WINDOW_THROUGH}
    for i, prop in enumerate((unreal.MaterialProperty.MP_BASE_COLOR, unreal.MaterialProperty.MP_EMISSIVE_COLOR)):
        code = custom(mat, WINDOW_HLSL, unreal.CustomMaterialOutputType.CMOT_FLOAT3,
                      ("P", "R", "Night", "Base", "Lit", "Glow", "Through", "Out"), -400, 300 * i)
        mel.connect_material_expressions(pos, "", code, "P")
        mel.connect_material_expressions(rnd, "", code, "R")
        mel.connect_material_expressions(night, "", code, "Night")
        mel.connect_material_expressions(lit_share, "", code, "Lit")
        b = mel.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -700, 300 + 300 * i)
        b.set_editor_property("constant", unreal.LinearColor(*base, 1.0))
        mel.connect_material_expressions(b, "", code, "Base")
        for j, (k, v) in enumerate(list(consts.items()) + [("Out", float(i))]):
            e = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -700, 400 + 300 * i + 40 * j)
            e.set_editor_property("r", v)
            mel.connect_material_expressions(e, "", code, k)
        mel.connect_material_property(code, "", prop)
    r = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -400, 700)
    r.set_editor_property("r", rough)
    mel.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mat.set_editor_property("used_with_nanite", True)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


# What's behind a shop's plate glass, drawn on it as rooms: the view ray, carried on past the glass, meets a
# window display just inside, a counter or tables, then the back wall, floor or ceiling. UV is metres
# along the front and up from the pavement, plus 16 x which (build_area.py's inside) along: 0-3 a takeaway's
# counter and menu boards, 4-7 a grocer's shelves, 8-11 goods on show, 12-15 a cafe. A lit shop is
# bright enough to see into by day; Shops says how many are open.
SHOP_HLSL = """
struct S {
    float h(float2 i) { float3 p = frac(i.xyx * 0.1031); p += dot(p, p.yzx + 33.33); return frac((p.x + p.y) * p.z); }
    float3 hue(float r) { float3 k = 0.5 + 0.5 * cos(6.283 * (r + float3(0.0, 0.33, 0.62))); float v = 0.12 + 0.5 * frac(r * 7.7); return v * lerp(dot(k, 0.333).xxx, k, 0.45); }
};
S s;
float which = floor(UV.x / 16 + 0.001);
float2 p = float2(UV.x - 16 * which, UV.y);
float sort = floor(which / 4);
float r = s.h(float2(which, 7));
float3 d = -normalize(V);
float3 q = float3(dot(d.xy, float2(-N.y, N.x)), d.z, max(-dot(d.xy, N.xy), 0.02));
float D = 3.2 + 2 * r, H = 2.6;
float tb = D / q.z;
float tf = q.y < 0 ? -p.y / q.y : 1e3;
float tc = q.y > 0 ? (H - p.y) / q.y : 1e3;
float t = min(tb, min(tf, tc));
float3 a = float3(p, 0) + q * t;
float3 wall = sort < 0.5 ? float3(0.62, 0.6, 0.55) : sort < 1.5 ? float3(0.6, 0.6, 0.58) : sort < 2.5 ?
              lerp(float3(0.6, 0.56, 0.5), float3(0.3, 0.38, 0.4), step(0.5, r)) : lerp(float3(0.42, 0.24, 0.15), float3(0.2, 0.3, 0.24), step(0.5, r));
float3 c;
float glow = 0;
if (t == tb) {
    c = wall;
    if (sort < 0.5) {                                                   // menu boards over the counter
        float2 b = float2(frac(a.x / 0.95), a.y);
        if (a.y > 1.65 && a.y < 2.25 && b.x > 0.04 && b.x < 0.96) {
            float2 m = floor(float2(a.x / 0.03, a.y / 0.03));           // lines of small print under a heading
            float text = step(fmod(m.y, 2), 0.5) * step(frac(b.x * 2), 0.35 + 0.5 * s.h(float2(floor(b.x * 2) + 9 * floor(a.x / 0.95), m.y))) * step(0.3, s.h(m));
            c = a.y > 2.13 ? s.hue(r) + 0.15 : lerp(0.05, 0.45, text);
            glow = 0.3;
        }
    } else if (sort < 2.5) {                                            // shelves
        float2 u = float2(sort < 1.5 ? 0.13 : 0.3, sort < 1.5 ? 0.36 : 0.5);
        float2 i = floor(a.xy / u), f = frac(a.xy / u);
        float full = 0.45 + 0.45 * s.h(i + which);
        c = f.y < 0.07 ? float3(0.5, 0.48, 0.44) : f.y < full && f.x > 0.08 && a.y < 2.1 ? s.hue(s.h(i + 3.7)) : wall * 0.55;
    } else {                                                            // pictures
        float2 i = floor(a.xy / float2(1.1, 3)), f = float2(frac(a.x / 1.1) * 1.1, a.y);
        if (f.x > 0.25 && f.x < 0.8 && f.y > 1.3 && f.y < 2.0) c = s.hue(s.h(i + which)) * 0.8;
        if (a.y < 1.0) c = wall * 0.5;
    }
} else if (t == tf) {
    float2 i = floor(a.xz / 0.45);
    c = sort < 1.5 ? float3(0.34, 0.33, 0.31) * (0.9 + 0.2 * s.h(i)) : float3(0.24, 0.15, 0.09) * (0.8 + 0.3 * s.h(floor(float2(a.x / 0.14, 3))));
} else {
    float2 f = frac(float2(a.x / 1.8, a.z / 1.5) + 0.3);
    c = float3(0.6, 0.6, 0.58);
    if (f.x > 0.2 && f.x < 0.8 && f.y > 0.4 && f.y < 0.62) { c = 1; glow = 4; }
}
float dep = a.z;
// The counter, or tables and chairs, part way back.
float zm = sort < 0.5 ? 1.7 : 1.3;
float3 b = float3(p, 0) + q * (zm / q.z);
if (zm / q.z < t && b.y > 0) {
    if (sort < 0.5 && b.y < 1.05) { c = b.y > 0.98 ? float3(0.5, 0.5, 0.5) : lerp(float3(0.3, 0.28, 0.25), s.hue(r), 0.4); dep = zm; glow = 0; }
    if (sort > 2.5) {
        float x = frac(b.x / 1.6) * 1.6;
        if ((b.y < 0.76 && b.y > 0.71 && x < 0.8) || (b.y < 0.72 && abs(x - 0.4) < 0.03) || (b.y < 0.9 && abs(x - 1.15) < 0.2 && (b.y > 0.45 || abs(abs(x - 1.15) - 0.18) < 0.02)))
        { c = float3(0.16, 0.09, 0.05); dep = zm; glow = 0; }
        float2 lamp = float2(x - 0.4, b.y - 1.85);
        if (dot(lamp, lamp) < 0.012) { c = float3(1, 0.75, 0.45); glow = 4; dep = zm; }
    }
}
// The window display: goods on a low shelf just inside.
float3 g = float3(p, 0) + q * (0.35 / q.z);
if (sort > 0.5 && sort < 2.5) {
    float wide = sort < 1.5 ? 0.24 : 0.42;
    float i = floor(g.x / wide), f = abs(frac(g.x / wide) - 0.5);
    float tall = 0.62 + (sort < 1.5 ? 0.22 : 0.65) * s.h(float2(i, which));
    float round_ = s.h(float2(i, which + 40)) > 0.5 ? 0.42 : 0.42 - 0.3 * saturate((g.y - 0.62) / max(tall - 0.62, 0.05));
    if (g.y < 0.62) { c = float3(0.45, 0.42, 0.38); dep = 0.35; glow = 0; }
    else if (g.y < tall && f < round_) { c = s.hue(s.h(float2(i, which + 9))) * 1.1; dep = 0.35; glow = 0; }
}
// Now and then a poster or a price card stuck to the glass itself.
float2 pi = floor(p / float2(0.7, 3)), pf = float2(frac(p.x / 0.7) * 0.7, p.y);
float poster = s.h(pi + which * 5.3);
if (poster > 0.9 && pf.x > 0.12 && pf.x < 0.54 && pf.y > 1.0 && pf.y < 1.6) {
    c = lerp(float3(0.5, 0.49, 0.46), s.hue(frac(poster * 37)), step(pf.y, 1.35) * step(0.18, pf.x) * step(pf.x, 0.48));
    dep = 0; glow = 0;
}
float food = sort < 0.5 || sort > 2.5;                                  // takeaways and pubs keep going at night
float open = step(r, Shops * (1.15 + 1.5 * food * Night));
float window = exp(-0.9 * dep);                                         // daylight reaching in
float lights = open * 0.075 * pow(42.7, Night) * (1 + glow);                // in steps with the exposure, or dusk burns it out
return c * (lights + 0.16 * window * (1 - Night)) * (0.75 + 0.25 * exp(-0.4 * dep));
"""

SHOP_SPILL = 8.0
WINDOW_SPILL = 6.0


def emit_with_spill(mat, code, gain):
    """code as mat's emissive, but gain times brighter to Lumen: its surface cache takes the "ray traced" side of
    the quality switch, so lit glass throws more light on the street than the camera sees in it. No lamps, no cost."""
    mel = unreal.MaterialEditingLibrary
    lit = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -200, 400)
    mel.connect_material_expressions(code, "", lit, "A")
    mel.connect_material_expressions(gain, "", lit, "B")
    switch = mel.create_material_expression(mat, unreal.MaterialExpressionRayTracingQualitySwitch, -50, 200)
    mel.connect_material_expressions(code, "", switch, "Normal")
    mel.connect_material_expressions(lit, "", switch, "RayTraced")
    mel.connect_material_property(switch, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)


def make_shop_glass():
    """M_shopglass: SHOP_HLSL as the glow of a dark, glossy pane, so the street still reflects in it."""
    mel = unreal.MaterialEditingLibrary
    mat = fresh_material("M_shopglass")
    code = custom(mat, SHOP_HLSL, unreal.CustomMaterialOutputType.CMOT_FLOAT3, ("UV", "V", "N", "Shops", "Night"), -400, 200)
    for cls, name, y in ((unreal.MaterialExpressionTextureCoordinate, "UV", 100), (unreal.MaterialExpressionCameraVectorWS, "V", 200),
                         (unreal.MaterialExpressionVertexNormalWS, "N", 300)):
        mel.connect_material_expressions(mel.create_material_expression(mat, cls, -800, y), "", code, name)
    mel.connect_material_expressions(world_param(mat, "Shops", -800, 400), "", code, "Shops")
    mel.connect_material_expressions(world_param(mat, "Night", -800, 500), "", code, "Night")
    # The shop's light on the pavement: SHOP_SPILL times brighter to Lumen after dark, the same by day.
    one = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -500, 600)
    one.set_editor_property("r", 1.0)
    spill = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -500, 700)
    spill.set_editor_property("r", SHOP_SPILL)
    gain = mel.create_material_expression(mat, unreal.MaterialExpressionLinearInterpolate, -300, 600)
    mel.connect_material_expressions(one, "", gain, "A")
    mel.connect_material_expressions(spill, "", gain, "B")
    mel.connect_material_expressions(world_param(mat, "Night", -500, 800), "", gain, "Alpha")
    emit_with_spill(mat, code, gain)
    base, rough = MATS["glass"]
    c = mel.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -400, -200)
    c.set_editor_property("constant", unreal.LinearColor(*base, 1.0))
    mel.connect_material_property(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
    r = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -400, -100)
    r.set_editor_property("r", rough)
    mel.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mat.set_editor_property("used_with_nanite", True)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)


def place_lamp_lights():
    """A spot light under each lamp head (pointing down, no shadows: shadowed lights would cost
    more than the street). The sky cycle (World/SkyCycle.cpp) finds them, as every spot light in
    the level, and turns them on at dusk."""
    with open(MESH_JSON) as f:     # the data's lamps plus build_area.py's gap-fillers
        lamps = json.load(f)["lamps"]
    for i, l in enumerate(lamps):
        x, y, z = l["pos"]
        a = math.radians(l["yaw"])
        light = spawn(unreal.SpotLight, (x + 90.0 * math.cos(a), y + 90.0 * math.sin(a), z + 505.0), (-90.0, 0.0, 0.0),
                      f"Lamp_{i}")
        c = light.get_component_by_class(unreal.SpotLightComponent)
        c.set_mobility(unreal.ComponentMobility.MOVABLE)
        c.set_editor_property("intensity_units", unreal.LightUnits.LUMENS)
        c.set_editor_property("intensity", LAMP_LUMENS)
        c.set_editor_property("use_temperature", True)
        c.set_editor_property("temperature", LAMP_KELVIN)
        c.set_editor_property("outer_cone_angle", 80.0)
        c.set_editor_property("inner_cone_angle", 55.0)
        c.set_editor_property("attenuation_radius", 2200.0)
        c.set_editor_property("source_radius", 20.0)
        c.set_editor_property("cast_shadows", False)
        light.set_editor_property("tags", ["StreetLamp"])
    log(f"{len(lamps)} lamp lights")


def light_lenses(actors):
    """The lens slot of each lamp head: M_lamp_glow_on, lit as MPC_World's Lamps says."""
    glow = make_glow_material()
    for actor in actors:
        comp = actor.static_mesh_component
        if "lamp_glow" in [str(n) for n in comp.get_material_slot_names()]:
            comp.set_material_by_name("lamp_glow", glow)


def light_lamps(meshes, actors):
    """The night level's lamps: lights, lit lenses, and the exposure pinned for a lamp-lit street."""
    place_lamp_lights()
    light_lenses(actors)
    # Exposure pinned (auto exposure would lift the night into a green dusk): manual, with no
    # physical camera, so the compensation is the exposure in stops off EV100 0.
    ppv = spawn(unreal.PostProcessVolume, label="NightExposure")
    ppv.set_editor_property("unbound", True)
    s = ppv.get_editor_property("settings")
    s.set_editor_property("override_auto_exposure_method", True)
    s.set_editor_property("auto_exposure_method", unreal.AutoExposureMethod.AEM_MANUAL)
    s.set_editor_property("override_auto_exposure_apply_physical_camera_exposure", True)
    s.set_editor_property("auto_exposure_apply_physical_camera_exposure", False)
    s.set_editor_property("override_auto_exposure_bias", True)
    s.set_editor_property("auto_exposure_bias", -NIGHT_EV)
    ppv.set_editor_property("settings", s)
    log("night exposure pinned")


def always(actor):
    """In a World Partition level: keep actor loaded wherever the player is (sky, sun, weather,
    the starts), not streamed with its cell."""
    if BOX:
        actor.set_editor_property("is_spatially_loaded", False)
    return actor


def spawn(cls, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), label=None):
    """Spawn an actor at loc (cm) with rot (pitch, yaw, roll in degrees)."""
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    actor = actors.spawn_actor_from_class(cls, unreal.Vector(*loc), unreal.Rotator(pitch=rot[0], yaw=rot[1], roll=rot[2]))
    if label:
        actor.set_actor_label(label)
    return actor


def main():
    if "--materials" in ARGS:      # just the live ones (lens, windows, door and shop glass, the ground): every level already using them follows
        make_glow_material()
        make_night_glass()
        make_window_material()
        make_ground_material()
        make_shop_glass()
        make_worn_paint(AREA_DATA["pave_h_cm"])
        flag_instance_meshes()
        return
    if not os.path.exists(MESH_JSON):
        unreal.log_error(f"make_area_level: {MESH_JSON} is missing: run tools/ue/build_area.py --area {AREA}")
        return
    with open(MESH_JSON) as f:
        view = json.load(f)["view"]

    ground = AREA_DATA["pave_h_cm"]
    if BOX and unreal.EditorAssetLibrary.does_asset_exist(f"{MATERIALS}/MI_window"):
        # The shared materials are the Walmer Road build's (it runs with the Unreal lock): a box
        # area only loads them, so it can build headless (-nullrhi) without the lock. Its own
        # sign atlas is its own.
        if not (VARIANT and unreal.EditorAssetLibrary.does_asset_exist(f"{MATERIALS}/M_{SIGNS}")):
            make_signs_material()
        make_shop_glass()        # only box areas have shopfronts
        wet = {p.split(".")[0].split("/")[-1][3:-4]: unreal.load_asset(p)
               for p in unreal.EditorAssetLibrary.list_assets(MATERIALS, recursive=False)
               if p.split(".")[0].split("/")[-1].startswith("MI_") and p.split(".")[0].endswith("_wet")}
        sky_mat = unreal.load_asset(f"{MATERIALS}/MI_HdriSky") \
            if unreal.EditorAssetLibrary.does_asset_exist(f"{MATERIALS}/MI_HdriSky") else unreal.load_asset(f"{MATERIALS}/M_OvercastSky")
    else:
        make_materials()
        make_worn_paint(ground)
        make_surfaces()
        make_flat_surfaces()
        make_scans(ground)
        make_garage_doors(ground)
        make_signs_material()
        make_puddle_material()
        wet = make_wet()
        sky_mat = (None if NIGHT else make_hdri_sky()) or make_sky_material()
        flag_instance_meshes()

    if BOX and (NIGHT or RAIN):
        unreal.log_error("make_area_level: a box area has only the day level (the World agent's day/night is live)")
        return

    # The level: emptied if it's there (deleting a map in use fails), else made. A World Partition
    # level is deleted and made afresh instead: its actors are in packages of their own, which
    # only load with their cells, so they can't all be emptied from here.
    levels = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    if BOX:
        for p in (f"/Game/__ExternalActors__{MAP[5:]}", f"/Game/__ExternalObjects__{MAP[5:]}"):
            if unreal.EditorAssetLibrary.does_directory_exist(p):
                unreal.EditorAssetLibrary.delete_directory(p)
        for p in (MAP, f"{MAP}_HLODLayer_Instanced", f"{MAP}_HLODLayer_Merged"):
            if unreal.EditorAssetLibrary.does_asset_exist(p):
                unreal.EditorAssetLibrary.delete_asset(p)
        if not levels.new_level(MAP, True):
            unreal.log_error(f"make_area_level: couldn't create {MAP}")
            return
    elif unreal.EditorAssetLibrary.does_asset_exist(MAP):
        if not levels.load_level(MAP):
            unreal.log_error(f"make_area_level: couldn't open {MAP}")
            return
        actors.destroy_actors(actors.get_all_level_actors())
    elif not levels.new_level(MAP):
        unreal.log_error(f"make_area_level: couldn't create {MAP}")
        return

    # The meshes: always rebuilt, so they match the data (the night level reuses the day's).
    if BOX:
        meshes = []         # built a streaming cell at a time, below
    elif NIGHT:
        meshes = [unreal.load_asset(p) for p in unreal.EditorAssetLibrary.list_assets(MESHES, recursive=False)]
    else:
        if unreal.EditorAssetLibrary.does_directory_exist(MESHES):
            unreal.EditorAssetLibrary.delete_directory(MESHES)
        meshes = unreal.AreaMeshLibrary.build_area_meshes(MESH_JSON, MESHES, MATERIALS)
        for m in meshes:
            unreal.EditorAssetLibrary.save_loaded_asset(m)
    if not meshes and not BOX:
        unreal.log_error("make_area_level: no meshes built")
        return
    log(f"{len(meshes)} meshes in {MESHES}")

    # The house kit's parts, rebuilt the same way.
    if not NIGHT and unreal.EditorAssetLibrary.does_directory_exist(KIT):
        unreal.EditorAssetLibrary.delete_directory(KIT)
    for m in [] if NIGHT else unreal.AreaMeshLibrary.build_area_meshes(KIT_JSON, KIT, MATERIALS):
        unreal.EditorAssetLibrary.save_loaded_asset(m)

    # Overcast: the sky dome lights the scene through the sky light; the sun only adds a little
    # soft modelling. No SkyAtmosphere or volumetric clouds (the clouds cost 1.4 ms on the 2060).
    sun = always(spawn(unreal.DirectionalLight, (0, 0, 5000), (-SUN_ELEVATION, -90.0, 0.0), "Sun"))
    sun_c = sun.get_component_by_class(unreal.DirectionalLightComponent)
    sun_c.set_mobility(unreal.ComponentMobility.MOVABLE)
    sun_c.set_editor_property("intensity", SUN_LUX)
    sun_c.set_editor_property("light_source_angle", SUN_ANGLE)
    dome = always(spawn(unreal.StaticMeshActor, label="SkyDome"))
    dome_c = dome.static_mesh_component
    dome_c.set_static_mesh(unreal.load_asset("/Engine/EngineSky/SM_SkySphere"))
    dome_c.set_material(0, sky_mat)
    dome_c.set_editor_property("cast_shadow", False)
    r = dome_c.static_mesh.get_bounds().sphere_radius
    k = 300000.0 / r     # 3 km
    dome.set_actor_scale3d(unreal.Vector(k, k, k))
    sky = always(spawn(unreal.SkyLight, (0, 0, 2000), label="SkyLight"))
    sky_c = sky.get_component_by_class(unreal.SkyLightComponent)
    sky_c.set_mobility(unreal.ComponentMobility.MOVABLE)
    sky_c.set_editor_property("real_time_capture", True)
    fog = always(spawn(unreal.ExponentialHeightFog, label="Fog"))
    fog_c = fog.get_component_by_class(unreal.ExponentialHeightFogComponent)
    fog_c.set_editor_property("fog_inscattering_luminance", unreal.LinearColor(*(c * SKY_BRIGHTNESS * 0.3 for c in SKY_HORIZON), 1.0))
    fog_c.set_editor_property("fog_density", 0.06 if RAIN else 0.03)
    cells = []
    for m in meshes:
        actor = spawn(unreal.StaticMeshActor, label=m.get_name())
        actor.static_mesh_component.set_static_mesh(m)
        cells.append(actor)
    if NIGHT:
        light_lamps(meshes, cells)
    if RAIN:
        wet_level(cells, wet)
    if BOX:
        # A streaming cell at a time: its mesh cells (each inside it), and a Kit actor holding the
        # instances standing in it, so World Partition streams the lot together.
        with open(MESH_JSON) as f:
            index = json.load(f)
        grids, grid = index["grids"], index["grid_cm"]
        if unreal.EditorAssetLibrary.does_directory_exist(MESHES):
            unreal.EditorAssetLibrary.delete_directory(MESHES)
        kits, n = [], 0
        for g in grids:
            path = os.path.join(os.path.dirname(MESH_JSON), g)
            for m in unreal.AreaMeshLibrary.build_area_meshes(path, MESHES, MATERIALS):
                unreal.EditorAssetLibrary.save_loaded_asset(m)
                actor = spawn(unreal.StaticMeshActor, label=m.get_name())
                actor.static_mesh_component.set_static_mesh(m)
                light_lenses([actor])
                meshes.append(m)
            # The actor goes in the middle of its streaming cell: World Partition files an actor by where
            # it is (its bounds, which for instanced meshes are the mesh's, at the actor), so one left at
            # the origin streamed in there and its windows, doors and cars never appeared in their cell.
            gx, gy = (int(v) for v in os.path.splitext(os.path.basename(g))[0].split("_")[1:])
            kit = spawn(unreal.StaticMeshActor, ((gx + 0.5) * grid, (gy + 0.5) * grid, 0.0),
                        label=f"Kit_{gx}_{gy}")
            n += unreal.AreaMeshLibrary.add_kit_instances(kit, path, KIT)
            kits.append(kit)
        log(f"{len(meshes)} meshes in {MESHES}, {n} kit parts in {len(kits)} streaming cells")
    else:
        kit = spawn(unreal.StaticMeshActor, label="Kit")
        log(f"{unreal.AreaMeshLibrary.add_kit_instances(kit, MESH_JSON, KIT)} kit parts")
        kits = [kit]
    light_windows(kits)
    if not NIGHT:
        place_lamp_lights()      # the sky cycle lights them at dusk (a night level has its own, in light_lamps)
        if not BOX:
            light_lenses(cells)  # a box area's cells have theirs already
    weather = always(spawn(unreal.Weather, label="Weather"))
    weather.set_editor_property("wet", list(wet.values()))
    weather.set_editor_property("wetness", 1.0 if RAIN else 0.0)
    weather.set_editor_property("rain_material", make_rain_material())
    weather.set_editor_property("rain", 1.0 if RAIN else 0.0)

    always(spawn(unreal.PlayerStart, tuple(view["pos"]), (0.0, view["yaw"], 0.0), "BenchView"))
    # The story's starts (export_area.py's STARTS), found by their tag: Neil_Start, Napier_2B.
    for st in AREA_DATA.get("starts", []):
        st["pos"] = clear_spot(st["pos"], st["yaw"])
        start = always(spawn(unreal.PlayerStart, tuple(st["pos"]), (0.0, st["yaw"], 0.0), st["name"]))
        start.set_editor_property("player_start_tag", st["name"])

    if levels.save_current_level():
        log(f"saved {MAP}")
    else:
        unreal.log_error(f"make_area_level: couldn't save {MAP}")


try:
    main()
finally:
    if "--stay" not in ARGS:
        unreal.SystemLibrary.quit_editor()
