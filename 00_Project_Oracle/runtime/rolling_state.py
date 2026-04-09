"""
Event Compaction / Rolling Windows

Use for: keeping detailed state recent while preserving summary history.

Keep the last N detailed items, but preserve aggregate counts from
older ones so summaries remain truthful.
"""

from collections import deque, Counter


class RollingState:
    """Bounded event/burst store with automatic summary preservation.
    
    When events are evicted from the deque (oldest drops off),
    their classification is counted in summary_counts so that
    aggregate statistics remain accurate even after compaction.
    """

    def __init__(self, max_events: int = 2000, max_bursts: int = 500):
        self.events: deque = deque(maxlen=max_events)
        self.bursts: deque = deque(maxlen=max_bursts)
        self.summary_counts: Counter = Counter()
        self.total_events_seen: int = 0
        self.total_bursts_seen: int = 0

    def add_event(self, event: dict) -> None:
        """Add an event, preserving summary of any evicted event."""
        if len(self.events) == self.events.maxlen:
            evicted = self.events[0]
            self.summary_counts[f"event:{evicted.get('behavior', 'unknown')}"] += 1
        self.events.append(event)
        self.total_events_seen += 1

    def add_burst(self, burst: dict) -> None:
        """Add a burst, preserving summary of any evicted burst."""
        if len(self.bursts) == self.bursts.maxlen:
            evicted = self.bursts[0]
            self.summary_counts[f"burst:{evicted.get('baseline_profile', 'unknown')}"] += 1
        self.bursts.append(burst)
        self.total_bursts_seen += 1

    def status(self) -> dict:
        """Current state of the rolling window."""
        return {
            "events_retained": len(self.events),
            "bursts_retained": len(self.bursts),
            "events_total": self.total_events_seen,
            "bursts_total": self.total_bursts_seen,
            "evicted_summary": dict(self.summary_counts),
        }
