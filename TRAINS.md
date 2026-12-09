# Trains

Rideable trains on the real Portsea Island line, used as fast travel. This file
records the design decisions. Phases 1 to 3 are built; the story is next.

## What they do
- Trains run the real line on a timetable. You can board at any station, ride in
  real time while the island streams past, and get off at any stop. Hold a button
  to fade-skip to the next stop.
- Stations: **Portsmouth Harbour, Portsmouth & Southsea (high and low level),
  Fratton, Hilsea** (Hilsea is new: a simple halt). North of Hilsea, trains leave
  over Portcreek and vanish into the fog bank or tunnel where the map ends.

## Fleet (third-rail EMUs, real liveries)
| Class | Operator | Unit | Runs as | Pattern |
|---|---|---|---|---|
| 450 Desiro | SWR | 4-car | 4 / 8 / 12 | Stopper: all four stations; some terminate in PNS low level |
| 444 Desiro | SWR | 5-car | 5 / 10 | Waterloo fast: Harbour, PNS, Fratton (skips Hilsea) |
| 377 Electrostar | Southern | 4-car | 4 / 8 | Coastway: Hilsea, Fratton, PNS, Harbour |

Modelled in headless Blender like the cars (`tools/cars/make_cars.py`). They must
be right: profiles, cab ends, door positions and formations to the real thing.
Stopping patterns are a first guess, so check them before phase 3.

## Track
- Centrelines come from OSM `railway=rail`, extracted by a new small script into
  `data/rail.json`, so the 15-minute tile rebuild isn't needed.
- **Viaduct.** The PNS to Harbour stretch is raised over the streets. Generate
  a brick viaduct/embankment along the OSM bridge sections, with arches over the
  roads. (`build_map.py` currently drops rail on bridges, line ~639.)
- Rails, sleepers, ballast and the **750 V third rail**. No overhead wires.
- Palisade fencing along the whole line. Neil can't climb it; Kane can.
  On the tracks, a train or the third rail is an instant knockout, then a blackout,
  and you wake up as the other one somewhere else (there's no death).

## Timetable
- The game clock runs at 60x and trains move at real speed, so **headways are
  in real seconds**: each pattern every ~3 to 4 real minutes. The game clock only
  sets the first and last trains (no service ~00:30 to 05:00).
- Dot-matrix boards show the next trains, counting down in real time.

## Stations
Full stations, walkable inside and laid out like the real ones:
- concourses, ticket offices and machines, a station shop and cafe, toilets, waiting rooms;
- platform slabs at the real height and length (12-car at the big ones), yellow lines;
- Fratton's footbridge; stairs, ramps and lifts up to the raised platforms (Harbour, PNS high level);
- ticket barriers (Kane vaults them), dot-matrix departure boards, waiting passengers;
- Harbour's link through to the ferries; the Hilsea halt stays small, because the real one is.

Each station's layout is checked against real photos and plans before it's modelled.
Interiors are built in code like the rest of the map. They're real walkable space
(not teleport rooms like the flats), so the camera, police and pedestrians all work inside.

## Riding
- A **seated state, like a car**: press E at the doors and you sit. The camera orbits
  the train, or switches to a window view. No walking inside. Followers sit too
  (the same as `doors.gd`).
- **Fares:** Neil auto-buys a ticket (money off). Kane fare-dodges. If an inspector
  is aboard, Kane gets a few seconds' warning ("Tickets, please") and can bail
  at the next stop; if he's caught, it's +1 heat, which belongs to the body.

## Sound (synthesised, no samples)
The Desiro's (450/444) rising stepped traction whine, the 377's hum, rail joints,
third-rail shoe arcing on wet nights, door beeps, the station chime. Announcements
are text on screen and on the boards, with no voice.

## Story
- **Free-roam hints:** with Kane "riding along", the inspector checks one ticket
  ("Just yourself, is it?"). The window reflection shows one person in the seats.
- **Matchday (11):** Neil and Lou get the train to Fratton: a packed 10-car 444, fans,
  the station crush.
- **Blackouts on board:** a new blackout spot. Wake up as the other one at the end of
  the line (Hilsea, in the fog), hours later.
- **Odd job, Kane, fare-dodge runs:** Tully wants a parcel moved across the island
  with no ticket trail. Ride A to B, beat the inspector (bail at the right stop
  or vault the barrier before the BTP arrive), deliver. Hint: the clean ticket in
  your pocket is in Neil's name.

## Build order (one PR each)
1. **Stations and track:** `data/rail.json`, track, third rail, viaduct, fencing,
   then full stations (concourses, ticket offices, shops, toilets, platforms,
   footbridge, stairs and lifts, barriers, boards) and the Hilsea halt. This is the
   biggest phase, so it may split into one PR per station.
   *Done:* track, viaduct, bridges, fence, and all five stations (Harbour,
   PNS, Fratton, Hilsea, Cosham). Layouts follow OSM; interiors are invented,
   and the PNS lift is for show (take the stairs).
2. **Train models:** 450, 444 and 377, with real liveries and formations.
   *Done:* cab and intermediate cars for each class, coupled into real
   formations and parked at Harbour, PNS and Fratton. Shades are matched by eye
   to photos; no lettering or unit numbers yet.
3. **Moving:** timetabled trains on the track, boarding, the seated ride and skip,
   track collisions, synth audio.
   *Done:* `tools/rail/make_routes.py` finds the real paths (left-hand running,
   no reversing at junctions) from the map edges to each terminus road and
   lists the platforms on them; `scripts/train_service.gd` runs them. Patterns:
   444 London Waterloo (Harbour, PNS, Fratton) and 450 London Waterloo and 377
   Brighton (all stations) every 6 real minutes, 450 Southampton via Cosham and
   450 Havant from PNS low level every 12. Trains appear in the fog at the east
   (Havant) or west (Fareham) edge, call, turn round at Harbour or PNS low
   level (taking a free platform road on the approach, held at a signal if
   there isn't one), and leave again. Look-ahead signalling keeps them apart,
   braking curves bring them in. E by an open door to sit (your mate sits
   too), E at a stop to get off, hold Space to skip to the next stop, V for the
   window seat. Through trains put you off at their last stop on the island.
   Departure boards count down live. Synth sounds: the Desiro's stepped whine,
   the Electrostar's hum, rolling, rail joints, shoe arcing on wet nights, door
   beeps, the chime and the horn. Tested by `tools/test/train_sim.gd` (an hour
   of timetable, headless) and `tools/test/train_ride.gd` (a ride in the game).
4. **Story:** fares and the inspector, hints, the Matchday rework, train blackouts,
   the dodge-run job.
