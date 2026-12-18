#!/usr/bin/env python3
"""Synthesise the two sound effects (bicycle bell + pelican honk) as OGG Vorbis.

Outputs: sounds/pelican_bike_bell.ogg, sounds/pelican_bike_honk.ogg
Requires: numpy, ffmpeg (with libvorbis).
"""
from __future__ import annotations

import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

SR = 44100


def write_wav(path, samples):
    x = np.clip(samples, -1.0, 1.0)
    data = (x * 32767.0).astype(np.int16)
    stereo = np.stack([data, data], axis=1)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes(stereo.tobytes())


def bell_strike(dur=1.1, f0=1975.0, amp=0.85):
    n = int(SR * dur)
    t = np.arange(n) / SR
    out = np.zeros(n)
    partials = [
        (1.0, 1.00, 0.50, 0.0),
        (2.0, 0.42, 0.34, 0.7),
        (2.76, 0.55, 0.26, 1.3),
        (4.07, 0.24, 0.16, 2.1),
        (5.40, 0.32, 0.11, 0.4),
        (6.8, 0.12, 0.07, 2.9),
    ]
    for mult, a, tau, ph in partials:
        out += a * np.sin(2 * np.pi * f0 * mult * t + ph) * np.exp(-t / tau)
    # fast rising attack + tiny click
    attack = 1.0 - np.exp(-t / 0.0015)
    out *= attack
    click = np.random.default_rng(7).standard_normal(n) * np.exp(-t / 0.004) * 0.35
    # gentle tremolo (bell wobble)
    out *= 1.0 + 0.08 * np.sin(2 * np.pi * 11.0 * t)
    return amp * 0.42 * (out + click)


def make_bell():
    dur = 1.9
    n = int(SR * dur)
    x = np.zeros(n)
    for onset, amp, f0 in ((0.0, 0.9, 1975.0), (0.23, 1.0, 1990.0)):
        s = bell_strike(1.3, f0, amp)
        i = int(onset * SR)
        k = min(len(s), n - i)
        x[i:i + k] += s[:k]
    fade = np.minimum(1.0, np.linspace(0, 1, n) * SR / 0.004) * np.minimum(1.0, (n - np.arange(n)) / (0.06 * SR))
    return x * fade


def make_honk():
    """Short nasal 'honk' ~0.38 s."""
    dur = 0.42
    n = int(SR * dur)
    t = np.arange(n) / SR
    # pitch: quick rise then drop
    f0 = 165.0 + 95.0 * np.exp(-((t - 0.045) / 0.045) ** 2) - 55.0 * (t / dur) ** 1.5
    phase = 2 * np.pi * np.cumsum(f0) / SR
    # harmonic source (saw-ish)
    src = np.zeros(n)
    for h in range(1, 22):
        src += (1.0 / h ** 1.05) * np.sin(h * phase)
    # nasal formants (resonant bandpass approximation with additive weighted sines)
    env = np.zeros(n)
    for fc, bw, g in ((720.0, 160.0, 1.0), (1450.0, 260.0, 0.55), (2600.0, 420.0, 0.22)):
        # apply a crude resonant filter per sample with vectorised biquad-like state using cumulative trick is complex;
        # instead amplitude-modulate a sine bank locked to harmonic frequencies near the formant
        env += g * np.exp(-((f0 - fc) / bw) ** 2)
    # time-domain formant filter via FFT
    X = np.fft.rfft(src)
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    H = np.zeros_like(freqs)
    for fc, bw, g in ((720.0, 190.0, 1.0), (1450.0, 300.0, 0.55), (2650.0, 480.0, 0.25)):
        H += g / (1.0 + ((freqs - fc) / bw) ** 2)
    H += 0.04
    y = np.fft.irfft(X * H, n)
    y /= np.max(np.abs(y)) + 1e-9
    # envelope: fast attack, wobble, decay
    a = 1.0 - np.exp(-t / 0.012)
    r = np.exp(-np.maximum(0, t - 0.22) / 0.09)
    wob = 1.0 + 0.18 * np.sin(2 * np.pi * 27.0 * t)
    y = y * a * r * wob
    # second softer honk
    x = np.zeros(int(SR * 0.75))
    x[:n] += 0.8 * y
    i = int(0.26 * SR)
    k = min(n, len(x) - i)
    x[i:i + k] += 0.55 * y[:k]
    x *= np.minimum(1.0, (len(x) - np.arange(len(x))) / (0.03 * SR))
    return x


def encode(samples, out: Path, title: str):
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "a.wav"
        write_wav(wav, samples)
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-c:a", "libvorbis", "-q:a", "4", str(out)]
        subprocess.run(cmd, check=True)
    print("wrote", out, out.stat().st_size, "bytes")


def main():
    root = Path(__file__).resolve().parent.parent
    (root / "sounds").mkdir(exist_ok=True)
    encode(make_bell(), root / "sounds" / "pelican_bike_bell.ogg", "bell")
    encode(make_honk(), root / "sounds" / "pelican_bike_honk.ogg", "honk")


if __name__ == "__main__":
    main()