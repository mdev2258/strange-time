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
  - free switching (Tab), with a sky-cam transition across town, and
  - involuntary blackouts: fade to black, a few hours lost, wake up as the other one.
    These get more frequent every time. Getting knocked out also triggers one.

## World
- **Actually Portsmouth.** Southsea, Fratton, Old Pompey and Gunwharf from
  OpenStreetMap: the real street layout, squashed to 60% across so it's quicker to get
  round (heights and road widths stay real, so it doesn't feel like a model village).
  Terraces, the Spinnaker on the skyline, the seafront, constant drizzle.
- Where OSM has no building outlines (a lot of Southsea), the map builder fills street
  frontage with made-up terraced houses.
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
1. Neil at home. Nothing ever happens. Switch to Kane.
2. Kane goes to The Anchor to collect from Dodgy Dave.
3. Dave's skint. Fight.
4. Dave points Kane at a car on Walmer Road. Kane takes it.
5. Kane dumps it at the lock-ups, then **forced blackout**.
6. Neil wakes up and his car's gone. Kev saw "a nutter in a red jacket, built just like you".
7. Neil finds it at the lock-ups and drives it home.
8. Neil's knuckles are split and bleeding. He doesn't remember hitting anything.

## Team
Max + Claude.

## Next up (after the slice plays well)
- Tune car handling and the camera once you've actually played it.
- Proper character models and animation (Mixamo-style rig).
- Police cars that chase you, and traffic.
- North of Fratton (Kingston, North End, the harbour) if the map needs to grow.
- More hint layers: mirrors, CCTV, shop owners who recognise "both" of you.
