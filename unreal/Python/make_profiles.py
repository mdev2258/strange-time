"""Makes Neil's and Kane's profiles, the numbers from scripts/personalities.gd
(metres there, centimetres here): /Game/Characters/Neil/DA_Neil and /Game/Characters/Kane/DA_Kane.
Safe to run again: it sets the numbers on the existing assets. Run headless, like make_neil.py.
"""
import unreal

PEOPLE = {
    "Neil": dict(display_name="Neil", walk_speed=150.0, sprint_speed=500.0, jump_velocity=380.0, can_climb=False,
                 punch_damage=6.0, punch_cooldown=0.8, drive_power=0.6, top_speed=1341.0),   # 30 mph
    "Kane": dict(display_name="Kane", walk_speed=170.0, sprint_speed=800.0, jump_velocity=500.0, can_climb=True,
                 punch_damage=30.0, punch_cooldown=0.45, drive_power=1.0, top_speed=3400.0),  # ~76 mph
}

eal = unreal.EditorAssetLibrary
tools = unreal.AssetToolsHelpers.get_asset_tools()
for who, p in PEOPLE.items():
    path = "/Game/Characters/%s/DA_%s" % (who, who)
    asset = eal.load_asset(path) if eal.does_asset_exist(path) else tools.create_asset(
        "DA_" + who, "/Game/Characters/" + who, unreal.CharacterProfile, unreal.DataAssetFactory())
    asset.set_editor_property("display_name", p["display_name"])
    look = unreal.load_class(None, "/Game/Characters/%s/BP_%s.BP_%s_C" % (who, who, who))
    asset.set_editor_property("look", look)
    for key in ("walk_speed", "sprint_speed", "jump_velocity", "can_climb", "punch_damage", "punch_cooldown",
                "drive_power", "top_speed"):
        asset.set_editor_property(key, p[key])
    eal.save_asset(path)
    print("PROFILES: %s -> walk %.0f sprint %.0f top %.0f power %.1f" % (
        path, asset.walk_speed, asset.sprint_speed, asset.top_speed, asset.drive_power))
