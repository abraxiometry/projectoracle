# 🔮 The Oracle v4.0 — Behavioral Intelligence Engine

> *"Evidence beats opinion."* — Axiom 1

A behavioral intelligence system that determines whether software is trustworthy
by analyzing network behavior — without decrypting a single payload.

Forked from [The Forge of Axiometry](file:///C:/%E2%9A%94%EF%B8%8F%20The_Forge_of_Axiometry).

## Quick Start

```powershell
# Offline analysis (no proxy, no setup)
python counterfactual.py

# Full analysis
python sentinel.py                        # Terminal 1: local monitor
mitmweb -s oracle.py -p 8080              # Terminal 2: network analysis
$env:HTTPS_PROXY="http://127.0.0.1:8080"  # Terminal 3: launch target
& "C:\path\to\app.exe"
python experiment.py                      # Terminal 4: guided tests
```

## Verdicts

| Verdict | Meaning |
|---------|---------|
| 🟢 **CLEAN** | Behavior matches known-good patterns |
| 🟡 **CONTAMINATED** | Minor deviations — monitor |
| 🔴 **HOSTILE** | Significant unexplained behavior — investigate |

## Components

| File | Purpose |
|------|---------|
| `oracle.py` | Network behavioral analysis (mitmproxy addon) |
| `sentinel.py` | Local keyboard/mouse/focus monitor (Win32) |
| `experiment.py` | Guided controlled experiments + preflight engine |
| `shadow.py` | Causal elimination simulator |
| `counterfactual.py` | Offline log analysis (self-detecting states) |
| `capture.py` | Raw payload dumper |

## 18 Capabilities

| # | Capability | Status |
|---|-----------|--------|
| 1 | Trigger correlation (local → network) | ✅ |
| 2 | Controlled experiment mode | ✅ |
| 3 | Session verdicts with evidence | ✅ |
| 4 | Baseline library / behavior fingerprints | ✅ |
| 5 | Silence as first-class evidence | ✅ |
| 6 | Burst anatomy | ✅ |
| 7 | Risk rules (metadata only) | ✅ |
| 8 | Human-readable cause explanations | ✅ |
| 9 | Preflight decision engine | ✅ |
| 10 | Counterfactual assistant | ✅ |
| 11 | Two modes: Basic + Investigator | ✅ |
| 12 | Plain-language summaries first | ✅ |
| 13 | Explain every score | ✅ |
| 14 | "What changed?" comparisons | ✅ |
| 15 | Causal graph with local events | ✅ |
| 16 | Endpoint role learning | ✅ |
| 17 | Drift detector for updates | ✅ |
| 18 | Shadow run (causal elimination) | ✅ |

## Project Structure

```
oracle/
├── README.md                  # this file
├── LICENSE                    # MIT (forked from Forge)
├── FOUNDING_AXIOMS.md         # invariant design principles
│
├── oracle.py                  # core engine
├── sentinel.py                # local event monitor
├── experiment.py              # guided experiments
├── shadow.py                  # causal elimination
├── counterfactual.py          # offline analysis
├── capture.py                 # raw payload dump
│
├── profiles/                  # target application profiles
│   ├── antigravity_ide.profile.json
│   └── generic_electron.profile.json
│
├── docs/                      # documentation
│   ├── SETUP.md               # installation + configuration
│   ├── WIKI.md                # architecture + extending
│   ├── FAQ.md                 # common questions
│   └── TROUBLESHOOTING.md     # problem solving
│
└── behavior_log/              # output (auto-created)
    ├── session_report.md
    ├── timeline.jsonl
    ├── anomalies.jsonl
    ├── sentinel_events.jsonl
    ├── session_signature.json
    ├── experiment_results.md
    ├── shadow_run_report.md
    └── counterfactual_analysis.md
```

## Requirements

- Python 3.10+
- Windows 10/11 (Sentinel requires Win32 API)
- mitmproxy (live capture only): `pip install mitmproxy`

## Documentation

- [Setup Guide](docs/SETUP.md)
- [Wiki](docs/WIKI.md)
- [FAQ](docs/FAQ.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Founding Axioms](FOUNDING_AXIOMS.md)

## License

MIT — see [LICENSE](LICENSE)

## Heritage

Built during Operation Sovereign Blowback. Architecture forked from
The Forge of Axiometry — sharing the same verdict taxonomy, profile system,
evidence-first philosophy, and founding axioms.
