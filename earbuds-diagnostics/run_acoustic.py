"""Standalone acoustic test runner — per-tone play+record, sweep, noise.

Usage:
  python run_acoustic.py --label noise --out-device "Noise Aura Buds" --in-device "Microphone Array"
  python run_acoustic.py --label oneplus --out-device "OnePlus" --in-device "Microphone Array"
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import sounddevice as sd
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config
from audio import tone_generator, spectrum, distortion
from diagnostics.logging_setup import get_logger

log = get_logger("run_acoustic")

FREQS = [20, 40, 60, 100, 250, 500, 1000, 2000, 4000, 8000, 12000, 16000, 20000]


def find_device(substr: str, kind: str) -> int | str | None:
    """Prefer Windows WASAPI devices (most stable); fall back to first match."""
    devices = sd.query_devices()
    hostapis = sd.query_hostapis()
    matches = []
    for i, d in enumerate(devices):
        if substr.lower() in d["name"].lower() and d[f"max_{kind}_channels"] > 0:
            matches.append((i, hostapis[d["hostapi"]]["name"]))
    if not matches:
        return None
    for i, h in matches:
        if "WASAPI" in h:
            return i
    return matches[0][0]


def record_while_play(sig: np.ndarray, sr: int, pre: float, post: float,
                      in_dev, out_dev) -> tuple[np.ndarray, float]:
    """Record `pre + sig + post` seconds while playing sig via stream API.

    sd.rec()+sd.play() blocking mode produces FLT_MAX garbage samples on this
    system when the A2DP render stream opens; stream API is clean.
    """
    chunks: list[np.ndarray] = []

    def cb(indata, frames, t, status):
        chunks.append(indata.copy())

    with sd.InputStream(samplerate=sr, channels=2, dtype="float32",
                        device=in_dev, callback=cb, blocksize=1024), \
         sd.OutputStream(samplerate=sr, channels=2, dtype="float32",
                         device=out_dev) as outst:
        time.sleep(pre)
        outst.write(sig.astype(np.float32))
        time.sleep(sig.shape[0] / sr + post)
    audio = np.nan_to_num(np.vstack(chunks), nan=0.0, posinf=0.0, neginf=0.0)
    return audio, pre


def analyze_tone_segment(audio: np.ndarray, sr: int, f0: float, offset: float,
                         tone_dur: float) -> dict:
    start = int((offset + 0.15) * sr)
    end = int((offset + tone_dur - 0.15) * sr)
    seg = audio[start:end]
    if len(seg) < 256 or seg.size == 0:
        return {"freq": f0, "error": "segment too short"}
    if np.abs(seg).max() > 5.0:
        return {"freq": f0, "error": "invalid samples (driver glitch)"}
    mono = seg.mean(axis=1) if seg.ndim == 2 else seg
    l, r = spectrum.channel_levels(seg, sr, f_lo=20, f_hi=min(20000, sr / 2 - 100))
    return {
        "freq": f0,
        "rms_left": l, "rms_right": r,
        "balance_db": spectrum.channel_balance_db(seg, sr, f_lo=20, f_hi=min(20000, sr / 2 - 100)),
        "thd": spectrum.thd_estimate(mono, sr, f0),
        "snr_db": spectrum.snr_estimate(mono, sr, f0),
        "peak": float(np.max(np.abs(seg))),
        "clipping": spectrum.clipping_fraction(seg),
    }


def run(label: str, out_sub: str, in_sub: str, channel: str = "stereo",
        amp: float = 0.15) -> dict:
    out_dev = find_device(out_sub, "output")
    in_dev = find_device(in_sub, "input")
    log.info("[%s] out_dev=%s in_dev=%s", label, out_dev, in_dev)
    if out_dev is None:
        return {"error": f"output device matching '{out_sub}' not found"}
    if in_dev is None:
        return {"error": f"input device matching '{in_sub}' not found"}

    sr = 48000
    tone_dur = 1.6
    pre, post = 0.4, 0.4
    results = {"label": label, "out_device": out_sub, "in_device": in_sub,
               "channel": channel,
               "sample_rate": sr, "tones": [], "warnings": []}

    def chan(sig: np.ndarray) -> np.ndarray:
        """Isolate one earbud: 'L' keeps left only, 'R' keeps right only."""
        if channel == "L":
            out = sig.copy(); out[:, 1] = 0; return out
        if channel == "R":
            out = sig.copy(); out[:, 0] = 0; return out
        return sig
    wavs = []

    # --- level check with a 1 kHz probe; warn if mic can't hear the buds ---
    probe = tone_generator.tone(1000, 1.2, sr=sr, amp=amp)
    cal_audio, _ = record_while_play(probe, sr, pre, post, in_dev, out_dev)
    seg = cal_audio[int((pre + 0.2) * sr):int((pre + 1.0) * sr)]
    cal_peak = float(np.abs(seg).max()) if seg.size else 0.0
    results["calibration"] = {
        "probe_amp": amp, "probe_peak": cal_peak,
        "note": "Mic measurements are RELATIVE/UNCALIBRATED. In-ear buds leak "
                "little sound; expect low SNR. Values below are comparative only.",
    }
    if cal_peak > 0.8:
        results["warnings"].append("Probe clipped; mic gain too hot — results may be unreliable.")
    elif cal_peak < 0.01:
        results["warnings"].append(
            "Probe barely audible to mic. In-ear placement gives poor acoustic "
            "coupling. For reliable THD/frequency response, hold each bud ~5 cm "
            "from the mic instead.")
    log.info("[%s] probe peak=%.4f amp=%.3f", label, cal_peak, amp)

    for f in FREQS:
        sig = chan(tone_generator.tone(f, tone_dur, sr=sr, amp=amp))
        audio, offset = record_while_play(sig, sr, pre, post, in_dev, out_dev)
        a = analyze_tone_segment(audio, sr, f, offset, tone_dur)
        results["tones"].append(a)
        if a.get("peak", 0) and a["peak"] > 0.85:
            results["warnings"].append(f"{f} Hz recording clipped (peak {a['peak']:.2f}) — THD unreliable.")
        log.info("[%s] %d Hz: bal=%.1f dB thd=%.4f snr=%.1f", label, f,
                 a.get("balance_db", float("nan")), a.get("thd", float("nan")), a.get("snr_db", float("nan")))
        time.sleep(0.3)
        # save a couple of representative recordings
        if f in (100, 1000, 8000):
            p = config.REPORTS / f"{label}_tone_{f}hz.wav"
            sf.write(str(p), audio, sr)
            wavs.append(str(p.name))

    # log sweep
    sweep = chan(tone_generator.log_sweep(20, 16000, 18.0, sr=sr, amp=0.15))
    audio, _ = record_while_play(sweep, sr, 0.4, 0.6, in_dev, out_dev)
    sf.write(str(config.REPORTS / f"{label}_sweep.wav"), audio, sr)
    spectrum.spectrogram(audio, sr, str(config.REPORTS / f"{label}_spectrogram.png"))
    results["sweep"] = distortion.analyze_recording(audio, sr)
    results["sweep"]["dropouts"] = spectrum.dropout_detect(audio, sr)

    # pink noise
    noise = chan(tone_generator.noise("pink", 8.0, sr=sr, amp=0.12))
    audio, _ = record_while_play(noise, sr, 0.4, 0.4, in_dev, out_dev)
    sf.write(str(config.REPORTS / f"{label}_pink.wav"), audio, sr)
    results["pink_noise"] = distortion.analyze_recording(audio, sr)

    results["recordings"] = wavs
    return results


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--out-device", required=True)
    ap.add_argument("--in-device", default="Microphone Array")
    ap.add_argument("--channel", default="stereo", choices=["stereo", "L", "R"])
    ap.add_argument("--amp", type=float, default=0.15)
    args = ap.parse_args()
    res = run(args.label, args.out_device, args.in_device, channel=args.channel, amp=args.amp)
    out = config.REPORTS / f"audio_{args.label}.json"
    out.write_text(json.dumps(res, indent=2, default=str), encoding="utf-8")
    log.info("Saved %s", out)


if __name__ == "__main__":
    main()
