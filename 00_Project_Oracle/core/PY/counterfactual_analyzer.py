"""
COUNTERFACTUAL ANALYZER v1.0
Analyzes existing cloudcode.log to determine:
  - Does the IDE behave differently when you're typing vs idle?
  - What is the baseline (idle) request rate?
  - What is the delta when you're active?

This runs on EXISTING data — no proxy needed.
"""

import re
import json
import os
from datetime import datetime, timedelta
from collections import defaultdict

LOG_FILE = r"C:\Users\derek\AppData\Roaming\Antigravity\logs\20260408T212704\cloudcode.log"
OUTPUT_FILE = r"D:\Project X Google\behavior_log\counterfactual_analysis.md"
os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

# ─── Parse the log ────────────────────────────────────────────────
pattern = re.compile(
    r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}) \[info\] \[CloudCode\] POST v1internal:(\w+) traceId: (\w+)"
)

events = []
with open(LOG_FILE, "r") as f:
    for line in f:
        m = pattern.match(line.strip())
        if m:
            ts = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S.%f")
            events.append({
                "timestamp": ts,
                "endpoint": m.group(2),
                "trace_id": m.group(3),
            })

# ─── Classify time periods ───────────────────────────────────────
# We know from conversation metadata:
#   - User was ACTIVE in IDE before ~10:28 PM (editing code)
#   - User was in THIS CONVERSATION from 10:28 PM onwards (mostly idle in editor)
#   - recordCodeAssistMetrics at 22:26, 22:28, 22:41 = user interacted with suggestions

idle_start = datetime(2026, 4, 8, 22, 28, 0)  # conversation started
active_end = datetime(2026, 4, 8, 22, 28, 0)  # before conversation = active

# Split events into ACTIVE vs IDLE periods
active_events = [e for e in events if e["timestamp"] < active_end]
idle_events = [e for e in events if e["timestamp"] >= idle_start]

# ─── Compute metrics per period ──────────────────────────────────
def analyze_period(period_events, label):
    if not period_events:
        return {"label": label, "count": 0}
    
    by_endpoint = defaultdict(list)
    for e in period_events:
        by_endpoint[e["endpoint"]].append(e["timestamp"])
    
    duration_sec = (period_events[-1]["timestamp"] - period_events[0]["timestamp"]).total_seconds()
    
    # Compute intervals per endpoint
    intervals = {}
    for ep, times in by_endpoint.items():
        if len(times) > 1:
            diffs = [(times[i] - times[i-1]).total_seconds() for i in range(1, len(times))]
            intervals[ep] = {
                "count": len(times),
                "avg_interval_sec": round(sum(diffs) / len(diffs), 1),
                "min_interval_sec": round(min(diffs), 1),
                "max_interval_sec": round(max(diffs), 1),
                "is_regular": all(abs(d - (sum(diffs)/len(diffs))) < 10 for d in diffs),
            }
        else:
            intervals[ep] = {"count": 1, "avg_interval_sec": None, "is_regular": False}
    
    return {
        "label": label,
        "count": len(period_events),
        "duration_sec": round(duration_sec),
        "duration_min": round(duration_sec / 60, 1),
        "requests_per_min": round(len(period_events) / max(duration_sec / 60, 0.1), 2),
        "endpoints": intervals,
        "first": period_events[0]["timestamp"].strftime("%H:%M:%S"),
        "last": period_events[-1]["timestamp"].strftime("%H:%M:%S"),
    }

active_analysis = analyze_period(active_events, "ACTIVE (editing code)")
idle_analysis = analyze_period(idle_events, "IDLE (in conversation, not editing)")

# ─── Counterfactual: Metrics events ─────────────────────────────
metrics_events = [e for e in events if e["endpoint"] == "recordCodeAssistMetrics"]
loadcode_events = [e for e in events if e["endpoint"] == "loadCodeAssist"]
models_events = [e for e in events if e["endpoint"] == "fetchAvailableModels"]

# ─── Delay Fingerprinting ────────────────────────────────────────
# For each loadCodeAssist, find the paired fetchAvailableModels
pairs = []
for lc in loadcode_events:
    for fm in models_events:
        delta = (fm["timestamp"] - lc["timestamp"]).total_seconds()
        if 0 < delta < 5:
            pairs.append({
                "loadCodeAssist": lc["timestamp"].strftime("%H:%M:%S.%f"),
                "fetchAvailableModels": fm["timestamp"].strftime("%H:%M:%S.%f"),
                "delta_ms": round(delta * 1000),
            })
            break

# ─── Behavior Signature ─────────────────────────────────────────
signature = {
    "heartbeat_interval_sec": None,
    "heartbeat_is_regular": False,
    "metrics_fires_during_idle": False,
    "loadCodeAssist_fires_during_idle": False,
    "model_check_always_follows_loadCode": False,
}

if loadcode_events and len(loadcode_events) > 2:
    lc_intervals = [(loadcode_events[i]["timestamp"] - loadcode_events[i-1]["timestamp"]).total_seconds() 
                     for i in range(1, len(loadcode_events))]
    signature["heartbeat_interval_sec"] = round(sum(lc_intervals) / len(lc_intervals), 1)
    signature["heartbeat_is_regular"] = all(abs(d - signature["heartbeat_interval_sec"]) < 5 for d in lc_intervals)

idle_metrics = [e for e in metrics_events if e["timestamp"] >= idle_start]
signature["metrics_fires_during_idle"] = len(idle_metrics) > 0

idle_loadcode = [e for e in loadcode_events if e["timestamp"] >= idle_start]
signature["loadCodeAssist_fires_during_idle"] = len(idle_loadcode) > 0

signature["model_check_always_follows_loadCode"] = len(pairs) == len(loadcode_events)

# ─── Write Report ────────────────────────────────────────────────
lines = [
    "# COUNTERFACTUAL ANALYSIS — cloudcode.log",
    f"**Generated**: {datetime.now().isoformat()}",
    f"**Source**: {LOG_FILE}",
    f"**Total Events**: {len(events)}",
    "",
    "---",
    "",
    "## 🧪 Experiment: ACTIVE vs IDLE",
    "",
    "| Metric | ACTIVE (editing) | IDLE (conversation) |",
    "|--------|-----------------|-------------------|",
    f"| Time Period | {active_analysis.get('first', '?')} → {active_analysis.get('last', '?')} | {idle_analysis.get('first', '?')} → {idle_analysis.get('last', '?')} |",
    f"| Duration | {active_analysis.get('duration_min', '?')} min | {idle_analysis.get('duration_min', '?')} min |",
    f"| Total Requests | {active_analysis['count']} | {idle_analysis['count']} |",
    f"| Requests/min | {active_analysis.get('requests_per_min', '?')} | {idle_analysis.get('requests_per_min', '?')} |",
    "",
    "---",
    "",
    "## 🔬 Counterfactual Verdict",
    "",
]

# The key question: does request rate change between active and idle?
if active_analysis.get("requests_per_min") and idle_analysis.get("requests_per_min"):
    active_rpm = active_analysis["requests_per_min"]
    idle_rpm = idle_analysis["requests_per_min"]
    delta = round(active_rpm - idle_rpm, 2)
    
    if abs(delta) < 0.5:
        verdict = "NO DIFFERENCE"
        explanation = (
            "The request rate is virtually identical whether you are actively editing or completely idle. "
            "This means the traffic is **automated polling**, not triggered by your actions."
        )
    elif delta > 0.5:
        verdict = "HIGHER WHEN ACTIVE"
        explanation = (
            f"The request rate increases by {delta} requests/min when you are editing. "
            "Some traffic may be action-driven, but the baseline idle rate shows automated polling also exists."
        )
    else:
        verdict = "HIGHER WHEN IDLE"
        explanation = (
            "Unusual: more requests during idle than active. This could indicate background sync or catch-up behavior."
        )
    
    lines.extend([
        f"### Verdict: **{verdict}**",
        "",
        f"- Active rate: **{active_rpm}** requests/min",
        f"- Idle rate: **{idle_rpm}** requests/min",  
        f"- Delta: **{delta:+.2f}** requests/min",
        "",
        f"> {explanation}",
    ])

# Metrics during idle
lines.extend([
    "",
    "---",
    "",
    "## 📊 Metrics Upload During Idle",
    "",
])
if idle_metrics:
    lines.append(f"**YES** — {len(idle_metrics)} `recordCodeAssistMetrics` events fired during idle:")
    for m in idle_metrics:
        lines.append(f"- `{m['timestamp'].strftime('%H:%M:%S')}`")
    lines.append("")
    lines.append("> Behavioral metrics were uploaded even when you were NOT interacting with code suggestions.")
else:
    lines.append("**NO** — no metrics events during idle period.")

# Pair analysis
lines.extend([
    "",
    "---",
    "",
    "## 🔗 Request Pairing (loadCodeAssist → fetchAvailableModels)",
    "",
    f"**{len(pairs)}** out of **{len(loadcode_events)}** loadCodeAssist calls were immediately followed by fetchAvailableModels.",
    "",
    "| loadCodeAssist | fetchAvailableModels | Delta |",
    "|---------------|---------------------|-------|",
])
for p in pairs[:10]:
    lines.append(f"| {p['loadCodeAssist'][:12]} | {p['fetchAvailableModels'][:12]} | {p['delta_ms']}ms |")

# Signature
lines.extend([
    "",
    "---",
    "",
    "## 🧬 Behavior Signature",
    "",
    f"| Property | Value |",
    f"|----------|-------|",
    f"| Heartbeat Interval | {signature['heartbeat_interval_sec']}s |",
    f"| Heartbeat Regular? | {'✅ YES' if signature['heartbeat_is_regular'] else '❌ NO'} |",
    f"| Metrics Fire During Idle? | {'⚠️ YES' if signature['metrics_fires_during_idle'] else '✅ NO'} |",
    f"| loadCodeAssist During Idle? | {'⚠️ YES' if signature['loadCodeAssist_fires_during_idle'] else '✅ NO'} |",
    f"| Model Check Always Follows loadCode? | {'✅ YES' if signature['model_check_always_follows_loadCode'] else '❌ NO'} |",
])

# Raw timeline
lines.extend([
    "",
    "---",
    "",
    "## 📜 Full Event Timeline",
    "",
])
for e in events:
    marker = ""
    if e["timestamp"] >= idle_start:
        marker = " [IDLE]"
    if e["endpoint"] == "recordCodeAssistMetrics":
        marker += " 📊"
    lines.append(f"- `{e['timestamp'].strftime('%H:%M:%S.%f')[:12]}` **{e['endpoint']}**{marker}")

with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
    f.write("\n".join(lines))

print(f"\n{'='*60}")
print(f"COUNTERFACTUAL ANALYSIS COMPLETE")
print(f"{'='*60}")
print(f"Output: {OUTPUT_FILE}")
print(f"Total events: {len(events)}")
if active_analysis.get("requests_per_min") and idle_analysis.get("requests_per_min"):
    print(f"Active rate: {active_analysis['requests_per_min']} req/min")
    print(f"Idle rate: {idle_analysis['requests_per_min']} req/min")
    print(f"Verdict: {verdict}")
print(f"{'='*60}")
