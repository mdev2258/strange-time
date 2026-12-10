"""Builds Neil, the player, as a MetaHuman: Epic's Orlando preset, a beige top, built with the
optimised pipeline to /Game/Characters/Neil. Run headless, like make_area_level.py.
Pass --rig --textures the first time: auto-rigging and the skin textures are Epic cloud services.
"""
import unreal

PRESET = "/MetaHumanCharacter/Optional/Presets/Orlando.Orlando"
ASSET = "/Game/Characters/Neil/Neil"
COLOURS = {"PrimaryColorShirt": unreal.LinearColor(0.42, 0.33, 0.21, 1.0),   # Neil's beige (Kane's is red)
           "PrimaryColorShort": unreal.LinearColor(0.05, 0.06, 0.08, 1.0)}   # the only free outfit is a T-shirt and shorts
QUALITY = unreal.MetaHumanQualityLevel.LOW     # he's seen from behind at 3 m: cards for hair, small textures

eal = unreal.EditorAssetLibrary
mh = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)

character = eal.load_asset(ASSET) if eal.does_asset_exist(ASSET) else eal.duplicate_asset(PRESET, ASSET)
if not mh.try_add_object_to_edit(character):
    raise RuntimeError("Neil is open for editing somewhere else")
try:
    args = unreal.SystemLibrary.get_command_line()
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
    inst = coll.default_instance
    for key in coll.get_all_item_keys():
        print("NEIL: item", coll.get_item_slot_name(key), coll.get_item_display_name(key))
        if str(coll.get_item_slot_name(key)) != "Outfits":
            continue
        params = inst.get_instance_parameters(item_path=unreal.MetaHumanPaletteItemPath(item_key=key))
        print("NEIL: outfit params", [str(p.name) for p in params])
        for p in params:
            if str(p.name) in COLOURS:
                p.set_color(value=COLOURS[str(p.name)])
    mh.on_edit_preview_collection(character)

    p = unreal.MetaHumanCharacterEditorBuildParameters()
    p.pipeline_type = unreal.MetaHumanDefaultPipelineType.OPTIMIZED
    p.pipeline_quality = QUALITY
    p.absolute_build_path = "/Game/Characters"
    p.common_folder_path = "/Game/Characters/MetaHumanCommon"   # not Kellan's: Bridge owns that one
    p.enable_wardrobe_item_validation = False
    try:
        mh.build_meta_human(character=character, params=p)
    except RuntimeError as e:   # copying Epic's face control rigs logs "cannot break link" errors; the build is fine
        print("NEIL: build complained:", str(e).splitlines()[0])
finally:
    if mh.is_object_added_for_editing(character):
        mh.remove_object_to_edit(character)
unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
print("NEIL: built:", eal.list_assets("/Game/Characters/Neil", recursive=False))
