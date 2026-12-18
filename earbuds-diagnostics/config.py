"""Central configuration for the earbuds diagnostic project."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "reports"
LOGS = ROOT / "logs"
for d in (REPORTS, LOGS):
    d.mkdir(parents=True, exist_ok=True)

# Discovered paired address of the Noise Aura Buds (Windows PnP enumeration).
EARBUDS_NAME = "Noise Aura Buds"
EARBUDS_ADDRESS = "30:B8:94:50:3A:43"  # classic BT address from BTHENUM instance id

# BLE address may differ; discovery will resolve it. Update after Phase 1 if found.
EARBUDS_BLE_ADDRESS: str | None = None

SCAN_TIMEOUT_SECONDS = 20.0
GATT_TIMEOUT_SECONDS = 15.0

# Safe acoustic test levels (linear amplitude, not dB).
TONE_AMPLITUDE = 0.15
SWEEP_AMPLITUDE = 0.10
RECORD_SECONDS = 8.0
RECORD_SAMPLE_RATE = 48000
PLAYBACK_SAMPLE_RATE = 48000
CHANNELS = 2

LOG_LEVEL = os.environ.get("DIAG_LOG_LEVEL", "INFO")
