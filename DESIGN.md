# Design: strange-time

The name is a Fight Club reference. The game is not about time.

## Core
- **Genre:** story-led psychological game in a GTA-style open world.
- **Hook:** GTA-style character switching between two playable characters, who turn out
  to be two personalities of the same person. Hints build throughout, Fight Club style.
- **The two:** opposites.
  - **Neil:** timid and law-abiding. Weak punch, slow, drives with a 30 mph limiter.
  - **Kane:** reckless and chaotic. Hits hard, fast, drives like a lunatic.
  - Same body, same height, same face. Only the clothes differ.
- **Switching:** a mix of
  - in Act 1, a whip-pan between Neil and Kane standing side by side (the buddy phase),
  - from Act 2, free switching (Tab), with a sky-cam transition across town, and
  - involuntary blackouts: fade to black, a few hours lost, wake up as the other one.
    These get more frequent every time. Getting knocked out also triggers one.

## World
- **Actually Portsmouth.** The whole of Portsea Island from OpenStreetMap at real
  scale, bridges off the island included, streamed in 400 m tiles around you. Each
  street's housing style comes from data/housing_zones.json, checked on Street View.
  Flat, except the motorway: the M275 is up on its flyovers and ramps (Rudmore,
  Tipner, the M27 junction), so there's somewhere to drive that isn't a terrace.
  Terraces, the Spinnaker on the skyline, the seafront, near-constant drizzle.
- **Day, night and weather.** The clock runs a minute a second and the sun sits where
  it really does over Portsmouth in December: up about eight, never above 16 degrees,
  gone by four. Lamps come on at dusk (earlier under heavy cloud), windows light up
  for teatime and go out after midnight, shops shut. Weather wanders between clear,
  cloudy, overcast, drizzle, rain, downpours and sea fog; rain soaks the roads, which
  puddle up, ripple while it's still coming down, and take hours to dry. Missions that
  need rain ask for it.
- Where OSM has no building outlines (a lot of Southsea), the map builder fills street
  frontage with made-up terraced houses. Never on the seafront, though, and never on a
  strip between a road and a park.
- **The seafront** is built the way Street View shows it (data/seafront.json). The
  Common is open grass to the kerb, with a stone balustrade along Clarence Parade and
  the South Parade gardens. Clarence Esplanade has a wide pale concrete prom behind a
  low sea wall. East of South Parade Pier it's red-and-buff paving with grey railings
  as far as Canoe Lake, then shingle, wire-fenced pitch and putt, beach huts, and the
  lawns in front of Eastney barracks. The lamps are the blue Victorian doubles, and the
  big blocks (Fastnet House, Rose Tower, Pendragon) are their real height.
- **House kit.** Up close, house fronts get real 3D parts: stone sills and lintels,
  brick arches, stucco hoods, Victorian door cases, canted bays with leaded roofs,
  porches, doorsteps, chimney stacks with pots, gutters and downpipes, plus the clutter:
  alarm boxes, sky dishes, meter boxes, TV aerials, council balconies. Each housing
  style dresses its houses its own way. Further off, the wall shader paints the same
  windows on the same grid, so nothing jumps when the parts fade out.
- **Industrial estates** (Burrfields, the airport site, Hilsea, the ferry port) are
  sheds, not houses (tools/pompey/sheds.py): profiled steel or old asbestos-cement
  cladding over a block or brick plinth, shallow portal-frame roofs with rooflights,
  roller shutters with floodlights over them, a side door, an office or trade counter
  on the end that faces the road, a sign board. Out front: yellow bollards, white vans
  backed up to the doors (nickable), lorry trailers, pallets, skips, containers, and
  steel palisade round the yards where OSM has a fence. Shutters go up and offices
  light up in working hours.
- Story locations sit on real streets: Neil on Walmer Road, Kane on Napier Road, The
  Anchor on Albert Road, Hollis Local on Fratton Road, the nick on Winston Churchill
  Avenue, the lock-ups off Orchard Road.
- **End goal:** full open world. **Plan:** grow it outward from the vertical slice.
- **Engine:** Godot 4, third-person camera, realistic-ish art eventually. Greybox until
  the mechanics feel right. If we use asset packs, keep them to one consistent source.

## Gameplay (slice)
- Walking, driving (from day one), melee fighting, missions.
- **No dialogue system or clue items.** Hints come from:
  - **The environment:** both flats share the same layout, mug, stain, poster and
    "Flat 2B" door sign.
  - **Mission design:** missions overlap. Kane is told to steal a car on Walmer Road;
    Neil's car is stolen from outside his flat on Walmer Road.
  - (Plus a few one-line barks, a glitchy blackout screen, and the clock jumping.)

## Sound
- **All synthesised** (`tools/audio/make_audio.py`), so it's one consistent source,
  like everything else here.
- **The town:** rain (light and heavy, following the weather), wind, distant traffic,
  gulls by day. Sit in a car and the outside goes dull.
- **One tune, two people.** Neil's theme is a timid felt piano; Kane's is distorted
  bass, drums and a nasty lead. They're the same melody over the same chords, in sync,
  and a switch just crossfades between them. Nobody's told. Once they're one body
  (Act 4), the other theme never quite goes away.
- **Heat** brings in a ticking string ostinato in the same key, and a bobby's whistle
  every time the level goes up.
- **Blackouts:** ringing ears and a heartbeat while everything else ducks away.

## Wanted level (shared)
- Heat goes from 0 to 3. Punching pedestrians or police, running people over and
  nicking the panda car all raise it.
- **It belongs to the body, not the personality.** Kane kicks off, you switch to Neil,
  and the police come for Neil. The first time it happens, Neil wonders why.
- Bobbies on foot spawn on the nearest road and run at you. They're faster than Neil
  and slower than Kane. Hold still near one for ~1 s and you're nicked: fade out, a few
  hours gone, released from the station. The custody sergeant keeps calling you by the
  *other* name.
- Stay out of their sight for 12 s to drop a level.
- No police cars chasing you yet. Driving AI is its own job.

## Slice story beats
The slice is being reworked so Neil starts alone and meets Kane outside The Anchor.
Kane then follows him round as a buddy for Act 1. The full mission list is in
[STORY.md](STORY.md). The current build still plays the old version: Neil at home,
Kane collects from Dave and nicks a car, then Neil finds his car gone. That moves to
Act 2 (mission 16).

## Team
Max + Claude.

## Next up (after the slice plays well)
- Tune car handling and the camera once you've actually played it.
- Proper character models and animation (Mixamo-style rig).
- Police cars that chase you, and traffic.
- North of Fratton (Kingston, North End, the harbour) if the map needs to grow.
- More hint layers: mirrors, CCTV, shop owners who recognise "both" of you.
