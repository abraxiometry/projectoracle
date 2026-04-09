# Setup Guide

## Requirements

- **Python 3.10+** (3.12+ recommended)
- **Windows 10/11** (Sentinel uses Win32 API)
- **mitmproxy** (for live network capture only)

## Installation

### 1. Verify Python

```powershell
python --version
# Should show 3.10 or higher
```

### 2. Install mitmproxy

```powershell
pip install mitmproxy
```

If pip warns about PATH, note the install location (e.g., `C:\Users\<you>\AppData\Local\Python\...\Scripts\`).

### 3. Clone or copy The Oracle

```powershell
# Copy the oracle/ folder to wherever you want it
Copy-Item -Recurse "D:\Project X Google\oracle" "C:\your\destination\oracle"
```

### 4. Configure your profile

Edit `profiles/antigravity_ide.profile.json` or create a new profile for your target app.

Key fields to customize:
- `targetHosts` — domains to monitor
- `knownEndpoints` — endpoints you expect to see
- `thresholds` — timing parameters

## Running

### Quick Start (Minimal: offline analysis only)

```powershell
# Analyze existing logs — no proxy needed
python counterfactual.py
```

### Full Analysis (Sentinel + Oracle + Experiments)

Open **four** terminal windows:

```
Terminal 1: python sentinel.py          # local event monitor
Terminal 2: mitmweb -s oracle.py -p 8080  # network analysis
Terminal 3: $env:HTTPS_PROXY="http://127.0.0.1:8080"; & "path\to\app.exe"
Terminal 4: python experiment.py        # guided tests
```

### Shadow Run (replay analysis)

```powershell
# After collecting data with Oracle + Sentinel:
python shadow.py
```

## Output Location

All output goes to `behavior_log/` (created automatically):

```
behavior_log/
├── session_report.md
├── timeline.jsonl
├── anomalies.jsonl
├── sentinel_events.jsonl
├── session_signature.json
├── experiment_results.md
├── shadow_run_report.md
└── counterfactual_analysis.md
```

## Uninstalling / Cleanup

The Oracle creates NO system-level changes. To remove:

1. Close all Oracle processes (Ctrl+C)
2. Delete the `oracle/` folder
3. Delete `behavior_log/` if you don't want the captured data
4. `pip uninstall mitmproxy` if you installed it

**Important**: If you installed the mitmproxy CA certificate (for payload decryption),
remove it from your Windows certificate store:
1. Run `certmgr.msc`
2. Navigate to Trusted Root Certification Authorities → Certificates
3. Find and delete the "mitmproxy" certificate
