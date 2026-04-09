"""
Purity / Claim Validation Gate

Use for: prevent Oracle from making strong claims on weak evidence.

Source pattern: PurityProtocol and ExterminationLogger.

Run this right before writing the final verdict. If invalid,
downgrade report language from "caused by" to "likely associated with."
"""


def validate_claim(
    evidence_count: int,
    confidence: float,
    variance: float,
    baseline_match: float,
) -> dict:
    """Validate whether a claim has sufficient evidence to be stated strongly.
    
    Args:
        evidence_count: Number of supporting evidence items.
        confidence: Overall confidence score (0.0–1.0).
        variance: How much the evidence varies (0.0–1.0). High = inconsistent.
        baseline_match: How well this matches known-good baseline (0.0–1.0).
    
    Returns:
        Dict with 'valid' (bool), 'score' (0.0–1.0), and 'issues' list.
    """
    score = 1.0
    issues = []

    if evidence_count < 2:
        score -= 0.35
        issues.append("low_evidence")

    if confidence > 0.9 and variance > 0.5:
        score -= 0.45
        issues.append("overconfidence_vs_variance")

    if baseline_match < 0.4:
        score -= 0.20
        issues.append("weak_baseline_alignment")

    score = max(0.0, min(1.0, score))

    return {
        "valid": score >= 0.5,
        "score": round(score, 3),
        "issues": issues,
    }


def downgrade_claim_language(
    confidence: float,
    evidence_count: int,
    baseline_match: float,
    unexplained_ratio: float,
) -> str:
    """Determine the appropriate claim strength language.
    
    This is the SINGLE SOURCE OF TRUTH for all claim wording.
    Every report sentence about causation must use this output.
    
    Returns one of: "confirmed", "likely", "possible", "uncertain"
    
    Usage in reports:
      - "confirmed user-driven behavior"
      - "likely user-driven behavior"
      - "possible user-driven behavior"
      - "uncertain cause"
    """
    if confidence >= 0.9 and evidence_count >= 3 and baseline_match >= 0.8 and unexplained_ratio < 0.1:
        return "confirmed"
    if confidence >= 0.75 and evidence_count >= 2 and unexplained_ratio < 0.25:
        return "likely"
    if confidence >= 0.55:
        return "possible"
    return "uncertain"
