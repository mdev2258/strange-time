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
  Terraces, the Spinnaker on the skyline, the seafront, near-constant drizzle.
- **Day, night and weather.** The clock runs a minute a second and the sun sits where
  it really does over Portsmouth in December: up about eight, never above 16 degrees,
  gone by four. Lamps come on at dusk (earlier under heavy cloud), windows light up
  for teatime and go out after midnight, shops shut. Weather wanders between clear,
  cloudy, overcast, drizzle, rain, downpours and sea fog; rain soaks the roads, which
  puddle up, ripple while it's still coming down, and take hours to dry. Missions that
  need rain ask for it.
- Where OSM has no building outlines (a lot of Southsea), the map builder fills street
  frontage with made-up terraced houses.
- **House kit.** Up close, house fronts get real 3D parts: stone sills and lintels,
  brick arches, stucco hoods, Victorian door cases, canted bays with leaded roofs,
  porches, doorsteps, chimney stacks with pots, gutters and downpipes, plus the clutter:
  alarm boxes, sky dishes, meter boxes, TV aerials, council balconies. Each housing
  style dresses its houses its own way. Further off, the wall shader paints the same
  windows on the same grid, so nothing jumps when the parts fade out.
- Story locations sit on real streets: Neil on Walmer Road, Kane on Napier Road, The
  Anchor on Albert Road, Hollis Local on Fratton Road, the nick on Winston Churchill
  Avenue, the lock-ups off Orchard Road.
- **End goal:** full open world. **Plan:** grow it outward from the vertical slice.
- **Engine:** Godot 4, third-person camera, realistic-ish art eventually. Greybox until
  the mechanics feel right. If we use asset packs, keep them to one consistent source.

## Gameplay (slice)
- Walking, driving (from day one), melee fighting, missions.
- **No dialogue trees or clue items.** Hints come from:
  - **The environment:** both flats share the same layout, mug, stain, poster and
    "Flat 2B" door sign.
  - **Mission design:** missions overlap. Kane is told to steal a car on Walmer Road;
    Neil's car is stolen from outside his flat on Walmer Road.
  - (Plus a few one-line barks, a glitchy blackout screen, and the clock jumping.)
- **Everything's voiced** (dialogue, narration, barks), but it's still just lines:
  the speaker's written into each one (`Kane: "..."`) and the voice follows from
  that. Narration is a thought, in the voice of whoever you're playing.

## Sound
- **All synthesised** (`tools/audio/make_audio.py`), so it's one consistent source,
  like everything else here. The one exception is voices: synthesis can't do a
  Pompey accent, so they're cloned from our own recordings (Chatterbox, MIT) and
  baked offline. See [tools/voices/README.md](tools/voices/README.md).
- **Kane's voice drifts into Neil's.** One person voices both. Act 1 is that person's
  Danny impression, pitched down and roughed up; each act takes some of the disguise
  off; Act 4 is Neil's own voice. Where Kane's voice comes from drifts too: his body
  in Act 1, your head by Act 4. Nobody's told.
- **Who you talking to?** In Act 1, when Kane talks with people about, they react to
  Neil. Never to Kane.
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
