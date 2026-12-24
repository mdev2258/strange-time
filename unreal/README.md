# strange-time in Unreal Engine 5

The Unreal rebuild ([ROADMAP.md](../ROADMAP.md)). The Godot game in the folder above is
frozen at v1.0; the Python map tools in `../tools` are shared by both.

**Unreal Engine 5.8**, C++ (no game logic in Blueprints: they're binary, so Claude can't read
or edit them). Axes everywhere: **X east, Y south, Z up, centimetres.**

## What's where

```
StrangeTime.uproject
Config/                    # engine and game settings (Lumen, virtual shadows, TSR, DX12)
Source/StrangeTime/        # the C++ module
  BenchSubsystem.*         # -BenchSeconds=N: record frame/GPU times, screenshot, quit
  Vehicles/StrangeCar.*    # AStrangeCar: the drivable car (Chaos), tuned against car.gd
  Vehicles/CarTest.*       # -CarTest / -CarDrive: put a car in the game and measure or bench it
  Weather.*                # AWeather: wet streets and falling rain, live (st.Wetness, st.Rain 0..1)
  World/SkyCycle.*         # day/night and the weather, live: the December sun, st.Hour, st.Weather
Python/                    # editor scripts (run inside Unreal)
  make_bench_level.py      # builds /Game/Maps/Bench: a greybox street, December sun
  make_area_level.py       # builds /Game/Maps/<Area> (WalmerRoad), --night/--rain variants, from the map data
  make_sky_cycle.py        # /Game/World/M_SkyCycle, the sky SkyCycle paints
Scripts/                   # PowerShell, run from this folder
  check.ps1                # build + make the bench level + bench it: the one command
  make_area.ps1            # map data -> meshes -> level, for an area (default walmer_road)
  build.ps1 / make_level.ps1 / bench.ps1
Data/                      # map data cut from the island for PCG (tools/ue/export_area.py)
Content/                   # PRIVATE: not in this repo, it's in Diversion (see below)
```

## Setting up (once, on your PC)

1. **Unreal Engine 5.8** from the Epic Games Launcher. In its install options, tick
   *Editor symbols for debugging* (readable crash logs).
2. **Visual Studio 2026** (Community is fine): it's what Epic recommends for 5.8. Tick the
   workloads *Game development with C++* and *Desktop development with C++*, and make sure the
   **MSVC 14.50** toolset is in. Install just the one Visual Studio: with 2022 there too, the
   build tools have been known to pick 2022 instead. (2022 17.14+ is still supported, as a fallback.)
3. **Diversion** for `Content/` (diversion.dev): sign up, install the desktop app, create a
   repo called `strange-time-content`, and point its workspace at this folder's `Content\`.
   Content is private because Fab, Megascans and MetaHuman files can't be redistributed, and
   GitHub's copy of this project is public. (`.gitignore` keeps every `.uasset` and `.umap`
   out of git as a safety net.)
4. **Claude Code on the PC**, in this repo, so it can build and run the bench itself. Either
   install it there, or allow cloud sessions in the Claude desktop app's Remote Control
   settings: your PC is listed there but doesn't offer folders to cloud sessions yet.
5. In PowerShell, from this folder:

   ```powershell
   .\Scripts\check.ps1
   ```

   If PowerShell refuses to run scripts, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`
   once. The scripts find Unreal through the Epic launcher; if that fails, add `-Engine 'X:\wherever\UE_5.8'`
   or set `UE_ROOT`.

   That compiles the C++, builds the bench level, runs it for 20 seconds at 1080p and prints
   the report, with a screenshot in `Bench\`. **That's M1 done.**

The C++ and the scripts were written without an Unreal install to test them on, so the first
build may need a fix or two. That's the first job for Claude Code on the PC.

## The bench

```powershell
.\Scripts\bench.ps1 -Map /Game/Maps/Bench -Seconds 20 -Res 1920x1080
```

`report.json` has the average fps, the 1% low (the fps of the slowest 1% of frames, which is
what stutter feels like), frame and GPU times (avg / p50 / p99) and the share of frames that
made 60, and `vram_mb`: the game's video memory use against Windows' budget for it (on the
2060 that budget is about 5.2 GB, and it's the first thing Megascans will run out of). The GPU time is what Lumen and Nanite cost; if the frame time is much higher than the
GPU time, the CPU is the bottleneck. Every milestone's perf check is this script.

It also writes `gpu.txt`: one frame's GPU time per render pass (Unreal's `ProfileGPU`, boiled
down by `Scripts/gpu_profile.py`). When the GPU time goes up, that says which pass did it.
Every run starts from the project's quality settings (`Config/DefaultGameUserSettings.ini`);
`-Exec "<console commands>"` tries something else for one run.

`-View X,Y,Z,Pitch,Yaw` (cm, degrees) puts the camera somewhere other than the level's
PlayerStart: for overviews, and for matching a Street View photo's spot.
`-Path "X,Y,Z;X,Y,Z;..." -Speed <cm/s>` moves it along a line instead, looking ahead, to
bench running or driving; `python Scripts/street_path.py "Walmer Road" [--side 350 --z 170]`
prints a street from the map data as one.
`-Walker <character class> [-WalkerLook <actor class>]` walks a character down the `-Path`
instead, with the camera over his shoulder; for Neil:

```powershell
$p = python Scripts\street_path.py "Renny Road" --side 360 --z 100
.\Scripts\bench.ps1 -Map /Game/Maps/WalmerRoad -Path $p -Warmup 40 `
  -Walker /Game/Blueprints/SandboxCharacter_CMC.SandboxCharacter_CMC_C `
  -WalkerLook /Game/Characters/Neil/BP_Neil.BP_Neil_C
```

The character is the Game Animation Sample's (motion matching); `Python/make_neil.py` builds
Neil's MetaHuman (`--rig --textures` the first time: those are Epic cloud services), in Epic's free
Techwear Outfit from Fab; `--kane` builds Kane from Neil's character (same face, STORY.md) with a red jacket.
The first run after new content compiles shaders for a minute or two, so warm up long.
`-Game /Script/StrangeTime.StrangeTimeGameMode` benches as the player instead (Neil at the
PlayerStart, our camera): `Scripts/play.ps1` (or `Play.bat`) plays the same. `Play.bat` pulls the latest main, builds, and plays FrattonSouthsea (`-NoUpdate` skips the first two, `-Map` picks another level).

## Playing as Neil

`Source/StrangeTime/Player/`: `StrangeTimeGameMode` makes the player the Game Animation
Sample's character (its own input: WASD, mouse, Shift) dressed as Neil's MetaHuman
(`Dress()`, which the bench's walker uses too), at the PlayerStart tagged `Neil_Start` or any
PlayerStart. `ThirdPersonCamera` is the Godot game's `camera_rig.gd`: 4.2 m arm, 1.6 m up,
eased pivot, swept so walls pull it in; shorter indoors. It isn't the project's default game
mode, because the bench wants the spectator: pick it with `?game=` on the map.

Kane stands beside Neil and **Tab** switches (`Player/SwitchManager`): `?mode=buddy` whip-pans across,
`?mode=sky` (the default) pulls up 80 m, pans over town and drops on the other one, and a blackout
(fade, lost hours, wake up as the other one) comes on a timer once `bBlackoutsEnabled` is set.
`?companion=0` leaves Kane out, `?hud=0` leaves the HUD out (the minimap, bottom left, lives on `AStrangeTimePlayerController`). Neil and Kane run on `DA_Neil` / `DA_Kane`: walk, jog and jump speeds, and `AStrangeTimeGameMode::ProfileOf` gives the cars their power and limiter. **E** or **F** gets Neil or Kane into the nearest car (a live empty one, else a parked one is nicked, 3.8 m reach) and out again; in a car the camera sits 6.5 m back and the mouse looks round, and Tab still switches (the car is left with its driver in it). The car runs at the driver's limiter and power from `DA_Neil` / `DA_Kane`. **Left mouse** punches (a short procedural arm swing, alternating arms: `UMeleeComponent::SwingArm` rotates the upper arm and forearm on the hidden skeleton the MetaHuman copies): anyone it lands on is a crime (once each), and so is nicking a parked car; the wanted stars show top right and the police's arrest fades to black and puts Neil back at `Neil_Start` with the heat cleared. More test hooks: `?heat=<n>?heatat=<s>` sets the stars, `?punch=<s>` punches once a second from then on (`bench.ps1 -Extra "-Police=2"` sends officers after Neil). Test hooks: `?enterat=<s>` / `?leaveat=<s>` press E that long after spawn (the first walks him to the nearest parked car), `?switchagain=<s>` presses Tab a second time, `?switchat=<s>` presses Tab that long after spawn,
`?blackout=1` makes it a blackout, e.g. `bench.ps1 -Game "/Script/StrangeTime.StrangeTimeGameMode?mode=sky?switchat=6"`.

**The M3 run.** `-Story=m3` (with `-BenchSeconds` long enough, e.g. 150) plays the M3 done-when by script
(`Player/StoryRunner.*`): Neil walks out of `Neil_Start` to the nearest parked car, nicks it, is seen
(2 stars) and drives off, the police arrest him, he wakes at the start, Tab switches to Kane, and a blackout
swaps back. Each beat takes a shot (`shot-<n>-<beat>.png`) and `report.json` gets a `beats` list with that
beat's frame, GPU and game-thread times:
`.\Scripts\bench.ps1 -Map /Game/Maps/FrattonSouthsea -Warmup 30 -Seconds 150 -Game "/Script/StrangeTime.StrangeTimeGameMode?mode=sky" -UI -Extra "-Story=m3" -Exec "st.Hour 14, st.Weather overcast"`.

`.\Scripts\gate_shots.ps1` takes the M2 gate's frames: a screenshot at each of
`Scripts/gate_spots.py`'s spots on Walmer Road and its side streets (`Bench\gate\<n>.png`),
with the Street View link for the same spot and heading in `Bench\gate\spots.txt`.

## The car

`AStrangeCar` is a Chaos wheeled vehicle on the Vehicle Variety Pack's hatchback (`SK_Hatchback`,
the same car as the parked "hatch"), tuned against the Godot game's `scripts/car.gd`. Its wheel
bones are posed in C++ (`UStrangeCarAnim`), because the pack's own Blueprints are UE4 PhysX ones that
no longer load. The straight-line test needs no GPU, so it doesn't need the lock:

```powershell
& "<UE>\Engine\Binaries\Win64\UnrealEditor.exe" "<repo>\unreal\StrangeTime.uproject" /Game/Maps/WalmerRoad -game -nullrhi `
  -BenchSeconds=120 -BenchOut="<dir>" -CarTest       # writes <dir>\car_test.json
python ..\tools\cars\cargd_ref.py                    # what car.gd does, for comparison
```

That's 0-60 mph, top speed, the stop from 30, Neil's limiter (30 mph cap, 60% power) and the
lateral g at full lock, on a runway it lays 5 km up. To bench driving down a street:

```powershell
$p = python Scripts\street_path.py "Walmer Road" --z 30
.\Scripts\bench.ps1 -Map /Game/Maps/WalmerRoad -Seconds 18 -Warmup 8 -Extra "-CarDrive=`"$p`" -CarSpeed=900"
```

Known issue: full lock at 45 mph spins the car (it snaps round to 140 degrees in a second). Rear grip bias,
a speed-sensitive steering lock and lifting the throttle (`-CarCornerThrottle=0`) didn't cure it, so it's
unresolved: car.gd's tyre slides past about 7 degrees of slip and understeers, and Chaos's keeps gripping.
Straight-line numbers, braking and ordinary cornering match car.gd.

The mesh's own centre of mass came out 17 cm behind the midpoint and 69 cm up (car.gd has it at hub height), which made full lock at 45 mph spin the car; `CenterOfMassOverride` puts it 8 cm ahead of the midpoint and 38 cm up and it now holds a steady 1.1 g corner like car.gd's. If you change the COM, the per-axle spring rates in `StrangeCar.cpp` need re-measuring (`-CarTest` logs the ride height of each axle against the model's 27.1 cm).

Bodies: `AStrangeCar` is the hatchback; `AStrangeCarSports`, `AStrangeCarSuv` and `AStrangeCarPickup` are the Variety Pack's sports car, SUV and pickup. They're the same car model scaled by the body (mass, wheel radius, wheelbase, centre of mass; spring rates per kg on the axle, brake torque with mass x wheel radius, engine torque with mass, final drive with the driven wheel's radius, drag with mass), so nothing is tuned by hand per body, and each does about what car.gd does. `-CarTest -CarBody=sports|suv|pickup` measures one:

| body | mass | 0-60 mph | top speed | 30-0 | full-lock 45 mph, steady |
|---|---|---|---|---|---|
| hatch | 1100 kg | 7.8 s | 97.5 mph | 9.5 m | 1.10 g |
| sports | 1300 kg | 7.9 s | 97.6 mph | 9.8 m | 1.13 g |
| suv | 1800 kg | 7.7 s | 97.6 mph | 10.1 m | 1.00 g |
| pickup | 2000 kg | 7.7 s | 97.6 mph | 10.0 m | 1.00 g |
| car.gd | 1100 kg | 7.5 s | 97 mph | 9.5 m | |

(`unreal/Perf/m3-car-bodies.json`.) The streets park only these four, in these shares: hatch 60%, SUV 25%, pickup 10%, sports 5% (`tools/ue/build_area.py`, FAB_CARS), so a nicked car is the car that was parked. Add a body by adding a row to `BodyOf` in `StrangeCar.cpp`, a wheel-class pair and a car subclass.

Nicking a parked car: `AStrangeCar::FindParked(World, At, Radius)` asks whether there is one, `AStrangeCar::NickNearest(World, At, Radius)` does it. The nearest parked car (by mesh name: `SM_Hatchback`, `SM_SportsCar`, `SM_SUV`, `SM_Pickup`) is removed from its `InstancedStaticMeshComponent` and the same body appears live in its spot, heading and paint. A live car with nobody in it sits on its handbrake. `-CarNick=X,Y` tests it: with `-BenchView` it drives the car off after 5 s and leaves the gap. `-CarNickRow="X,Y,Z;X,Y,Z"` parks one of each body in a row down the first leg of that route (the Walmer route works), shoots it, nicks all four and shoots again (`nick-before.png`, `nick-after.png` in `-BenchOut`).

Car paint and glass (`Python/make_car_paint.py`, run in `UnrealEditor-Cmd` holding the lock): it rebuilds the shared `M_carpaint_0..7` in place (clear coat, a UK colour mix, road dirt on the sills), so every level and every nicked car follows without a rebuild. Each swaps only the flat paint colour of the pack's own body texture, so lamps, grille, bumpers and trim stay (the hatch's clear rear lamps are tinted red); which body it is on comes from the mesh's size, and made-up number plates (`tools/cars/make_plates.py`) sit at a fixed height per body (the registration goes by body and paint, so a nicked car keeps its own), so a new body or a rescaled one needs adding there. It also puts an opaque glossy `M_CarGlass` on each pack car's glass slot, because Nanite can't draw the pack's translucent glass.

Tyre effects (`Vehicles/TyreFx.*`, on every `AStrangeCar`): when a wheel's Chaos slip or skid passes about 1 m/s, it lays skid-mark decals along its path (an 80-decal pool per car; the oldest fade out first) and puffs smoke (a pool of 64 camera-facing quads in one instanced mesh; no Niagara, which can't be authored from code). Both stop beyond 60 m of the camera. The two materials come from `Python/make_tyre_fx.py` (run it once in `UnrealEditor-Cmd`). Test: `-CarRunway -CarSkid -CarChase` (a handbrake turn on the flat strip, chase camera, shots in `-BenchOut`).

## Shopping streets and the look pass

OSM often draws a whole block of shops as one outline, which the map classes as industrial, so Albert Road was
built as warehouses. For box areas `tools/ue/export_area.py` cuts those blocks (`parade()`) into two- and
three-storey buildings one to three shops wide with yards behind, and parks cars along the street
(`shop_parking()`). `tools/ue/shopfronts.py` gives each its shopfront: the trade is the map's where it has one,
the name is always made up, and neighbours don't share one. `M_shopglass` (`SHOP_HLSL`) draws the inside of the
shop behind the glass, lit as `MPC_World`'s Shops and Night say. `/Game/Maps/AlbertRoad` is a small area for working on this:

```powershell
python ..\tools\ue\export_area.py --area albert_road
.\Scripts\make_area.ps1 -Area albert_road
.\Scripts\look_shots.ps1 -Tag test -Skies "12 overcast;14 clear" -Spots shops,street
```

`make_area_level.py --materials` remakes the shared glass, lamp, ground, paint and stone materials without a
level build, and lets the parked cars' materials be instanced (without that their tyres draw pale grey).

If a street looks flat, check that the lighting can see the buildings: `-ExecCmds="ShowFlag.VisualizeGlobalDistanceField 1"`
should show them as solid shapes. Until 23 Dec `AreaMeshLibrary` made every mesh without a section info map, so the
engine built it an empty distance field and Lumen lit every street as an open field. Maps built before then
need a full rebuild to get theirs.

### The look, on every map

Max's call (23 Dec): the whole game looks like Albert Road does, and so does anything new.

- **Meshes go through `UAreaMeshLibrary::BuildAreaMeshes` or an importer.** One made any other way needs a
  section info map, or the lighting can't see it and the street goes flat. A new level gets the distance field
  check above before its PR.
- **No flat boxes.** Doorways, windows and shopfronts are set back; sills, bands and gutters stick out.
- **No clean paint.** Use the shared `M_paint_*`, `M_stone` and `M_Ground` rather than a new plain colour.
- **One sky.** `SkyCycle` sets the light for every map. Don't light or grade a level by hand to fix a shot.
- **Shots:** noon overcast, 2 pm clear and 8 pm, with `look_shots.ps1`, looked at before the PR and linked in it.
  Nothing pure black or burnt out by day. GPU stays under 13 ms at 1080p on the 2060.

## The crowd

`Crowd/CrowdSubsystem` keeps up to 200 people walking the pavements round the player, as Mass entities
(the MassGameplay plugin; `Crowd/CrowdMass` is their walk, `Crowd/CrowdPed` the close-up body). It's on
in the game itself (the `AStrangeTimeGameMode`) and nowhere else, so other benches aren't charged: `-Crowd=<n>`
on the command line or `st.Crowd <n>` in the console turns it on for a bench (0 off).

Each person walks one side of one road on the pavement `build_area.py` lays, one way about 1.5 m from the
kerb and the other about 0.9 m so they pass instead of walking through each other (each a little different,
none of it avoidance), and turns round at its end (junction choices are for later). Roads weigh by street: Albert Road and Commercial
Road 4, primaries 2.5, residential 1, service lanes 0.15. The number out follows the clock and the weather
(about 8% of 200 at 3 am, full from midday to 5, a bit under half again in heavy rain). People appear
90-140 m from the player and are binned 170 m away. Mass draws each one as the UEFN mannequin on a looping
walk inside 25 m (at most 40 of them, `st.CrowdBodies` / `st.CrowdBodyRange`), and as a person-sized cylinder
beyond, a dark coat over darker legs (`/Game/World/M_CrowdFar`). Neither goes into Lumen or the global distance
field, which cost about 1 ms a frame for 200 moving people. Each close-up person
gets a random coat colour and a slightly different height (`ACrowdPed`; the material is `/Game/World/M_CrowdPed`,
both materials are made by `Python/make_crowd_material.py`). For a shot with people close to the camera, `st.CrowdFillMax 2500`
(the crowd spawns round the camera, so `-View` benches get one too).

The three Mass processors that sort people by distance and draw them ship switched off; the subsystem
switches them on (and Mass writes that to `Config/DefaultMass.ini`).

## Traffic

`Traffic/TrafficSubsystem` keeps cheap cars driving the lanes (`Data/<area>.lanes.json`) round the player:
the parked cars' four bodies and eight paints, instanced, no physics. On in the game itself like the
crowd (up to 200, and no more than one per 50 m of the area's lane); `-Traffic=<n>` or `st.Traffic <n>`
turns it on for a bench (0 off), and the hour and rain thin it
the same way. `Traffic/TrafficSim` is the driving, with no UObjects so `StrangeTime.Traffic.Sim` can run
five minutes of it: keep a gap, slow for turns, stop for anyone in the road (a car left standing there is
given up on: whoever's stuck behind it is cleared when you aren't looking), give way, one car at a time
through a junction (short stretches between junctions make them one), don't enter what you can't clear,
and take turns on single-track streets (after 10 s of waiting you squeeze by instead, so nothing locks
solid). Cars appear and go out of view, 60-420 m away. The 8 nearest the player are solid. To make one a
real car, `Peek` / `Take` hand it over.

## Map data

`python3 ../tools/ue/export_area.py --area walmer_road` cuts Walmer Road (300 m round Neil's
flat) out of the island into `Data/walmer_road.json`. Format: [Data/README.md](Data/README.md).
It takes one-way streets and speed limits from `../data/ue/road_tags.json`, which
`python3 ../tools/ue/fetch_road_tags.py` refreshes from OpenStreetMap (they aren't in `pompey.json`).

Day and night run live (`World/SkyCycle`, the Godot game's `sky_cycle.gd`): one real second is a
game minute, the sun is where it really is over Portsmouth in December, and the weather wanders
between clear, cloudy, overcast, drizzle, rain, a downpour and fog, soaking the street as it goes.
A level starts as built (the day ones at noon, overcast; the night ones at ten; the wet ones raining).
To bench a time or a weather: `-Exec "st.Hour 16.25, st.Weather clear"`; `st.SkyCycle 0` leaves the
level as built. The sky material and `MPC_World` come from `Python/make_sky_cycle.py` (headless, once).

`MPC_World` is the day/night switch for everyone's materials, set every frame by `USkyCycle`: `Lamps`
(on at sunset, earlier under cloud), `Windows` (how many are lit: most at teatime, few at 3am),
`Night`, `Daylight`, `Shops`, `Work`. The same code turns every SpotLight in the level (the street
lamps, including World Partition cells as they stream in) on and off with `Lamps`.

The materials read it: lamp lenses (`M_lamp_glow_on`) glow with `Lamps`; windows (`M_Window`) and
door glass (`M_glass_night`) light with `Windows` and `Night`. `make_area_level.py` places the lamp
lights (tag `StreetLamp`) in every level, Fratton included. The map data only has lamps on roads 5.5 m and wider, so `build_area.py`
fills the gaps on every street but the service roads (30 m apart, one side under 7 m wide, staggered from 7 m;
marked `gen` in the mesh.json's `lamps`; check: `python tools/ue/test_lamps.py`). The lamps *look* is tuned at runtime,
not at build time, so a 66-minute Fratton rebuild isn't needed to change it: `st.LampScale` (1.3, on the
built 4000 lm), `st.LampCone` (84), `st.LampInner` (70), `st.LampRadius` (2800 cm) are applied to every
lamp by `USkyCycle` (0 on the last three means "as built"). The wide cone and long reach keep the road
readable between lamps 30 m apart, with a brighter pool under each, for about 0.3 ms of GPU over the old
tight pools (4, 50, 10, 1800). Known limit: the lamps cast no shadows, so a little light shows in the yards behind the
houses. After editing those three materials,
`py make_area_level.py --materials` rebuilds just them (seconds, not a level rebuild).

Night and dawn have their own dials: `st.NightFill` and `st.NightFillCloud` (16 and 3, the sky light after dark, clear and overcast), `st.NightEV` (1.5,
the night exposure; lower is brighter), `st.MoonLux` (0.6, a clear full moon) and `st.LampDay` (0.04, what
is left of a lamp once the day is up, or an 8 am lamp burns the road white). Shop glass and lit windows
throw light on the street without any lamps: they are brighter to Lumen than to the camera
(`emit_with_spill`; `SHOP_SPILL`, `WINDOW_SPILL`). A level or `--materials` run from a checkout without
that puts the old glass back in the shared `Area/Materials`.

The day sky is a CC0 HDRI that `python3 ../tools/ue/fetch_sky.py` downloads to `Saved/Sky/` (without
it the levels fall back to a grey gradient).

`.\Scripts\make_area.ps1 -Area walmer_road` turns that into the levels `/Game/Maps/WalmerRoad` and `WalmerRoadNight` (same meshes, lamps and windows lit) and `WalmerRoadNightRain` (wet):

1. `../tools/ue/build_area.py` (plain Python, needs `pip install shapely numpy`) works out
   the geometry: roads, pavements and kerbs, every building's walls, roofs and chimneys, in
   50 m cells. Terrace rows (often one OSM outline for a whole street's worth) are cut into
   houses a style's width apart (`UNIT` in `tools/pompey/kit_place.py`), each with its own
   pitched roof and stacks on the party walls; other buildings get a flat roof behind a parapet.
   Street walls get real holes for windows and doors, and a list of the house kit's parts
   (`assets/kit/house_kit.glb`) that fill them. It writes `Saved/Area/walmer_road.mesh.json`
   and the kit's parts as `Saved/Area/kit.mesh.json`.
2. `Python/make_area_level.py`, in the editor, hands that to the C++ `UAreaMeshLibrary`, which
   makes one Nanite mesh per cell in `/Game/Area/walmer_road` and one per kit part in
   `/Game/Area/Kit`, then builds the level round them, the kit parts as instances. Its
   materials must be flagged for Nanite and instancing: without that the game quietly draws
   the meshes' low-poly fallbacks (look for `missing usage flag` in the log).
   Where Fab has a real surface (`SURFACES` in the script: Megascans asphalt, render, slate; brick is `M_BrickScan`, world-projected),
   the meshes use an `MI_<name>` instance of it, tiled to its real size and its textures capped
   at 2K; everything else is a flat `M_<name>` stand-in. A kit part named with a full asset path
   (`/Game/...`, e.g. the Megascans kerb stones) is placed as that mesh as it is; a
   `__<slot>=<material>` suffix swaps one of its slots (the Fab cars get our paints that way),
   and the script switches Nanite on for such meshes and copies any engine-side master
   material into `/Game/Fab/Materials` with the flags it needs.
   Surfaces that get wet have an `MI_<name>_wet` child (the flat ones are `MI_<name>` of
   `M_Flat` so they can blend); each level's Weather actor blends between the two.

Nothing in the level is placed by hand: delete it and the script makes it again from the data.

## Minimap

`Source/StrangeTime/UI/`: `UMinimap` is a round radar, drawn straight in Slate from `FMapData` (the roads and buildings in `Data/*.json`, picked from the map name). It rotates with the camera, zooms out when you drive, and takes a `Route` (the GPS line), a `Waypoint` and flashing `Blips`. Add it from C++ with `CreateWidget<UMinimap>(PC)` and put it in a corner; no Blueprint needed.

For checking it without the game's HUD: `st.Minimap 1` shows it bottom left. To get widgets into `shot.png`, bench with `-UI` (`.\Scripts\bench.ps1 ... -UI -Exec "st.Minimap 1"`). Cost is in the noise (Walmer Road 11.82 ms GPU on, 11.88 off; `Perf/m3-minimap-*.json`).

### Big map and GPS

`UMapUI` (a world subsystem) holds the mission waypoint, your own waypoint, the blips and the sat-nav routes; the radar and the big map (`UBigMap`) just draw them. `UMapUI::ToggleBigMap()` is the M key: it pauses the game; Esc or M gets back. Pan with drag or WASD, zoom with the wheel, right-click / double-click / Enter drops a waypoint on the nearest road. The route comes from `FMapData::Route`, an A* over the road points (roads join where they share a point exactly), obeying one-ways only when the radar says you're driving. Roads in the area data are not all joined up; where the two ends are in separate pieces there is no route.

Quick looks: `st.BigMap 1`, `st.Waypoint <x> <y>` (level cm) or `st.Waypoint off`, with `bench.ps1 -UI`. Big map open on Walmer Road: 11.41 ms GPU (`Perf/m3-bigmap.json`).
