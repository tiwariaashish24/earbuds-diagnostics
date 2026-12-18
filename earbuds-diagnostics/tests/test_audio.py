import numpy as np
import pytest

from audio import tone_generator, spectrum, distortion


def test_tone_shape():
    x = tone_generator.tone(1000, 0.1, sr=8000, amp=0.1)
    assert x.shape[1] == 2
    assert x.max() <= 0.1 + 1e-6


def test_channel_routing():
    x = tone_generator.tone(440, 0.05, sr=8000, channel=1)
    assert np.allclose(x[:, 1], 0)
    x = tone_generator.tone(440, 0.05, sr=8000, channel=2)
    assert np.allclose(x[:, 0], 0)


def test_thd_clean_tone_low():
    sr = 48000
    t = np.arange(sr) / sr
    x = 0.5 * np.sin(2 * np.pi * 1000 * t)
    x = np.column_stack([x, x])
    thd = spectrum.thd_estimate(x[:, 0], sr, 1000)
    assert thd < 0.01


def test_dropouts_detected():
    sr = 8000
    x = np.random.randn(sr).astype(np.float32) * 0.01
    x[int(0.3 * sr):int(0.6 * sr)] = 0  # 300ms gap
    drops = spectrum.dropout_detect(x, sr, frame_ms=10, silence_db=-40)
    assert any(d[0] < 0.35 and d[1] > 0.55 for d in drops)


def test_freq_response_flat():
    sr = 48000
    freqs = [1000.0]
    x = np.random.randn(sr * 2).astype(np.float32) * 0.001
    # not a real tone test; just ensure function runs
    out = distortion.freq_response_from_recording(
        np.column_stack([x, x]), sr, freqs, tone_dur=1.0, gap=0.0)
    assert isinstance(out, dict)
