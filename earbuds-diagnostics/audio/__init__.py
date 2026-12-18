"""Audio diagnostic engine: tones, sweeps, noise, recording, FFT/THD analysis.

Safety: all signals are low-amplitude with raised-cosine fades. Volume is never
auto-adjusted. Label all mic-based measurements UNCALIBRATED unless a reference
mic/coupler is used.
"""
