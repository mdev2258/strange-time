# Story: strange-time

The whole story, told as missions. It's built round what the slice already has: Neil,
Kane, Dodgy Dave, Kev next door, the custody sergeant, Flat 2B, the lock-ups, the shared
wanted level, and blackouts (including the one you get from being knocked out).

Nothing here needs a dialogue system. The story comes from missions that overlap, the
environment, and one-line barks.

## The problem this story has to solve

Players will guess "Kane isn't real" almost straight away. The README quotes Fight Club,
Kane has Neil's face, and nobody else talks to him. So **don't try to hide it.** Play it
as dramatic irony: the player knows before Neil does, and spotting the hints is the
fun. The real twist comes after that reveal (Act 4): **who Kane is, and who was
driving.**

Keep it away from a beat-for-beat Fight Club too. The sparring is two men behind some
garages, not a club. The bonding is driving fast, not fighting. And the second half is
about a brother, not an anarchist.

## The truth (what the player doesn't know yet)

- His name is **Neil Kane**. "Kane" isn't another person. It's his surname.
- He had an older brother, **Danny Kane**. Everyone round Albert Road just called Danny
  "Kane". Danny was loud, fast, owed money all over town and was loved anyway.
- Two years ago Danny died in a crash on **Clarence Esplanade**, by Southsea Castle.
  Neil remembers Danny driving. **Neil was driving.** Danny had made him go faster.
- Neil couldn't live with that, so part of him became Danny. Kane holds the memory
  and the guilt, and he does everything Neil won't.
- That's why Neil never goes over 30. It isn't who he is. It's what happened.

## The cast

| | Who |
|---|---|
| **Neil** | Timid. Works nights at Hollis Local. Lives alone on Walmer Road. |
| **Kane** | Turns up out of an alley in a red jacket and becomes his best mate. Actually Neil being Danny. |
| **Dodgy Dave** | Small-time. Went to Danny's funeral, so the man who decks him outside The Anchor scares him stiff. |
| **Kev** | Neil's neighbour. Nosy, harmless, always losing his cat. |
| **Tully** | Runs the lock-ups. Danny owed him. He knows exactly what's going on with Neil and uses it anyway. The villain. |
| **Lou** | Neil and Danny's sister. A nurse. She's been covering for Neil for two years. |
| **The sergeant** | Calls him "Mr Kane". Correct, as it turns out. |

## Systems the missions lean on

All of these belong to the **body**, like the wanted level already does:

- **Wallet.** One shared pot of money. Neil earns it and Kane spends it.
- **Grudges.** Anyone Kane beats up remembers the face, and has a go at Neil later.
- **Enemies only fight the active character.** This is already true in the code:
  `npc_thug.gd` asks the switcher who's active and only swings at them. In the buddy
  phase it's a hint: nobody ever throws a punch at Kane while you're playing Neil.
- **Two kinds of switching.** In Act 1 it's a quick whip-pan between two people
  standing next to each other. From Act 2 it's the sky-cam across town.
- **Neil's punch grows.** Each sparring session with Kane bumps Neil's punch up a
  notch. He's learning Kane's moves, which were always his own moves. It pays off in
  Act 4.

## Act 1: The Meeting (the new slice)

Neil starts alone. Kane walks into his life as a separate person you can see, and he
stays beside you for the whole act.

**1. Late Shift (Neil).** Clock off at Hollis Local on Fratton Road. Drive down to
Albert Road for a takeaway with the 30 mph limiter on. Teaches walking and driving.

**2. The Anchor (Neil, then Kane).** Dodgy Dave and two mates are blocking the pavement
outside The Anchor and start on Neil over a scraped bumper. You can try fighting, but
Neil's punches barely land and you go down. Before Dave can kick him, **Kane steps out
of the alley** in the red jacket. The camera stays tight so you don't get a good look
at his face. **First switch:** a whip-pan snap to Kane, who floors Dave in two hits.
As Dave gets up he stares at Kane like he's seen a ghost.
Kane: "Come on, mate. Let's get a pint."
Inside, Neil orders two pints. The barman puts down one: "Just the one, yeah, Neil?"
Kane's already in the corner booth with a glass.

**3. Lessons (both).** Kane takes Neil out on the seafront at night. "Go on. Faster."
Neil's capped at 30, so switch to Kane to drive. Look across and the passenger seat
is empty, or Neil's asleep against the window. He wakes up when you switch back. Kane
drives like a lunatic but **always brakes for one corner by the Castle**, and won't
say why. Kane's driving raises heat, so switch back to Neil to cruise past the police.
> The bonding activity is Kane making Neil go faster, which is exactly what Danny did
> the night he died. The game is setting up the finale from mission 3.

**4. Sparring (both, repeatable).** Kane trains Neil behind the Orchard Road lock-ups,
one on one. Tully's lads lean on the shutters and laugh. You assume it's because
Neil's getting battered. Each session, Neil's punch gets a little better.

**5. Two on Three (both).** Dave's back with mates. It's a proper street brawl with
both of you, snapping between them. Watch closely and nobody ever swings at whoever
you're not playing. Win, and Kane says: "Told you, mate."

**6. Home (Neil).** Drive home. Kane gets out on Albert Road: "See you tomorrow,
Neily." Kev's on the doorstep at Walmer Road: "Who were you shouting at out there?"
**End of the slice.**

## Act 2: The Drift

**7. Flood (Neil).** The first blackout. Neil wakes up to the bath overflowing and the
ceiling down in Kev's flat below. He doesn't remember running it. The landlord evicts
him on the spot.

**8. Napier Road (both).** Kane takes Neil to his "squat": Flat 2B, Napier Road, the
same layout as Neil's old flat but damp and trashed. The second bedroom is **locked**.
Kane: "Leave that one." There's a letter on the mat addressed to **"Mr Kane"**, so you
read it as Kane's post. The electric's paid by a standing order. If you look at the
statement, it's from Neil's account.
> This becomes the hub. The locked door sits there for the rest of the game.

From here **Kane stops hanging around.** He's out on "errands", and Tab becomes the
sky-cam switch across town, because Neil thinks Kane's off doing his own thing.

**9. Errands (Kane).** Tully gives Kane a list of people who owe money round Albert
Road. One runs (a foot chase), one has mates (a fight), and one pays straight away,
white as a sheet: "I thought you were... sorry. Sorry." The wallet goes up, then Kane
spends half of it in The Anchor.

**10. Delivery Boy (Neil).** A Hollis Local delivery round: timed drops with a damage
meter for the eggs. One customer is a man from mission 9. He slams the door on Neil.
The wallet's short again.

**11. Matchday (Neil).** Lou turns up with two tickets to Fratton Park. The ticket at
the turnstile reads **D. KANE**. Afterwards, one of Dave's mates squares up to Neil in
the pub. Neil's better than he was, but not enough. Get knocked out and you black
out...

**12. Afters (Kane).** ...and wake up as Kane outside the same pub, mid-fight. Win it,
then lose the police.

**13. Tail (Kane).** Tully wants to know who's been asking about him. Follow a small
blue car without being spotted. It parks outside Neil's old place on Walmer Road and a
woman goes up to see Kev about the flood. Kane stops dead: "**Lou?**"
> Why does Kane know Neil's sister?

**14. Night Shift (Neil).** Work the till at Hollis Local. You get a forced blackout
mid-shift...

**15. The Till (Kane).** ...and you're Kane, in the same shop, holding a balaclava.
Empty the till and get away with heat 3.

**16. The Overlap (Neil).** Neil wakes up in Flat 2B with split knuckles, and his car's
gone. This is the current slice's car-theft mission moved here, and most of the code
gets reused. Kev rings: he saw Neil "screaming at thin air outside The Anchor".

## Act 3: "Why do people think I'm you?"

**17. Gunwharf (Kane).** Tully's job: torch a debt collector's car near Gunwharf.
Petrol can, lighter, and a getaway with heat 3.

**18. Custody (Neil).** Neil gets nicked on Winston Churchill Avenue. The sergeant
doesn't bother asking about anyone else. On the monitor behind the desk is a CCTV
still: **Neil, in the red jacket, holding the petrol can. Alone.** "Sign here, Mr
Kane."

**19. Walk Home (Neil).** Walk back to Napier Road in the rain. Every press of Tab now
snaps the sky-cam to a scene from earlier, **replayed without Kane in it**:
- Outside The Anchor: Neil decking Dave on his own.
- In the car: Neil driving like a maniac, talking to an empty passenger seat.
- At the lock-ups: Neil shadowboxing alone while Tully's lads wet themselves laughing.
  *That's* what they were laughing at.

Build these as short staged scenes on the real locations, not a replay system.

**20. The Sofa (both).** Kane is sitting on the sofa in Flat 2B, smoking. Walk at him.
Every time you try to grab or hit him, control snaps between the two of you, faster
and faster, until the two models merge into one. Neil is alone in the flat, and
blue lights are flashing on the street below. Get out with heat 3.

## Act 4: Danny

There's **no Tab any more**. The one character wears the red jacket over the Hollis
Local polo, and Kane only comes back through blackouts, which happen more and more often.

**21. The Locked Room (Neil).** Kick the bedroom door in. You can do it now because
Neil's punch is as strong as Kane's, which is the payoff for all that sparring. Inside
is a room kept exactly as it was. Find four things:
- a photo of two brothers at Fratton Park
- Danny's season ticket
- a newspaper cutting: "Southsea man, 27, dies in seafront crash". It doesn't name the driver.
- an empty coat hook where the red jacket used to hang

**22. Dave Talks (Neil).** Dave panics and runs, so chase him down Albert Road. When
you catch him he cracks: *"You're Danny's brother. You've been walking round in his
jacket for two years, and Tully's been selling tickets to watch."* If you were nasty
to Dave in free roam, he's harder to catch and won't say as much.

**23. Lift Home (Neil, then Kane).** Pick Lou up after her shift. She tells him about
Danny as you drive, but she won't say who was driving. On Clarence Esplanade comes a
**forced blackout**. You're Kane, at the wheel, with Lou in the passenger seat and no
limiter. Lou: "Not again. Please, not again." The mission only ends if you slow down
and stop.

**24. Last Job (both).** Tully's big one: load a van at the lock-ups and torch the
place. He calls you **"Danny"** by mistake. Then the tug of war starts: control flips
every 20 to 30 seconds. When Kane's driving, the waypoint is Tully's drop at the ferry
terminal. When Neil's driving, it's the nick. Whoever's at the wheel when you arrive
decides whether Tully gets arrested or gets paid.

## Finale: 25. Clarence Esplanade (Neil and Kane)

One last drive along the seafront, at night, in the rain, past the Castle. Same car,
same route. **There's no switching.** The jacket on the model is half red and half beige.

- The car's top speed creeps up from Neil's 30 towards Kane's 76 on its own. Throttle
  is Kane. **The handbrake (Space) is Neil.**
- At the corner where it happened the flashback plays as gameplay. You're in the
  passenger seat of the night two years ago, and the driver turns to look at you. It's
  Neil. That's the second twist.
- **Ending A, "Let him go":** stop the car before the corner. Neil gets out and walks
  to the sea wall, and **Kane gets out of the passenger side**. It's the first time
  since Act 3 you've seen him as a separate person, like in the buddy phase. He walks
  the other way down the prom without looking back. The HUD shows one name:
  **NEIL KANE.** Free roam carries on, Tab does nothing any more, and the limiter's gone.
  He can drive normally now.
- **Ending B, "Keep him":** you take the corner flat out and make it this time. Kane
  stays. Free roam carries on with switching, but the blackouts never stop, and the
  sergeant has your name down for good. It's bleaker but nobody dies.

There's deliberately no ending where he crashes. With a brother already dead, an ending
where the player kills him is the wrong note, and the hopeful ending lands harder
without it.

## Odd jobs (repeatable, free roam)

These pay into the shared wallet and keep the overlap going between story missions.

| Job | Who | Loop | Hint baked in |
|---|---|---|---|
| **Hollis deliveries** | Neil | Timed drops, don't break anything | Doors get slammed by people Kane's hurt |
| **Collections** | Kane | Pick a name off Tully's list, then chase and fight | Some of the names are Neil's delivery customers |
| **Seafront runs** | Kane | Street races along Clarence Esplanade | The finale road. Kane always brakes for one corner and doesn't know why. |
| **Kev's favours** | Neil | Cat, sofa, a lift to the tip | Kev keeps asking who you were talking to. He never sees anyone else. |

## Hints that pay off

| Where | What it means |
|---|---|
| Dave stares at Kane like he's seen a ghost (2) | He went to Danny's funeral. |
| "Just the one, yeah, Neil?" (2) | There's only one of you at the bar. |
| Empty passenger seat, or Neil asleep (3) | There's only one of you in the car. |
| Kane brakes for one corner by the Castle (3) | The crash site. |
| Tully's lads laughing at the sparring (4, 19) | Neil is boxing thin air. |
| Nobody swings at the other one (5) | There's only one of you in the fight. |
| "Who were you shouting at?" (6) | Kev only saw Neil. |
| Letter to "Mr Kane" on the Napier Road mat (8) | It's Neil's post. Kane is his surname. |
| Neil's account pays Kane's electric (8) | It's been Neil's flat all along: the brothers' flat. |
| "I thought you were..." (9) | ...dead. |
| The wallet always being short | Kane spends what Neil earns. |
| D. KANE on the ticket (11) | Danny's season ticket. |
| "Lou?" (13) | Danny's her brother too. |
| The sergeant's "Mr Kane" | Just his name. |
| Neil's 30 mph limiter | He's been scared of speed since the crash. |

## Build order

1. **Rework the slice (missions 1 to 6).** New things needed:
   - a follower AI that walks beside you and fights
   - a passenger seat in the car, including Neil "asleep" in it
   - the whip-pan switch between two people standing close together
   - Kane hidden from the world: NPCs act as though only the active character exists
     (Dave's targeting already works this way)
   - sparring that bumps Neil's punch up

   The current sky-cam switch, blackouts and car theft aren't wasted: they move to Act 2.
2. **Wallet and grudges.** Small and systemic, and they make every later mission drop
   hints without extra work.
3. **Act 2 (7 to 16).** New things: the flood, the Napier Road hub with its locked door,
   a delivery timer, foot chases, Tully, Lou, tailing, the shop interior.
4. **Act 3 (17 to 20).** New things: a car fire, the custody scene, the staged flashback
   scenes, the merge.
5. **Act 4 and the finale last.**

The current `mission_manager.gd` is one long list of steps. Before any of this it wants
splitting into one mission per file, with a shared runner.
