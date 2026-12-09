# Voices

Every line in the game is voiced: dialogue, narration and the street's barks. The
voices are cloned from our own recordings with [Chatterbox](https://github.com/resemble-ai/chatterbox)
(Resemble AI, MIT licence, so selling the game later is fine), baked offline into
`assets/voices/`, and committed through Git LFS like the map tiles. Nothing runs at
play time: no network, no keys.

Until someone's recorded, their lines get a **placeholder**: Chatterbox's built-in
voice, pitched per character. It's meant to sound wrong. Lines with no clip at all
just stay subtitles, so the game never breaks for want of a voice.

## How lines get their voice

Nobody tags anything. The speaker's already written into the line:

```gdscript
await line("Kane: \"Come on, mate. Let's get a pint.\"")      # Kane
await line("Neil orders two pints.")                         # a thought: whoever you're playing
say("Neil never goes over 30. Never.", 7.0, "W / S to drive")  # the third bit's shown, never said
hint("Press Tab.")                                            # shown, never said
```

`lines.py` reads every `say()`/`line()` in `scripts/` the way the game does and
splits each into speech (`Name: "words"`) and narration (the rest). Names map to
voices in `data/voices/cast.json`; barks live in `data/voices/barks.json`. Lines
with a runtime value in them (`"%s legs it."`, money, times) can't be baked, so they
stay subtitles. Add a new line to a mission and re-run the tool: that's all.

Narration is baked twice: once as Neil, once as Kane at that mission's act. Kane's
barks are baked once per act.

## Kane

Kane is Neil doing his dead brother Danny, so **one person voices both**:

| | Recording | Processing |
|---|---|---|
| Act 1 (`kane1`) | `danny.wav` (the impression) | pitched down 2 semitones, lots of grit, big delivery |
| Act 2 (`kane2`) | `danny.wav` | less of all that |
| Act 3 (`kane3`) | `neil.wav` | a bit |
| Act 4 (`kane4`) | `neil.wav` | none: Neil's own voice, Kane's delivery |

Where his voice comes from drifts too: from his body in Act 1, then more of it from
inside your head each act (dry, centred), until Act 4 is all head (`kane_head` in
`cast.json`). Nobody's told. And in Act 1, when Kane says something with people
about, they look at Neil.

Tune the drift in `cast.json` (`pitch` in semitones, `rasp` 0 to 1,
`exaggeration` 0.25 to 2, `cfg_weight`, `kane_head`). Listen to Act 1 against
Act 4. The aim is to notice it only in hindsight.

## Recording (the bit that actually takes time)

You need 30 to 60 seconds per voice. Phone voice memos are fine.

- **Somewhere quiet and dead.** A bedroom with a duvet over your head beats a
  kitchen. No music, no telly, no wind, no other voices.
- **Talk naturally, in character.** Tell a story, rant about something, read
  some of their lines plus anything else. Cloning copies *how* you sound,
  so a flat reading gives you a flat character.
- **One take, one person, no edits.** Trim silence off the ends if you like.
- Save it as **WAV** (or FLAC) in `tools/voices/ref/`, named after the role:
  `neil.wav`, `danny.wav`, `dave.wav`, `kev.wav`, `tully.wav`, `lou.wav`,
  `sergeant.wav`, `barman.wav`, `thug1.wav`, `thug2.wav`, `extra_m.wav`,
  `extra_f.wav`. Converting a voice memo: `ffmpeg -i memo.m4a neil.wav`.

You don't need twelve people. The pedestrians and police already borrow other
roles' recordings with a pitch shift (see `ref` and `pitch` in `cast.json`). With
four to six people, give one person two or three minor roles: copy their file
under each name, or point the role's `ref` at it, and set a `pitch` so they don't
sound like twins.

**Whoever does Neil also records `danny.wav`:** the same person, as Neil's loud,
cocky older brother. Pick the one with the most range, not the first to say yes.

`tools/voices/ref/` is git-ignored. Recordings of people's voices stay on your
machine and don't go up to GitHub. The baked clips do: they're the game.

### Consent

Get it in writing before cloning anyone, even a mate. A message they reply "yes"
to is enough. Keep it somewhere that isn't this repo:

> I'm happy for my voice to be recorded and cloned with AI to voice characters in
> strange-time, a game by Max, including if it's ever sold. I can ask for it to be
> taken out of future versions at any time.

If someone pulls out, delete their recording and re-bake. Their roles go back to
placeholders.

## Running it

Once, on a PC with an NVIDIA GPU (Python 3.10 to 3.12; 3.11 is the safe bet):

```bash
python -m venv .venv-voices
```

```bash
.venv-voices\Scripts\activate          # Windows (Linux/Mac: source .venv-voices/bin/activate)
```

```bash
pip install chatterbox-tts
```

If `python -c "import torch; print(torch.cuda.is_available())"` says False,
reinstall torch with CUDA: `pip install torch==2.6.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cu124`.

Then, from the project folder:

```bash
python tools/voices/make_voices.py --list
```

shows every voice, how many lines it has, and which recordings are still missing.

```bash
python tools/voices/make_voices.py
```

bakes everything that's new or changed. The first run downloads the model (about
3 GB) and does all ~460 clips; on a GPU that's tens of minutes, on CPU leave it
overnight. After that it only does what changed: a new recording re-bakes that
voice, an edited line re-bakes that line. `--only lou` does one voice, `--prune`
clears out clips for lines that no longer exist, `--force` redoes everything.

Then open the project in Godot so it imports the new clips, and commit
`assets/voices/` (it goes through LFS).

No GPU and just want to check the plumbing? `--engine test` writes beeps in place
of voices with nothing to install. They're `.wav` and git-ignored, so they can't
get committed by accident. Run it again without `--engine test` to replace them.

Chatterbox watermarks everything it makes (an inaudible mark, Resemble's
"Perth" watermark), so the clips can be identified as AI-made. That's fine for us.

## In game

**F6** cycles voices and subtitles / voices only / subtitles only. Tutorial hints
always show. The music backs off while anyone's talking.

## Checking the game and the tool agree

`scripts/voice.gd` splits lines with the same rules as `lines.py`. If they ever
disagree, lines go quietly unvoiced, so after changing either:

```bash
python3 tools/voices/make_voices.py --dump-segments /tmp/segments.json
```

```bash
godot --headless --path . --script res://tools/test/voice_keys.gd -- /tmp/segments.json
```
