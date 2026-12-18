"""Test signal generation with fade-in/out and channel routing."""
from __future__ import annotations

import numpy as np


def _fade(x: np.ndarray, fade_frac: float = 0.05) -> np.ndarray:
    n = len(x)
    f = int(n * fade_frac)
    if f <= 0:
        return x
    ramp = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, f))
    y = x.copy()
    y[:f] *= ramp
    y[-f:] *= ramp[::-1]
    return y


def tone(freq: float, duration: float, sr: int = 48000, amp: float = 0.15,
         channel: int = 0) -> np.ndarray:
    """channel: 0=both, 1=left only, 2=right only."""
    t = np.arange(int(duration * sr)) / sr
    sig = amp * np.sin(2 * np.pi * freq * t)
    sig = _fade(sig)
    if channel == 0:
        return np.column_stack([sig, sig])
    left = sig if channel == 1 else np.zeros_like(sig)
    right = sig if channel == 2 else np.zeros_like(sig)
    return np.column_stack([left, right])


def log_sweep(f0: float, f1: float, duration: float, sr: int = 48000,
              amp: float = 0.10) -> np.ndarray:
    """Exponential (log) chirp from f0 to f1."""
    n = int(duration * sr)
    t = np.arange(n) / sr
    k = np.log(f1 / f0) / duration
    phase = 2 * np.pi * f0 * (np.exp(k * t) - 1) / k
    sig = _fade(amp * np.sin(phase))
    return np.column_stack([sig, sig])


def noise(kind: str, duration: float, sr: int = 48000, amp: float = 0.10,
          seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(duration * sr)
    if kind == "white":
        x = rng.standard_normal(n)
    else:  # pink via Paul Kellet filter
        b0 = [0.049922035, -0.095993537, 0.050612699, -0.004408786]
        b1 = [0.050612699, -0.095993537, 0.050612699 * 0.0, 0]  # simplified
        # use scipy-free pink approximation: Voss via FFT shaping
        freqs = np.fft.rfftfreq(n, 1 / sr)
        freqs[0] = freqs[1]
        shape = 1 / np.sqrt(freqs)
        spec = (rng.standard_normal(len(freqs)) + 1j * rng.standard_normal(len(freqs))) * shape
        x = np.fft.irfft(spec, n)
        x /= np.max(np.abs(x))
    x = _fade(amp * x / np.max(np.abs(x)))
    return np.column_stack([x, x])


def impulse(channel: int = 0, sr: int = 48000, amp: float = 0.2) -> np.ndarray:
    n = int(0.5 * sr)
    x = np.zeros((n, 2))
    x[:8] = amp * np.hanning(8)[:, None]
    if channel == 1:
        x[:, 1] = 0
    elif channel == 2:
        x[:, 0] = 0
    return x
