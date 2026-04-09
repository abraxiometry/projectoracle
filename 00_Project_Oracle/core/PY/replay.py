"""
Deterministic Replay + Reproducibility Testing

Use for: verifying Oracle gives the same verdict on the same evidence.

Source: importLedger(), replayActions(), runProofValidation()
from ProofOfDeterminism.js.

Feed normalized ledger events only, not live OS hooks.
Replay should be pure and deterministic.
"""

from dataclasses import dataclass
from typing import Callable, Iterable, Any


@dataclass
class ReplayResult:
    """Result of a deterministic replay run."""
    actions_replayed: int
    final_hash: str
    verdict: dict


def replay_actions(
    actions: Iterable[dict],
    oracle_step: Callable[[dict], None],
    oracle_collect_state: Callable[[], dict],
    state_hash_fn: Callable[[dict], str],
    oracle_get_verdict: Callable[[], dict],
) -> ReplayResult:
    """Replay a sequence of actions through Oracle and capture final state.
    
    Args:
        actions: Iterable of normalized event dicts (from ledger).
        oracle_step: Function to feed one action to Oracle.
        oracle_collect_state: Function to capture Oracle's full state.
        state_hash_fn: Deterministic hashing function.
        oracle_get_verdict: Function to get Oracle's current verdict.
    
    Returns:
        ReplayResult with action count, final hash, and verdict.
    """
    count = 0
    for action in actions:
        oracle_step(action)
        count += 1

    final_state = oracle_collect_state()
    final_hash = state_hash_fn(final_state)
    verdict = oracle_get_verdict()

    return ReplayResult(
        actions_replayed=count,
        final_hash=final_hash,
        verdict=verdict,
    )


def reproducibility_test(
    actions: list[dict],
    oracle_factory: Callable,
    state_hash_fn: Callable[[dict], str],
) -> dict:
    """Prove Oracle is stable across repeated runs with identical inputs.
    
    Creates two independent Oracle instances, replays the same actions,
    and verifies identical outcomes.
    
    Best run in test/CI mode, not during every live session.
    """
    # Run 1
    oracle1 = oracle_factory()
    r1 = replay_actions(
        actions,
        oracle1.step,
        oracle1.collect_state,
        state_hash_fn,
        oracle1.get_verdict,
    )

    # Run 2
    oracle2 = oracle_factory()
    r2 = replay_actions(
        actions,
        oracle2.step,
        oracle2.collect_state,
        state_hash_fn,
        oracle2.get_verdict,
    )

    identical = (
        r1.final_hash == r2.final_hash and
        r1.verdict == r2.verdict
    )

    return {
        "identical": identical,
        "run1_hash": r1.final_hash,
        "run2_hash": r2.final_hash,
        "run1_verdict": r1.verdict,
        "run2_verdict": r2.verdict,
    }
