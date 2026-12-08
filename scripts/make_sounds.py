"""Generate the site's sound effects as small WAV files (original, made in code).

Usage: python -I scripts/make_sounds.py <project folder>
"""
import os
import sys
import wave

import numpy as np

SR = 22050
out = os.path.join(sys.argv[1], "assets")
os.makedirs(out, exist_ok=True)
rng = np.random.default_rng(7)


def save(name, x):
    x = np.clip(x / (np.abs(x).max() + 1e-9) * 0.8, -1, 1)
    with wave.open(os.path.join(out, name), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype(np.int16).tobytes())


def tone(freq, dur, decay=6.0):
    t = np.arange(int(SR * dur)) / SR
    return np.sin(2 * np.pi * freq * t) * np.exp(-decay * t)


# card flip: two short paper snaps
snap = rng.normal(size=int(SR * 0.05)) * np.exp(-np.linspace(0, 9, int(SR * 0.05)))
gap = np.zeros(int(SR * 0.06))
save("flip.wav", np.concatenate([snap, gap, snap * 0.7]))

# pack rip: a noise burst that sweeps up, then a sparkle
n = int(SR * 0.45)
noise = rng.normal(size=n)
env = np.sin(np.linspace(0, np.pi, n)) ** 0.5
rip = np.convolve(noise, np.ones(6) / 6, mode="same") * env
sparkle = sum(tone(f, 0.5, 5) * a for f, a in [(1318.5, 1), (1975.5, 0.6), (2637, 0.4)])
save("rip.wav", np.concatenate([rip, sparkle]))

# battle win: a rising four-note chime
notes = [523.25, 659.25, 783.99, 1046.5]
save("win.wav", np.concatenate([tone(f, 0.16 if i < 3 else 0.6, 4) for i, f in enumerate(notes)]))
print(sorted(os.listdir(out)), [os.path.getsize(os.path.join(out, f)) for f in sorted(os.listdir(out))])
