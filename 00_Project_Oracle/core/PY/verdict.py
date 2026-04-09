"""
Verdict Engine — Consensus + Phase 2 Gate

Rule 3: All verdicts must come from exactly one place: compute_consensus_verdict()
Rule 4: All phase-2 recommendations must come from exactly one place: phase2_recommendation()

All input signals must be normalized to 0.0 → 1.0.
For penalty-style inputs, lower = better unless inverted before feeding.
"""

from typing import Mapping


VERDICT_WEIGHTS = {
    "trigger_correlation": 1.5,
    "idle_silence": 1.3,
    "regularity_penalty": 1.2,
    "anomaly_penalty": 1.4,
    "endpoint_familiarity": 1.1,
    "baseline_match": 1.6,
}


def compute_consensus_verdict(
    signals: Mapping[str, float],
    weights: dict[str, float] | None = None,
) -> dict:
    """Compute a weighted consensus verdict from multiple normalized signals.
    
    Args:
        signals: Dict of signal_name → value (0.0 to 1.0).
                 Higher = more trustworthy.
        weights: Optional custom weight overrides. Defaults to VERDICT_WEIGHTS.
    
    Returns:
        Dict with 'score' (0.0–1.0), 'label', and 'signals_used'.
    """
    w = weights or VERDICT_WEIGHTS
    total = 0.0
    weight_sum = 0.0
    used = {}

    for key, weight in w.items():
        value = float(signals.get(key, 0.0))
        total += value * weight
        weight_sum += weight
        if key in signals:
            used[key] = round(value, 3)

    score = total / weight_sum if weight_sum else 0.0

    if score >= 0.80:
        label = "CLEAN"
    elif score >= 0.60:
        label = "LIKELY_CLEAN"
    elif score >= 0.40:
        label = "UNCERTAIN"
    else:
        label = "SUSPICIOUS"

    return {
        "score": round(score, 3),
        "label": label,
        "signals_used": used,
    }


def phase2_recommendation(
    unexplained_ratio: float,
    idle_request_count: int,
    large_idle_payloads: int,
    unknown_endpoints: int,
    baseline_match: float,
) -> dict:
    """Deterministic Phase 2 recommendation gate.
    
    Replaces "maybe inspect payloads?" with a structured decision.
    Run AFTER the verdict engine, consuming derived evidence.
    """
    concerns = []
    assurances = []

    if idle_request_count == 0:
        assurances.append("zero requests during measured idle")
    elif idle_request_count > 5:
        concerns.append(f"{idle_request_count} requests during idle")

    if large_idle_payloads > 0:
        concerns.append(f"{large_idle_payloads} large idle payloads")
    else:
        assurances.append("no large transfers during idle")

    if unknown_endpoints > 0:
        concerns.append(f"{unknown_endpoints} unknown endpoints observed")
    else:
        assurances.append("all endpoints matched known roles")

    if unexplained_ratio > 0.30:
        concerns.append(f"high unexplained burst ratio ({unexplained_ratio:.0%})")
    else:
        assurances.append(f"most bursts explained ({1 - unexplained_ratio:.0%})")

    if baseline_match >= 0.80:
        assurances.append("strong baseline alignment")
    elif baseline_match < 0.50:
        concerns.append("weak baseline alignment")

    if len(concerns) == 0:
        decision = "NOT_NEEDED"
    elif len(concerns) == 1 and len(assurances) >= 3:
        decision = "OPTIONAL"
    elif len(concerns) >= 3:
        decision = "RECOMMENDED"
    else:
        decision = "WORTH_CONSIDERING"

    return {
        "decision": decision,
        "concerns": concerns,
        "assurances": assurances,
    }
