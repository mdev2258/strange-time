#!/usr/bin/env python3
"""Every sound and all the music in strange-time, synthesised from scratch.

    python3 -I tools/audio/make_audio.py .

Needs numpy and ffmpeg (with libvorbis). Writes assets/audio/*.ogg. No samples,
no downloads: rain is filtered noise, the engine is a pulse train, the piano is a
handful of decaying partials. Everything is seeded, so it rebuilds the same.

Loops are made circular (filters and reverb wrap round the end), so they repeat
without a click. One-shots get padded instead.

The score: one tune, three ways, all in D minor at 80 bpm, 16 bars (48 s), so the
game can run them in sync and crossfade:
  music_neil   felt piano and a pad. Timid.
  music_kane   the SAME tune on a dirty lead over distorted bass and drums.
  music_heat   a pulsing string ostinato and a ticking clock, layered when wanted.
Players are meant to notice, eventually, that Neil's and Kane's themes are one song.
"""
import os
import subprocess
import sys

import numpy as np

SR = 44100
OUT = "assets/audio"


# ---------------------------------------------------------------- basics

def rng(seed):
    return np.random.default_rng(seed)


def n_of(secs):
    return int(round(secs * SR))


def t_of(n):
    return np.arange(n) / SR


def mtof(m):
    return 440.0 * 2.0 ** ((m - 69) / 12.0)


def band(x, lo=0.0, hi=SR / 2, soft=0.25):
    """Band-pass by FFT mask with soft edges (in octaves). Circular: filter
    stationary noise BEFORE shaping it, or pad first."""
    n = len(x)
    f = np.fft.rfftfreq(n, 1.0 / SR)
    lf = np.log2(np.maximum(f, 1.0))
    m = np.ones_like(f)
    if lo > 0:
        m *= 1.0 / (1.0 + np.exp(-(lf - np.log2(lo)) / (soft / 4)))
    if hi < SR / 2:
        m *= 1.0 / (1.0 + np.exp((lf - np.log2(hi)) / (soft / 4)))
    return np.fft.irfft(np.fft.rfft(x) * m, n)


def peaks(x, centres, width):
    """Narrow resonances (Hz) by FFT mask: gaussian bumps of `width` Hz."""
    n = len(x)
    f = np.fft.rfftfreq(n, 1.0 / SR)
    m = np.zeros_like(f)
    for c, g in centres:
        m += g * np.exp(-0.5 * ((f - c) / width) ** 2)
    return np.fft.irfft(np.fft.rfft(x) * m, n)


def norm(x, peak=0.89):
    p = np.max(np.abs(x))
    return x * (peak / p) if p > 0 else x


def pan(mono, p):
    """Constant-power pan, p in -1..1."""
    a = (p + 1) * np.pi / 4
    return np.stack([mono * np.cos(a), mono * np.sin(a)], axis=1)


def add_at(buf, x, at, loop):
    """Mix x into buf at sample `at`, wrapping round the end for loops."""
    n = len(buf)
    if loop:
        idx = (at + np.arange(len(x))) % n
        np.add.at(buf, idx, x)
    else:
        end = min(n, at + len(x))
        if end > at:
            buf[at:end] += x[: end - at]


def reverb(x, secs=1.8, wet=0.3, loop=False, seed=7, hi=5000.0):
    """Stereo noise-tail reverb by FFT convolution. x is (n, 2) or (n,)."""
    r = rng(seed)
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    n = len(x)
    ir_n = n_of(secs)
    out = np.empty((n if loop else n + ir_n, 2))
    t = t_of(ir_n)
    for ch in range(2):
        ir = r.standard_normal(ir_n) * np.exp(-t * 6.9 / secs)
        ir = band(ir, 120.0, hi) * np.minimum(1.0, t / 0.012)   # a short pre-delay swell
        ir /= np.sqrt(np.sum(ir ** 2)) + 1e-9
        if loop:
            folded = np.zeros(n)
            add_at(folded, ir, 0, True)
            y = np.fft.irfft(np.fft.rfft(x[:, ch]) * np.fft.rfft(folded), n)
            out[:, ch] = x[:, ch] * (1 - wet) + y * wet * 2.0
        else:
            m = n + ir_n
            y = np.fft.irfft(np.fft.rfft(x[:, ch], m) * np.fft.rfft(ir, m), m)
            dry = np.concatenate([x[:, ch], np.zeros(ir_n)])
            out[:, ch] = dry * (1 - wet) + y * wet * 2.0
    return out


def trim(x, floor=1e-4):
    """Cut a one-shot's silent tail and fade the last 20 ms."""
    a = np.abs(x) if x.ndim == 1 else np.max(np.abs(x), axis=1)
    keep = np.nonzero(a > floor * np.max(a))[0]
    end = (keep[-1] + 1) if len(keep) else len(x)
    x = x[:end].copy()
    f = min(len(x), n_of(0.02))
    ramp = np.linspace(1, 0, f)
    if x.ndim == 1:
        x[-f:] *= ramp
    else:
        x[-f:] *= ramp[:, None]
    return x


def write(name, x, q=4, wav=False):
    """Float array (n,) mono or (n, 2) stereo -> assets/audio/name.ogg. Short loops go
    out as 16-bit WAV instead: Vorbis can come back a few samples short, which clicks
    on every lap of a one-second engine loop."""
    x = np.clip(x, -1.0, 1.0).astype(np.float32)
    ch = 1 if x.ndim == 1 else 2
    path = os.path.join(OUT, name + (".wav" if wav else ".ogg"))
    codec = ["-c:a", "pcm_s16le"] if wav else ["-c:a", "libvorbis", "-q:a", str(q)]
    p = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", str(ch),
         "-i", "-"] + codec + ["-bitexact", path],
        input=x.tobytes(), capture_output=True)
    if p.returncode != 0:
        sys.exit(p.stderr.decode())
    print("  %-18s %5.1f s  %s" % (name, len(x) / SR, "stereo" if ch == 2 else "mono"))


def smooth_random(n, cycles, r, power=1.0):
    """A slow random wobble that loops exactly: a few sinusoids with a whole number
    of cycles over n samples. Returns roughly -1..1."""
    t = np.arange(n) / n
    y = np.zeros(n)
    for k in range(1, cycles + 1):
        y += r.standard_normal() / k ** power * np.sin(2 * np.pi * k * t + r.uniform(0, 2 * np.pi))
    return y / (np.max(np.abs(y)) + 1e-9)


# ---------------------------------------------------------------- ambience (loops)

def droplets(n, per_sec, r, f_lo, f_hi, amp, loop=True):
    buf = np.zeros(n)
    count = int(per_sec * n / SR)
    for _ in range(count):
        f = r.uniform(f_lo, f_hi)
        d = n_of(r.uniform(0.006, 0.03))
        t = t_of(d)
        tick = np.sin(2 * np.pi * f * t * (1 - 0.3 * t / t[-1])) * np.exp(-t * r.uniform(150, 400))
        add_at(buf, tick * amp * r.uniform(0.2, 1.0), int(r.integers(0, n)), loop)
    return buf


def amb_rain_light():
    n, r = n_of(24), rng(11)
    out = np.zeros((n, 2))
    for ch in range(2):
        hiss = band(r.standard_normal(n), 1500, 9000) * 0.25
        hiss *= 1 + 0.15 * smooth_random(n, 12, r)
        out[:, ch] = hiss + droplets(n, 45, r, 2500, 6000, 0.5)
    write("amb_rain_light", norm(reverb(out, 0.8, 0.25, loop=True), 0.7))


def amb_rain_heavy():
    n, r = n_of(24), rng(12)
    out = np.zeros((n, 2))
    gutter = np.zeros(n)
    # A downpipe gurgling and a gutter dripping on something hollow.
    for _ in range(int(2.5 * n / SR)):
        d = n_of(0.12)
        t = t_of(d)
        f = r.uniform(380, 700)
        plink = np.sin(2 * np.pi * f * (1 + 0.6 * t / t[-1]) * t) * np.exp(-t * 35)
        add_at(gutter, plink * r.uniform(0.3, 0.8), int(r.integers(0, n)), True)
    for ch in range(2):
        roar = band(r.standard_normal(n), 400, 11000) * 0.6
        roar += band(r.standard_normal(n), 60, 400) * 0.5
        roar *= 1 + 0.25 * smooth_random(n, 20, r)
        out[:, ch] = roar + droplets(n, 260, r, 1800, 7000, 0.6) + gutter * (0.6 if ch else 0.35)
    write("amb_rain_heavy", norm(reverb(out, 1.0, 0.25, loop=True), 0.8))


def amb_wind():
    n, r = n_of(30), rng(13)
    out = np.zeros((n, 2))
    gust = 0.55 + 0.45 * smooth_random(n, 9, r)
    for ch in range(2):
        low = band(r.standard_normal(n), 40, 500) * 0.9
        # A thin whistle round the chimneys that rises with the gusts.
        whistle = peaks(r.standard_normal(n), [(620, 1.0), (930, 0.5)], 25) * 0.35
        out[:, ch] = (low * gust + whistle * gust ** 3) * (1 + 0.1 * smooth_random(n, 15, r))
    write("amb_wind", norm(out, 0.75))


def amb_town():
    """Distant traffic, the odd car swishing past on a wet road, a far-off train."""
    n, r = n_of(32), rng(14)
    out = np.zeros((n, 2))
    for ch in range(2):
        out[:, ch] = band(r.standard_normal(n), 35, 260) * (0.6 + 0.2 * smooth_random(n, 6, r))
    for i in range(7):
        d = n_of(r.uniform(3.0, 5.5))
        t = t_of(d)
        env = np.sin(np.pi * t / t[-1]) ** 3
        swish = band(r.standard_normal(d), 250, 4000) * env * r.uniform(0.25, 0.55)
        start = int(i * n / 7 + r.integers(0, n // 14))
        p = r.choice([-1, 1]) * np.linspace(-0.8, 0.8, d)
        st = np.stack([swish * np.cos((p + 1) * np.pi / 4), swish * np.sin((p + 1) * np.pi / 4)], axis=1)
        for ch in range(2):
            add_at(out[:, ch], st[:, ch], start, True)
    write("amb_town", norm(reverb(out, 2.2, 0.35, loop=True, hi=2500), 0.6))


def gull(seed):
    """A herring gull: a run of 'kyow' calls, each a harsh glide up and down."""
    r = rng(seed)
    calls = int(r.integers(3, 6))
    out = np.zeros(n_of(3.5))
    at = 0
    base = r.uniform(650, 820)
    for i in range(calls):
        d = n_of(r.uniform(0.22, 0.34) if i else 0.45)
        t = t_of(d)
        u = t / t[-1]
        f = base * (1 + 0.55 * np.sin(np.pi * u ** 0.6)) * (1 - 0.06 * i)
        ph = 2 * np.pi * np.cumsum(f) / SR
        v = sum(np.sin(k * ph) / k ** 0.8 for k in range(1, 9))
        v = np.tanh(2.2 * v) * np.sin(np.pi * u) ** 0.5
        add_at(out, v, at, False)
        at += d + n_of(r.uniform(0.05, 0.12))
    out = band(out, 700, 5000)
    out = reverb(trim(out), 1.8, 0.4, seed=seed)
    return trim(norm(out, 0.8))


# ---------------------------------------------------------------- people

def footstep(seed):
    r = rng(seed)
    n = n_of(0.3)
    t = t_of(n)
    thud = band(r.standard_normal(n), 60, 350) * np.exp(-t * 55) * 1.4
    scuff = band(r.standard_normal(n), 900, 6000) * np.exp(-t * 30) * np.minimum(1, t / 0.008) * 0.45
    # Wet: a little spatter just after the heel goes down.
    spl = band(r.standard_normal(n), 2500, 9000) * np.exp(-((t - 0.035) / 0.025) ** 2) * 0.35
    spl *= 1 + 0.8 * np.sign(r.standard_normal(n)) * (r.random(n) < 0.08)
    return trim(norm(thud + scuff + spl, 0.8))


def whoosh_swing(seed):
    r = rng(seed)
    n = n_of(0.22)
    t = t_of(n)
    out = np.zeros(n)
    src = r.standard_normal(n)
    for i, f in enumerate(np.geomspace(300, 2400, 10)):
        c = 0.04 + 0.1 * i / 9
        out += band(src, f / 1.3, f * 1.3) * np.exp(-((t - c) / 0.035) ** 2)
    return trim(norm(out, 0.7))


def punch_hit(seed):
    r = rng(seed)
    n = n_of(0.35)
    t = t_of(n)
    f0 = r.uniform(70, 95)
    body = np.sin(2 * np.pi * f0 * t * (1 - 0.35 * t)) * np.exp(-t * 22)
    slap = band(r.standard_normal(n), 700, 4000) * np.exp(-t * 90)
    crunch = band(r.standard_normal(n), 200, 1200) * np.exp(-t * 40) * 0.6
    return trim(norm(np.tanh(1.8 * (body + slap * 0.8 + crunch)), 0.9))


def body_fall():
    r = rng(31)
    n = n_of(0.8)
    t = t_of(n)
    out = np.zeros(n)
    for at, g in [(0.0, 1.0), (0.09, 0.6), (0.21, 0.3)]:
        tt = np.maximum(t - at, 0) * (t >= at)
        out += np.sin(2 * np.pi * 55 * tt) * np.exp(-tt * 18) * g * (t >= at)
        out += band(r.standard_normal(n), 150, 2500) * np.exp(-tt * 28) * 0.5 * g * (t >= at)
    return trim(norm(out, 0.9))


# ---------------------------------------------------------------- cars

def engine(f0, harsh, seed):
    """One second of engine at firing frequency f0 (whole cycles, so it loops)."""
    r = rng(seed)
    n = SR
    t = t_of(n)
    cyc = int(f0)
    ph = 2 * np.pi * cyc * t
    # Each firing slightly different, but the same every second.
    jitter = 1 + 0.12 * smooth_random(n, cyc, r, power=0.0)
    v = np.zeros(n)
    for k in range(1, 40):
        if k * cyc > 9000:
            break
        g = 1.0 / k ** (1.25 - 0.4 * harsh)
        if k % 2 == 0:
            g *= 0.7      # four-pot burble: the half orders are weaker
        v += g * np.sin(k * ph + r.uniform(0, 2 * np.pi))
    v *= jitter
    # Combustion roar, pulsed by the firing.
    pulse = (0.5 + 0.5 * np.cos(ph)) ** 3
    roar = band(r.standard_normal(n), 120, 2500 + 3000 * harsh) * pulse * (0.3 + 0.6 * harsh)
    # Exhaust and intake resonances.
    v = v + roar
    v = 0.6 * v + peaks(v, [(140, 1.0), (380, 0.6 + harsh), (1100, 0.3 + harsh)], 60) * 1.5
    v = np.tanh(1.4 * norm(v, 1.0))
    write("car_engine_%s" % ("high" if harsh else "low"), norm(v, 0.8), wav=True)


def car_skid():
    n, r = SR * 3, rng(41)
    t = t_of(n)
    squeal = peaks(r.standard_normal(n), [(950, 1.0), (1900, 0.45), (2850, 0.2)], 18)
    squeal *= 1 + 0.25 * smooth_random(n, 30, r)
    scrape = band(r.standard_normal(n), 300, 6000) * 0.25
    write("car_skid", norm(np.tanh(2 * norm(squeal, 1.0)) + scrape, 0.8), wav=True)


def car_crash(seed, big):
    r = rng(seed)
    n = n_of(2.0)
    t = t_of(n)
    bang = band(r.standard_normal(n), 60, 9000) * np.exp(-t * (9 if big else 16))
    thump = np.sin(2 * np.pi * 48 * t) * np.exp(-t * 10) * 1.2
    metal = np.zeros(n)
    for _ in range(9 if big else 5):
        f = r.uniform(380, 3200)
        metal += np.sin(2 * np.pi * f * t + r.uniform(0, 6)) * np.exp(-t * r.uniform(4, 10)) * r.uniform(0.1, 0.35)
    glass = np.zeros(n)
    if big:
        for _ in range(60):
            at = int(r.uniform(0.02, 0.6) * SR)
            d = n_of(0.05)
            tt = t_of(d)
            ping = np.sin(2 * np.pi * r.uniform(3500, 9000) * tt) * np.exp(-tt * 120)
            add_at(glass, ping * r.uniform(0.05, 0.25), at, False)
    out = np.tanh(1.5 * (bang + thump + metal + glass))
    return trim(norm(out, 0.95))


def car_door(close):
    r = rng(51 if close else 52)
    n = n_of(0.6)
    t = t_of(n)
    if close:
        out = np.sin(2 * np.pi * 70 * t) * np.exp(-t * 25) * 1.2
        out += band(r.standard_normal(n), 150, 3000) * np.exp(-t * 45)
        out += band(r.standard_normal(n), 2000, 7000) * np.exp(-np.maximum(t - 0.03, 0) * 80) * (t > 0.03) * 0.3
    else:
        click = band(r.standard_normal(n), 1500, 7000) * np.exp(-t * 150)
        clunk = np.sin(2 * np.pi * 140 * t) * np.exp(-t * 40) * 0.5
        out = click + clunk
        tt = np.maximum(t - 0.1, 0)
        out += band(r.standard_normal(n), 400, 2500) * np.exp(-tt * 30) * (t > 0.1) * 0.4
    return trim(norm(out, 0.85))


# ---------------------------------------------------------------- police, switching, UI

def whistle():
    """A bobby's pea whistle: short, long."""
    r = rng(61)
    out = np.zeros(n_of(1.4))
    at = 0
    for d in (0.22, 0.7):
        n = n_of(d)
        t = t_of(n)
        trill = 1 + 0.035 * np.sin(2 * np.pi * 27 * t + r.uniform(0, 6))
        f = 2850 * trill
        ph = 2 * np.pi * np.cumsum(f) / SR
        v = np.sin(ph) + 0.25 * np.sin(2 * ph) + 0.1 * np.sin(3 * ph)
        v *= (0.65 + 0.35 * np.sin(2 * np.pi * 27 * t)) * np.minimum(1, t / 0.015) * np.minimum(1, (t[-1] - t) / 0.03)
        v += band(r.standard_normal(n), 2000, 6000) * 0.08
        add_at(out, v, at, False)
        at += n + n_of(0.12)
    return trim(norm(reverb(out, 1.2, 0.2, seed=61).sum(axis=1), 0.75))


def switch_whoosh():
    r = rng(71)
    n = n_of(0.9)
    t = t_of(n)
    out = np.zeros((n, 2))
    for ch in range(2):
        src = r.standard_normal(n)
        for i, f in enumerate(np.geomspace(180, 7000, 18)):
            c = 0.1 + 0.45 * i / 17
            out[:, ch] += band(src, f / 1.25, f * 1.25) * np.exp(-((t - c) / 0.09) ** 2) * (1 - 0.3 * i / 17)
    # A low swell underneath, the "sky cam" lifting off.
    out += (np.sin(2 * np.pi * (60 + 50 * t) * t) * np.sin(np.pi * t / t[-1]) * 0.5)[:, None]
    return trim(norm(reverb(out, 1.0, 0.3, seed=71), 0.75))


def glitch():
    r = rng(81)
    n = n_of(0.6)
    out = np.zeros(n)
    i = 0
    while i < n:
        d = int(r.integers(n_of(0.01), n_of(0.06)))
        kind = r.integers(0, 3)
        t = t_of(d)
        if kind == 0:
            seg = np.sign(np.sin(2 * np.pi * r.uniform(80, 2000) * t))
        elif kind == 1:
            seg = r.standard_normal(d)
        else:
            seg = np.zeros(d)
        add_at(out, seg * r.uniform(0.2, 0.8), i, False)
        i += d
    out = np.round(out * 6) / 6          # crushed
    return trim(norm(out, 0.6))


def blackout():
    """The ringing in your ears, a heartbeat, and the world going away."""
    r = rng(91)
    n = n_of(4.0)
    t = t_of(n)
    ring = np.sin(2 * np.pi * 7400 * t) * np.minimum(1, t / 1.2) ** 2 * np.exp(-np.maximum(t - 2.6, 0) * 3) * 0.25
    drone = sum(np.sin(2 * np.pi * f * t + r.uniform(0, 6)) for f in (36.7, 55.0, 73.4, 110.3)) / 4
    drone *= np.minimum(1, t / 0.6) * np.exp(-np.maximum(t - 2.6, 0) * 2)
    beat = np.zeros(n)
    for b in np.arange(0.2, 3.2, 0.85):
        for off, g in ((0.0, 1.0), (0.18, 0.7)):
            k = n_of(0.3)
            tt = t_of(k)
            add_at(beat, np.sin(2 * np.pi * 42 * tt) * np.exp(-tt * 20) * g, n_of(b + off), False)
    out = ring + drone * 0.6 + beat * 0.9
    st = reverb(out, 2.5, 0.35, seed=91)
    gl = glitch()
    st[: len(gl)] += pan(gl, 0.2) * 0.35
    return trim(norm(st, 0.85))


# ---------------------------------------------------------------- instruments

def piano(f, dur, vel, r):
    """Felt piano: a few slightly stretched partials, soft hammer."""
    n = n_of(dur + 2.5)
    t = t_of(n)
    out = np.zeros(n)
    B = 0.0004
    for k in range(1, 10):
        fk = f * k * np.sqrt(1 + B * k * k)
        if fk > 8000:
            break
        decay = 0.6 + 0.35 * k + f / 900
        out += np.sin(2 * np.pi * fk * t + r.uniform(0, 6)) * np.exp(-t * decay) / k ** (1.4 + 0.4 * (1 - vel))
    out *= np.minimum(1, t / 0.006)
    out *= np.where(t < dur, 1.0, np.exp(-(t - dur) * 7))    # key up: dampers on
    thud = band(r.standard_normal(n), 100, 1200) * np.exp(-t * 60) * 0.03
    return (out + thud) * vel


def saw(f, n, r, top=6000, vib=0.0, detune=0.0):
    t = t_of(n)
    ff = f * (1 + detune) * (1 + vib * np.sin(2 * np.pi * 5.2 * t + r.uniform(0, 6)))
    ph = 2 * np.pi * np.cumsum(ff) / SR + r.uniform(0, 6)
    out = np.zeros(n)
    for k in range(1, 60):
        if k * f > top:
            break
        out += np.sin(k * ph) / k * np.exp(-k * f / top * 2)
    return out


def pad(f, dur, vel, r):
    n = n_of(dur + 1.5)
    t = t_of(n)
    v = sum(saw(f, n, r, 2500, 0.002, d) for d in (-0.006, 0.0, 0.0065)) / 3
    env = np.minimum(1, t / 0.9) * np.where(t < dur, 1.0, np.exp(-(t - dur) * 3))
    return v * env * vel


def dist_bass(f, dur, vel, r):
    n = n_of(dur + 0.3)
    t = t_of(n)
    v = saw(f, n, r, 3000)
    v = np.tanh(4 * v) * np.exp(-t * 2.5) * np.where(t < dur, 1.0, np.exp(-(t - dur) * 30))
    v += np.sin(2 * np.pi * f * t) * 0.8 * np.where(t < dur, 1.0, np.exp(-(t - dur) * 30))
    return band(v, 0, 1800) * vel


def dirty_lead(f, dur, vel, r):
    n = n_of(dur + 0.6)
    t = t_of(n)
    v = saw(f, n, r, 5000, 0.004, -0.004) + saw(f, n, r, 5000, 0.004, 0.004)
    v = np.tanh(3 * v) * np.minimum(1, t / 0.01) * np.where(t < dur, 1.0, np.exp(-(t - dur) * 10))
    return band(v, 200, 3500) * vel


def strings(f, dur, vel, r):
    n = n_of(dur + 0.25)
    t = t_of(n)
    v = sum(saw(f, n, r, 4000, 0.003, d) for d in (-0.004, 0.004)) / 2
    env = np.minimum(1, t / 0.015) * np.where(t < dur, np.exp(-t * 3), np.exp(-dur * 3) * np.exp(-(t - dur) * 25))
    return band(v, 90, 3500) * env * vel


def kick(r):
    n = n_of(0.5)
    t = t_of(n)
    f = 45 + 80 * np.exp(-t * 30)
    v = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 8)
    v += band(r.standard_normal(n), 1500, 6000) * np.exp(-t * 300) * 0.3
    return np.tanh(1.6 * v)


def snare(r):
    n = n_of(0.4)
    t = t_of(n)
    v = band(r.standard_normal(n), 900, 8000) * np.exp(-t * 18) * 0.8
    v += np.sin(2 * np.pi * 185 * t) * np.exp(-t * 25) * 0.6
    return np.tanh(1.5 * v)


def hat(r, open_=False):
    n = n_of(0.3 if open_ else 0.08)
    t = t_of(n)
    return band(r.standard_normal(n), 7000, 16000) * np.exp(-t * (14 if open_ else 70))


def tick(r):
    n = n_of(0.05)
    t = t_of(n)
    return band(r.standard_normal(n), 2500, 9000) * np.exp(-t * 160) + np.sin(2 * np.pi * 3100 * t) * np.exp(-t * 200) * 0.4


# ---------------------------------------------------------------- the score

BPM = 80.0
BEAT = 60.0 / BPM
BARS = 16
LEN = n_of(BARS * 4 * BEAT)

# Two bars each. D minor: i VI III VII i VI iv V.
CHORDS = [
    ("Dm", [50, 57, 62, 65]),
    ("Bb", [46, 53, 58, 62]),
    ("F", [41, 53, 57, 60]),
    ("C", [48, 55, 60, 64]),
    ("Dm", [50, 57, 62, 65]),
    ("Bb", [46, 53, 58, 62]),
    ("Gm", [43, 55, 58, 62]),
    ("A", [45, 57, 61, 64]),
]

# The tune. (beat within the two bars, midi note, length in beats). Neil plays it on
# the piano; Kane plays exactly the same notes an octave down on something nasty.
MOTIF = [
    [(0, 69, 1.5), (1.5, 65, 0.5), (2, 64, 1), (3, 62, 4)],
    [(0, 74, 1.5), (1.5, 72, 0.5), (2, 70, 1), (3, 65, 4)],
    [(0, 72, 1.5), (1.5, 69, 0.5), (2, 67, 1), (3, 65, 4)],
    [(0, 64, 1.5), (1.5, 67, 0.5), (2, 65, 1), (3, 64, 4)],
    [(0, 69, 1.5), (1.5, 65, 0.5), (2, 64, 1), (3, 62, 4)],
    [(0, 77, 1.5), (1.5, 74, 0.5), (2, 72, 1), (3, 70, 4)],
    [(0, 70, 1.5), (1.5, 69, 0.5), (2, 67, 1), (3, 62, 4)],
    [(0, 73, 1.5), (1.5, 76, 0.5), (2, 73, 1), (3, 69, 4)],
]


def render(parts, loop=True):
    """parts: list of (instrument(f, dur, vel, r) or a fixed sample, events, pan, gain, seed).
    events: (beat, midi or None, beats, vel). Returns (LEN, 2)."""
    out = np.zeros((LEN, 2))
    for inst, events, p, gain, seed in parts:
        r = rng(seed)
        mono = np.zeros(LEN)
        for beat, m, beats, vel in events:
            v = inst(mtof(m), beats * BEAT, vel, r) if m is not None else inst(r) * vel
            add_at(mono, v, n_of(beat * BEAT + r.normal(0, 0.004) * (m is not None)), loop)
        out += pan(mono, p) * gain
    return out


def music_neil():
    r = rng(100)
    arp, pads, mel = [], [], []
    for i, (_, notes) in enumerate(CHORDS):
        b0 = i * 8
        pads.append((b0, notes[0] - 12, 8, 0.5))
        for m in notes[1:]:
            pads.append((b0, m, 8, 0.22))
        # A slow broken chord, root to top and back, not every eighth.
        shape = [0, 1, 2, 3, 2, 1, 2, 1]
        for k in range(8):
            if r.random() < 0.82:
                arp.append((b0 + k, notes[shape[k]] + (12 if shape[k] > 1 else 0), 1.4, 0.32 + 0.1 * r.random()))
        # The tune: first half of the loop, and its last phrase, so it breathes.
        if i < 4 or i == 7:
            for b, m, d, in MOTIF[i]:
                mel.append((b0 + b, m + 12, d, 0.55))
    music = render([
        (piano, arp, -0.25, 0.8, 101),
        (piano, mel, 0.2, 1.0, 102),
        (pad, pads, 0.0, 0.35, 103),
    ])
    write("music_neil", norm(reverb(music, 3.2, 0.42, loop=True, seed=104), 0.85), q=5)


def music_kane():
    r = rng(200)
    bass, lead, drums_k, drums_s, drums_h, pads = [], [], [], [], [], []
    for i, (_, notes) in enumerate(CHORDS):
        b0 = i * 8
        root = notes[0] if notes[0] < 48 else notes[0] - 12
        for k in range(16):
            m = root + (12 if k % 4 == 3 else 0)
            bass.append((b0 + k * 0.5, m, 0.42, 0.85 if k % 2 == 0 else 0.6))
        pads.append((b0, notes[1] - 12, 8, 0.4))
        if i < 4 or i == 7:
            for b, m, d in MOTIF[i]:
                lead.append((b0 + b, m, d, 0.6))
        for bar in range(2):
            bb = b0 + bar * 4
            for k in (0, 1.5, 2.5) if bar == 0 else (0, 2.5, 3.0):
                drums_k.append((bb + k, None, 0, 1.0))
            for k in (1, 3):
                drums_s.append((bb + k, None, 0, 0.9))
            for k in range(8):
                drums_h.append((bb + k * 0.5, None, 0, 0.35 + 0.25 * (k % 2 == 0) + 0.1 * r.random()))
        if i == 7:
            for k in (3.0, 3.25, 3.5, 3.75):
                drums_s.append((b0 + 4 + k, None, 0, 0.5 + 0.12 * k))
    music = render([
        (dist_bass, bass, 0.0, 0.75, 201),
        (dirty_lead, lead, 0.15, 0.45, 202),
        (pad, pads, -0.2, 0.25, 203),
        (lambda r_: kick(r_), drums_k, 0.0, 0.9, 204),
        (lambda r_: snare(r_), drums_s, 0.05, 0.55, 205),
        (lambda r_: hat(r_), drums_h, 0.3, 0.25, 206),
    ])
    music = np.tanh(1.3 * norm(reverb(music, 1.4, 0.2, loop=True, seed=207), 1.0))
    write("music_kane", norm(music, 0.85), q=5)


def music_heat():
    r = rng(300)
    ost, low, ticks = [], [], []
    for i, (_, notes) in enumerate(CHORDS):
        b0 = i * 8
        root = notes[0] if notes[0] < 48 else notes[0] - 12
        for k in range(32):
            m = root + 12 + (7 if k % 4 == 2 else 0) + (12 if k % 8 == 7 else 0)
            ost.append((b0 + k * 0.25, m, 0.2, 0.6 + 0.3 * (k % 4 == 0)))
        for k in range(8):
            low.append((b0 + k, root - 12, 0.7, 0.9))
        for k in range(16):
            ticks.append((b0 + k * 0.5, None, 0, 0.5 + 0.4 * (k % 2 == 0)))
    music = render([
        (strings, ost, -0.3, 0.6, 301),
        (strings, [(b + 0.125, m + 12, d, v * 0.6) for b, m, d, v in ost], 0.35, 0.4, 302),
        (lambda f, d, v, r_: np.sin(2 * np.pi * f * t_of(n_of(d))) * np.exp(-t_of(n_of(d)) * 4) * v, low, 0.0, 0.8, 303),
        (lambda r_: tick(r_), ticks, 0.4, 0.3, 304),
    ])
    write("music_heat", norm(reverb(music, 1.6, 0.25, loop=True, seed=305), 0.85), q=5)


def stings():
    """Mission start / passed / failed, in the same key as the score."""
    def chord(notes, spread, dur, vel, seed):
        r = rng(seed)
        n = n_of(dur + 3)
        out = np.zeros(n)
        for j, m in enumerate(notes):
            v = piano(mtof(m), dur, vel, r)
            add_at(out, v, n_of(j * spread), False)
        return out

    r = rng(400)
    start = chord([50, 62, 65, 69], 0.0, 0.9, 0.6, 401)
    p = pad(mtof(38), 1.2, 0.5, r)
    add_at(start, p, 0, False)
    write("sting_start", trim(norm(reverb(start, 2.5, 0.4, seed=402), 0.8)))

    # Passed: up through D minor and land on D major. Just for once.
    passed = chord([50, 57, 62, 65, 69, 74], 0.11, 1.6, 0.55, 403)
    land = chord([50, 57, 62, 66, 69, 78], 0.0, 2.2, 0.6, 404)
    add_at(passed, land, n_of(0.75), False)
    add_at(passed, pad(mtof(50), 2.2, 0.4, r), n_of(0.75), False)
    write("sting_pass", trim(norm(reverb(passed, 3.0, 0.4, seed=405), 0.8)))

    failed = chord([39, 38, 50, 51], 0.18, 1.6, 0.7, 406)
    add_at(failed, pad(mtof(26), 2.0, 0.7, r), 0, False)
    write("sting_fail", trim(norm(reverb(failed, 3.0, 0.45, seed=407), 0.8)))


def cash():
    r = rng(500)
    n = n_of(1.0)
    t = t_of(n)
    out = np.zeros(n)
    for at, f in ((0.0, 2200), (0.07, 2650)):
        tt = np.maximum(t - at, 0)
        on = t >= at
        for k, g in ((1, 1.0), (2.76, 0.5), (5.4, 0.25)):
            out += np.sin(2 * np.pi * f * k * tt) * np.exp(-tt * (6 + 4 * k)) * g * on
    out += band(r.standard_normal(n), 3000, 9000) * np.exp(-t * 60) * 0.2
    write("cash", trim(norm(out, 0.6)))


def blip():
    n = n_of(0.25)
    t = t_of(n)
    out = (np.sin(2 * np.pi * 1320 * t) * (t < 0.07) + np.sin(2 * np.pi * 1760 * t) * (t >= 0.08)) * np.exp(-t * 18)
    write("blip", trim(norm(out * np.minimum(1, t / 0.003), 0.5)))


# ---------------------------------------------------------------- trains

def train_motor(name, base, kind, seed):
    """Traction, two seconds, looped; the game bends the pitch with speed.
    desiro: the Siemens IGBT whine, a bright chord of inverter tones with a
    whistling carrier (the game steps its pitch up through the gears, which is
    what makes a 450 or 444 sing as it pulls away). hum: the Electrostar's
    smoother, lower motor hum."""
    r = rng(seed)
    n = SR * 2
    t = t_of(n)
    v = np.zeros(n)
    if kind == "desiro":
        # Whole cycles in 2 s so it loops: round every frequency to 0.5 Hz.
        for k, g in ((1, 1.0), (1.5, 0.55), (2, 0.6), (3, 0.3), (4, 0.18), (6, 0.08)):
            f = round(base * k * 2) / 2
            v += g * np.sin(2 * np.pi * f * t + r.uniform(0, 6.28))
        carrier = round(base * 3.75 * 2) / 2
        v += 0.35 * np.sin(2 * np.pi * carrier * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 6 * t))
        v += band(r.standard_normal(n), base * 2.5, base * 6) * 0.12
    else:
        for k, g in ((1, 1.0), (2, 0.45), (3, 0.25), (5, 0.1), (6, 0.06)):
            f = round(base * k * 2) / 2
            v += g * np.sin(2 * np.pi * f * t + r.uniform(0, 6.28))
        v *= 1 + 0.15 * np.sin(2 * np.pi * 50 * t)
        v += band(r.standard_normal(n), base * 0.8, base * 4) * 0.2
    write(name, norm(np.tanh(1.2 * norm(v, 1.0)), 0.8), wav=True)


def train_roll():
    """Steel wheels on steel rail: a rumble and a hiss, three seconds, looped."""
    r = rng(71)
    n = SR * 3
    rumble = band(r.standard_normal(n), 40, 260) * 1.0
    roar = band(r.standard_normal(n), 250, 1800) * 0.45
    hiss = band(r.standard_normal(n), 2500, 7000) * 0.08
    flange = peaks(r.standard_normal(n), [(2900, 0.3), (4100, 0.15)], 25) * (0.5 + 0.5 * smooth_random(n, 5, r)) * 0.25
    v = rumble * (1 + 0.3 * smooth_random(n, 9, r)) + roar + hiss + flange
    write("train_roll", norm(v, 0.8), wav=True)


def train_joint(seed):
    """A bogie over a rail joint: da-dum."""
    r = rng(seed)
    n = n_of(0.5)
    t = t_of(n)
    out = np.zeros(n)
    for at, g in ((0.0, 1.0), (0.11, 0.8)):
        tt = np.maximum(t - at, 0)
        on = t >= at
        out += np.sin(2 * np.pi * 85 * tt) * np.exp(-tt * 30) * g * on
        out += band(r.standard_normal(n), 300, 3500) * np.exp(-tt * 60) * 0.5 * g * on
    return trim(norm(out, 0.8))


def train_arc():
    """The shoe skipping on an icy, wet conductor rail: a crack and a fizz."""
    r = rng(75)
    n = n_of(0.8)
    t = t_of(n)
    crackle = r.standard_normal(n) * (r.random(n) < 0.06) * 3.0
    crackle = band(crackle, 800, 9000)
    out = crackle * np.exp(-t * 6) + band(r.standard_normal(n), 2000, 8000) * np.exp(-t * 9) * 0.4
    out += np.sin(2 * np.pi * 100 * t) * np.exp(-t * 8) * 0.3
    return trim(norm(out, 0.8))


def train_doors(beep):
    """beep: the warning before the doors close, then the thunk. Otherwise
    the doors opening: a pneumatic sigh and the slide."""
    r = rng(76 if beep else 77)
    n = n_of(3.2 if beep else 1.4)
    t = t_of(n)
    out = np.zeros(n)
    if beep:
        for k in range(8):
            at = k * 0.25
            tt = np.maximum(t - at, 0)
            on = (t >= at) & (t < at + 0.13)
            out += np.sin(2 * np.pi * 2100 * tt) * on * 0.4 * np.minimum(1, tt / 0.004)
        at = 2.3
        tt = np.maximum(t - at, 0)
        on = t >= at
        out += band(r.standard_normal(n), 300, 3000) * np.exp(-tt * 3) * 0.25 * on * np.minimum(1, tt / 0.3)
        out += np.sin(2 * np.pi * 75 * tt) * np.exp(-np.maximum(tt - 0.45, 0) * 25) * (tt > 0.45) * 1.0
    else:
        out += band(r.standard_normal(n), 900, 6000) * np.exp(-t * 4) * 0.5 * np.minimum(1, t / 0.02)
        tt = np.maximum(t - 0.25, 0)
        out += band(r.standard_normal(n), 150, 1500) * np.exp(-tt * 3) * 0.35 * (t > 0.25)
        out += np.sin(2 * np.pi * 95 * tt) * np.exp(-np.maximum(tt - 0.7, 0) * 30) * (tt > 0.7) * 0.6
        # Three bright pips as they open.
        for k in range(3):
            at = 0.05 + k * 0.18
            tp = np.maximum(t - at, 0)
            out += np.sin(2 * np.pi * 1750 * tp) * ((t >= at) & (t < at + 0.09)) * 0.25
    return trim(norm(out, 0.8))


def train_chime():
    """The bing-bong before an announcement."""
    n = n_of(2.5)
    t = t_of(n)
    out = np.zeros(n)
    for at, m in ((0.0, 76), (0.42, 72)):
        tt = np.maximum(t - at, 0)
        on = t >= at
        f = mtof(m)
        for k, g in ((1, 1.0), (2, 0.3), (3, 0.12), (4.2, 0.05)):
            out += np.sin(2 * np.pi * f * k * tt) * np.exp(-tt * (2.2 + k)) * g * on
    return trim(norm(reverb(out, 1.2, 0.25, seed=78), 0.6))


def train_horn():
    """Two-tone horn, high then low."""
    r = rng(79)
    n = n_of(1.5)
    t = t_of(n)
    out = np.zeros(n)
    for at, dur, f in ((0.0, 0.55, 370.0), (0.6, 0.8, 311.0)):
        tt = t - at
        on = (tt >= 0) & (tt < dur)
        env = np.minimum(1, np.maximum(tt, 0) / 0.04) * np.minimum(1, np.maximum(dur - tt, 0) / 0.06)
        tone = sum(np.sin(2 * np.pi * f * k * tt) / k ** 0.8 for k in range(1, 9))
        out += tone * env * on
    out = np.tanh(1.5 * norm(out, 1.0)) + band(r.standard_normal(n), 500, 4000) * 0.03
    return trim(norm(out, 0.85))


def make_trains():
    print("trains")
    train_motor("train_desiro", 420.0, "desiro", 70)
    train_motor("train_hum", 300.0, "hum", 72)
    train_roll()
    for i in range(3):
        write("train_joint_%d" % (i + 1), train_joint(73 + i))
    write("train_arc", train_arc())
    write("train_doors_beep", train_doors(True))
    write("train_doors_open", train_doors(False))
    write("train_chime", train_chime())
    write("train_horn", train_horn())


# ---------------------------------------------------------------- go

def main():
    global OUT
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    OUT = os.path.join(root, "assets", "audio")
    os.makedirs(OUT, exist_ok=True)
    if len(sys.argv) > 2 and sys.argv[2] == "trains":
        make_trains()      # python3 -I tools/audio/make_audio.py . trains: just these
        return
    print("ambience")
    amb_rain_light()
    amb_rain_heavy()
    amb_wind()
    amb_town()
    for i in range(3):
        write("gull_%d" % (i + 1), gull(20 + i))
    print("people")
    for i in range(4):
        write("step_%d" % (i + 1), footstep(30 + i))
    write("swing", whoosh_swing(35))
    for i in range(3):
        write("hit_%d" % (i + 1), punch_hit(36 + i))
    write("fall", body_fall())
    print("cars")
    engine(30.0, 0.0, 40)
    engine(90.0, 1.0, 41)
    car_skid()
    write("crash_small", car_crash(42, False))
    write("crash_big", car_crash(43, True))
    write("door_open", car_door(False))
    write("door_close", car_door(True))
    print("story")
    write("whistle", whistle())
    write("switch", switch_whoosh())
    write("glitch", glitch())
    write("blackout", blackout())
    stings()
    cash()
    blip()
    make_trains()
    print("music")
    music_neil()
    music_kane()
    music_heat()


if __name__ == "__main__":
    main()
