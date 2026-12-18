"""FFT spectrum, THD, SNR, channel balance, clipping, dropout analysis."""
from __future__ import annotations

import numpy as np
from scipy import signal as sig


def band_rms(x: np.ndarray, sr: int, f_lo: float, f_hi: float) -> float:
    """RMS energy of x within [f_lo, f_hi) via FFT masking."""
    n = len(x)
    X = np.fft.rfft(x * np.hanning(n))
    freqs = np.fft.rfftfreq(n, 1 / sr)
    mask = (freqs >= f_lo) & (freqs < f_hi)
    power = np.sum(np.abs(X[mask]) ** 2)
    # coherent gain correction for Hann ~ 0.5
    return float(np.sqrt(power) / (n * 0.5) * 2)


def thd_estimate(x: np.ndarray, sr: int, f0: float, n_harm: int = 5) -> float:
    """Estimate THD of a tone at f0 using FFT bin magnitudes.

    Returns ratio (linear) of harmonic power to fundamental power.
    """
    n = len(x)
    X = np.fft.rfft(x * np.hanning(n))
    freqs = np.fft.rfftfreq(n, 1 / sr)
    mag = np.abs(X)

    def peak_near(f: float, tol: float = 3.0) -> float:
        idx = np.where(np.abs(freqs - f) < tol)[0]
        return float(np.max(mag[idx])) if len(idx) else 0.0

    fund = peak_near(f0)
    if fund <= 0:
        return float("nan")
    harm = 0.0
    for h in range(2, n_harm + 1):
        hf = f0 * h
        if hf >= sr / 2:
            break
        harm += peak_near(hf) ** 2
    return float(np.sqrt(harm) / fund)


def snr_estimate(x: np.ndarray, sr: int, f0: float, guard_hz: float = 20.0) -> float:
    """SNR estimate: signal band power vs out-of-band noise floor."""
    n = len(x)
    X = np.fft.rfft(x * np.hanning(n))
    freqs = np.fft.rfftfreq(n, 1 / sr)
    power = np.abs(X) ** 2
    sig_mask = np.abs(freqs - f0) < guard_hz
    noise_mask = (freqs > f0 + 5 * guard_hz) & (freqs < sr / 2 - 100)
    if not noise_mask.any():
        return float("nan")
    sig_p = power[sig_mask].sum()
    noise_p = power[noise_mask].mean() * sig_mask.sum()  # scaled comparison
    if noise_p <= 0:
        return float("inf")
    return float(10 * np.log10(sig_p / noise_p))


def channel_levels(x: np.ndarray, sr: int, f_lo=20, f_hi=20000) -> tuple[float, float]:
    """RMS level per channel within band."""
    left = band_rms(x[:, 0] if x.ndim == 2 else x, sr, f_lo, f_hi)
    right = band_rms(x[:, 1] if x.ndim == 2 else x, sr, f_lo, f_hi)
    return left, right


def channel_balance_db(x: np.ndarray, sr: int, f_lo=20, f_hi=20000) -> float:
    l, r = channel_levels(x, sr, f_lo, f_hi)
    if l <= 0 or r <= 0:
        return float("nan")
    return float(20 * np.log10(l / r))


def clipping_fraction(x: np.ndarray, thresh: float = 0.98) -> float:
    flat = np.abs(x) >= thresh
    return float(np.mean(flat))


def dropout_detect(x: np.ndarray, sr: int, frame_ms: float = 20.0,
                   silence_db: float = -50.0) -> list[tuple[float, float]]:
    """Return list of (start_s, end_s) silent gaps in a mono/stereo signal."""
    mono = x.mean(axis=1) if x.ndim == 2 else x
    frame = int(sr * frame_ms / 1000)
    n_frames = len(mono) // frame
    rms = np.sqrt(np.mean(mono[: n_frames * frame].reshape(n_frames, frame) ** 2, axis=1))
    ref = np.percentile(rms, 95) + 1e-12
    silent = rms < ref * (10 ** (silence_db / 20))
    drops = []
    i = 0
    while i < n_frames:
        if silent[i]:
            j = i
            while j < n_frames and silent[j]:
                j += 1
            if j - i >= 3:  # >=60ms
                drops.append((i * frame / sr, j * frame / sr))
            i = j
        else:
            i += 1
    return drops


def spectrogram(x: np.ndarray, sr: int, out_path: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    mono = x.mean(axis=1) if x.ndim == 2 else x
    f, t, Sxx = sig.spectrogram(mono, sr, nperseg=2048, noverlap=1024)
    plt.figure(figsize=(10, 4))
    plt.pcolormesh(t, f, 10 * np.log10(Sxx + 1e-12), shading="auto", cmap="viridis")
    plt.ylim(0, sr / 2)
    plt.ylabel("Hz"); plt.xlabel("s"); plt.colorbar(label="dB")
    plt.tight_layout(); plt.savefig(out_path, dpi=120); plt.close()
