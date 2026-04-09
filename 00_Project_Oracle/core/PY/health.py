"""
Self-Health / Memory Monitor

Use for: keeping Oracle from bloating or degrading silently.

Source: FieldMemoryMonitor and REV_Vacuum.auditMemory().

Tie compact_needed() to event pruning, summary compaction,
and ledger batching. Don't delete audit evidence; summarize
old detail into aggregates.
"""

from collections import deque
from dataclasses import dataclass
import time


@dataclass
class MemorySnapshot:
    """Point-in-time snapshot of Oracle's memory load."""
    ts: float
    events: int
    bursts: int
    anomalies: int
    ledger_records: int


class OracleHealthMonitor:
    """Monitors Oracle's internal state for bloat and degradation.
    
    Thresholds determine when to warn or trigger compaction.
    """

    def __init__(self, warning_threshold: int = 5000, critical_threshold: int = 20000):
        self.warning_threshold = warning_threshold
        self.critical_threshold = critical_threshold
        self.history: deque[MemorySnapshot] = deque(maxlen=100)

    def record(
        self,
        events_count: int,
        bursts_count: int,
        anomalies_count: int,
        ledger_count: int,
    ) -> dict:
        """Record current state and return health check."""
        snap = MemorySnapshot(
            ts=time.time(),
            events=events_count,
            bursts=bursts_count,
            anomalies=anomalies_count,
            ledger_records=ledger_count,
        )
        self.history.append(snap)
        return self.check()

    def current_load(self) -> int:
        """Total number of items Oracle is tracking."""
        if not self.history:
            return 0
        last = self.history[-1]
        return last.events + last.bursts + last.anomalies + last.ledger_records

    def check(self) -> dict:
        """Return current health status."""
        load = self.current_load()
        if load >= self.critical_threshold:
            return {"status": "CRITICAL", "load": load, "message": "state load exceeded critical threshold"}
        if load >= self.warning_threshold:
            return {"status": "WARNING", "load": load, "message": "state load exceeded warning threshold"}
        return {"status": "OK", "load": load, "message": "healthy"}

    def compact_needed(self) -> bool:
        """Whether Oracle should compact/prune old detailed state."""
        return self.current_load() >= self.warning_threshold
