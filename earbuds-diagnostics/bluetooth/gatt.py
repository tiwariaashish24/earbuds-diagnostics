"""Enumerate GATT services/characteristics on the earbuds over BLE.

NOTE: Many TWS earbuds only expose BLE for control (battery, firmware update,
ANC) while audio runs over BR/EDR A2DP. This module connects via BLE and
dumps everything readable. Writes are NEVER performed.
"""
from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field, asdict
from typing import Any

from bleak import BleakClient

from diagnostics.logging_setup import get_logger

log = get_logger("bluetooth.gatt")

# Standard service/characteristic name table (subset).
UUID_NAMES = {
    "1800": "Generic Access", "1801": "Generic Attribute", "1802": "Immediate Alert",
    "1803": "Link Loss", "1805": "Current Time", "1806": "Reference Time Update",
    "1808": "Battery Service", "180A": "Device Information", "180D": "Heart Rate",
    "180F": "Battery Service", "1812": "Human Interface Device",
    "1819": "Cycling Speed and Cadence", "FE59": "Fast Pair",
    "2A19": "Battery Level", "2A29": "Manufacturer Name", "2A24": "Model Number",
    "2A26": "Firmware Revision", "2A27": "Hardware Revision", "2A28": "Software Revision",
    "2A25": "Serial Number", "2A23": "System ID", "2A50": "PnP ID",
    "2A22": "Bootloader", "2A4A": "Appearance", "2A4B": "Peripheral Privacy Flag",
    "2A4C": "Reconnection Address", "2A4D": "Peripheral Preferred Connection Params",
    "2A4E": "Service Changed", "2A00": "Device Name", "2A01": "Appearance",
}


def _name(uuid: str) -> str:
    short = uuid.split("-")[0] if "-" in uuid else uuid[:8]
    # bleak gives 128-bit; try suffix match on standard 16-bit
    if uuid.lower().endswith(uuid[:8].lower()) is False:
        pass
    tail = uuid.replace("-", "")[-8:].upper()
    if len(tail) == 8 and tail[:4] in UUID_NAMES:
        return UUID_NAMES[tail[:4]]
    return UUID_NAMES.get(short, "")


@dataclass
class CharacteristicInfo:
    uuid: str
    properties: list[str]
    handle: int | None = None
    value_hex: str | None = None
    value_text: str | None = None
    read_error: str | None = None


@dataclass
class ServiceInfo:
    uuid: str
    name: str
    characteristics: list[CharacteristicInfo] = field(default_factory=list)


@dataclass
class GattDump:
    address: str
    connected: bool
    services: list[ServiceInfo] = field(default_factory=list)
    error: str | None = None


async def dump_gatt(address: str, timeout: float = 20.0) -> GattDump:
    dump = GattDump(address=address, connected=False)
    try:
        async with BleakClient(address, timeout=timeout) as client:
            dump.connected = client.is_connected
            for svc in client.services:
                sinfo = ServiceInfo(uuid=str(svc.uuid), name=_name(str(svc.uuid)))
                for ch in svc.characteristics:
                    ci = CharacteristicInfo(
                        uuid=str(ch.uuid),
                        properties=list(ch.properties),
                        handle=getattr(ch, "handle", None),
                    )
                    if "read" in ch.properties:
                        try:
                            val = await asyncio.wait_for(client.read_gatt_char(ch.uuid), timeout=5)
                            ci.value_hex = val.hex()
                            try:
                                ci.value_text = val.decode("utf-8", errors="replace")
                            except Exception:
                                pass
                        except Exception as exc:  # noqa: BLE001
                            ci.read_error = str(exc)
                    sinfo.characteristics.append(ci)
                dump.services.append(sinfo)
    except Exception as exc:  # noqa: BLE001
        dump.error = str(exc)
        log.warning("GATT dump failed for %s: %s", address, exc)
    return dump


def summarize(dump: GattDump) -> dict[str, Any]:
    """Extract device info / battery / firmware fields from the dump."""
    summary: dict[str, Any] = {
        "connected": dump.connected,
        "error": dump.error,
        "service_count": len(dump.services),
        "services": [],
        "device_info": {},
        "battery": {},
        "writable_characteristics": [],
        "notifying_characteristics": [],
    }
    for svc in dump.services:
        summary["services"].append({
            "uuid": svc.uuid, "name": svc.name,
            "chars": [{"uuid": c.uuid, "props": c.properties} for c in svc.characteristics],
        })
        for ch in svc.characteristics:
            short = ch.uuid.upper().replace("-", "")[-8:][:4]
            if "write" in ch.properties:
                summary["writable_characteristics"].append(ch.uuid)
            if "notify" in ch.properties or "indicate" in ch.properties:
                summary["notifying_characteristics"].append(ch.uuid)
            if ch.value_hex is not None:
                entry = {"uuid": ch.uuid, "name": _name(ch.uuid),
                         "hex": ch.value_hex, "text": ch.value_text}
                if short in ("2A19",):
                    summary["battery"]["level_pct"] = int.from_bytes(bytes.fromhex(ch.value_hex), "little")
                elif short in ("2A29", "2A24", "2A26", "2A27", "2A28", "2A25", "2A23", "2A00"):
                    summary["device_info"][UUID_NAMES.get(short, short)] = ch.value_text or ch.value_hex
    return summary
