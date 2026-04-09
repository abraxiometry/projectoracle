"""
Evidence Ledger — Append-only audit trail.

Use for: forensic memory of what Oracle observed, decided, and why.

Source pattern: action ledger + LedgerStreamBuffer.

Record types:
  - burst_detected
  - trigger_correlated
  - anomaly_flagged
  - verdict_issued
  - phase2_recommendation
  - keyframe_detected
  - escalation_changed
"""

import json
import time
from pathlib import Path
from typing import Any


class EvidenceLedger:
    """Append-only NDJSON ledger for forensic audit.
    
    Every meaningful event is logged with a type and timestamp.
    This becomes Oracle's forensic memory — never deleted, only appended.
    """

    def __init__(self, path: str = "oracle_ledger.ndjson"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._count = 0

    def append(self, record_type: str, data: dict[str, Any]) -> None:
        """Append a typed record to the ledger."""
        record = {
            "ts": time.time(),
            "type": record_type,
            "data": data,
        }
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._count += 1

    def read_all(self) -> list[dict[str, Any]]:
        """Read all records from the ledger."""
        if not self.path.exists():
            return []
        out = []
        with self.path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
        return out

    def read_by_type(self, record_type: str) -> list[dict[str, Any]]:
        """Read only records of a specific type."""
        return [r for r in self.read_all() if r.get("type") == record_type]

    @property
    def count(self) -> int:
        """Number of records appended this session."""
        return self._count
