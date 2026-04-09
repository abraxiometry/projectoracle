"""
Deterministic State Hashing

Use for: stable session fingerprints, verdict fingerprints,
"same inputs = same conclusion."

Source pattern: calculateStateHash() + normalizeForHash().
"""

import json
import hashlib
from typing import Any


def _round_number(value: float) -> float | str:
    """Round floats to 6 decimal places. Handle NaN/Inf as strings."""
    if value != value or value in (float("inf"), float("-inf")):
        return str(value)
    return round(value, 6)


def normalize_for_hash(value: Any) -> Any:
    """Recursively normalize a value for deterministic hashing.
    
    - Sorts dict keys
    - Rounds floats to 6 decimal places
    - Handles NaN, Inf as string representations
    - Preserves None, bool, int, str as-is
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return _round_number(value)
    if isinstance(value, (list, tuple)):
        return [normalize_for_hash(v) for v in value]
    if isinstance(value, dict):
        return {k: normalize_for_hash(value[k]) for k in sorted(value.keys())}
    return value


def calculate_state_hash(state: dict) -> str:
    """Compute a deterministic SHA-256 hash of a normalized state dict.
    
    Same inputs will always produce the same hash, regardless of
    insertion order, float precision, or platform differences.
    """
    normalized = normalize_for_hash(state)
    payload = json.dumps(normalized, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
