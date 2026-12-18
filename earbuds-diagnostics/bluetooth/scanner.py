"""BLE + Classic discovery using Bleak and Windows PnP enumeration."""
from __future__ import annotations

import asyncio
import json
import subprocess
from dataclasses import dataclass, field, asdict
from typing import Any

from bleak import BleakScanner
from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData

from diagnostics.logging_setup import get_logger

log = get_logger("bluetooth.scanner")

KNOWN_COMPANY_IDS = {
    0x004C: "Apple", 0x0006: "Microsoft", 0x000F: "Broadcom", 0x010D: "Nordic",
    0x02E5: "Espressif", 0x0075: "Samsung", 0x0002: "Intel", 0x0499: "Ralink",
    0x0131: "Qualcomm", 0x0040: "LG", 0x0004: "Nokia", 0x0000: "Reserved",
    0x0723: "MediaTek", 0x0519: "MediaTek", 0x05D6: "Unknown(05D6)",
    0x105D: "Unknown(105D)", 0x000A: "Noise (PID 000A seen in PnP)",
}

SERVICE_UUID_NAMES = {
    "1800": "Generic Access", "1801": "Generic Attribute", "1802": "Immediate Alert",
    "1803": "Link Loss", "1805": "Current Time", "1806": "Reference Time Update",
    "1808": "Battery Service", "180A": "Device Information",
    "180F": "Battery Service", "1812": "Human Interface Device",
    "181C": "User Data", "FE59": "Fast Pair",
}


def _adv_to_dict(adv: AdvertisementData | None) -> dict[str, Any]:
    if adv is None:
        return {}
    mfg = []
    for cid, data in (adv.manufacturer_data or {}).items():
        mfg.append({
            "company_id": cid,
            "company_name": KNOWN_COMPANY_IDS.get(cid, "unknown"),
            "data_hex": data.hex(),
        })
    return {
        "local_name": adv.local_name,
        "tx_power": adv.tx_power,
        "rssi": getattr(adv, "rssi", None),
        "service_uuids": [str(u) for u in (adv.service_uuids or [])],
        "service_data": {str(k): v.hex() for k, v in (adv.service_data or {}).items()},
        "manufacturer_data": mfg,
    }


@dataclass
class DiscoveredDevice:
    name: str | None
    address: str
    rssi: int | None
    tx_power: int | None
    is_connected: bool
    advertisement: dict[str, Any]


async def scan_ble(timeout: float = 15.0) -> list[DiscoveredDevice]:
    """Scan for BLE advertisements (does NOT cover BR/EDR classic audio devices
    unless they also advertise BLE)."""
    devices: dict[str, DiscoveredDevice] = {}

    def cb(device: BLEDevice, adv: AdvertisementData) -> None:
        d = devices.get(device.address)
        advd = _adv_to_dict(adv)
        if d is None:
            devices[device.address] = DiscoveredDevice(
                name=advd.get("local_name") or device.name,
                address=device.address,
                rssi=advd.get("rssi"),
                tx_power=advd.get("tx_power"),
                is_connected=device.name is not None and False,
                advertisement=advd,
            )
        else:
            # keep strongest/last advertisement, merge uuid lists
            merged = set(d.advertisement.get("service_uuids", []))
            merged.update(advd.get("service_uuids", []))
            d.advertisement["service_uuids"] = sorted(merged)
            d.advertisement["manufacturer_data"].extend(advd.get("manufacturer_data", []))
            if advd.get("rssi") is not None:
                d.rssi = advd["rssi"]
            if advd.get("local_name"):
                d.name = advd["local_name"]

    scanner = BleakScanner(detection_callback=cb)
    await scanner.start()
    await asyncio.sleep(timeout)
    await scanner.stop()
    log.info("BLE scan found %d devices", len(devices))
    return list(devices.values())


def scan_classic_pnp() -> list[dict[str, Any]]:
    """Enumerate paired Bluetooth Classic devices via Windows PnP."""
    ps = (
        "Get-PnpDevice -Class Bluetooth | "
        "Where-Object { $_.InstanceId -like 'BTHENUM\\DEV_*' } | "
        "ForEach-Object { $_.FriendlyName + '|' + $_.InstanceId + '|' + $_.Status }"
    )
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True, text=True, timeout=30,
        )
        rows = []
        for line in out.stdout.splitlines():
            parts = line.strip().split("|")
            if len(parts) == 3:
                rows.append({"name": parts[0], "instance_id": parts[1], "status": parts[2]})
        return rows
    except Exception as exc:  # noqa: BLE001
        log.warning("PnP classic enumeration failed: %s", exc)
        return []


def find_earbuds(devices: list[DiscoveredDevice], classic_rows: list[dict]) -> dict[str, Any]:
    """Locate the Noise Aura Buds across BLE scan and classic PnP results."""
    result: dict[str, Any] = {"found_ble": None, "found_classic": None, "matches": []}
    for d in devices:
        if d.name and "noise" in d.name.lower() and "aura" in d.name.lower():
            result["found_ble"] = asdict(d)
            result["matches"].append({"transport": "ble", "address": d.address})
    for row in classic_rows:
        if "noise aura" in row["name"].lower():
            result["found_classic"] = row
            addr = row["instance_id"].split("BLUETOOTHDEVICE_")[-1]
            result["matches"].append({"transport": "classic", "address": addr})
    return result


async def run_discovery(timeout: float = 15.0) -> dict[str, Any]:
    ble = await scan_ble(timeout)
    classic = scan_classic_pnp()
    report = {
        "ble_devices": [asdict(d) for d in ble],
        "classic_devices": classic,
        "earbuds": find_earbuds(ble, classic),
    }
    return report
