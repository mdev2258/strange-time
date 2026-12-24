# Roadmap: strange-time at GTA-level visual fidelity

The goal is **visual fidelity**: screenshots of Portsmouth that a mate can't instantly tell
from Street View. It does not mean matching GTA V's scope. GTA V was ~1,000 people over five
years; this is Max + Claude, so the plan spends effort where the eye notices it most.

Hours will vary a lot (A-levels, instructing, sailing), so this is planned in **milestones,
not dates**. Each one leaves something playable or showable, so a dead month never leaves
the project half-ported.

## Decisions (from the grilling, December 2026)

| Topic | Decision |
|---|---|
| What "realism" means | Visual fidelity first. Living streets second (an empty street never looks real). |
| Engine | **Move to Unreal Engine 5**, but only after a fidelity test passes. |
| Hardware | Max's PC: **RTX 2060 (6 GB)**, Ryzen 5 3600. (The grilling assumed a 3060; the M1 bench showed otherwise.) |
| Performance target | **1080p 60 fps** on that PC (TSR upscaling allowed). Measured at every milestone, though it isn't a pass/fail gate. |
| Godot build | **Frozen as v1.** Fix game-breakers only, tag it, package it for the portfolio. Its code becomes the gameplay spec for the port. |
| Assets | **Fab / Megascans** photoscanned materials and props, placed procedurally from data. |
| Characters | **MetaHumans** (Neil and Kane share one face; clothes and posture differ) + Epic's **Game Animation Sample** (motion matching). |
| Map | Python keeps turning OSM into data (footprints, roads, zones, heights as JSON). **Our Python and C++** (`build_area.py`, `UAreaMeshLibrary`) build the geometry, not PCG graphs: those are binary assets agents can't read or diff. **World Partition** + HLODs stream it. Revisit runtime generation (in C++) at M5 if baking the island is too slow or too big. |
| Streets | **Mass** traffic and crowds on the OSM road graph. |
| Release | **Personal / portfolio.** |
| Repos | **Code public, assets private.** Fab and MetaHuman source files can't be redistributed, so Unreal `Content/` lives in **Perforce or Diversion**; C++, config and Python tools stay on public GitHub. |
| Workflow | **Claude Code runs on Max's PC.** Claude writes C++ and Unreal Python, builds, and runs headless tests and screenshot scripts through `UnrealEditor-Cmd`. Max judges the visuals and does editor-only work. |
| Port order | Playable core in Southsea, then the whole island, then the story. |
| Dialogue | Parked until the story milestone; voice and **facial capture** (MetaHuman Animator from phone video) then. |
| Audio | **Library sounds** (Fab / free SFX packs, licensed music). See the score risk below. |

## Milestones

### M0: Freeze Godot v1
- [x] Fix anything that stops a full playthrough. On Godot 4.7: smoke, flyover and the full
      25-mission playthrough all pass (0 stuck). Fixed two broken texture paths on the fallback
      characters and stopped Godot importing `docs/`.
- [x] Export presets that pack what the game reads off disk (tiles, kit, JSON). Windows and
      Linux builds exported; the Linux one was run and loads.
- [x] Publish the GitHub release (tag `godot`). Attach the Windows zip to it.
- [ ] **Play the Windows build on your own PC** before publishing. It hasn't been run on Windows yet.
- [ ] Record two or three minutes of footage (portfolio, and the "before" for comparison).
      Needs a real GPU: OBS on Max's PC, night and rain, a drive down Albert Road, a switch, a blackout.
- [x] README: say Godot is frozen and point at this roadmap.

**Done when:** someone else can download v1 and play it start to finish.

### M1: Unreal setup
Everything lives in [unreal/](unreal/README.md); its README has the setup steps.
- [x] UE 5.8 C++ project (`unreal/`): Lumen, virtual shadows, TSR, DX12, PCG and Python plugins.
- [x] Repo split: `.gitignore` keeps `Content/` and every `.uasset`/`.umap` out of GitHub;
      `Content/` goes in **Diversion** (simpler than running a Perforce server for two people).
- [x] Headless loop Claude can drive: `Scripts/check.ps1` builds, makes a greybox bench level
      from Python, runs it with `-BenchSeconds`, and writes `report.json` (fps, 1% low, frame
      and GPU times) plus a screenshot.
- [x] Map data for PCG: `build_map.py` now also writes every building's outline, height,
      style and what each wall faces (`data/ue/buildings.json.gz`); `tools/ue/export_area.py`
      cuts an area out in Unreal's units (schema: `unreal/Data/README.md`). Walmer Road is exported.
- [x] **On Max's PC:** UE 5.8 + VS 2026 installed; `check.ps1` compiled first time, built the level
      and benched it.
- [x] Claude Code running on the PC.
- [x] Diversion set up for `unreal/Content` (repo `strange-time-content`).

**Baseline** (`unreal/Perf/m1-bench.json`): the empty greybox street at native 1080p runs at
108 fps average, 66 fps 1% low, **8.8 ms GPU**. That's over half the 16.7 ms budget spent
on sky, clouds, fog and Lumen alone, and the GPU is the bottleneck. M2 has to be planned
around that (below).

**Correction:** that run was on Shader Model 5, which silently turns virtual shadow maps off.
With SM6 on (as it now is), the same street is **13.9 ms GPU** (`unreal/Perf/m1-bench-sm6.json`),
and Walmer Road's greybox 12.4 ms: three quarters of the budget before any content. Rendering
at 67% only saves 1 ms and dropping volumetric clouds 1.6 ms, so the cost is mostly passes that
don't scale with resolution. Finding out which comes before anything heavy goes into M2.

**Found and fixed** (`unreal/Perf/m2-scalability.json`): the bench now logs every render pass's
GPU time (`gpu.txt`). At Epic quality, TSR upscaling cost 4.0 ms, Lumen's indirect light 3.5 ms
and volumetric clouds 1.4 ms; geometry, shadows and the sun under 1.5 ms between them. The project
now starts at High for anti-aliasing, global illumination and reflections
(`Config/DefaultGameUserSettings.ini`; no visible difference at street level) and the area levels
have no volumetric clouds: Walmer Road is **7.6 ms GPU**, leaving 9 ms for content.

**Done when:** one command builds the project and writes a screenshot plus a perf log.

### M2: Fidelity test on Walmer Road (the go / no-go gate): passed, 10 December 2026
A few hundred metres of Walmer Road and its side streets, day and night, dry and wet.
- [x] PCG graph: OSM footprints → terraced houses from a modular Nanite kit (bays, sills,
      lintels, doors, chimneys, gutters, the clutter: dishes, alarm boxes, wheelie bins).
      Housing style from `data/housing_zones.json`.
  - [x] Data → Nanite meshes, with nothing hand-placed: `Scripts/make_area.ps1` builds
        `/Game/Maps/WalmerRoad` (759 buildings, roads, pavements, kerbs; pitched roofs and
        chimneys where the outline is a plain rectangle). 8.4 ms GPU, no dearer than the empty
        M1 street (`unreal/Perf/m2-shells.json`).
  - [x] Cut terrace rows into houses (one OSM outline is often a whole 80 m row), each with
        its own pitched roof and chimneys: 1,291 houses, still 8.4 ms GPU.
  - [x] Facades with real openings from the kit (`tools/kit`): holes cut in every street wall,
        filled with the kit's sashes, uPVC windows and doors, plus sills, lintels and steps
        (18,111 instanced parts). 8.2 ms GPU (`unreal/Perf/m2-facades.json`). Found on the way:
        the generated materials lacked Nanite's usage flag, so until now the game drew every
        area mesh as its low-poly fallback; fixed, and the numbers above were on the fallbacks.
  - [x] Bay windows: 663 canted bays (one or two storeys, the Godot map's odds per style) with
        the kit's sill bands, corner posts and lead-roofed caps; front doors in six paints.
        8.4 ms GPU (`unreal/Perf/m2-bays.json`).
  - [x] Wall clutter: gutters on every eave, downpipes and hoppers on the party walls, alarm
        boxes between the upstairs windows, dishes only on walls that face the satellite.
        No GPU cost: 9.1 ms (`unreal/Perf/m2-clutter.json`).
  - [x] Behind the windows (`M_Window`, drawn on the glass per window): nets, curtains open at
        the sides, roller blinds part way down, vertical blinds, or a dark room; the lit ones glow
        through the fabric at night. With the scanned brick: 8.95 ms GPU, 106 fps at Renny Road,
        no cost against the Fab cars' 9.9 (`unreal/Perf/m2-curtains.json`).
  - [x] Front gardens and bins: the data's 926 garden walls and hedges (brick dwarf walls,
        copings, piers, some railings) with gates cut where our doors are; one or two wheelie
        bins outside most terraced houses. 9.15 ms GPU (`unreal/Perf/m2-gardens.json`).
- [x] Megascans materials: brick, render, slate, pavement slabs, kerbs, tarmac with patching.
  - [x] Pavement flags and road patching (`M_Ground`): roads and pavements carry UVs in their
        road's frame (`build_area.py`'s `along_roads`), so flags run square to the kerb, in one of
        three patterns per street (600 x 600, 450 x 450, 600 x 450 half-bond), each a shade off,
        with the odd newer flag and blocks dug up and tarmacked over; the road gets saw-cut patches
        and trench reinstatements sealed round with bitumen. 10.2 ms GPU, no change
        (`unreal/Perf/m2-slabs-patching.json`).
  - [x] Render, slate and asphalt from Fab, as `MI_<name>` instances tiled to real size (2K
        textures, not 8K). 8.5 ms GPU, 2.8 GB of the 5.2 GB VRAM budget, which the bench now
        reports (`unreal/Perf/m2-megascans.json`).
  - [x] Kerbs: Megascans kerb stones (two variants) laid along every road edge, 12,894 of
        them. 9.1 ms GPU, +0.55 ms (`unreal/Perf/m2-kerbs.json`).
  - [x] Brick: Megascans Brick Wall Worn (`M_BrickScan`), laid from world position at UK course
        height so the kit's parts get it and courses line up house to house; it wets like the rest.
        (Before it, `M_BrickBond` drew the bond procedurally: 9.1 ms, `unreal/Perf/m2-brick.json`.)
  - [x] Pavement: Megascans Concrete Pavement (plain concrete, so no slab grid to line up with
        the streets), wets like the road.
  - [x] Weathering and paint: brick and render share one master (`M_Scan`, world-projected),
        which adds damp at the foot of every wall, streaks running down from up high and faint
        blotches; rendered houses are each painted their own colour (seven, mostly white and
        cream). 9.3 ms GPU at Renny Road, +0.3 (`unreal/Perf/m2-grime.json`).
  - [x] Garages on Renny Road: not in OpenStreetMap, so the map had filled the spot with made-up
        houses. `export_area.py`'s `GARAGES` turns made-up houses there into lock-ups: brick, flat
        roofs, a ribbed up-and-over door per bay (five paints, rust at the foot). With the
        pavement: 9.3 ms GPU at Renny Road, no change (`unreal/Perf/m2-garages.json`).
- [x] Road surface: lines, drains, ironwork, wet-road shader driven by a weather parameter.
  - [x] Lines and ironwork from the road data: double yellows round every junction (following
        the kerb), give-way lines at side-road mouths, kerbside gullies every 25 m, manhole
        covers every 40 m. 9.4 ms GPU, no change (`unreal/Perf/m2-markings.json`).
  - [x] Wet, live: every level has a Weather actor (C++) whose Wetness (0 to 1, or `st.Wetness`
        at the console) blends the street's surfaces from dry to wet as the game runs. The flat
        stand-ins are instances of one master now so they blend too. Soaked costs 0.4 ms at
        night (9.3 against 8.9, `unreal/Perf/m2-weather.json`).
- [x] Street furniture, placed from the road data (`build_area.py`'s `street_furniture`).
  - [x] Telegraph poles every ~40 m down one side of each residential street, drop wires sagging
        to about half the houses (none through a building); at side-road corners now and then a
        pillar box, a green telecom cabinet or a pair of bollards; the data's litter bins. The
        wires are thin three-sided tubes: square eight-segment ones cost 0.4 ms in Nanite's slow
        path, these about nothing (`unreal/Perf/m2-street-furniture.json`, other apps on the GPU).
  - [x] Street name plates on two legs at the mouth of each named side road, and 20 mph
        repeaters back to back on about half the residential lamp columns, from a texture atlas
        drawn from the road data (`signs.png`, `M_signs`).
  - [x] One-way streets: OSM's `oneway` and `maxspeed` for the island, fetched into
        `data/ue/road_tags.json` (`tools/ue/fetch_road_tags.py`; `pompey.json` untouched) and
        matched to the roads by `export_area.py`. A blue one-way arrow where you may turn in, a
        pair of no-entry signs where you may not; the 20 mph repeaters now only on 20 mph roads.
        No parking-zone signs: OSM has no zones here, and made-up ones would fail the Street View
        test. 10.1 ms GPU (`unreal/Perf/m2-one-way.json`).
- [x] Lighting: Lumen, the real December sun angle, sodium/LED street lamps, overcast sky,
      rain, puddles, wet reflections.
  - [x] Overcast day (the gate's light): a grey sky dome lighting the scene through the
        real-time sky light, a dim soft-shadowed December sun, haze. 8.5 ms GPU, same as sunny
        (`unreal/Perf/m2-overcast.json`).
  - [x] A photographed sky for the day: Poly Haven's overcast "Mud Road (Pure Sky)" HDRI (CC0,
        `tools/ue/fetch_sky.py`) on the dome, at the brightness that lights the street as the
        gradient did. Soft grey cloud, as Street View shows on an overcast day. Night keeps its
        own sky. 9.3 ms GPU, +64 MB VRAM (`unreal/Perf/m2-sky.json`).
  - [x] Street lamps: the data's 87, built like the Godot game's (steel column, arm, flat LED
        head with a lens for night). 9.4 ms GPU (`unreal/Perf/m2-lamps.json`).
  - [x] Night: `make_area.ps1` also builds `WalmerRoadNight` from the same meshes: a murky
        town-glow sky, the lamps lit (spot lights, 4000 K, no shadows), a third of the
        windows lit, exposure pinned. 9.0 ms GPU at a lamp (`unreal/Perf/m2-night.json`).
        Also fixed the sky material, which tinted the sky by compass direction.
  - [x] Wet: `WalmerRoadNightRain`, the night level with every surface swapped for a wet one
        (dark and glossy ground and roofs, damp walls), so the road mirrors the lamps and
        windows. 9.2 ms GPU (`unreal/Perf/m2-night-rain.json`). Wetness is live now (Road
        surface, above).
  - [x] Falling rain: the Weather actor's Rain (or `st.Rain`) draws streaks on two see-through
        cylinders that follow the camera, lit by the scene, so rain shows under the lamps and
        fades into the dark. +0.3 ms.
  - [x] Puddles: ovals in the gutters (more at the gullies, where water runs), from the road
        data. Their material shows them only as the street gets wet, growing from ragged
        middles. No measurable cost: 9.6 ms GPU raining at a lamp (`unreal/Perf/m2-rain.json`).
- [x] Parked unbranded cars from Fab: a generic saloon (85%) and coupé (15%) in our eight
      paints; vans stay ours. Nanite, anisotropy off, out of Lumen's indirect: 9.9 ms GPU at
      Renny Road, +1.0 (`unreal/Perf/m2-fab-cars.json`).
  - [x] More shapes: the Vehicle Variety Pack's hatchback (35%) and City Sample's people
        carrier (15%) join the saloon and coupé, in the same paints. Neither pack has a British
        van (City Sample's is an American step van), so vans stay ours. No cost: 10.4 ms with
        the GPU ~20% busy with other apps, against 10.45 for the garages in the same state
        (`unreal/Perf/m2-hatch-mpv.json`).
  - [x] Stand-ins before that: the data's 466 parked cars as our own generated models
        (`tools/cars`, six bodies, the Godot game's weights and eight paints). 9.45 ms GPU,
        +0.3 (`unreal/Perf/m2-cars.json`).
  - [x] The van, rebuilt (`tools/ue/make_van.py`, headless Blender): a medium panel van of no
        make, square-shouldered with a raked screen, black cladding and bumpers, nearside sliding
        door, barn doors, steel wheels with hubcaps, plain UK plates. Neither vehicle pack had a
        British one. No cost (`unreal/Perf/m2-van.json`, taken with other apps on the GPU).
- [x] MetaHuman Neil walking it with motion matching (not part of the gate, but it shows
      whether people sit right in the scene). Epic's Game Animation Sample is in `Content/`
      (motion matching on its UEFN mannequin); `unreal/Python/make_neil.py` builds Neil from the
      Orlando preset (auto-rig and skin textures from Epic's cloud), and the bench's `-Walker`
      walks him down a street with GASP's retarget on his body. Pavements and kerbs now collide.
      Low quality (card hair) costs +0.4 ms GPU (`unreal/Perf/m2-neil.json`); medium was +6.
  - [ ] Neil's clothes: the only free MetaHuman outfit is a T-shirt and shorts, so he's beige
        and barefoot. He needs the beige jacket, jeans and trainers (a Fab outfit, or modelled).

**Gate (both must pass):**
1. **Street View match:** frames side by side with Google Street View of the same spot;
   Todd/Soren can't tell at a glance which one is the game (daytime, overcast).
2. **Pipeline proven:** nothing on the street is hand-placed; delete it and PCG rebuilds it
   from the JSON.

**Result:** passed on Max's call, 10 December 2026, without the Todd/Soren side-by-side
(the shots are in `unreal/Bench/gate/`; do the blind test when the M3 street is ready, as a
check, not a gate). The pipeline is Python and C++ (`make_area.ps1` rebuilds the street from
the JSON in about four minutes), not Unreal's PCG graphs; that holds for M5's rollout.

**Check (not a gate):** record fps at 1080p while running and driving the street at night in
rain. If it's well under 60 here, fix it now; it only gets worse with the whole island.
- [x] Done on the wet night level (no falling rain yet), the bench now moving the camera along
      the street: driving 86 fps (10.9 ms GPU, 1% lows 73), running 88 fps (10.6 ms). Every
      frame over 60 (`unreal/Perf/m2-night-rain-moving.json`).
- [x] Redone with rain falling: driving 84.5 fps (11.1 ms GPU, 1% lows 73), running 86.5 fps
      (10.8 ms). Still every frame over 60 (`unreal/Perf/m2-rain-moving.json`).

**Budget for an RTX 2060 (6 GB):**
- Render below 1080p and upscale (DLSS works on RTX 20-series; TSR otherwise). Already upscaling
  from 1400x788 with TSR at High (2.6 ms); DLSS would likely halve that if the budget gets tight.
- Lumen in software mode, or 5.8's lighter mode. No hardware ray tracing.
- Overcast skies as the default (cheaper than volumetric clouds, and more like Pompey anyway).
- Video memory is the tight one with Megascans, Nanite and MetaHumans: the bench reports it
  (`vram_mb`); watch it every time something goes in.

**If it fails:** unfreeze Godot and bring the lessons back. Megascans textures, the better kit
and the lighting work all carry over. No sunk-cost spiral.

### M3: Playable core in Southsea and Fratton
Port the moment-to-moment game, using the Godot scripts as the spec.
- [x] Character controller and camera (Game Animation Sample as the base): `Player/StrangeTimeGameMode` + `ThirdPersonCamera`, `play.ps1`; 11.7 ms GPU standing, 12.6 walking Renny Road.
- [x] Neil and Kane as data assets (`personalities.gd` stats): speed, punch, Neil's 30 mph limiter: `Player/CharacterProfile`, `DA_Neil` / `DA_Kane` from `Python/make_profiles.py`.
- [x] Switching: whip-pan, sky cam across town, blackouts (`switch_manager.gd`): `Player/SwitchManager`, Tab; 11.3 ms GPU with Neil and Kane both out. Seat-swapping in a shared car (Buddy), Merged take-over and the glitch switch are in; show_scene still to do.
- [ ] Chaos Vehicles car with handling tuned against `car.gd`; nicking parked cars; tyre FX.
  - [x] One drivable car: `AStrangeCar` (C++ Chaos, the parked hatch's skeletal mesh), against car.gd 0-60 7.9 s (7.5),
        top 97.5 mph (97), 30-0 in 9.4 m (9.5) (`unreal/Perf/m3-car-tuning.json`, `tools/cars/cargd_ref.py`).
  - [x] Nicking parked cars: `AStrangeCar::NickNearest` swaps the parked instance for a live car in its spot and paint (hatch, saloon, coupe; vans later).
  - [x] Four bodies from one scaled model: hatch, sports car, SUV, pickup (Variety Pack rigs), each with its own mass, springs, brakes and wheel classes, all inside a few percent of car.gd's numbers (`unreal/Perf/m3-car-bodies.json`). A nick keeps the parked car's body. Van and box truck need rigging first.
- [ ] Melee; heat 0 to 3 belonging to the body; bobbies on foot; arrests (`wanted_manager.gd`, `police.gd`).
  - Done so far: Player/MeleeComponent (punch, health, knock-out) and Player/HeatComponent (heat 0-3, suspicion, cooling), with StrangeTime.Player automation tests. Now wired into the game mode (`AStrangeTimeGameMode`): left mouse punches (a procedural arm swing, no animation pack), a punch or a nicked car is a crime, the police's arrest blacks out and wakes Neil at Neil_Start with the heat gone, and the stars show top right (`Player/HeatStars`). Not done: a proper punch animation pack (Fab; needs Max), the custody suite, the police's heat-driven spawn rarely finds a spot (World's `UPoliceSpawner`).
- [x] Day/night with the real December sun, the weather states, lamps on at dusk, windows lit at teatime (`sky_cycle.gd`): `World/SkyCycle`; lamp lenses, windows and door glass read `MPC_World`, Fratton has 1285 lamp lights (dusk 8.90 ms GPU, midnight 8.97, noon 10.43: `Perf/m3-lamps-fratton-*.json`).
- [x] Minimap, big map, GPS along the road graph.
- [x] PCG + World Partition over Southsea and Fratton, the Acts 1–2 area.
  Built as a World Partition level without PCG graphs (Python and C++ build the geometry):
  `/Game/Maps/FrattonSouthsea`, 1.43 × 1.84 km, 6,101 buildings, 848 mesh cells of 64 m in 245
  streaming cells of 128 m (`unreal/Scripts/make_area.ps1 fratton_southsea`; Python 6.5 min, editor
  5.8 min). Starts `Neil_Start` (Walmer Road flat 2B) and `Napier_2B` are always loaded. Benched
  1080p on the 2060: standing 7.6 ms GPU, driving Winter Road 9.7 ms (99.9 % of frames at 60),
  walking Fratton Road 8.7 ms; VRAM 2.9 of 5.2 GB (`unreal/Perf/m3-fratton-*.json`).
  The seafront strip east to Clarence Pier is its own level, `/Game/Maps/SouthseaSeafront` (3.0 × 0.8 km,
  2,326 buildings, same origin as FrattonSouthsea so they line up; `make_area.ps1 southsea_seafront`):
  standing 8.1-9.6 ms GPU, driving the Esplanade 10.0 ms, p99 frame 14-16 ms, VRAM 3.5 GB. It has the
  terraces, roads, lamps and parked cars; the sea, prom, piers and groynes are M5.
  Still to do: HLOD.

**Done when:** you can walk out of Flat 2B, nick a car, get chased, switch, and black out,
all in Unreal, at 60 fps.

Scripted proof (`-Story=m3`, `Player/StoryRunner`, `unreal/Perf/m3-story-run.json`): on FrattonSouthsea, 1080p,
sun pinned, the run walks out of the start, nicks a car, is seen (2 stars), is arrested, wakes, Tab-switches to Kane
and blacks out in 42 s at 10.6 ms GPU (VRAM 3.3 of 5.2 GB, 97.7 % of frames at 60). The 400 ms "max" in each
beat is the beat's own screenshot; the real hitches are the first second (1.0 s, streaming) and the first
police spawn. Still rough: Neil_Start's camera sits behind a pair of bins, the nicked hatchback is flat grey
(`M_carpaint_0` lacks the SkeletalMesh usage flag), and the car is arrested after a few seconds, not chased.

### M4: Living streets
- [x] Generate traffic lanes from the `pompey.json` road graph (junctions, give-ways, roundabouts). `tools/ue/build_lanes.py`; no ZoneGraph, C++ reads the `.lanes.json` directly (`UI/LaneData.h`).
- [ ] Mass traffic: hundreds of cheap cars, promoted to full Chaos vehicles near the player. The cheap cars drive
  (`unreal/README.md`, Traffic); turning one into a real car when you nick or hit it is next.
- [x] Mass crowds on the pavements, denser on Commercial Road and Albert Road, emptier at 3 am and in rain: `Crowd/`, 200 people, +0.7 ms GPU and +1.2 ms game thread on Albert Road at noon (`Perf/m4-crowd-albert-road-*.json`); 11 people at 3 am in rain. People walk one road each and turn round at its end (no junction choices yet), mannequins near and grey capsules far.
- [ ] Look pass, Albert Road first (`unreal/README.md`, `Perf/look-albert-road.json`):
  - [x] Shops instead of warehouses, lighting by day, paving, parked cars, on `/Game/Maps/AlbertRoad`.
  - [x] Depth: the lighting now sees the buildings (it never had, on any map), deep shopfronts, bays, hanging signs, weathered paint.
  - [x] The same on FrattonSouthsea, SouthseaSeafront and Walmer Road (`Perf/look-every-map.json`): Fratton's drive 73 to 70 fps, its walk past the shops 83 to 73. Rebuilt again on 23 Dec with the house fronts (#101) and no collision on the kerb stones (#107): the crowd drive went from 72 to 76 fps, and its frames over 20 ms from 1.8% to 0.9%. The rules for anything new are in `unreal/README.md`.
  - [ ] People who aren't mannequins; shops that light the pavement at night.
  - [x] Street lamps where the map data has none (added in #108, look in #113): every non-service road in the four areas is now within 30 m of one. Counting all road, the share over 30 m fell from 30% to 22% in Fratton, 27% to 23% on the seafront, 53% to 40% on Walmer Road and 72% to 67% on Albert Road.
  - [ ] The blind Street View test (Todd/Soren).
- [ ] **Police cars that chase you**, which the Godot version never had.
- [ ] Reactions: people flee, film you, call it in.

**Done when:** a screenshot of Albert Road on a Friday night looks busy, and fps holds.

### M5: The whole island
- [ ] Roll PCG out over every housing zone, then the special cases:
  - the seafront (`data/seafront.json`): Common, prom, sea wall, balustrades, huts, the big blocks;
  - industrial estates (`sheds.py` logic ported to PCG);
  - the M275 decks and ramps (spline meshes from the `decks` list);
  - stations and trains (`TRAINS.md`), landmarks, the Spinnaker as a hand-finished hero model.
- [ ] HLODs for distance; the Spinnaker and tower blocks visible from everywhere.
- [ ] Perf check: driving the M275 flat out while tiles stream.

**Done when:** you can drive from Eastney to the M27 without a hitch, and nothing looks greyboxed.

### M6: The story
- [ ] Mission framework in C++ (start, pass, fail, chain; the go/drive/beat/inspect helpers from `mission.gd`).
- [ ] Port the 25 missions and five odd jobs from `scripts/missions/`; port the save system.
- [ ] The environmental hints: identical flats, the custody sergeant using the wrong name, overlapping missions.
- [ ] Voice recording and MetaHuman Animator facial capture for the scenes that need faces.
- [ ] Audio: library SFX and ambience; the score (see the risk below).

**Done when:** the full story plays through in Unreal, both endings.

### M7: Portfolio
- [ ] Packaged build, trailer, and a write-up of the OSM → PCG pipeline (the impressive bit for uni and jobs).
- [ ] Before/after: Godot v1 vs Unreal, same street, same time of day.

## Risks and pushback

- **The score is a story mechanic, not just audio.** Neil's piano and Kane's distortion are the
  same melody, crossfaded on a switch, and in Act 4 one never quite fades out. Library music only
  keeps that if the track comes as **stems in one key and tempo**. If you can't find one, keep
  the synthesised score (or commission one) and use library sounds for everything else.
- **60 fps isn't a gate.** Performance is far cheaper to design in than to claw back. If M2's
  check is bad, treat it like a failed gate.
- **Blueprints are binary.** Claude can't read or edit them. Keep logic in C++ and Unreal
  Python; use Blueprints only for thin glue that Max owns.
- **UE6 is coming.** 5.8 is Epic's last planned UE5 release; UE6 early access is aimed at
  late 2027. Stay on 5.8 for this whole roadmap and only look at UE6 once it's out of early access.
- **Unreal's learning curve is the real schedule risk.** Expect M1–M2 to take longer than
  everything after them.
- **Licensing:** no Fab/MetaHuman source files in public GitHub, ever. Unbranded cars. Real
  Portsmouth street names are fine; for a portfolio, real pub and shop names are a grey area,
  so swap them if it ever goes public as a game.
- **Exam seasons:** don't start a milestone in the run-up to summer exams. Finish or park the
  current one cleanly first.
- **Uncanny valley:** photoreal streets with stiff people look worse than stylised everything.
  If MetaHumans plus motion matching still look off in M2, fix that before M3.
