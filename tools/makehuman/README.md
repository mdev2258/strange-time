# MakeHuman cast

16 characters for strange-time: Neil, Kane, Dodgy Dave, Kev, the custody sergeant,
two PCs, Raj from the corner shop, Shell behind the bar at The Anchor, and seven
pedestrians.

## Build them
1. MakeHuman: **Settings > User Plugins > Install Plugin File**, pick `build_cast.py`.
2. Restart MakeHuman.
3. **Utilities > strange-time > Build cast**. Takes a minute.
4. **Files > Load** and open the `strange-time` folder. Everyone's there, dressed.

(Got the Scripting or Shell tabs? Those work too, see the top of the script.)

Anything it couldn't find on your install is listed in the popup and skipped. Edit
the `CAST` list at the top of the script and run it again; it overwrites.

`models/` has body-only copies (no hair or clothes) in case the script won't run.
Regenerate them with `python3 build_cast.py`.

## Rules
- **Neil and Kane share one body (`BODY_NK`).** Same face, same hair. Only the
  clothes differ. That's the whole twist, so don't tweak one without the other.
- Clothes colours in MakeHuman don't matter much: `humanoid.gd` repaints jacket,
  trousers and shoes in Godot from `personalities.gd`.

## Getting them into Godot (not done yet)
Export each one: **Files > Export > glTF or FBX**, skeleton **Game engine**, scale
**metres**. Heads-up: these won't drop straight into `humanoid.gd`. It expects
Quaternius bone names for the UAL animations, so the MakeHuman rig needs retargeting
(Godot's BoneMap + SkeletonProfileHumanoid does it). And DESIGN.md says stick to one
asset source, so it's MakeHuman *or* Quaternius for people, not both.
