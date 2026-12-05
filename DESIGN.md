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
- Grim British town (Portsmouth/Southsea energy): terraces, a pub, lock-ups, a corner shop,
  a sea wall, constant drizzle.
- **End goal:** full open world. **Plan:** grow it outward from the vertical slice.
- **Engine:** Godot 4, third-person camera, realistic-ish art eventually. Greybox until
  the mechanics feel right. If we use asset packs, keep them to one consistent source.

## Gameplay (slice)
- Walking, driving (from day one), melee fighting, missions.
- **No dialogue system or clue items.** Hints come from:
  - **The environment:** both flats share the same layout, mug, stain, poster and
    "Flat 2B" door sign.
  - **Mission design:** missions overlap. Kane is told to steal a car on Mill Road;
    Neil's car is stolen from outside his flat on Mill Road.
  - (Plus a few one-line barks, a glitchy blackout screen, and the clock jumping.)

## Slice story beats
1. Neil at home. Nothing ever happens. Switch to Kane.
2. Kane goes to The Anchor to collect from Dodgy Dave.
3. Dave's skint. Fight.
4. Dave points Kane at a car on Mill Road. Kane takes it.
5. Kane dumps it at the lock-ups, then **forced blackout**.
6. Neil wakes up and his car's gone. Kev saw "a nutter in a red jacket, built just like you".
7. Neil finds it at the lock-ups and drives it home.
8. Neil's knuckles are split and bleeding. He doesn't remember hitting anything.

## Team
Max + Claude.

## Next up (after the slice plays well)
- Tune car handling and the camera once you've actually played it.
- Proper character models and animation (Mixamo-style rig).
- Second district, more NPCs, pedestrians and traffic.
- More hint layers: mirrors, CCTV, shop owners who recognise "both" of you.
