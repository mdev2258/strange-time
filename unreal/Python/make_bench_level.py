"""Builds /Game/Maps/Bench: a greybox street to benchmark and screenshot.

Run inside the editor (Scripts/make_level.ps1 does this headless):
    UnrealEditor-Cmd.exe StrangeTime.uproject -ExecutePythonScript=Python/make_bench_level.py

Everything here is made from code, so the level can always be rebuilt and nothing in it
needs to live in Diversion. Two rows of greybox terraces either side of a road, lit like
Portsmouth at noon in December: the sun due south and only 16 degrees up.

Axes, as in every Unreal file in this project: X east, Y south, Z up, centimetres.
"""
import sys

import unreal

MAP = "/Game/Maps/Bench"
M = 100.0                      # Unreal works in centimetres

HOUSES = 24                    # per side of the street
HOUSE_W, HOUSE_D, HOUSE_H = 5.0, 9.0, 8.0
ROAD_W, PAVE_W = 7.0, 2.0
SUN_ELEVATION = 16.0           # degrees, Portsmouth at noon in late December

FORCE = "--force" in sys.argv or "-force" in sys.argv


def log(msg):
    unreal.log(f"make_bench_level: {msg}")


def spawn(cls, loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), label=None):
    """Spawn an actor at loc (metres) with rot (pitch, yaw, roll in degrees)."""
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    actor = actors.spawn_actor_from_class(cls, unreal.Vector(loc[0] * M, loc[1] * M, loc[2] * M),
                                          unreal.Rotator(pitch=rot[0], yaw=rot[1], roll=rot[2]))
    if label:
        actor.set_actor_label(label)
    return actor


def box(mesh, centre, size, label):
    """A greybox block: the engine cube (1 m) scaled to size (metres), sitting on the ground."""
    actor = spawn(unreal.StaticMeshActor, (centre[0], centre[1], size[2] / 2.0), label=label)
    actor.static_mesh_component.set_static_mesh(mesh)
    actor.set_actor_scale3d(unreal.Vector(*size))
    return actor


def main():
    levels = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if unreal.EditorAssetLibrary.does_asset_exist(MAP):
        if not FORCE:
            log(f"{MAP} already exists (pass --force to rebuild it)")
            return
        unreal.EditorAssetLibrary.delete_asset(MAP)
    if not levels.new_level(MAP):
        unreal.log_error(f"make_bench_level: couldn't create {MAP}")
        return

    # Sky and light. Everything movable: Lumen, and later a day/night cycle.
    sun = spawn(unreal.DirectionalLight, (0, 0, 50), (-SUN_ELEVATION, -90.0, 0.0), "Sun")
    sun_c = sun.get_component_by_class(unreal.DirectionalLightComponent)
    sun_c.set_mobility(unreal.ComponentMobility.MOVABLE)
    sun_c.set_editor_property("atmosphere_sun_light", True)
    spawn(unreal.SkyAtmosphere, label="Sky")
    sky = spawn(unreal.SkyLight, (0, 0, 20), label="SkyLight")
    sky_c = sky.get_component_by_class(unreal.SkyLightComponent)
    sky_c.set_mobility(unreal.ComponentMobility.MOVABLE)
    sky_c.set_editor_property("real_time_capture", True)
    spawn(unreal.ExponentialHeightFog, label="Fog")
    spawn(unreal.VolumetricCloud, label="Clouds")

    cube = unreal.load_asset("/Engine/BasicShapes/Cube")
    length = HOUSES * HOUSE_W

    # Ground: one slab under the whole street, its top at z = 0.
    ground = box(cube, (length / 2.0, 0.0), (length + 60.0, 80.0, 0.2), "Ground")
    ground.set_actor_location(unreal.Vector(length / 2.0 * M, 0.0, -0.1 * M), False, False)

    # Pavements, kerb height 12 cm.
    for side in (-1, 1):
        y = side * (ROAD_W / 2.0 + PAVE_W / 2.0)
        box(cube, (length / 2.0, y), (length, PAVE_W, 0.12), f"Pavement{'N' if side < 0 else 'S'}")

    # Terraces: a row of houses each side, fronts on the pavement, slightly varied heights.
    for side in (-1, 1):
        y = side * (ROAD_W / 2.0 + PAVE_W + HOUSE_D / 2.0)
        for i in range(HOUSES):
            h = HOUSE_H + (0.6 if (i * 7 + (side > 0)) % 5 == 0 else 0.0)
            box(cube, (HOUSE_W / 2.0 + i * HOUSE_W, y), (HOUSE_W - 0.02, HOUSE_D, h),
                f"House{'N' if side < 0 else 'S'}{i:02d}")

    # Where the bench camera stands: on the pavement at one end, eye height, looking down the street.
    spawn(unreal.PlayerStart, (-4.0, ROAD_W / 2.0 + 1.0, 1.7), (0.0, -4.0, 0.0), "BenchView")

    if levels.save_current_level():
        log(f"saved {MAP}")
    else:
        unreal.log_error(f"make_bench_level: couldn't save {MAP}")


try:
    main()
finally:
    if "--stay" not in sys.argv:
        unreal.SystemLibrary.quit_editor()
