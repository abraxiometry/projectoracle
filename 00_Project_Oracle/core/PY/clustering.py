"""
Burst Clustering + Feature Extraction

Use for: grouping similar bursts into behavioral families and
extracting stable feature vectors for baseline comparison.

Source: convergence thresholding from matrix_worker.js.

Normalize features early and never change ordering casually,
or baselines and clusters drift.
"""

from math import sqrt


def burst_features(burst: dict) -> list[float]:
    """Extract a stable feature vector from a burst dict.
    
    Feature order is fixed — do not reorder without
    rebuilding all baselines and cluster centroids.
    
    Features:
      [0] burst size (request count)
      [1] total bytes (scaled by 10K)
      [2] duration in seconds (if available)
      [3] trigger present (1.0 / 0.0)
      [4] idle state (1.0 / 0.0)
      [5] contains loadCodeAssist (1.0 / 0.0)
      [6] contains fetchAvailableModels (1.0 / 0.0)
    """
    endpoints = burst.get("endpoints", [])
    return [
        float(burst.get("size", 0)),
        float(burst.get("total_bytes", 0)) / 10000.0,
        float(burst.get("duration_ms", 0)) / 1000.0,
        1.0 if (burst.get("trigger") and burst["trigger"].get("trigger_type") != "NONE_DETECTED") else 0.0,
        1.0 if burst.get("state") == "IDLE" else 0.0,
        1.0 if any("loadCodeAssist" in ep for ep in endpoints) else 0.0,
        1.0 if any("fetchAvailableModels" in ep for ep in endpoints) else 0.0,
    ]


def vector_distance(a: list[float], b: list[float]) -> float:
    """Euclidean distance between two feature vectors."""
    if len(a) != len(b):
        raise ValueError("feature vectors must be same length")
    return sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def assign_burst_cluster(
    feature_vector: list[float],
    centroids: dict[str, list[float]],
    threshold: float = 0.75,
) -> dict:
    """Assign a burst to the nearest known cluster, or flag as new.
    
    Args:
        feature_vector: Output of burst_features().
        centroids: Dict of cluster_name → centroid feature vector.
        threshold: Max distance to qualify as a cluster member.
    
    Returns:
        Dict with cluster name (or None), distance, and is_new_cluster flag.
    """
    if not centroids:
        return {"cluster": None, "distance": None, "is_new_cluster": True}

    best_name = None
    best_dist = None

    for name, centroid in centroids.items():
        dist = vector_distance(feature_vector, centroid)
        if best_dist is None or dist < best_dist:
            best_name = name
            best_dist = dist

    return {
        "cluster": None if best_dist is None or best_dist > threshold else best_name,
        "distance": round(best_dist, 3) if best_dist is not None else None,
        "is_new_cluster": best_dist is None or best_dist > threshold,
    }


def evidence_strength(
    trigger_found: bool,
    trigger_delta_ms: int | None,
    cluster_match: bool,
    baseline_match: float,
    anomaly_count: int,
) -> float:
    """Per-burst evidence strength score.
    
    This is a local confidence helper, not the final session verdict.
    Gives explainable per-burst support quality.
    """
    score = 0.0

    if trigger_found:
        score += 0.35
        if trigger_delta_ms is not None:
            if trigger_delta_ms <= 200:
                score += 0.20
            elif trigger_delta_ms <= 500:
                score += 0.10

    if cluster_match:
        score += 0.15

    score += baseline_match * 0.20
    score -= min(anomaly_count * 0.10, 0.30)

    return round(max(0.0, min(1.0, score)), 3)
