# music/

Your own tracks for the car radio. Drop `.mp3` or `.ogg` files in here and they play
whenever you're in a car (R for the next track, or off). The file name is what the
game shows, so `Where_Is_My_Mind.mp3` shows as "Where Is My Mind".

Once the game's exported, a `music` folder next to the .exe works too.

**Everything in here is git-ignored, on purpose.** Music you bought or ripped is fine
to play on your own machine, but committing it puts it in the repo, and that's
distributing it. Covers count too: a cover is your recording of someone else's song,
and putting a song in a game needs the publisher's permission (a "sync" licence).

To ship a track with the game, it has to be one you own outright (written and recorded
by you), or one under a licence that allows use in games, with credit in CREDITS.md.
Then move it into `assets/` and commit it there.

(The `.gdignore` stops Godot importing these; the radio reads them straight off disk.)
