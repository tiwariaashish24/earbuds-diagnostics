"""Play alternating Left/Right 1kHz tones through Noise Aura Buds.

Schedule (12 s): silence 0.5s, then 5 cycles of [L 2s / R 2s], then silence.
User reports which earbud(s) produce sound and whether it alternates.
"""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import sounddevice as sd
import config
from run_acoustic import find_device

sr = 48000
amp = 0.35
t = np.arange(int(sr * 2.0)) / sr
tone = (np.sin(2 * np.pi * 1000 * t) * amp).astype(np.float32)

n_pre = int(sr * 0.5)
n_post = int(sr * 0.5)
sig = np.zeros((n_pre + 20 * sr + n_post, 2), dtype=np.float32)
for i in range(5):
    start = n_pre + i * 4 * sr
    # L block
    sig[start:start + 2 * sr, 0] = tone[: 2 * sr]
    # R block
    sig[start + 2 * sr:start + 4 * sr, 1] = tone[: 2 * sr]

out_dev = find_device("Noise Aura Buds", "output")
in_dev = find_device("Microphone Array", "input")
print("output device:", out_dev, sd.query_devices(out_dev)["name"])
print("input device:", in_dev, sd.query_devices(in_dev)["name"])

rec = sd.rec(int(sig.shape[0] / sr * sr), samplerate=sr, channels=2,
             device=in_dev, dtype="float32", blocking=False)
sd.play(sig, samplerate=sr, device=out_dev)
sd.wait()
sd.wait()  # ensure rec finishes
import soundfile as sf
sf.write(str(config.REPORTS / "lr_test_mic.wav"), rec, sr)
print("done — recording saved to reports/lr_test_mic.wav")
