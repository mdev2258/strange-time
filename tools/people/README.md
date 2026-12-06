# The cast

`make_people.py` builds everyone in `cast.json` with MakeHuman (MPFB2) in headless
Blender and writes `assets/people/<name>.gltf` (+ `.bin`; textures shared in
`assets/people/textures/`) and `assets/people/cast.json` for the game.

Each person gets MPFB's `game_engine` rig, whose bones have the same UE-style names as
the Quaternius Universal Animation Library. The script turns MakeHuman's A-pose rest
into the UAL mannequin's T-pose, and `scripts/humanoid.gd` converts each animation key
from one skeleton's bone axes to the other's.

## Setting up

1. `pip install bpy pillow numpy` (bpy is Blender as a Python module; it needs the
   Python version it was built for, 3.13 for bpy 5.3).
2. Get MPFB2: `git clone https://github.com/makehumancommunity/mpfb2` and link
   `mpfb2/src/mpfb` into Blender's extensions as `user_default/mpfb`
   (`bpy.utils.user_resource('EXTENSIONS', path='user_default')`), then enable
   `bl_ext.user_default.mpfb`.
3. Download the CC0 asset pack
   (`https://files.makehumancommunity.org/asset_packs/makehuman_system_assets/makehuman_system_assets_cc0.zip`)
   and put its folders (clothes, hair, skins, eyes...) in MPFB's user data folder,
   `bpy.utils.extension_path_user('bl_ext.user_default.mpfb') + '/data'`.

Then: `python -I tools/people/make_people.py . [name ...]` (about four seconds a person).

## cast.json

- `role`: `hero`, `copper`, `thug` or `ped`. The game picks pedestrians and coppers
  by role and `gender` (1 man, 0 woman).
- `age` in years; `muscle`, `weight`, `height`, `proportions`: MakeHuman sliders, 0 to 1.
- `race`: blend of `african`, `asian`, `caucasian` (affects the face and body shape).
- `skin`, `hair`, `eyebrows`, `clothes`: asset names from the pack. Leave `hair` out
  for bald.
- `tint_top`, `tint_legs`: how much the game re-dyes the top / trousers with the
  colours it's given (0 keeps the texture). Good on the plain white tee
  (`male_casualsuit06`); muddy on patterns.

Neil and Kane must keep identical body settings. That's the plot.
