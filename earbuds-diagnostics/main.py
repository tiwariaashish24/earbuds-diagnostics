"""Earbuds Diagnostics — main orchestrator.

Usage:
  python main.py discover     # Phase 1: BLE + classic discovery
  python main.py info         # Phase 2: GATT/device info
  python main.py codec        # Phase 3: codec analysis (best-effort)
  python main.py signal       # Phase 4: signal monitor
  python main.py acoustic     # Phase 5-6: tone/sweep + recording + analysis
  python main.py all          # everything (acoustic prompts first)
  python main.py report       # regenerate reports from stored evidence
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import config
from diagnostics.analyzer import EvidenceStore
from diagnostics.logging_setup import get_logger
from diagnostics import root_cause, recommendations

log = get_logger("main")

STORE_PATH = config.REPORTS / "evidence.json"


def load_store() -> EvidenceStore:
    store = EvidenceStore()
    if STORE_PATH.exists():
        try:
            store.data = json.loads(STORE_PATH.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            log.warning("Could not load prior evidence: %s", exc)
    return store


def save_store(store: EvidenceStore) -> None:
    STORE_PATH.write_text(json.dumps(store.all(), indent=2, default=str), encoding="utf-8")


async def phase_discover(store: EvidenceStore) -> None:
    from bluetooth import scanner
    rep = await scanner.run_discovery(timeout=config.SCAN_TIMEOUT_SECONDS)
    store.put("discovery", "ble_devices", rep["ble_devices"])
    store.put("discovery", "classic_devices", rep["classic_devices"])
    store.put("discovery", "earbuds", rep["earbuds"])
    (config.REPORTS / "bluetooth_report.json").write_text(
        json.dumps(rep, indent=2, default=str), encoding="utf-8")
    log.info("Discovery complete. Earbuds match: %s", rep["earbuds"].get("matches"))


async def phase_info(store: EvidenceStore) -> None:
    from bluetooth import device_info, classic
    addr = config.EARBUDS_ADDRESS
    ble_addr = config.EARBUDS_BLE_ADDRESS
    rep = await device_info.collect(addr, ble_address=ble_addr)
    store.put("device_info", "all", rep)
    (config.REPORTS / "firmware_report.json").write_text(
        json.dumps(rep, indent=2, default=str), encoding="utf-8")
    log.info("Device info collected: %d GATT services", rep["gatt"].get("service_count", 0))


def phase_codec(store: EvidenceStore) -> None:
    from bluetooth import codec
    rep = codec.collect(config.EARBUDS_ADDRESS)
    store.put("codec", "all", rep)
    (config.REPORTS / "codec_report.json").write_text(
        json.dumps(rep, indent=2, default=str), encoding="utf-8")
    log.info("Codec report written (best-effort; negotiated codec not directly observable).")


async def phase_signal(store: EvidenceStore, duration: float = 30.0) -> None:
    from bluetooth import signal_monitor
    # use BLE address if known else classic (monitor only sees BLE anyway)
    addr = config.EARBUDS_BLE_ADDRESS or config.EARBUDS_ADDRESS
    samples = await signal_monitor.monitor(addr, duration=duration, interval=2.0)
    summary = signal_monitor.summarize_samples(samples)
    store.put("signal", "summary", summary)
    import csv
    with open(config.REPORTS / "signal_report.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t", "rssi", "connected_classic", "source"])
        for s in samples:
            w.writerow([s.t, s.rssi, s.connected_classic, s.source])
    (config.REPORTS / "signal_report.json").write_text(
        json.dumps(summary, indent=2, default=str), encoding="utf-8")
    log.info("Signal monitor done: %s", summary)


def phase_acoustic(store: EvidenceStore, mode: str = "interactive") -> None:
    """Interactive acoustic test. mode: 'tones'|'sweep'|'noise'|'record'|'full'"""
    import sounddevice as sd
    import numpy as np
    from audio import frequency_sweep, speaker_test, tone_generator, spectrum, distortion

    out = sd.query_devices(kind="output")
    inp = sd.query_devices(kind="input")
    log.info("Default output: %s", out["name"])
    log.info("Default input : %s", inp["name"])

    if mode == "devices":
        for i, d in enumerate(sd.query_devices()):
            print(i, d["name"], "in" if d["max_input_channels"] > 0 else "",
                  "out" if d["max_output_channels"] > 0 else "")
        return

    answer = input("Place earbuds in ears / near mic? Play test audio? [y/N] ").strip().lower()
    if answer != "y":
        log.info("Acoustic phase skipped by user.")
        return

    sr = config.PLAYBACK_SAMPLE_RATE
    results = {"tones": [], "sweep": None, "recordings": []}

    if mode in ("tones", "full"):
        tone_results = frequency_sweep.run_tone_series(duration=2.0, amp=config.TONE_AMPLITUDE, sr=sr)
        results["tones"] = [vars(t) for t in tone_results]
        # record the tail of tone playback for analysis if mic available
        rec = speaker_test.record(5.0, sr=48000)
        if rec.audio is not None:
            analysis = distortion.analyze_recording(rec.audio, rec.sr)
            results["recordings"].append({"kind": "post_tones", "analysis": analysis})
            spectrum.spectrogram(rec.audio, rec.sr, str(config.REPORTS / "spectrum_analysis.png"))

    if mode in ("sweep", "full"):
        r = frequency_sweep.run_sweep(duration=20.0, amp=config.SWEEP_AMPLITUDE, sr=sr)
        results["sweep"] = vars(r)
        rec = speaker_test.record(config.SWEEP_SECONDS if hasattr(config, "SWEEP_SECONDS") else 22.0, sr=48000)
        if rec.audio is not None:
            import soundfile as sf
            sf.write(str(config.REPORTS / "sweep_recording.wav"), rec.audio, rec.sr)
            spectrum.spectrogram(rec.audio, rec.sr, str(config.REPORTS / "spectrogram_sweep.png"))
            results["recordings"].append({"kind": "sweep", "analysis": distortion.analyze_recording(rec.audio, rec.sr)})

    if mode in ("noise", "full"):
        frequency_sweep.run_noise("pink", duration=8.0, amp=config.TONE_AMPLITUDE, sr=sr)

    store.put("audio", "results", results)
    store.put("audio", "bad_on_multiple_devices", True)  # user-reported
    (config.REPORTS / "audio_report.json").write_text(
        json.dumps(results, indent=2, default=str), encoding="utf-8")
    log.info("Acoustic phase complete.")


def phase_report(store: EvidenceStore) -> None:
    ev = store.all()
    hyps = root_cause.evaluate(ev)
    recs = recommendations.build(hyps)

    (config.REPORTS / "root_cause_report.md").write_text(
        "# Root Cause Analysis — Noise Aura Buds\n\n"
        + "\n".join(
            f"## {i+1}. {h['cause']}  (confidence {h['confidence']:.0%})\n"
            f"- Supporting: {'; '.join(h['supporting_evidence']) or 'none'}\n"
            f"- Contradicting: {'; '.join(h['contradicting_evidence']) or 'none'}\n"
            f"- Next step: {h['recommended_next_step']}\n"
            f"- Repair: {h['possible_repair']}\n"
            f"- Software fixable: {h['software_repair_possible']} | Physical inspection: {h['physical_inspection_required']}\n"
            for i, h in enumerate(hyps)
        ),
        encoding="utf-8",
    )
    (config.REPORTS / "recommendations.json").write_text(
        json.dumps(recs, indent=2), encoding="utf-8")

    # simple HTML report
    html = ["<html><head><title>Earbuds Diagnostic Report</title></head><body>",
            "<h1>Noise Aura Buds — Diagnostic Report</h1>",
            "<h2>Hypotheses</h2><table border=1><tr><th>Cause</th><th>Confidence</th><th>Software fixable</th></tr>"]
    for h in hyps:
        html.append(f"<tr><td>{h['cause']}</td><td>{h['confidence']:.0%}</td><td>{h['software_repair_possible']}</td></tr>")
    html.append("</table><h2>Recommendations</h2><ol>")
    for r in recs:
        html.append(f"<li><b>{r['priority']}</b>: {r['action']} <i>({r['addresses']})</i></li>")
    html.append("</ol></body></html>")
    (config.REPORTS / "diagnostic_report.html").write_text("".join(html), encoding="utf-8")
    log.info("Reports written to %s", config.REPORTS)


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["discover", "info", "codec", "signal", "acoustic", "all", "report", "devices"])
    ap.add_argument("--mode", default="full", help="acoustic mode: tones|sweep|noise|record|full|devices")
    ap.add_argument("--duration", type=float, default=30.0)
    args = ap.parse_args()

    store = load_store()

    if args.phase in ("discover", "all"):
        await phase_discover(store); save_store(store)
    if args.phase in ("info", "all"):
        await phase_info(store); save_store(store)
    if args.phase in ("codec", "all"):
        phase_codec(store); save_store(store)
    if args.phase in ("signal", "all"):
        await phase_signal(store, args.duration); save_store(store)
    if args.phase in ("acoustic", "all"):
        phase_acoustic(store, mode=args.mode if args.phase == "acoustic" else "full")
        save_store(store)
    if args.phase == "devices":
        phase_acoustic(store, mode="devices")
        return
    if args.phase in ("report", "all"):
        phase_report(store)


if __name__ == "__main__":
    asyncio.run(main())
