"""
Session Keyframe Detector

Use for: spotting when behavior meaningfully changes mid-session.

Source: keyframe detection from HDCCausalEngine.

Use on session-level metrics, not raw packet values. Good axes:
  - unexplained ratio
  - idle activity ratio  
  - anomaly density
  - baseline match
  - trigger correlation
"""


def detect_keyframe(
    previous_metrics: dict,
    current_metrics: dict,
    threshold: float = 0.15,
) -> dict:
    """Detect whether a significant behavioral shift occurred.
    
    Compares two metric snapshots and identifies the primary axis
    of change. A keyframe means the session's character changed.
    
    Args:
        previous_metrics: Earlier metric snapshot (name → float value).
        current_metrics: Current metric snapshot.
        threshold: Minimum delta to qualify as a keyframe.
    
    Returns:
        Dict with is_keyframe, primary_axis, delta, and all_deltas.
    """
    deltas = {}
    keys = sorted(set(previous_metrics) | set(current_metrics))

    for key in keys:
        a = float(previous_metrics.get(key, 0.0))
        b = float(current_metrics.get(key, 0.0))
        deltas[key] = round(abs(b - a), 4)

    max_key = max(deltas, key=deltas.get) if deltas else None
    max_delta = deltas[max_key] if max_key else 0.0

    return {
        "is_keyframe": max_delta > threshold,
        "primary_axis": max_key,
        "delta": round(max_delta, 3),
        "all_deltas": deltas,
    }
