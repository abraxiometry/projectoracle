"""
Oracle Core — Foundational modules for the Oracle intelligence engine.

Provides: hashing, ledger, causal graph, consensus verdict,
          purity validation, baseline comparison,
          health monitoring, keyframe detection,
          clustering, replay, reports.
"""

from .hashing import normalize_for_hash, calculate_state_hash
from .ledger import EvidenceLedger
from .causal_graph import CausalGraph, CausalEdge, generate_explanation
from .verdict import compute_consensus_verdict, VERDICT_WEIGHTS, phase2_recommendation
from .purity import validate_claim, downgrade_claim_language
from .baseline import compare_to_baseline, build_behavior_fingerprint, load_baseline, save_baseline
from .health import OracleHealthMonitor, MemorySnapshot
from .keyframe import detect_keyframe
from .clustering import burst_features, assign_burst_cluster, vector_distance, evidence_strength
from .replay import replay_actions, reproducibility_test, ReplayResult
from .reports import (
    render_verdict_block, render_baseline_block, render_escalation_block,
    render_health_block, compare_experiments, build_session_bundle, reduce_ledger,
    render_session_report
)
