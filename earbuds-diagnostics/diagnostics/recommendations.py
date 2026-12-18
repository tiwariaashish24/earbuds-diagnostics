"""Turn root-cause results into prioritized recommendations."""
from __future__ import annotations

from typing import Any


def build(hypotheses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    recs = []
    order = {"software": 0, "inspection": 1, "service": 2}
    for h in hypotheses:
        if h["software_repair_possible"] and h["confidence"] >= 0.3:
            recs.append({
                "priority": "high" if h["confidence"] >= 0.5 else "medium",
                "action": h["recommended_next_step"],
                "addresses": h["cause"],
                "effort": "software",
            })
    # Always include acoustic test recommendation if not already covered
    recs.append({
        "priority": "high",
        "action": "Run the acoustic test suite (Phase 5-6): play log sweep + tones at the earbuds with a phone mic ~30 cm away, then analyze THD/frequency response per bud.",
        "addresses": "Speaker/amp/DSP verification",
        "effort": "measurement",
    })
    recs.append({
        "priority": "medium",
        "action": "Factory reset the earbuds (per Noise manual: usually hold case button ~10 s until LED flashes) and re-pair on both hosts.",
        "addresses": "Firmware/DSP state",
        "effort": "physical",
    })
    return recs
