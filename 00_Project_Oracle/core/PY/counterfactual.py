"""
COUNTERFACTUAL ANALYZER v2.0 — Self-Detecting States

No hardcoded timestamps. Infers ACTIVE vs IDLE from the data itself:
  - Clusters requests by inter-arrival gaps
  - Detects bursts (rapid consecutive requests)
  - Detects silence (long gaps between requests)
  - Compares request rates across auto-detected periods

Usage: python counterfactual.py [optional: path to cloudcode.log]
"""

import re
import json
import os
import sys
from datetime import datetime
from collections import defaultdict

# ─── CONFIG ───────────────────────────────────────────────────────
DEFAULT_LOG = r"C:\Users\derek\AppData\Roaming\Antigravity\logs\20260408T212704\cloudcode.log"
OUTPUT_DIR = r"D:\Project X Google\behavior_log"
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "counterfactual_analysis.md")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Thresholds (seconds)
SILENCE_THRESHOLD = 45.0    # gap longer than this = silence period
BURST_THRESHOLD = 3.0       # gap shorter than this = part of a burst
MIN_WINDOW_EVENTS = 2       # minimum events to count as a window


# ─── Parse Log ────────────────────────────────────────────────────
def parse_log(path):
    pattern = re.compile(
        r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}) "
        r"\[info\] \[CloudCode\] POST v1internal:(\w+) traceId: (\w+)"
    )
    events = []
    with open(path, "r") as f:
        for line in f:
            m = pattern.match(line.strip())
            if m:
                ts = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S.%f")
                events.append({
                    "timestamp": ts,
                    "epoch": ts.timestamp(),
                    "endpoint": m.group(2),
                    "trace_id": m.group(3),
                })
    return events


# ─── Auto-Detect Activity Windows ────────────────────────────────
def detect_windows(events):
    """
    Split the event stream into activity windows based on inter-arrival gaps.
    A gap > SILENCE_THRESHOLD starts a new window.
    Each window is classified as ACTIVE or PERIODIC based on request clustering.
    """
    if len(events) < 2:
        return []

    windows = []
    current_window = [events[0]]

    for i in range(1, len(events)):
        gap = events[i]["epoch"] - events[i-1]["epoch"]
        if gap > SILENCE_THRESHOLD:
            # Close current window
            windows.append(current_window)
            current_window = [events[i]]
        else:
            current_window.append(events[i])

    # Close final window
    if current_window:
        windows.append(current_window)

    return windows


def classify_window(window_events):
    """
    Classify a window as ACTIVE_BURST, PERIODIC, or MIXED
    based on internal timing patterns.
    """
    if len(window_events) < 2:
        return "SINGLE_EVENT"

    intervals = [
        window_events[i]["epoch"] - window_events[i-1]["epoch"]
        for i in range(1, len(window_events))
    ]

    avg_interval = sum(intervals) / len(intervals)
    variance = sum((i - avg_interval)**2 for i in intervals) / len(intervals)

    # Count bursts (rapid consecutive requests)
    bursts = sum(1 for i in intervals if i < BURST_THRESHOLD)
    burst_ratio = bursts / len(intervals)

    # Is it regular (like a heartbeat)?
    is_regular = variance < 25.0 and avg_interval > 30.0

    if is_regular:
        return "PERIODIC"
    elif burst_ratio > 0.5:
        return "ACTIVE_BURST"
    else:
        return "MIXED"


def analyze_window(window_events):
    """Compute metrics for a single window."""
    if not window_events:
        return None

    duration = window_events[-1]["epoch"] - window_events[0]["epoch"]
    by_endpoint = defaultdict(int)
    for e in window_events:
        by_endpoint[e["endpoint"]] += 1

    intervals = []
    if len(window_events) > 1:
        intervals = [
            window_events[i]["epoch"] - window_events[i-1]["epoch"]
            for i in range(1, len(window_events))
        ]

    return {
        "start": window_events[0]["timestamp"].strftime("%H:%M:%S"),
        "end": window_events[-1]["timestamp"].strftime("%H:%M:%S"),
        "duration_sec": round(duration, 1),
        "duration_min": round(duration / 60, 1),
        "event_count": len(window_events),
        "requests_per_min": round(len(window_events) / max(duration / 60, 0.1), 2),
        "endpoints": dict(by_endpoint),
        "avg_interval": round(sum(intervals) / len(intervals), 1) if intervals else None,
        "min_interval": round(min(intervals), 1) if intervals else None,
        "max_interval": round(max(intervals), 1) if intervals else None,
        "variance": round(
            sum((i - sum(intervals)/len(intervals))**2 for i in intervals) / len(intervals), 2
        ) if intervals else None,
    }


# ─── Detect Silence Periods ──────────────────────────────────────
def detect_silences(events):
    """Find gaps between events longer than the silence threshold."""
    silences = []
    for i in range(1, len(events)):
        gap = events[i]["epoch"] - events[i-1]["epoch"]
        if gap > SILENCE_THRESHOLD:
            silences.append({
                "start": events[i-1]["timestamp"].strftime("%H:%M:%S"),
                "end": events[i]["timestamp"].strftime("%H:%M:%S"),
                "duration_sec": round(gap, 1),
                "requests_during": 0,
            })
    return silences


# ─── Behavior Signature ──────────────────────────────────────────
def compute_signature(events, windows, window_types):
    """Generate a behavioral fingerprint from observed patterns."""
    sig = {}

    # Heartbeat detection
    lc_events = [e for e in events if e["endpoint"] == "loadCodeAssist"]
    if len(lc_events) >= 3:
        lc_intervals = [lc_events[i]["epoch"] - lc_events[i-1]["epoch"]
                        for i in range(1, len(lc_events))]
        avg = sum(lc_intervals) / len(lc_intervals)
        var = sum((i - avg)**2 for i in lc_intervals) / len(lc_intervals)
        sig["heartbeat_avg_sec"] = round(avg, 1)
        sig["heartbeat_variance"] = round(var, 2)
        sig["heartbeat_is_regular"] = var < 25.0

    # Metrics behavior
    metrics = [e for e in events if e["endpoint"] == "recordCodeAssistMetrics"]
    sig["metrics_count"] = len(metrics)

    # Window composition
    sig["window_count"] = len(windows)
    sig["window_types"] = dict(defaultdict(int, {t: window_types.count(t) for t in set(window_types)}))

    # Does loadCodeAssist fire during detected silence?
    silences = detect_silences(events)
    sig["silence_periods"] = len(silences)
    sig["loadCodeAssist_fires_regardless_of_state"] = sig.get("heartbeat_is_regular", False)

    return sig


# ═══════════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════════
def main():
    log_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_LOG
    events = parse_log(log_path)

    if not events:
        print("No events found.")
        return

    # Auto-detect windows
    windows = detect_windows(events)
    window_types = [classify_window(w) for w in windows]
    window_analyses = [analyze_window(w) for w in windows]
    silences = detect_silences(events)
    signature = compute_signature(events, windows, window_types)

    # ─── Counterfactual: compare PERIODIC vs ACTIVE_BURST windows ─
    periodic_windows = [a for a, t in zip(window_analyses, window_types) if t == "PERIODIC"]
    burst_windows = [a for a, t in zip(window_analyses, window_types) if t == "ACTIVE_BURST"]
    mixed_windows = [a for a, t in zip(window_analyses, window_types) if t == "MIXED"]

    periodic_rpm = (sum(w["requests_per_min"] for w in periodic_windows) / len(periodic_windows)
                    if periodic_windows else 0)
    burst_rpm = (sum(w["requests_per_min"] for w in burst_windows) / len(burst_windows)
                 if burst_windows else 0)

    # ─── Write Report ─────────────────────────────────────────────
    L = []
    w = L.append

    w("# COUNTERFACTUAL ANALYSIS v2.0 — Self-Detecting States")
    w(f"**Source**: `{log_path}`")
    w(f"**Events**: {len(events)}")
    w(f"**Auto-detected Windows**: {len(windows)}")
    w(f"**Silence Periods**: {len(silences)}")
    w(f"**Generated**: {datetime.now().isoformat()}")
    w("")
    w("> No hardcoded timestamps. All state boundaries detected from data.")
    w("")
    w("---")
    w("")

    # ─── Auto-detected windows table ───
    w("## 🪟 Auto-Detected Activity Windows")
    w("")
    w("| # | Type | Start | End | Duration | Events | Req/min | Avg Interval |")
    w("|---|------|-------|-----|----------|--------|---------|-------------|")
    for i, (a, t) in enumerate(zip(window_analyses, window_types)):
        icon = {"PERIODIC": "⏰", "ACTIVE_BURST": "⌨️", "MIXED": "🔀", "SINGLE_EVENT": "·"}.get(t, "?")
        w(f"| {i+1} | {icon} {t} | {a['start']} | {a['end']} | {a['duration_min']}m | "
          f"{a['event_count']} | {a['requests_per_min']} | {a['avg_interval'] or '—'}s |")

    # ─── Counterfactual comparison ───
    w("")
    w("---")
    w("")
    w("## 🧪 Counterfactual: PERIODIC vs BURST Windows")
    w("")

    if periodic_windows and burst_windows:
        delta = round(burst_rpm - periodic_rpm, 2)
        w(f"| Metric | PERIODIC windows | BURST windows |")
        w(f"|--------|-----------------|---------------|")
        w(f"| Count | {len(periodic_windows)} | {len(burst_windows)} |")
        w(f"| Avg req/min | {round(periodic_rpm, 2)} | {round(burst_rpm, 2)} |")
        w(f"| **Delta** | — | **{delta:+.2f} req/min** |")
        w("")
        if abs(delta) < 0.5:
            w("### Verdict: **NO SIGNIFICANT DIFFERENCE**")
            w("> Request rate is the same in periodic and burst windows.")
            w("> This traffic is **automated** — not driven by user activity.")
        elif delta > 0.5:
            w("### Verdict: **HIGHER DURING BURSTS**")
            w(f"> Burst windows show {delta:+.2f} more requests/min.")
            w("> Some traffic is **action-driven**, but periodic baseline exists.")
        else:
            w("### Verdict: **HIGHER DURING PERIODIC**")
            w("> Unusual — more requests during regular intervals than during bursts.")
    elif periodic_windows:
        w("Only PERIODIC windows detected — all traffic appears automated.")
        w(f"Average rate: {round(periodic_rpm, 2)} req/min")
    elif burst_windows:
        w("Only BURST windows detected — all traffic appears action-driven.")
        w(f"Average rate: {round(burst_rpm, 2)} req/min")
    else:
        w("Insufficient data for comparison.")

    # ─── Silence mapping ───
    w("")
    w("---")
    w("")
    w("## 🤫 Silence Periods")
    w("")
    if silences:
        w("| Start | End | Duration | Requests During |")
        w("|-------|-----|----------|----------------|")
        for s in silences:
            w(f"| {s['start']} | {s['end']} | {s['duration_sec']}s | {s['requests_during']} |")
    else:
        w("No significant silence periods detected.")

    # ─── Signature ───
    w("")
    w("---")
    w("")
    w("## 🧬 Behavior Signature")
    w("")
    w(f"| Property | Value |")
    w(f"|----------|-------|")
    for k, v in signature.items():
        if isinstance(v, bool):
            v = "✅ YES" if v else "❌ NO"
        elif isinstance(v, dict):
            v = ", ".join(f"{kk}:{vv}" for kk, vv in v.items())
        w(f"| {k} | {v} |")

    # ─── Full timeline with state markers ───
    w("")
    w("---")
    w("")
    w("## 📜 Full Timeline (state-annotated)")
    w("")

    # Map each event to its window
    event_window_map = {}
    for wi, window in enumerate(windows):
        for e in window:
            event_window_map[id(e)] = (wi, window_types[wi])

    for e in events:
        wi, wtype = event_window_map.get(id(e), (-1, "?"))
        icon = {"PERIODIC": "⏰", "ACTIVE_BURST": "⌨️", "MIXED": "🔀"}.get(wtype, "·")
        extra = ""
        if e["endpoint"] == "recordCodeAssistMetrics":
            extra = " 📊"
        w(f"- `{e['timestamp'].strftime('%H:%M:%S')}` {icon} [{wtype}] **{e['endpoint']}**{extra}")

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(L))

    # ─── Console output ──────────────────────────────────────────
    print(f"\n{'='*60}")
    print(f"COUNTERFACTUAL ANALYSIS v2.0 COMPLETE")
    print(f"{'='*60}")
    print(f"Output: {OUTPUT_FILE}")
    print(f"Events: {len(events)}")
    print(f"Windows: {len(windows)} ({', '.join(f'{t}:{window_types.count(t)}' for t in set(window_types))})")
    print(f"Silences: {len(silences)}")
    if periodic_windows:
        print(f"Periodic rate: {round(periodic_rpm, 2)} req/min")
    if burst_windows:
        print(f"Burst rate: {round(burst_rpm, 2)} req/min")
    print(f"Heartbeat regular: {signature.get('heartbeat_is_regular', '?')}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
