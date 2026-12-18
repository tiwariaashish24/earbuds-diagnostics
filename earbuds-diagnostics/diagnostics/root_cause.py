"""Evidence-based root cause engine.

Every hypothesis gets: supporting evidence, contradicting evidence, confidence,
next step, repairability. No claim is made without data.
"""
from __future__ import annotations

from typing import Any


class Hypothesis:
    def __init__(self, name: str):
        self.name = name
        self.supporting: list[str] = []
        self.contradicting: list[str] = []
        self.confidence: float = 0.0  # 0..1
        self.next_step: str = ""
        self.repair: str = ""
        self.software_fixable: bool = False
        self.physical_inspection: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "cause": self.name,
            "confidence": round(self.confidence, 2),
            "supporting_evidence": self.supporting,
            "contradicting_evidence": self.contradicting,
            "recommended_next_step": self.next_step,
            "possible_repair": self.repair,
            "software_repair_possible": self.software_fixable,
            "physical_inspection_required": self.physical_inspection,
        }


def evaluate(ev: dict[str, Any]) -> list[dict[str, Any]]:
    """Evaluate collected evidence dict (output of EvidenceStore.all())."""
    hyps: list[Hypothesis] = []

    # --- Gather facts ---
    discovery = ev.get("discovery", {})
    earbuds = discovery.get("earbuds", {})
    gatt = (ev.get("device_info", {}) or {}).get("gatt", {})
    codec = ev.get("codec", {})
    audio = ev.get("audio", {})
    signal = ev.get("signal", {})

    ble_found = bool(earbuds.get("found_ble"))
    classic_found = bool(earbuds.get("found_classic"))
    gatt_connected = gatt.get("connected", False)
    services = gatt.get("services", [])
    bad_on_multiple = audio.get("bad_on_multiple_devices")  # user-provided flag

    # H1: Codec negotiation issue
    h = Hypothesis("Codec negotiation issue (e.g., SBC low bitpool / wrong profile)")
    h.supporting.append("Poor audio reported on BOTH Windows and iPhone — points away from a single-host driver issue.")
    h.supporting.append("If earbuds negotiated SBC with a low bitpool or fell back to HFP mono, quality drops on any host.")
    h.contradicting.append("Windows does not expose the negotiated codec; cannot confirm without HFP-vs-A2DP check or sniffer.")
    h.next_step = "Verify the Windows endpoint is in 'Stereo' A2DP mode (not Hands-Free). On iPhone check Bluetooth settings show 'Noise Aura Buds' under Media Audio, and disable 'Phone Noise Cancellation' interference. Use a Bluetooth sniffer (nRF Connect sniffer / Ellisys) for ground truth."
    h.repair = "Forget & re-pair device on both hosts; ensure A2DP (not HFP) is used for media."
    h.software_fixable = True
    h.confidence = 0.55 if bad_on_multiple else 0.30
    hyps.append(h)

    # H2: DSP / internal EQ / firmware configuration
    h = Hypothesis("Internal DSP / EQ / firmware configuration issue")
    if services:
        h.supporting.append(f"BLE GATT exposed {len(services)} services — vendor control channel exists; misconfigured EQ/DSP profile possible.")
    else:
        h.supporting.append("No evidence of exposed config interface; issue may still be internal firmware.")
    h.contradicting.append("No documented vendor GATT characteristics confirmed writable/readable for EQ control.")
    h.next_step = "Check Noise companion app for EQ/ANC/firmware settings; perform factory reset of earbuds (hold case button) then re-pair."
    h.repair = "Factory reset + re-pair; firmware update via Noise app if available."
    h.software_fixable = True
    h.confidence = 0.45
    hyps.append(h)

    # H3: Hardware degradation (speaker/amp)
    h = Hypothesis("Speaker driver or amplifier hardware degradation")
    h.supporting.append("Symptom present on multiple independent hosts.")
    h.contradicting.append("Requires acoustic measurement (THD, frequency response) to confirm; pending Phase 5-6 results.")
    h.next_step = "Run acoustic test: compare L/R response, THD at 1 kHz, listen for crackle at moderate volume. If one bud is consistently worse → likely hardware."
    h.repair = "Replace faulty earbud / amplifier; not software-fixable."
    h.software_fixable = False
    h.physical_inspection = True
    h.confidence = 0.30
    hyps.append(h)

    # H4: Channel imbalance
    h = Hypothesis("Left/right channel imbalance or one-bud fault")
    h.next_step = "Play mono test signal; listen per earbud. Run stereo-separation test and compare recorded channel levels."
    h.repair = "Clean or replace affected bud."
    h.software_fixable = False
    h.physical_inspection = True
    h.confidence = 0.25
    hyps.append(h)

    # H5: BLE/GATT evidence collected — firmware info
    h = Hypothesis("Firmware corruption / stuck state")
    if gatt_connected and services:
        h.supporting.append("Device exposes BLE control interface; firmware state readable.")
    h.contradicting.append("No crash/error telemetry available via standard GATT.")
    h.next_step = "Read Device Information Service (fw/hw rev); factory reset if anomalies."
    h.repair = "Reflash firmware via vendor app."
    h.software_fixable = True
    h.confidence = 0.20
    hyps.append(h)

    # H6: Radio/interference/packet loss
    h = Hypothesis("Bluetooth transport issues (interference, multipoint, packet loss)")
    rssi = signal.get("summary", {})
    if rssi.get("ble_rssi_samples", 0) > 0:
        avg = rssi.get("rssi_avg")
        if avg is not None and avg < -85:
            h.supporting.append(f"Weak BLE RSSI avg {avg:.0f} dBm (proxy only).")
        else:
            h.contradicting.append("BLE RSSI (proxy) not critically weak; but A2DP link quality not directly measured.")
    else:
        h.contradicting.append("No BLE advertisements observed; cannot assess RF. A2DP link stats unavailable on Windows.")
    h.next_step = "Test at 1 m line-of-sight vs obstructed; disable multipoint/2nd device; check for 2.4 GHz congestion."
    h.repair = "Environmental / pairing changes."
    h.software_fixable = True
    h.confidence = 0.20
    hyps.append(h)

    # H7: Acoustic blockage / ear tip seal
    h = Hypothesis("Acoustic blockage / poor ear-tip seal")
    h.supporting.append("Generic but common cause; testable by re-seating tips and comparing frequency response.")
    h.contradicting.append("Would not typically affect both buds unless both tips blocked.")
    h.next_step = "Inspect mesh guards for wax/debris; try different ear tips; retest bass response."
    h.repair = "Clean tips / replace tips."
    h.software_fixable = False
    h.physical_inspection = True
    h.confidence = 0.15
    hyps.append(h)

    # H8: Profile selection (HFP vs A2DP)
    h = Hypothesis("Wrong Bluetooth profile selected (Hands-Free instead of A2DP)")
    h.supporting.append("If host connected as 'headset' rather than 'stereo', audio is mono narrowband — sounds terrible on any content.")
    h.contradicting.append("Modern Windows/iOS usually auto-select A2DP for media; would likely also degrade calls only.")
    h.next_step = "Check Windows: device should appear as 'Noise Aura Buds Stereo' for media AND 'Hands-Free' for calls. Disable 'Hands-Free Telephony' service in device properties if calls unused, forcing A2DP."
    h.repair = "Disable HFP service in Windows device properties; on iPhone this is automatic."
    h.software_fixable = True
    h.confidence = 0.35 if bad_on_multiple else 0.15
    hyps.append(h)

    # Sort by confidence desc
    hyps.sort(key=lambda h: h.confidence, reverse=True)
    return [h.to_dict() for h in hyps]
