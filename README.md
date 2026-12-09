# strange-time

> "You met me at a very strange time in my life."

A third-person, open-world psychological game set in a grim British town. You play two
characters and switch between them GTA-style. Neil is timid and Kane is reckless, and the
hints build until you find out they're the same person.

Portsmouth (the whole of Portsea Island at real scale, built from OpenStreetMap), both characters,
switching (whip-pan, sky cam, blackouts), cars you can nick off the street, melee, and the
whole story from [STORY.md](STORY.md): 25 missions over four acts, a finale with two
endings, and five repeatable odd jobs (yellow blips are story, blue are jobs).
Progress saves itself after every mission.

> **This Godot version is frozen at v1.0.** It plays start to finish, and only game-breaking
> bugs get fixed now. New work goes into the Unreal 5 rebuild: see [ROADMAP.md](ROADMAP.md) and [unreal/](unreal/README.md).

## Playing it

Download the Windows or Linux zip from the
[latest release](https://github.com/mdev2258/strange-time/releases/latest), unzip it and run
`strange-time.exe` (or `strange-time.x86_64`). Keep the `.pck` file next to it. Put your own
`.mp3`/`.ogg` files in the `music` folder beside it for the car radio.

## Running it from source

1. Install **Godot 4.3 or newer** (the standard build, not .NET): <https://godotengine.org/download>
   and **Git LFS** (<https://git-lfs.com>; run `git lfs install` once). The map tiles live
   in LFS: if you've already cloned without it, run `git lfs pull` in this folder.
2. Open Godot, then go to **Import** and pick this folder's `project.godot`.
3. Press **F5**.

v1.0 was tested and packaged with Godot 4.7. To build the zips yourself, install the
export templates and run `godot --headless --export-release "Windows" export/windows/strange-time.exe`
(or `"Linux"`). The presets in `export_presets.cfg` pack the map tiles, kit and JSON the game reads
straight off disk; a plain export leaves them out and the island doesn't load.

It's mostly built in code: Poly Haven textures, MakeHuman people, a kaytomasu car plus six generated ones, wet roads with puddle
reflections, volumetric fog round the street lamps, and a lot of drizzle. Every sound and the
whole score are synthesised too (no samples). If it runs
slowly, press **F3** to turn off the expensive effects.

## Controls

| | Keyboard / mouse | Controller |
|---|---|---|
| Move / drive | WASD | Left stick |
| Look | Mouse | Right stick |
| Run | Shift | L3 |
| Jump / handbrake | Space | A |
| Punch | Left click | X |
| Get in / out of car (or nick a parked one) | E | Y |
| Switch character | Tab | D-pad down |
| Big map | M | Back / View |
| Map: move / zoom | Drag or WASD / scroll or +- | Left stick / triggers |
| Map: set or remove waypoint | Right-click, double-click or Enter | A |
| Map: back | M or Esc | B |
| Free / capture mouse | Esc | |
| Graphics high / low | F3 | |
| Music on / off | F4 | |
| Car radio: next track / off | R | D-pad right |
| Look at / use (story items) | E | Y |
| Skip the current mission | F8 | |
| Restart the story (hold) | F7 | |
| Debug: clock on an hour / next weather | F9 / F10 | |
| Controls help | F1 | |

## Layout

```
project.godot
scenes/main.tscn          # just a root node, everything is built in code
shaders/                  # building (brick/render, windows, doors, shopfronts), road, ground, roof, weathered,
                          #   shed + shed_roof (the industrial estates' cladding, shutters, rooflights),
                          #   window + reveal (the kit's real window and door openings)
                          # (all read the grime map + wetness in grime.gdshaderinc), clothes
assets/map/tiles/         # the island in 400 m tiles: ground, kerbs, buildings, roofs (generated, gzipped glTF)
                          #   plus floor.tile (flat collision) and decks.tile (the flyovers and ramps)
                          #   plus X_Z.kit: where the house kit goes on that tile
assets/kit/house_kit.glb  # the house kit: sills, lintels, door cases, bays, chimneys... (generated)
tools/kit/make_kit.py     # models the house kit in Blender (see below)
data/pompey.json          # roads, walking graph, lamps, story plots (generated)
data/roads.json           # what's beside the roads, railway cuttings, bridge heights (by hand)
data/housing_zones.json   # which housing style each street gets (hand-made, checked on Street View)
data/seafront.json        # the seafront, Clarence Pier to Eastney: open land, prom, edges, huts, heights
tools/pompey/             # builds the tiles and pompey.json from OpenStreetMap (see below)
                          #   sheds.py: the industrial estates (sheds, yards, palisade)
tools/test/               # headless smoke test, story playthrough, flyover test and screenshot script
assets/audio/             # every sound and the music (generated)
tools/audio/make_audio.py # synthesises them (see below)
assets/people/            # the cast: MakeHuman people as glTF (generated)
tools/people/             # builds them: cast.json + make_people.py
scripts/
  main.gd                 # wires it all together
  world_builder.gd        # loads Pompey, sea, lamps, Spinnaker + story buildings
  map_streamer.gd         # streams the map tiles around the camera
  kit_streamer.gd         # builds the house kit (3D window and door dressing) near the camera
  landmarks.gd            # stations, piers, castle, memorial, Warrior, Gunwharf, groynes
  pompey_map.gd           # map data: road graph, nearest road, plots
  lamp_lights.gd          # moves a pool of lights to the lamps near the camera
  props.gd                # parked cars, trees, collision for garden walls, yard clutter and palisade (instanced)
  doors.gd                # the flats' front doors: in and out of the interiors below
  minimap.gd              # GTA-style radar
  map_view.gd             # the big map (M): pan, zoom, waypoints
  gps.gd                  # sat nav: shortest route along the roads
  personalities.gd        # Neil and Kane's stats (edit me)
  character.gd            # player controller (shared by both)
  camera_rig.gd           # third-person camera
  switch_manager.gd       # switching (whip-pan, sky cam, one body) + blackouts
  car.gd                  # raycast car physics (tyres, springs, roll bars) + model loading
  tyre_fx.gd              # skid marks and tyre smoke
  npc.gd                  # everyone in the story: Dave, Tully, Lou, Kev, the flashback puppets
  pedestrian.gd           # people walking the pavements
  police.gd               # bobbies on foot
  wanted_manager.gd       # shared wanted level, arrests
  npc_util.gd             # collision layers, car hits, crime reports
  story.gd                # story state: progress, money, grudges, flags, save file
  missions/
    runner.gd             # starts, passes, fails and chains missions; the world act by act
    mission.gd            # base class: go / drive / beat / inspect / line helpers
    places.gd             # where things are (roads, takeaways, the seafront route)
    m01_*.gd .. m25_*.gd  # the story, one file a mission
    job_*.gd              # odd jobs
  hud.gd                  # UI, fades, glitch
  sky_cycle.gd            # day and night (the real December sun), weather, wet roads
  humanoid.gd             # MakeHuman people + retargeted UAL animations (Quaternius, then greybox, as fallbacks)
  audio.gd                # sound and music: rain, gulls, footsteps, engine, crashes, stings, the score
  radio.gd                # car radio: plays your own tracks from music/
  input_setup.gd          # input map
```

See [DESIGN.md](DESIGN.md) for the design decisions, [ROADMAP.md](ROADMAP.md) for the plan to rebuild it in Unreal 5, [STORY.md](STORY.md) for the story and [TRAINS.md](TRAINS.md) for the train plan.

## Rebuilding the map

The map is generated, so you only need this to change it (different area, wider
roads, new story plots). Needs Python 3 with `shapely numpy mapbox_earcut`.

1. Download the island's OSM data in tiles (it splits any tile the API refuses):
   `python3 tools/pompey/fetch_osm_api.py path/to/osm`
2. Build it: `python3 -u tools/pompey/build_map.py . path/to/osm/*.osm`
   (about 15 minutes). This writes `data/pompey.json`, the minimap and the
   gzipped 400 m tiles in `assets/map/tiles/`. The seafront (no made-up houses on the
   Common or the prom, the promenade paving, sea wall, balustrades, beach huts, the big
   blocks' real heights) comes from `data/seafront.json` via `tools/pompey/seafront.py`.
   House styles come from `data/housing_zones.json`; `python3 tools/pompey/zones.py path/to/osm docs/housing_zones.jpg`
   redraws the zone map so you can check them.
3. Check the streaming and the flats' doors still work:
   `godot --headless --path . --script res://tools/test/smoke.gd`,
   and that the flyovers hold you up:
   `godot --headless --path . --script res://tools/test/decks.gd`
4. Cheat through every story mission to see none of them get stuck:
   `godot --headless --path . --script res://tools/test/playthrough.gd` (about 10 minutes;
   `-- from=N` starts at mission N + 1).

## Bridges, flyovers and ramps

The island is flat apart from what's built on it. `tools/pompey/heights.py` lifts
every road bridge in OSM onto a deck, working from OSM's tags, since OSM has no heights:

- Each bridge gets a deck height from what it crosses: 6.6 m over a road, 5.55 m over
  the railway (less where the line runs in a cutting), 4.2 m over a footpath, 3.2 m
  for the motorway over water, a 2.4 m span for anything else over the sea, and a hump
  over a dock, a pond or a ditch (short culverts aren't lifted at all).
  A bridge over another bridge goes up a level. `data/roads.json` can set one by hand.
- The approaches ramp down at a sensible gradient (4.5% on the motorway, 6.5% on a
  street), spreading along the roads from every deck, so a slip road that leaves a
  ramp half way up leaves at the right height, and a side street that joins a
  bridge's ramp slopes up to meet it. Streets away from the bridges stay on the
  ground with their houses.
- Each raised stretch becomes a deck in `decks.tile`: road surface, parapets
  (concrete on the big roads, brick with pavements on the streets' bridges) with the
  lamps on them, retaining walls down to the ground on the ramps, and a slab on piers
  over the gaps (kept off the roads and the railway underneath). The game loads it
  whole with collision, like the floor.

You can drive over the Rudmore Flyover, across the Tipner roundabout, through the
M27 junction, over Copnor Bridge and Fratton Bridge, and across Langstone Harbour on
the Eastern Road. `pompey.json` has a `decks` list (centrelines with heights) and
raised graph edges carry a height per point, so `PompeyMap.ground_y()` knows
whether a spot is up on a deck or underneath it. Police spawn at the right height
and pedestrians keep off the decks.

At Fratton the railway runs in a cutting (`rail_cuttings` in `data/roads.json`):
the map leaves a hole with a sloping floor and brick retaining walls, the rail builder
lowers the track into it, and the bridges over it (Fratton Road, Holbrook Road) only
hump a little, as they really do.

## What's beside the road

`data/roads.json` says what each kind of road has beside it, where OSM doesn't:
pavements (OSM's `sidewalk` tags win where they exist), rough grass verges, steel crash
barriers along the verge and down the central reservation, hard strips, and the lane
width. The motorway, the A27 and the slip roads get verges and barriers rather than
pavements; the dual carriageways out of town (the Eastern Road, Mile End Road,
Southampton Road) get verges with their footways set back. The land locked inside a
junction's slip roads is verge too. Carriageway widths come from OSM's `width` tag,
else its `lanes`, else (for a terraced street) the gap between the houses either side.

The numbers were checked against the real roads on Street View:
`GOOGLE_MAPS_API_KEY=... python3 -I tools/pompey/road_survey.py path/to/osm OUT_DIR`
takes a look every ~150 m along the big roads, at every road bridge, and at 100
streets picked at random, and makes contact sheets. The images are Google's and stay
local: never commit them.

![Under the Rudmore Flyover, and the M27/M275 junction](docs/flyovers.jpg)

## Grime and textures

How grimy each part of the island is lives in `assets/map/grime.png` (soot, damp,
street-to-street noise), painted from the housing zones:
`python3 tools/pompey/grime_map.py` (re-run it after editing `data/housing_zones.json`
or `LEVELS` in the script). Every outdoor shader reads it, plus the weather's
wetness, through the shader globals in `project.godot`. The Poly Haven textures
come from `python3 tools/fetch_textures.py`.

## Rebuilding the house kit

The kit is modelled in code with Blender's Python module (`pip install bpy`, which
needs Python 3.13). Each part comes in a detailed L0 and a plain L1.

1. `python tools/kit/make_kit.py` writes `assets/kit/house_kit.glb`
   (add `--preview docs/house_kit.jpg` for a picture of every part).
2. Where each part goes is decided by `tools/pompey/kit_place.py` while the map
   builds, so after changing that, rebuild the map.
3. The game reads the `.glb` itself at start (`kit_streamer._load_kit()`), not
   Godot's imported copy. That copy only refreshes when the editor rescans, and a
   stale one left every window a see-through hole. If the window pockets are
   missing anyway, the walls don't cut holes at all.

Windows and doors are real openings close up. Each wall's window grid lives in
two places that must agree: the wall shader (`shaders/building.gdshader`) and
`kit_place.openings()`. Far off, the shader paints the windows. Within 55 m it
cuts a hole in each one, on walls the builder has flagged with a negative UV2.x.
A "pocket" part (`pk_*`) fills each hole:

- the reveal, in the wall's own brick or render;
- a timber sash (one-over-one or two-over-two) or a uPVC casement, set back
  into the wall;
- glass with a lit or dark room behind it, and curtains, nets or blinds;
- or a panelled, uPVC or composite front door, with a step and a fanlight.

Window parts are made for a 1.24 x 1.54 m hole and 9-sliced to fit each one
(`shaders/pocket.gdshaderinc`). Which windows are lit, and their curtains, come
from one integer hash, shared by Python and the shaders
(`shaders/wall.gdshaderinc`). So a window looks the same painted at 200 m as it
does modelled at 5 m.

![Real window and door openings, afternoon and night](docs/windows.jpg)

The street parts (`st_*`) come from the same kit. `kit_place.front_clutter()` puts
wheelie bins (some with green recycling lids), food caddies, bin bags, pots and
the odd chained bike out front, on the side away from the door.
`kit_place.garden_wall()` lines front gardens with clipped hedges
(`shaders/foliage.gdshader`), or low brick walls with copings, piers and
sometimes railings. The map builder spaces green BT cabinets, grit bins, cones
and bollards along the kerbs, and puts benches and litter bins where OSM has
them. The pavement shader (`shaders/ground.gdshader`) adds utility covers,
hairline cracks, weeds in the joints, drifts of leaves, fag ends, gum and
litter, more of it where the grime map says so.

![Front gardens and bins out on Napier Road](docs/street.jpg)

## Rebuilding the railway

The railway comes from the same OpenStreetMap extract as the map. Run

    python -I tools/rail/build_rail.py . path/to/*.osm

to write `data/rail.json`: every running line, siding and crossover with its
height (up on the viaduct to Harbour, down in the cutting under Fratton's
bridges, flat on the ground elsewhere), the conductor-rail side, the platforms,
footbridges and the lineside fence. The road bridges over the line are built with
the map (above), so rebuild the map first. `scripts/railway.gd` builds the track,
third rail, viaduct, footbridges and fence from it, and `scripts/stations.gd` builds
Harbour, Portsmouth & Southsea, Fratton, Hilsea and Cosham: platforms with
coping, tactile strips and yellow lines, canopies, footbridges and stairs, and
walk-in booking halls with gatelines, ticket offices, machines, shops, toilets
and waiting rooms. The station layouts follow OSM; the interiors are made up.
`tools/test/rail_shots.gd` takes screenshots (see the top of the file).

![Fratton from above, Harbour's concourse, Hilsea, Fratton's booking hall](docs/stations.jpg)

## Rebuilding the trains

The South Western Railway 450 and 444 Desiros and the Southern 377 Electrostar
are built in headless Blender (`pip install bpy pillow`):

    python -I tools/trains/make_trains.py . [450,444,377]

Each class is a cab car and an intermediate car (`assets/trains/gen/`): a smooth
lofted body section (tumblehome, rounded roof) running into a cab front that is
a surface of its own (upright lower front, raked screens rolling over into the
roof, rounded corners), with the gangway door standing proud. The livery is a
painted texture matched to photos (SWR silver with navy cab ends and the cyan
slash; Southern white over dark green with light green doors and cab ends),
with see-through windows, recessed doors and baked ambient occlusion. Bogies
(flanged wheels, springs, air bags, dampers, shoe beams), underframe, couplers,
bellows, lamps and a 3+2 or 2+2 interior are bolted on. `scripts/trains.gd`
couples them into the real formations (450 and 377 in fours, 444 in fives) and
lays them on the track; for now one stands at Harbour, Portsmouth & Southsea
and Fratton. `tools/test/train_preview.gd` shows them on their own.

![Desiro and Electrostar fronts, a 450's side and inside, all three classes, a bogie](docs/trains.jpg)

## Rebuilding the people

Everyone is a MakeHuman body made with MPFB2 in headless Blender. Edit
`tools/people/cast.json` (age, build, skin, hair, clothes; `tint_top` / `tint_legs`
say how much the game may re-dye them) and see `tools/people/README.md`.

## Your own music (car radio)

Drop `.mp3` or `.ogg` files in `music/` and they play whenever you're in a car. R
changes track. The folder is git-ignored, so what you put there stays on your machine.
See [music/README.md](music/README.md) for what's safe to commit.

## Rebuilding the sounds

There are no recordings: rain is filtered noise, the engine is a pulse train, the piano
is a few decaying partials. Needs Python 3 with numpy, and ffmpeg with libvorbis.

```bash
python3 -I tools/audio/make_audio.py .
```

That rewrites everything in `assets/audio/` in about 40 seconds. The score is one tune
done three ways (`music_neil`, `music_kane`, `music_heat`): same key, same tempo, same
48 seconds, so the game runs all three in sync and only moves the faders. If you change
the tune, keep them the same length.

## Rebuilding the cars

Besides the A02City there are six generated cars (supermini, hatch, saloon, estate,
SUV, van), lofted from a few profile curves in headless Blender:

```bash
python -I tools/cars/make_cars.py .
```

That writes `assets/cars/gen/*.glb` and `cars.json` (sizes, collision boxes, plate and
lamp positions, how often each turns up). Tweak a type's curves in `TYPES` at the top.
Parked cars pick a model by position, so the same street looks the same every time.

Story locations (the flats, The Anchor, the shop, the nick, the lock-ups) are
`make_plot(...)` calls in `build_map.py`: a lat/lon and a street. The builder clears
those plots and the game builds the story buildings on them, except the two flats.
Neil's (Walmer Road) and Kane's (Napier Road) are ordinary houses in the terrace,
built by the kit like their neighbours. The builder picks the real front door
nearest each plot (`door` in the plot's entry in `pompey.json`). The flat itself
is built 20 m below the house (`INTERIOR_Y` in `world_builder.gd`), so the minimap
and GPS still show you at home. Press E at the front door to fade through
(`scripts/doors.gd`); whoever's following you comes too. Missions get two
transforms per flat, `walmer_xf` / `napier_xf` inside and `walmer_out` /
`napier_out` on the street. Both have the front door at local (-2.5, 0, 0) and
+Z running into the house. Objective markers, `go()` and the other brother's
walking all route through the door when the target is on the other side of it.

![Kane's front door on Napier Road, and the flat behind it](docs/flat_door.jpg)
