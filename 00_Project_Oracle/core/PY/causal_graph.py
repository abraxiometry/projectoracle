"""
Causal Graph Core — Track cause → effect relationships over time.

Use for: structured causal reasoning backed by integrity scores.

Source inspiration: TemporalCausalEngine causal graph + integrity tracking.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from time import time
from typing import Optional


@dataclass
class CausalEdge:
    """A single observed cause → effect relationship."""
    effect: str
    strength: float
    timestamp: float


class CausalGraph:
    """Tracks repeated cause → effect relationships with integrity scoring.
    
    Integrity is an exponential moving average of observed strength:
    new_integrity = old * 0.8 + observed_strength * 0.2
    
    This means consistent relationships build high integrity,
    while sporadic ones decay.
    """

    def __init__(self, max_edges_per_cause: int = 100):
        self.graph: dict[str, list[CausalEdge]] = defaultdict(list)
        self.integrity: dict[str, float] = {}
        self.max_edges = max_edges_per_cause

    def update(self, cause: str, effect: str, strength: float) -> None:
        """Record an observed cause → effect relationship."""
        edges = self.graph[cause]
        edges.append(CausalEdge(effect=effect, strength=strength, timestamp=time()))

        # Cap edge history per cause
        if len(edges) > self.max_edges:
            self.graph[cause] = edges[-self.max_edges:]

        # Update integrity (exponential moving average)
        key = f"{cause}->{effect}"
        prev = self.integrity.get(key, 0.5)
        self.integrity[key] = round(prev * 0.8 + strength * 0.2, 3)

    def top_causes_for(self, effect: str) -> list[dict]:
        """Find the strongest causes for a given effect."""
        rows = []
        for cause, edges in self.graph.items():
            for edge in edges:
                if edge.effect == effect:
                    rows.append({
                        "cause": cause,
                        "strength": edge.strength,
                        "integrity": self.integrity.get(f"{cause}->{effect}", 0.0),
                    })
        rows.sort(key=lambda x: (-x["strength"], -x["integrity"]))
        return rows

    def all_effects(self) -> list[str]:
        """Get all unique effects in the graph."""
        effects = set()
        for edges in self.graph.values():
            for edge in edges:
                effects.add(edge.effect)
        return sorted(effects)

    def summary(self) -> dict:
        """Get a summary of the graph state."""
        total_edges = sum(len(edges) for edges in self.graph.values())
        return {
            "causes": len(self.graph),
            "edges": total_edges,
            "integrity_entries": len(self.integrity),
            "top_integrity": sorted(
                self.integrity.items(), key=lambda x: -x[1]
            )[:5],
        }


def generate_explanation(effect: str, causal_graph: CausalGraph) -> str:
    """Generate a human-readable causal explanation for an effect.
    
    Produces one explanation per burst type, not per raw event.
    """
    causes = causal_graph.top_causes_for(effect)

    if not causes:
        return f"No strong causal explanation found for {effect}."

    primary = causes[0]
    parts = [
        f"Primary cause: {primary['cause']}",
        f"strength={primary['strength']:.2f}",
        f"integrity={primary['integrity']:.2f}",
    ]

    if len(causes) > 1:
        secondary = causes[1]
        parts.append(f"secondary={secondary['cause']}")

    if primary["integrity"] < 0.5:
        parts.append("warning=low_consistency")

    return " | ".join(parts)
