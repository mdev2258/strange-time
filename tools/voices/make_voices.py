"""Bake every line of dialogue, narration and bark into assets/voices/.

    python tools/voices/make_voices.py --list         what would be made, and what's missing
    python tools/voices/make_voices.py                bake whatever's new or changed (Chatterbox, GPU)
    python tools/voices/make_voices.py --only lou     just one voice (comma-separate for more)
    python tools/voices/make_voices.py --prune        also delete clips nothing uses any more
    python tools/voices/make_voices.py --engine test  beeps instead of voices, no GPU or installs:
                                                      for checking the game end to end

Voices are cloned with Chatterbox (MIT) from the reference recordings in
tools/voices/ref/ (see the README there). A voice with no recording yet gets
Chatterbox's built-in voice, pitched per character so you can tell them apart:
a placeholder. Drop the recording in and re-run, and only that voice re-bakes.

Each clip's settings are hashed into assets/voices/baked.json, so a re-run only
makes what changed: a new line, an edited line, a new recording, a tweaked voice.

Lines come from tools/voices/lines.py (which reads the scripts and barks.json) and
voices from data/voices/cast.json.
"""

import argparse
import hashlib
import json
import math
import os
import random
import struct
import sys
import time
import wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lines as L  # noqa: E402

REF_DIR = os.path.join(L.ROOT, "tools", "voices", "ref")
BAKED_PATH = os.path.join(L.OUT_DIR, "baked.json")
VERSION = 1           # bump to re-bake everything (e.g. after changing the processing)


# ---------------------------------------------------------------- bookkeeping

def file_sha(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()[:12]


def ref_for(cfg):
    """The recording a voice is cloned from, or None (placeholder)."""
    for name in (cfg.get("ref"), cfg.get("fallback_ref")):
        if name and os.path.isfile(os.path.join(REF_DIR, name)):
            return os.path.join(REF_DIR, name)
    return None


def settings_hash(engine, voice, cfg, spoken, ref):
    d = {"v": VERSION, "engine": engine, "voice": voice, "cfg": cfg, "text": spoken,
         "ref": file_sha(ref) if ref else None}
    return hashlib.sha1(json.dumps(d, sort_keys=True).encode()).hexdigest()[:16]


def load_baked():
    if os.path.isfile(BAKED_PATH):
        with open(BAKED_PATH, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_baked(baked):
    os.makedirs(L.OUT_DIR, exist_ok=True)
    with open(BAKED_PATH, "w", encoding="utf-8") as f:
        json.dump(baked, f, indent=1, sort_keys=True)
        f.write("\n")


# ---------------------------------------------------------------- engines

class TestEngine:
    """Beeps the length of the line, one per word, pitched by voice. Writes .wav."""
    name = "test"
    ext = ".wav"

    def make(self, voice, cfg, spoken, ref, out_path):
        sr = 22050
        rng = random.Random(L.key(voice, spoken))
        base = 140.0 * 2 ** (cfg.get("placeholder_pitch", 0.0) / 12.0)
        frames = []
        for _word in spoken.split():
            f = base * rng.uniform(0.9, 1.25)
            n = int(sr * 0.22)
            for i in range(n):
                env = math.sin(math.pi * i / n)
                frames.append(0.25 * env * math.sin(2 * math.pi * f * i / sr))
            frames.extend([0.0] * int(sr * 0.08))
        frames.extend([0.0] * int(sr * 0.1))
        with wave.open(out_path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(b"".join(struct.pack("<h", int(max(-1.0, min(1.0, s)) * 32767)) for s in frames))


class ChatterboxEngine:
    """Clones each voice from its reference recording, then does the disguise in post."""
    name = "chatterbox"
    ext = ".ogg"

    def __init__(self, device):
        import torch
        from chatterbox.tts import ChatterboxTTS
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else (
                "mps" if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available() else "cpu")
        print("Loading Chatterbox on %s..." % device)
        if device == "cpu":
            print("  (no GPU: this works, but it's slow. Leave it running.)")
        self.torch = torch
        self.model = ChatterboxTTS.from_pretrained(device=device)
        self.sr = self.model.sr
        self.default_conds = self.model.conds       # the built-in voice, for placeholders
        self._conds_for = None

    def _condition(self, ref, cfg):
        want = (ref, cfg.get("exaggeration", 0.5))
        if self._conds_for == want:
            return
        if ref:
            self.model.prepare_conditionals(ref, exaggeration=want[1])
        else:
            self.model.conds = self.default_conds
        self._conds_for = want

    def make(self, voice, cfg, spoken, ref, out_path):
        import numpy as np
        self._condition(ref, cfg)
        self.torch.manual_seed(int(L.key(voice, spoken)[:8], 16))
        wav = self.model.generate(spoken, exaggeration=cfg.get("exaggeration", 0.5),
                                  cfg_weight=cfg.get("cfg_weight", 0.5),
                                  temperature=cfg.get("temperature", 0.8))
        y = wav.squeeze(0).detach().cpu().numpy().astype(np.float32)
        y = post_process(y, self.sr, cfg, placeholder=ref is None)
        import soundfile as sf
        sf.write(out_path, y, self.sr, format="OGG", subtype="VORBIS")


def post_process(y, sr, cfg, placeholder):
    """Trim, disguise (pitch and rasp: Kane), level-match, pad."""
    import numpy as np
    import librosa
    y, _ = librosa.effects.trim(y, top_db=40)
    pitch = cfg.get("placeholder_pitch", 0.0) if placeholder else cfg.get("pitch", 0.0)
    if abs(pitch) > 0.01:
        y = librosa.effects.pitch_shift(y, sr=sr, n_steps=pitch)
    rasp = cfg.get("rasp", 0.0)
    if rasp > 0.0:
        # Grit: soft-clip a driven copy and mix it back in, plus a touch more low end.
        drive = 1.0 + 8.0 * rasp
        dirty = np.tanh(y * drive) / np.tanh(drive)
        y = (1.0 - 0.6 * rasp) * y + 0.6 * rasp * dirty
    try:
        import pyloudnorm
        meter = pyloudnorm.Meter(sr)
        if len(y) > sr * 0.4:
            y = pyloudnorm.normalize.loudness(y, meter.integrated_loudness(y), -20.0)
    except Exception:
        pass
    peak = float(np.max(np.abs(y))) if len(y) else 0.0
    if peak > 0.89:
        y = y * (0.89 / peak)
    pad = np.zeros(int(sr * 0.06), dtype=np.float32)
    return np.concatenate([pad, y.astype(np.float32), pad])


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true", help="show the plan and stop")
    ap.add_argument("--engine", choices=["chatterbox", "test"], default="chatterbox")
    ap.add_argument("--device", default="auto", help="cuda, mps, cpu or auto")
    ap.add_argument("--only", default="", help="comma-separated voice ids")
    ap.add_argument("--limit", type=int, default=0, help="stop after this many clips")
    ap.add_argument("--force", action="store_true", help="re-bake even if nothing changed")
    ap.add_argument("--prune", action="store_true", help="delete clips that nothing uses")
    ap.add_argument("--dump-segments", metavar="FILE", help="write every line's segments as JSON (parity test)")
    args = ap.parse_args()

    if args.dump_segments:
        out = [{"text": t, "segments": [list(s) for s in L.segments(t)]} for t in L.all_texts()]
        cast = L.load_cast()
        keys = sorted({(v, s) for v in cast["voices"] for t in L.all_texts() for _sp, s in L.segments(t)})[:40]
        with open(args.dump_segments, "w", encoding="utf-8") as f:
            json.dump({"lines": out, "keys": [[v, s, L.key(v, s)] for v, s in keys]}, f, indent=1)
        print("Wrote %d lines to %s" % (len(out), args.dump_segments))
        return

    cast = L.load_cast()
    jobs, warnings = L.plan()
    for w in sorted(set(warnings)):
        print("warning:", w)
    only = {v.strip() for v in args.only.split(",") if v.strip()}

    # Recordings: who's real and who's a placeholder.
    used = sorted({v for v, _ in jobs})
    refs = {v: ref_for(cast["voices"][v]) for v in used}
    missing = sorted({cast["voices"][v].get("ref") for v in used if refs[v] is None})

    engine_name = args.engine
    ext = ".wav" if engine_name == "test" else ".ogg"
    baked = load_baked()
    todo = []
    for (voice, spoken), where in sorted(jobs.items()):
        if only and voice not in only:
            continue
        cfg = cast["voices"][voice]
        h = settings_hash(engine_name, voice, cfg, spoken, refs[voice])
        rel = L.rel_path(voice, spoken) + ext
        if not args.force and baked.get(rel) == h and os.path.isfile(os.path.join(L.OUT_DIR, rel)):
            continue
        todo.append((voice, spoken, cfg, h, rel))

    per_voice = {}
    for v, _ in jobs:
        per_voice[v] = per_voice.get(v, 0) + 1
    print("%d clips in %d voices; %d to make." % (len(jobs), len(per_voice), len(todo)))
    if args.list:
        for v in sorted(per_voice):
            src = os.path.basename(refs[v]) if refs[v] else "PLACEHOLDER (no %s)" % cast["voices"][v].get("ref")
            print("  %-9s %4d   %s" % (v, per_voice[v], src))
        if missing:
            print("\nRecordings still to get (tools/voices/ref/): " + ", ".join(missing))
        return
    if missing and engine_name != "test":
        print("No recording yet for: %s. Those voices get placeholders for now." % ", ".join(missing))

    # Stale clips: files nobody uses any more.
    wanted = {L.rel_path(v, s) for v, s in jobs}
    stale = []
    if os.path.isdir(L.OUT_DIR):
        for d in os.listdir(L.OUT_DIR):
            full = os.path.join(L.OUT_DIR, d)
            if not os.path.isdir(full):
                continue
            for f in os.listdir(full):
                stem, e = os.path.splitext(f)
                if e in (".ogg", ".wav") and "%s/%s" % (d, stem) not in wanted:
                    stale.append("%s/%s" % (d, f))
    if stale:
        if args.prune:
            for rel in stale:
                os.remove(os.path.join(L.OUT_DIR, rel))
                baked.pop(rel, None)
            print("Pruned %d clips nothing uses any more." % len(stale))
        else:
            print("%d clips aren't used any more (--prune deletes them)." % len(stale))

    if not todo:
        save_baked(baked)
        print("Nothing to do.")
        return
    if args.limit:
        todo = todo[:args.limit]

    engine = TestEngine() if engine_name == "test" else ChatterboxEngine(args.device)
    # Grouped by voice so each recording is only prepared once.
    todo.sort(key=lambda j: (j[0], j[1]))
    t0 = time.time()
    for i, (voice, spoken, cfg, h, rel) in enumerate(todo):
        out = os.path.join(L.OUT_DIR, rel)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        engine.make(voice, cfg, spoken, refs[voice], out)
        # Only one of .ogg / .wav per line, whichever engine made it last.
        other = os.path.splitext(out)[0] + (".wav" if ext == ".ogg" else ".ogg")
        if os.path.isfile(other):
            os.remove(other)
            baked.pop(os.path.splitext(rel)[0] + os.path.splitext(other)[1], None)
        baked[rel] = h
        if (i + 1) % 10 == 0 or i + 1 == len(todo):
            save_baked(baked)
            el = time.time() - t0
            print("  %d/%d  (%s) %s  [%.0fs, ~%.0fs left]" % (i + 1, len(todo), voice, spoken[:50], el,
                                                         el / (i + 1) * (len(todo) - i - 1)))
    save_baked(baked)
    print("Done. Open the project in Godot so it imports the new clips.")


if __name__ == "__main__":
    main()
