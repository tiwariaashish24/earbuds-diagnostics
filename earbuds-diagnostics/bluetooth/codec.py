"""A2DP codec negotiation analysis — best-effort on Windows.

IMPORTANT DISTINCTIONS (enforced in the report):
  - SUPPORTED codecs: what the adapter/driver reports (often not exposed).
  - NEGOTIATED codec: chosen by A2DP negotiation; Windows does not expose this
    via a stable public API.
  - WINDOWS ENDPOINT FORMAT: the PCM format Windows hands to the A2DP source
    (visible via audio endpoint properties).
  - TRANSMITTED FORMAT: SBC/AAC payload params (bitpool, bit rate) — generally
    NOT observable without HCI snooping (requires Bluetooth controller support
    for sniffing, which MediaTek MT7921 consumer adapters do NOT provide).

What we CAN do read-only:
  1. Query the BTHPORT/A2DP registry keys for the device.
  2. Check ETW trace capability for Microsoft-Windows-Bluetooth-A2dp / BthAvctp.
  3. Report the endpoint mix format via PowerShell audio device APIs.
"""
from __future__ import annotations

import json
import subprocess
from typing import Any

from diagnostics.logging_setup import get_logger

log = get_logger("bluetooth.codec")

A2DP_CODEC_IDS = {
    0: "SBC", 1: "MP3", 2: "AAC", 3: "ATRAC", 4: "ATRAC Advanced LP",
    5: "ATRAC X", 6: "Non-A2DP", 7: "Vendor dependent",
    # A2DP v1.3+/v1.4 optional codecs (USB/ECD/LC3 in some stacks)
}


def _ps(script: str) -> str:
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command", script],
        capture_output=True, text=True, timeout=60,
    )
    return out.stdout


def a2dp_registry_info(address: str) -> dict[str, Any]:
    """Look for A2DP source sink registration under BTHPORT."""
    # Windows stores per-device A2DP info under BTHPORT\Parameters\Devices\<addr>
    # plus AudioEndpointBuilder keys. Best-effort read-only enumeration.
    ps_path = "HKLM:\\SYSTEM\\CurrentControlSet\\Services\\BTHPORT\\Parameters\\Devices\\" + address.replace(":", "")
    script = (
        f"Get-ItemProperty -Path '{ps_path}' -ErrorAction SilentlyContinue | ConvertTo-Json -Depth 4; "
        f"Get-ChildItem 'HKLM:\\SYSTEM\\CurrentControlSet\\Services\\BTHPORT\\Parameters\\Devices' -ErrorAction SilentlyContinue | "
        "Where-Object { $_.PSChildName -eq '" + address.replace(":", "") + "' } | "
        "Get-ItemProperty | ConvertTo-Json -Depth 4"
    )
    raw = _ps(script)
    result: dict[str, Any] = {"raw_registry": raw[:4000] if raw else None}
    try:
        result["parsed"] = json.loads(raw) if raw.strip() else None
    except json.JSONDecodeError:
        result["parsed"] = None
    return result


def endpoint_format() -> dict[str, Any]:
    """Report the Windows audio endpoint mix format for the BT stereo device.

    This is the PCM format at the Windows audio layer — NOT the Bluetooth codec.
    """
    script = (
        "Get-PnpDevice -Class AudioEndpoint -ErrorAction SilentlyContinue | "
        "Where-Object { $_.FriendlyName -match 'Noise|Aura|Stereo|Hands-Free' } | "
        "ForEach-Object { $_.FriendlyName + '|' + $_.InstanceId }"
    )
    raw = _ps(script)
    endpoints = [l.split("|") for l in raw.splitlines() if "|" in l]
    return {"windows_audio_endpoints": endpoints,
            "note": "Endpoint presence only; PCM format not exposed via PnP."}


def etw_capability() -> dict[str, Any]:
    """Check whether Microsoft-Windows-Bluetooth ETW providers exist (read-only)."""
    script = (
        "logman query providers 2>$null | Select-String -Pattern 'Bluetooth' | "
        "ForEach-Object { $_.Line.Trim() }"
    )
    raw = _ps(script)
    providers = [l for l in raw.splitlines() if l]
    return {"bluetooth_etw_providers": providers}


def collect(address: str) -> dict[str, Any]:
    return {
        "address": address,
        "a2dp_registry": a2dp_registry_info(address),
        "endpoints": endpoint_format(),
        "etw": etw_capability(),
        "supported_codecs": "Unknown — not exposed by Windows for this adapter/device pair.",
        "negotiated_codec": "Not directly observable without HCI snoop (unsupported on MT7921).",
        "transmitted_format": "Not observable; requires Bluetooth sniffer or vendor tool.",
        "analysis_notes": [
            "Windows A2DP source typically negotiates SBC (mandatory) or AAC if both "
            "sides support it; MediaTek MT7921 + Windows 11 supports SBC and AAC.",
            "SBC bitpool for stereo music is typically 53 (44.1kHz) giving ~328 kbps; "
            "if the earbuds fell back to a low bitpool or mono SBC, quality degrades.",
            "If the device is in 'headset' (HFP/HSP) mode instead of A2DP, audio is "
            "narrowband/wideband mono — a classic cause of 'bad audio on both devices' "
            "only if both hosts mis-negotiate, which is less likely.",
        ],
    }
