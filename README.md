# strange-time

> "You met me at a very strange time in my life."

A third-person, open-world psychological game set in a grim British town. You play two
characters and switch between them GTA-style. Neil is timid and Kane is reckless, and the
hints build until you find out they're the same person.

This is **milestone 1, the vertical slice**: one district, both characters, switching
(including blackouts), one drivable car, melee, and one pair of overlapping missions.

## Running it

1. Install **Godot 4.3 or newer** (the standard build, not .NET): <https://godotengine.org/download>
2. Open Godot, then go to **Import** and pick this folder's `project.godot`.
3. Press **F5**.

It's mostly built in code: Poly Haven textures, Quaternius people, a kaytomasu car, wet roads with puddle
reflections, volumetric fog round the street lamps, and a lot of drizzle. If it runs
slowly, press **F3** to turn off the expensive effects.

## Controls

| | Keyboard / mouse | Controller |
|---|---|---|
| Move / drive | WASD | Left stick |
| Look | Mouse | Right stick |
| Sprint | Shift | L3 |
| Jump / handbrake | Space | A |
| Punch | Left click | X |
| Get in / out of car | E | Y |
| Switch character | Tab | D-pad down |
| Free / capture mouse | Esc | |
| Graphics high / low | F3 | |

## Layout

```
project.godot
scenes/main.tscn          # just a root node, everything is built in code
shaders/                  # wall (brick/render), road (wet + puddles), paving
scripts/
  main.gd                 # wires it all together
  world_builder.gd        # greybox town + story locations
  personalities.gd        # Neil and Kane's stats (edit me)
  character.gd            # player controller (shared by both)
  camera_rig.gd           # third-person camera
  switch_manager.gd       # sky-cam switching + blackouts
  car.gd                  # VehicleBody3D hatchback
  npc_thug.gd             # Dodgy Dave
  pedestrian.gd           # people walking round the blocks
  police.gd               # bobbies on foot
  wanted_manager.gd       # shared wanted level, arrests
  npc_util.gd             # collision layers, car hits, crime reports
  mission_manager.gd      # the slice's story steps
  hud.gd                  # UI, fades, glitch
  humanoid.gd             # Quaternius people + UAL animations (greybox fallback)
  input_setup.gd          # input map
```

See [DESIGN.md](DESIGN.md) for the design decisions.
