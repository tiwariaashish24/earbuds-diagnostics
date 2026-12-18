"""Frequency response / sweep playback orchestration."""
from __future__ import annotations

import time
from dataclasses import dataclass, asdict

import numpy as np

from . import tone_generator, speaker_test
from diagnostics.logging_setup import get_logger

log = get_logger("audio.frequency_sweep")

TEST_FREQUENCIES_HZ = [20, 40, 60, 100, 250, 500, 1000, 2000, 4000, 8000, 12000, 16000, 20000]


@dataclass
class ToneResult:
    freq: float
    played: bool
    duration: float
    channel: int
    error: str | None = None


def run_tone_series(freqs=TEST_FREQUENCIES_HZ, duration: float = 2.0,
                    amp: float = 0.15, sr: int = 48000,
                    out_device=None, gap: float = 0.4) -> list[ToneResult]:
    results = []
    for f in freqs:
        if speaker_test._stop_event.is_set():
            break
        sig = tone_generator.tone(f, duration, sr=sr, amp=amp, channel=0)
        r = speaker_test.play(sig, sr=sr, device=out_device)
        results.append(ToneResult(freq=f, played=r.played, duration=duration,
                                  channel=0, error=r.error))
        log.info("Tone %d Hz played=%s", f, r.played)
        time.sleep(gap)
    return results


def run_sweep(f0=20.0, f1=20000.0, duration: float = 20.0, amp: float = 0.10,
              sr: int = 48000, out_device=None) -> speaker_test.PlayResult:
    sig = tone_generator.log_sweep(f0, f1, duration, sr=sr, amp=amp)
    return speaker_test.play(sig, sr=sr, device=out_device)


def run_noise(kind: str = "pink", duration: float = 10.0, amp: float = 0.10,
              sr: int = 48000, out_device=None) -> speaker_test.PlayResult:
    sig = tone_generator.noise(kind, duration, sr=sr, amp=amp)
    return speaker_test.play(sig, sr=sr, device=out_device)
