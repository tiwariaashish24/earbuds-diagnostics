"""High-level device info collection: classic PnP + BLE GATT DIS/BAS."""
from __future__ import annotations

import asyncio
import json
from typing import Any

from . import classic, gatt
from diagnostics.logging_setup import get_logger

log = get_logger("bluetooth.device_info")


async def collect(address: str, ble_address: str | None = None, name_fragment: str = "30B894503A43") -> dict[str, Any]:
    report: dict[str, Any] = {"address": address}

    report["pnp_properties"] = classic.device_properties(name_fragment)
    report["bound_profiles"] = classic.service_uuids_for_device(address)
    report["registry"] = classic.registry_device_info(address)
    report["audio_endpoints"] = classic.audio_endpoint_info(name_fragment)

    # Try GATT on the BLE address if known; also try classic address (some stacks unify).
    target = ble_address or address
    dump = await gatt.dump_gatt(target)
    report["gatt"] = gatt.summarize(dump)
    if not dump.connected and ble_address is None:
        # BLE address often equals classic on dual-mode devices; already tried.
        log.info("GATT connect failed on %s (expected for audio-only buds)", target)
    return report
