# The Oracle — Wiki

## Table of Contents
1. [Architecture](#architecture)
2. [Components](#components)
3. [Verdict System](#verdict-system)
4. [Profile System](#profile-system)
5. [The Forge Connection](#the-forge-connection)
6. [Data Flow](#data-flow)
7. [Extending Oracle](#extending-oracle)

---

## Architecture

The Oracle is a modular behavioral intelligence system built from six components
that can run independently or together.

```
                          ┌──────────────────┐
                          │  THE EXPERIMENTER │
                          │  guided tests     │
                          │  preflight engine │
                          └────────┬──────────┘
                                   │ reads
                                   ▼
┌─────────────┐  JSONL    ┌────────────────┐  report    ┌──────────────┐
│  SENTINEL   │ ────────► │  THE ORACLE    │ ─────────► │  VERDICT     │
│  keyboard   │           │  classify      │            │  CLEAN       │
│  mouse      │           │  correlate     │            │  CONTAMINATED│
│  focus      │           │  explain       │            │  HOSTILE     │
│  idle       │           │  score         │            └──────────────┘
└─────────────┘           └────────┬───────┘
                                   │
                          ┌────────▼───────┐
                          │  SHADOW RUN    │
                          │  eliminate     │
                          │  test causality│
                          └────────────────┘
```

---

## Components

### oracle.py — The Oracle v4.0
The core engine. Runs as a mitmproxy addon, classifying every network request
into behavioral categories with confidence scores. Features:
- State machine (STARTUP → ACTIVE → IDLE → BACKGROUND)
- Confidence scoring with evidence chains
- Anomaly detection (5 rules)
- Burst tracking and anatomy
- Trigger correlation against Sentinel events
- Session verdicts with the Forge's CLEAN/CONTAMINATED/HOSTILE taxonomy
- Trust scoring (0.0–1.0)
- Silence mapping
- Endpoint role inference
- Session fingerprinting for drift detection

### sentinel.py — The Sentinel
Local system event monitor using Win32 API. Captures:
- Keyboard activity (timing only, not keystrokes)
- Mouse movement (significant distance threshold)
- Active window changes (title tracking)
- Idle/active transitions

Writes to `sentinel_events.jsonl` which Oracle reads for trigger correlation.

### experiment.py — The Experimenter
Guided controlled experiments that eliminate ambiguity:
1. **IDLE TEST** — 60s of doing nothing → baseline
2. **TYPING TEST** — 15s of active typing → action rate
3. **FOCUS TEST** — alt-tab away and back → rehydration detection
4. **FILE OPEN TEST** — open file, no edits → context loading
5. **EXTENDED IDLE** — 5 min coffee break → heartbeat detection

Includes the **Preflight Decision Engine** which tells you whether Phase 2
(payload decryption) is needed based on experimental evidence.

### shadow.py — The Shadow Run
Causal elimination simulator. Replays captured logs and systematically removes
each local event type to test whether network bursts remain explainable.
Answers: "If I remove typing events, do bursts still have a cause?"

### counterfactual.py — The Counterfactual
Offline log analyzer with self-detecting states. Identifies active vs idle
periods from inter-request gaps (no hardcoded timestamps) and compares
request rates across conditions.

### capture.py — The Capture
Raw payload dumper. Saves full request/response bodies as JSON files.
Superseded by oracle.py for most use cases but useful for deep inspection.

---

## Verdict System

Forked from [The Forge of Axiometry](file:///C:/%E2%9A%94%EF%B8%8F%20The_Forge_of_Axiometry).

### Taxonomy

| Verdict | Meaning | Action |
|---------|---------|--------|
| **CLEAN** | Behavior matches known-good patterns | No action needed |
| **CONTAMINATED** | Minor deviations from expected behavior | Monitor or investigate |
| **HOSTILE** | Significant unexplained or suspicious behavior | Deep inspection recommended |

### How verdicts are computed

1. **Per-burst**: Each network burst is classified against the active profile's `burstProfiles`
2. **Per-session**: All bursts, anomalies, and trust signals are aggregated into a session verdict
3. **Per-experiment**: Controlled test results feed into the preflight recommendation

### Trust Score → Verdict mapping

| Score | Verdict | Preflight |
|-------|---------|-----------|
| 0.8–1.0 | CLEAN | Phase 2 NOT NEEDED |
| 0.6–0.8 | CONTAMINATED | Phase 2 OPTIONAL |
| 0.4–0.6 | CONTAMINATED | Phase 2 WORTH CONSIDERING |
| 0.0–0.4 | HOSTILE | Phase 2 RECOMMENDED |

---

## Profile System

Profiles define what "normal" looks like for a target application.
Stored as `.profile.json` files in the `profiles/` directory.

### Profile structure

```json
{
  "profileName": "my_app",
  "targetHosts": ["api.example.com"],
  "knownEndpoints": {
    "getData": { "role": "INTERACTIVE" }
  },
  "burstProfiles": { ... },
  "doctrineRules": {
    "HOSTILE": ["large_idle_payload"],
    "CONTAMINATED": ["idle_request"],
    "CLEAN": ["action_triggered"]
  },
  "thresholds": { ... }
}
```

### Creating a custom profile

1. Copy `profiles/generic_electron.profile.json`
2. Rename to `<your_app>.profile.json`
3. Set `targetHosts` to the domains your app communicates with
4. Run Oracle with basic monitoring to discover endpoints
5. Add discovered endpoints to `knownEndpoints`
6. Define `burstProfiles` for observed patterns

---

## The Forge Connection

The Oracle inherits architectural patterns from The Forge of Axiometry:

| Forge Concept | Oracle Implementation |
|--------------|----------------------|
| Sentinel (file watcher) | Sentinel (input watcher) |
| Inquisitor (verdict engine) | Trust scoring + verdict system |
| Profile system | Profile JSON files |
| CLEAN/CONTAMINATED/HOSTILE | Same taxonomy |
| Ledger (append-only log) | timeline.jsonl + anomalies.jsonl |
| THE_VOID (quarantine) | anomalies.jsonl |
| Founding Axioms | FOUNDING_AXIOMS.md |
| ManifestScanner (domain classifier) | Endpoint role inference |

### Shared principles
- Evidence beats opinion (Axiom 1 / Forge Axiom 3)
- Determinism is non-negotiable (Axiom 2 / Forge Axiom 4)
- Nothing important is lost (Axiom 3 / Forge Axiom 5)
- No silent drift (Axiom 4 / Forge Axiom 7)

---

## Data Flow

```
App Traffic ──► mitmproxy ──► oracle.py ──► timeline.jsonl
                                │                │
                                ▼                ▼
User Input ──► sentinel.py ──► sentinel_events.jsonl
                                │
                                ▼
                         session_report.md
                         session_signature.json
                         anomalies.jsonl
                                │
                                ▼
                         experiment.py ──► experiment_results.md
                                │
                                ▼
                         shadow.py ──► shadow_run_report.md
```

---

## Extending Oracle

### Adding a new anomaly rule

In `oracle.py`, add to the `_check_anomalies()` method:

```python
if your_condition:
    anomalies.append({
        "rule": "YOUR_RULE_NAME",
        "severity": "WARNING",  # INFO, WARNING, or CRITICAL
        "message": "Human-readable explanation"
    })
```

### Adding a new experiment

In `experiment.py`, add to the `EXPERIMENTS` list:

```python
{
    "id": "your_test",
    "name": "YOUR TEST",
    "icon": "🔬",
    "instruction": "What the user should do",
    "duration": 30,  # seconds
    "description": "What this tests",
    "expect": "What you expect to see",
}
```

### Adding a new baseline profile

Add to your `.profile.json`:

```json
"burstProfiles": {
    "your_pattern": {
        "description": "What this pattern means",
        "burstSize": 2,
        "endpoints": ["endpoint1", "endpoint2"],
        "verdict": "CLEAN",
        "trustBias": 0.05
    }
}
```
