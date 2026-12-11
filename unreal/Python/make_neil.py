"""Builds Neil, the player, as a MetaHuman: Epic's Orlando preset in Epic's free Techwear Outfit
(from Fab, in /Game/Fab/MetaHuman), built with the optimised pipeline to /Game/Characters/Neil.
With --kane, builds Kane instead: a copy of Neil's character, so the same face and body
(STORY.md), in the same outfit with a red jacket, to /Game/Characters/Kane.
With --cop=<Preset> (e.g. --cop=Bruce), builds a police officer instead: that Epic preset's face (never
Neil's: Kane has Neil's face "and nobody else", STORY.md), the same outfit in navy with black boots, to
/Game/Characters/Police/Cop<Preset>. Pass --rig --textures the first time for each.
Run headless, like make_area_level.py.
Pass --rig --textures the first time (Neil): auto-rigging and the skin textures are Epic cloud services.
"""
import re
import unreal

PRESET = "/MetaHumanCharacter/Optional/Presets/Orlando.Orlando"
OUTFIT = "/Game/Fab/MetaHuman/WI_OA_techwearOutfit"
QUALITY = unreal.MetaHumanQualityLevel.LOW     # he's seen from behind at 3 m: cards for hair, small textures

def rgb(r, g, b):
    return unreal.LinearColor(r, g, b, 1.0)

BEIGE, DENIM, RED = rgb(0.42, 0.33, 0.21), rgb(0.06, 0.09, 0.16), rgb(0.45, 0.03, 0.02)
DARK, BLACK, WHITE = rgb(0.05, 0.05, 0.06), rgb(0.02, 0.02, 0.025), rgb(0.7, 0.7, 0.68)
# The Techwear Outfit's colour parameters: a jacket over trousers, with trainers.
COLOURS = {
    "Neil": {"JacketBodyColor": BEIGE, "JacketYokeColor": BEIGE, "JacketCuffsColor": BEIGE,
             "JacketTrimColor": DARK, "PantsPrimaryColor": DENIM, "PantsCuffsColor": DENIM,
             "ShoesPrimaryColor": WHITE, "ShoesSecondaryColor": DARK},
    "Kane": {"JacketBodyColor": RED, "JacketYokeColor": RED, "JacketCuffsColor": RED,
             "JacketTrimColor": BLACK, "PantsPrimaryColor": BLACK, "PantsCuffsColor": BLACK,
             "ShoesPrimaryColor": BLACK, "ShoesSecondaryColor": WHITE},
}

args = unreal.SystemLibrary.get_command_line()
COP = re.search(r"--cop=(\w+)", args)
WHO = "Cop" + COP.group(1) if COP else "Kane" if "--kane" in args else "Neil"
BUILD_DIR = "/Game/Characters/Police" if COP else "/Game/Characters"
ASSET = "%s/%s/%s" % (BUILD_DIR, WHO, WHO)
SOURCE = ("/MetaHumanCharacter/Optional/Presets/" + COP.group(1) if COP
          else PRESET if WHO == "Neil" else "/Game/Characters/Neil/Neil")   # Kane has Neil's face
if COP:
    NAVY, BOOTS = rgb(0.025, 0.04, 0.11), rgb(0.01, 0.01, 0.012)
    COLOURS[WHO] = {"JacketBodyColor": NAVY, "JacketYokeColor": NAVY, "JacketCuffsColor": NAVY,
                    "JacketTrimColor": DARK, "PantsPrimaryColor": NAVY, "PantsCuffsColor": NAVY,
                    "ShoesPrimaryColor": BOOTS, "ShoesSecondaryColor": BOOTS}

eal = unreal.EditorAssetLibrary
mh = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)

character = eal.load_asset(ASSET) if eal.does_asset_exist(ASSET) else eal.duplicate_asset(SOURCE, ASSET)
if not mh.try_add_object_to_edit(character):
    raise RuntimeError("%s is open for editing somewhere else" % WHO)
try:
    if "--rig" in args:                     # once: Epic's cloud fits a face rig to the preset
        req = unreal.MetaHumanCharacterAutoRiggingRequestParams()
        req.blocking, req.report_progress = True, False
        req.rig_type = unreal.MetaHumanRigType.JOINTS_ONLY
        mh.request_auto_rigging(character, req)
    if "--textures" in args:                # once: and makes his skin textures
        req = unreal.MetaHumanCharacterTextureRequestParams()
        req.blocking, req.report_progress = True, False
        mh.request_texture_sources(character, req)

    mh.assemble_for_preview(character=character)
    coll = mh.get_preview_collection(character)     # the built one: its instance has the outfit's parameters
    outfit = next((k for k in coll.get_all_item_keys() if str(coll.get_item_slot_name(k)) == "Outfits"
                   and str(coll.get_item_display_name(k)) == "OA_techwearOutfit"), None)
    if outfit is None:
        outfit = coll.try_add_item_from_wardrobe_item("Outfits", eal.load_asset(OUTFIT))
    coll.default_instance.set_single_slot_selection("Outfits", outfit)
    mh.on_edit_preview_collection(character)
    mh.assemble_for_preview(character=character)    # again, so the outfit's parameters exist

    coll = mh.get_preview_collection(character)
    inst = coll.default_instance
    for key in coll.get_all_item_keys():
        print("%s: item" % WHO.upper(), coll.get_item_slot_name(key), coll.get_item_display_name(key))
        if str(coll.get_item_slot_name(key)) != "Outfits":
            continue
        params = inst.get_instance_parameters(item_path=unreal.MetaHumanPaletteItemPath(item_key=key))
        for p in params:
            if str(p.name) in COLOURS[WHO]:
                p.set_color(value=COLOURS[WHO][str(p.name)])
                print("%s: %s set" % (WHO.upper(), p.name))
    mh.on_edit_preview_collection(character)

    p = unreal.MetaHumanCharacterEditorBuildParameters()
    p.pipeline_type = unreal.MetaHumanDefaultPipelineType.OPTIMIZED
    p.pipeline_quality = QUALITY
    p.absolute_build_path = BUILD_DIR
    p.common_folder_path = "/Game/Characters/MetaHumanCommon"   # not Kellan's: Bridge owns that one
    p.enable_wardrobe_item_validation = False
    try:
        mh.build_meta_human(character=character, params=p)
    except RuntimeError as e:   # copying Epic's face control rigs logs "cannot break link" errors; the build is fine
        print("%s: build complained:" % WHO.upper(), str(e).splitlines()[0])
finally:
    if mh.is_object_added_for_editing(character):
        mh.remove_object_to_edit(character)
unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
print("%s: built:" % WHO.upper(), eal.list_assets(BUILD_DIR + "/" + WHO, recursive=False))
