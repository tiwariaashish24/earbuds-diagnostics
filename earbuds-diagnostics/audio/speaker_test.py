"""Playback + simultaneous recording for acoustic measurement.

IMPORTANT: recording measures the MICROPHONE's view of the earbuds (or
whatever is sounding). If the earbuds are not positioned at the mic, results
are relative/uncalibrated. Loopback of the Windows render stream would only
measure Windows audio, NOT the earbuds — we do NOT do that.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass

import numpy as np
import sounddevice as sd
import soundfile as sf

from diagnostics.logging_setup import get_logger

log = get_logger("audio.speaker_test")

_stop_event = threading.Event()


def request_stop() -> None:
    _stop_event.set()


def clear_stop() -> None:
    _stop_event.clear()


def list_devices() -> dict:
    return sd.query_devices()


def default_output() -> dict:
    return sd.query_devices(kind="output")


def default_input() -> dict:
    return sd.query_devices(kind="input")


@dataclass
class PlayResult:
    played: bool
    duration: float
    device: str | None = None
    error: str | None = None


def play(signal: np.ndarray, sr: int = 48000, device: int | str | None = None) -> PlayResult:
    """Blocking playback of a stereo float32 signal in [-1, 1]."""
    clear_stop()
    t0 = time.time()
    try:
        sd.play(signal.astype(np.float32), samplerate=sr, device=device)
        # wait until done or user stop
        while sd.get_stream() is not None and sd.get_stream().active and not _stop_event.is_set():
            time.sleep(0.05)
        sd.stop()
        return PlayResult(played=not _stop_event.is_set(), duration=time.time() - t0,
                          device=str(device) if device else "default")
    except Exception as exc:  # noqa: BLE001
        log.error("Playback failed: %s", exc)
        return PlayResult(played=False, duration=time.time() - t0, error=str(exc))


@dataclass
class RecordResult:
    audio: np.ndarray | None
    sr: int
    device: str | None = None
    error: str | None = None


def record(duration: float, sr: int = 48000, device: int | str | None = None,
           channels: int = 2) -> RecordResult:
    """Record from default (or specified) input device."""
    try:
        rec = sd.rec(int(duration * sr), samplerate=sr, channels=channels,
                     dtype="float32", device=device)
        sd.wait()
        return RecordResult(audio=np.asarray(rec), sr=sr,
                            device=str(device) if device else "default")
    except Exception as exc:  # noqa: BLE001
        log.error("Recording failed: %s", exc)
        return RecordResult(audio=None, sr=sr, error=str(exc))


def play_and_record(signal: np.ndarray, rec_duration: float, sr: int = 48000,
                    out_device=None, in_device=None, pre_roll: float = 0.2) -> tuple[PlayResult, RecordResult, np.ndarray | None]:
    """Start recording, play signal, return both. Recording includes pre/post roll."""
    total = pre_roll + signal.shape[0] / sr + 0.5
    rec_frames = int(total * sr)
    rec = sd.rec(rec_frames, samplerate=sr, channels=2, dtype="float32", device=in_device)
    time.sleep(pre_roll)
    res = play(signal, sr=sr, device=out_device)
    sd.wait()
    audio = np.asarray(rec)
    return res, RecordResult(audio=audio, sr=sr,
                             device=str(in_device) if in_device else "default"), audio
