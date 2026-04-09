"""
Escalation Governor — Determines Oracle's operational mode.

Use for: deciding when Oracle stays observational vs recommends
deeper investigation.
"""

from dataclasses import dataclass


@dataclass
class EscalationMetrics:
    """Input metrics for pressure computation. All ratios 0.0 → 1.0."""
    unexplained_ratio: float       # fraction of bursts with no local trigger
    idle_activity_ratio: float     # requests during idle / total requests
    anomaly_ratio: float           # anomalies / total events
    unknown_endpoint_ratio: float  # unknown endpoints / total endpoints
    large_idle_payloads: int       # absolute count


def compute_pressure(m: EscalationMetrics) -> float:
    """Compute escalation pressure from metrics.
    
    Returns 0.0 → 1.0 pressure score. Higher = more concerning.
    """
    pressure = (
        m.unexplained_ratio * 0.40 +
        m.idle_activity_ratio * 0.25 +
        m.anomaly_ratio * 0.20 +
        m.unknown_endpoint_ratio * 0.10 +
        (0.05 if m.large_idle_payloads > 0 else 0.0)
    )
    return round(max(0.0, min(1.0, pressure)), 3)


def determine_mode(pressure: float) -> str:
    """Map pressure score to operational mode.
    
    OBSERVE   — passive monitoring, no action needed
    ANALYZE   — closer attention, flag anomalies
    EXPERIMENT — recommend controlled experiments
    ESCALATE  — recommend payload inspection / Phase 2
    """
    if pressure < 0.30:
        return "OBSERVE"
    if pressure < 0.55:
        return "ANALYZE"
    if pressure < 0.75:
        return "EXPERIMENT"
    return "ESCALATE"
