"""Recorder convenience wrapper (Phase 6)."""
from __future__ import annotations

import soundfile as sf

from . import speaker_test
from diagnostics.logging_setup import get_logger

log = get_logger("audio.recorder")


def record_to_file(path: str, duration: float, sr: int = 48000,
                   device=None, channels: int = 2) -> bool:
    res = speaker_test.record(duration, sr=sr, device=device, channels=channels)
    if res.audio is None:
        return False
    sf.write(path, res.audio, sr)
    log.info("Saved recording to %s", path)
    return True
