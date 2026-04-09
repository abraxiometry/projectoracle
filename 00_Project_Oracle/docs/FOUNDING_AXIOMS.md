# Founding Axioms

## Purpose
This document defines the invariant principles of The Oracle.
It is not a feature list. It is the layer that must remain true as the system grows.

## Core Statement
The Oracle exists to make software behavior transparent, interpretable, and verifiable
without requiring payload decryption, reverse engineering, or trust in the observed application.

## Axiom 1: Evidence Beats Opinion
Every verdict must be grounded in observable evidence.
Classifications are not allowed to be gut feelings, heuristics pretending to be facts,
or opaque scores without explanation. If a score exists, the reasoning is shown.

## Axiom 2: Determinism Is Non-Negotiable
The same traffic under the same profile must produce the same verdict.
If The Oracle cannot reproduce its own judgment on replayed data, it is broken.

## Axiom 3: Nothing Important Is Lost
The system preserves:
- every observed event (timeline.jsonl)
- every verdict (verdicts.jsonl)
- every anomaly (anomalies.jsonl)
- every session fingerprint (session_signature.json)
- every experiment result (experiment_results.md)

Destructive forgetting is not the model. Evidence accumulation is.

## Axiom 4: No Silent Drift
Session fingerprints enable detection of behavioral changes across time.
If an application updates and its behavior shifts, The Oracle surfaces the diff.
Silent self-modification by the observed application is treated as a signal, not ignored.

## Axiom 5: Silence Is Evidence
The absence of activity is as meaningful as its presence.
Silence periods are tracked, measured, and reported as first-class evidence.
A system that is quiet when expected is evidence of trustworthiness.

## Axiom 6: Human Sovereignty Is Final
The Oracle can observe, classify, score, and recommend.
Final authority over action belongs to the operator.
The system never modifies the observed application or its configuration.

## Axiom 7: Causality Over Correlation
The Oracle does not merely observe that events coincide.
It tests causality through controlled experiments, counterfactual analysis,
and shadow runs that systematically eliminate explanations.

## Axiom 8: Plain Language First
Every finding must be expressible in plain language before technical detail.
A tool that only speaks to experts is not fit for sovereign operators.

## Anti-Goals
The Oracle is not:
- a packet sniffer pretending to be intelligence
- a dashboard of numbers without interpretation
- a tool that requires payload decryption to be useful
- a system that trusts the application it observes
- a runtime that modifies what it monitors
