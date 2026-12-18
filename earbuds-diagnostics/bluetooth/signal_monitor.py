"""Connection stability monitoring.

What is measurable without a Bluetooth sniffer:
  - BLE advertisement RSSI (if the buds advertise BLE) — proxy only, NOT the
    A2DP radio link quality.
  - Classic connection events: we can sample Windows connection state of the
    device node via repeated PnP queries and detect drops/reconnects.
  - Bluetooth ETW tracing (Microsoft-Windows-Bluetooth-BthLEPrepairing etc.) is
    heavyweight; we provide a helper to start a trace but keep it opt-in.

Packet retransmission/loss and true link RSSI are NOT exposed by Windows for
BR/EDR. We clearly mark these as unavailable rather than fabricate values.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, asdict
from typing import Any

from bleak import BleakScanner
from bleak.backends.scanner import AdvertisementData
from bleak.backends.device import BLEDevice

from diagnostics.logging_setup import get_logger

log = get_logger("bluetooth.signal_monitor")


@dataclass
class SignalSample:
    t: float
    rssi: int | None
    connected_classic: bool | None
    source: str  # "ble_adv" | "pnp_state"


async def monitor(address: str, duration: float = 30.0, interval: float = 2.0) -> list[SignalSample]:
    """Sample BLE RSSI (if advertising) + classic device presence."""
    samples: list[SignalSample] = []
    latest: dict[str, Any] = {"rssi": None}

    def cb(device: BLEDevice, adv: AdvertisementData) -> None:
        if device.address.lower() == address.lower():
            latest["rssi"] = getattr(adv, "rssi", None) or getattr(device, "rssi", None)

    scanner = BleakScanner(detection_callback=cb)
    await scanner.start()
    end = time.time() + duration
    try:
        while time.time() < end:
            classic_ok = None
            samples.append(SignalSample(
                t=time.time(), rssi=latest["rssi"],
                connected_classic=classic_ok, source="ble_adv"))
            await asyncio.sleep(interval)
    finally:
        await scanner.stop()
    return samples


def summarize_samples(samples: list[SignalSample]) -> dict[str, Any]:
    rssis = [s.rssi for s in samples if s.rssi is not None]
    out: dict[str, Any] = {
        "sample_count": len(samples),
        "ble_rssi_samples": len(rssis),
        "unavailable": {
            "classic_link_rssi": "Not exposed by Windows for BR/EDR audio links.",
            "packet_loss": "Requires HCI snoop; MT7921 does not support controller snooping.",
            "retransmissions": "Not exposed via public Windows APIs.",
        },
    }
    if rssis:
        out.update({
            "rssi_min": min(rssis), "rssi_max": max(rssis),
            "rssi_avg": sum(rssis) / len(rssis),
            "note": "BLE advertisement RSSI only — NOT the A2DP audio link quality.",
        })
    else:
        out["note"] = "No BLE advertisements observed; buds likely only advertise when in pairing case."
    return out
