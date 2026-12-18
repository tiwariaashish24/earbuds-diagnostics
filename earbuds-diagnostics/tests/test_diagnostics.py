import json

from diagnostics.analyzer import EvidenceStore
from diagnostics import root_cause, recommendations


def test_root_cause_runs_empty():
    ev = {}
    hyps = root_cause.evaluate(ev)
    assert len(hyps) >= 5
    assert all(0 <= h["confidence"] <= 1 for h in hyps)
    recs = recommendations.build(hyps)
    assert len(recs) >= 1


def test_store_roundtrip(tmp_path, monkeypatch):
    import config
    monkeypatch.setattr(config, "REPORTS", tmp_path)
    s = EvidenceStore()
    s.put("phase", "k", {"a": 1})
    assert s.get("phase", "k")["a"] == 1
