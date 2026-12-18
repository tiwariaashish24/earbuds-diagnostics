"""Distortion / artifact analysis helpers."""
from __future__ import annotations

import numpy as np
from scipy import signal as sig

from .spectrum import thd_estimate, snr_estimate, clipping_fraction, dropout_detect


def analyze_recording(x: np.ndarray, sr: int, test_freqs: list[float] | None = None) -> dict:
    """Full analysis of a recorded acoustic signal.

    test_freqs: if provided, compute per-tone THD/SNR assuming tones were
    played sequentially — caller must pass matching segmentation; for simple
    use we analyze the strongest spectral peaks instead.
    """
    mono = x.mean(axis=1) if x.ndim == 2 else x
    out = {
        "duration_s": len(mono) / sr,
        "peak_abs": float(np.max(np.abs(x))),
        "rms": float(np.sqrt(np.mean(mono ** 2))),
        "clipping_fraction": clipping_fraction(x),
        "dropouts": dropout_detect(x, sr),
    }
    # spectral peaks
    n = len(mono)
    X = np.fft.rfft(mono * np.hanning(n))
    freqs = np.fft.rfftfreq(n, 1 / sr)
    mag = np.abs(X)
    peaks, props = sig.find_peaks(mag, height=np.max(mag) * 0.1, distance=5)
    top = sorted(zip(mag[peaks], freqs[peaks]), reverse=True)[:10]
    out["top_peaks_hz"] = [float(f) for _, f in top]
    out["top_peak_magnitudes"] = [float(m) for m, _ in top]

    if test_freqs:
        # evaluate THD at each expected tone freq over whole clip (coarse)
        out["thd_by_freq"] = {str(f): thd_estimate(mono, sr, f) for f in test_freqs}
        out["snr_by_freq"] = {str(f): snr_estimate(mono, sr, f) for f in test_freqs}
    return out


def freq_response_from_recording(x: np.ndarray, sr: int,
                                 stim_freqs: list[float],
                                 tone_dur: float, gap: float) -> dict[float, float]:
    """Estimate relative response at each stimulus tone frequency.

    Assumes tones played sequentially with known timing. Aligns by energy in
    each time window. Returns {freq: relative_dB} normalized to 1 kHz.
    """
    mono = x.mean(axis=1) if x.ndim == 2 else x
    step = tone_dur + gap
    levels = {}
    for i, f in enumerate(stim_freqs):
        start = int((i * step + 0.2) * sr)
        end = int((i * step + tone_dur - 0.1) * sr)
        if end > len(mono) or start < 0:
            continue
        seg = mono[start:end]
        n = len(seg)
        if n < 256:
            continue
        X = np.fft.rfft(seg * np.hanning(n))
        freqs = np.fft.rfftfreq(n, 1 / sr)
        idx = np.argmin(np.abs(freqs - f))
        # take peak within ±5 Hz
        mask = np.abs(freqs - f) < 5
        levels[f] = float(np.max(np.abs(X[mask]))) if mask.any() else 0.0
    if 1000.0 in levels and levels[1000.0] > 0:
        ref = levels[1000.0]
        levels = {f: 20 * np.log10(v / ref) if v > 0 else -120.0 for f, v in levels.items()}
    return levels
