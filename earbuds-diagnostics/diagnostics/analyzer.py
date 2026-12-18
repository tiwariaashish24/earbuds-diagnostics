"""Aggregate diagnostic results into a single evidence store."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from config import REPORTS


class EvidenceStore:
    def __init__(self) -> None:
        self.data: dict[str, Any] = {}

    def put(self, phase: str, key: str, value: Any) -> None:
        self.data.setdefault(phase, {})[key] = value

    def get(self, phase: str, key: str, default=None):
        return self.data.get(phase, {}).get(key, default)

    def save(self, name: str) -> Path:
        path = REPORTS / name
        path.write_text(json.dumps(self.data, indent=2, default=str), encoding="utf-8")
        return path

    def all(self) -> dict[str, Any]:
        return self.data
