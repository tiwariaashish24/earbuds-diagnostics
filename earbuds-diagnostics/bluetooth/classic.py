"""Bluetooth Classic device information via Windows PnP properties and registry.

Windows does not expose A2DP codec negotiation or per-packet stats via public
APIs. This module collects what IS available: friendly name, address, class,
service UUIDs registered under the device, and driver/service state.
"""
from __future__ import annotations

import json
import re
import subprocess
from typing import Any

from diagnostics.logging_setup import get_logger

log = get_logger("bluetooth.classic")


def _ps(script: str) -> str:
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command", script],
        capture_output=True, text=True, timeout=60,
    )
    return out.stdout


def device_properties(instance_id_fragment: str) -> dict[str, Any]:
    """Pull PnP properties for the buds' BTHENUM device node."""
    script = (
        f"Get-PnpDevice | Where-Object {{ $_.InstanceId -like '*{instance_id_fragment}*' }} | "
        "ForEach-Object { "
        "  $p = Get-PnpDeviceProperty -InstanceId $_.InstanceId -ErrorAction SilentlyContinue; "
        "  [PSCustomObject]@{ "
        "    Name=$_.FriendlyName; InstanceId=$_.InstanceId; Status=$_.Status; Class=$_.Class; "
        "    Manufacturer=($p | Where-Object KeyName -like '*DEVPKEY_Device_Manufacturer*').Data; "
        "    BusReported=$p.Data | Out-String "
        "  } | ConvertTo-Json -Depth 4 }"
    )
    raw = _ps(script)
    try:
        return json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        log.warning("Failed to parse PnP properties JSON: %r", raw[:500])
        return {"raw": raw}


def service_uuids_for_device(address: str) -> list[str]:
    """List the profile/service UUIDs Windows has bound to this paired device."""
    script = (
        "Get-PnpDevice | Where-Object { $_.InstanceId -like '*" + address.replace(":", "") + "*' -or "
        "$_.InstanceId -like '*" + address + "*' } | "
        "Select-Object -ExpandProperty InstanceId"
    )
    # simpler: enumerate all BTHENUM service nodes under the device container
    script2 = (
        "Get-PnpDevice -Class Bluetooth | "
        "Where-Object { $_.InstanceId -match '" + address.replace(":", "") + "' } | "
        "ForEach-Object { $_.FriendlyName + ' :: ' + $_.InstanceId }"
    )
    raw = _ps(script2)
    services = []
    for line in raw.splitlines():
        m = re.search(r"\{([0-9A-Fa-f\-]{36})\}", line)
        if m:
            services.append({"profile_uuid": m.group(1), "node": line.strip()})
    return services


def registry_device_info(address: str) -> dict[str, Any]:
    """Read BTHPORT device parameters from registry (read-only)."""
    key = r"HKLM\SYSTEM\CurrentControlSet\Services\BTHPORT\Parameters\Devices\\" + address.replace(":", "")
    script = (
        f"Get-ItemProperty -Path '" + key.replace("HKLM", "HKLM:") + "' -ErrorAction SilentlyContinue | "
        "ConvertTo-Json -Depth 3"
    )
    # Build correct PS path: HKLM:\SYSTEM\...
    ps_path = "HKLM:\\SYSTEM\\CurrentControlSet\\Services\\BTHPORT\\Parameters\\Devices\\" + address.replace(":", "")
    script = (
        f"Get-ItemProperty -Path '{ps_path}' -ErrorAction SilentlyContinue | ConvertTo-Json -Depth 3"
    )
    raw = _ps(script)
    try:
        return json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        return {"raw": raw[:1000]}


def audio_endpoint_info(address_fragment: str) -> dict[str, Any]:
    """Get Windows audio endpoint(s) associated with the device via PnP."""
    script = (
        "Get-PnpDevice -Class AudioEndpoint -ErrorAction SilentlyContinue | "
        "Where-Object { $_.FriendlyName -match 'Noise|Aura|Bluetooth' } | "
        "ForEach-Object { $_.FriendlyName + '|' + $_.Status + '|' + $_.InstanceId }"
    )
    raw = _ps(script)
    return {"endpoints": [l.split("|") for l in raw.splitlines() if "|" in l]}
