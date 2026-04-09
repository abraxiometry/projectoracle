"""
THE SHADOW RUN — Causal Elimination Simulator

Replays captured logs and systematically removes event types to test
whether the behavioral model still explains observed network bursts.

Questions it answers:
  - If I remove typing events, does the model still explain bursts?
  - If I remove focus changes, what's left unexplained?
  - Which event type is the strongest causal predictor?
  - Are any bursts unexplainable by ANY local event?

Usage: python shadow.py
       (reads timeline.jsonl + sentinel_events.jsonl from behavior_log/)
       
       python shadow.py --log cloudcode.log --sentinel sentinel_events.jsonl
"""

import os
import sys
import json
import datetime
from collections import defaultdict, Counter

# ─── CONFIG ───────────────────────────────────────────────────────
OUTPUT_DIR = r"D:\Project X Google\behavior_log"
TIMELINE_FILE = os.path.join(OUTPUT_DIR, "timeline.jsonl")
SENTINEL_FILE = os.path.join(OUTPUT_DIR, "sentinel_events.jsonl")
REPORT_FILE = os.path.join(OUTPUT_DIR, "shadow_run_report.md")

# How close (in ms) a local event must be to "explain" a network burst
CORRELATION_WINDOW_MS = 500
CORRELATION_WINDOW_WIDE_MS = 2000


# ─── Load Events ─────────────────────────────────────────────────
def load_jsonl(filepath):
    events = []
    if not os.path.exists(filepath):
        return events
    with open(filepath, "r") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    events.append(json.loads(line))
                except:
                    pass
    return events


def get_epoch(event):
    """Extract epoch timestamp from either format."""
    if "epoch" in event:
        return event["epoch"]
    if "timestamp" in event:
        try:
            return datetime.datetime.fromisoformat(event["timestamp"]).timestamp()
        except:
            pass
    return 0


# ─── Burst Detector ──────────────────────────────────────────────
def detect_bursts(network_events, gap_threshold=5.0):
    """Group network events into bursts (separated by > gap_threshold seconds)."""
    if not network_events:
        return []

    bursts = []
    current = [network_events[0]]

    for i in range(1, len(network_events)):
        t_prev = get_epoch(network_events[i-1])
        t_curr = get_epoch(network_events[i])
        if t_curr - t_prev > gap_threshold:
            bursts.append(current)
            current = [network_events[i]]
        else:
            current.append(network_events[i])

    if current:
        bursts.append(current)

    return bursts


# ─── Correlation Engine ──────────────────────────────────────────
def find_trigger(burst, local_events, window_ms=CORRELATION_WINDOW_MS):
    """Find the local event that best explains a burst."""
    burst_start = get_epoch(burst[0])
    window_sec = window_ms / 1000.0

    best = None
    best_delta = float('inf')

    for event in local_events:
        e_epoch = get_epoch(event)
        delta = burst_start - e_epoch
        if 0 < delta < window_sec and delta < best_delta:
            best = event
            best_delta = delta

    if best:
        return {
            "type": best.get("type", "?"),
            "delta_ms": round(best_delta * 1000),
            "details": best.get("details", {}),
        }
    return None


# ═══════════════════════════════════════════════════════════════════
#  SHADOW RUN ENGINE
# ═══════════════════════════════════════════════════════════════════
class ShadowRun:
    def __init__(self, network_events, local_events):
        self.network_events = network_events
        self.local_events = local_events
        self.bursts = detect_bursts(network_events)

        # Get all unique local event types
        self.local_types = list(set(e.get("type", "?") for e in local_events))
        self.local_types.sort()

    def run_baseline(self):
        """Run with ALL local events — the full picture."""
        explained = 0
        unexplained = 0
        triggers = Counter()

        for burst in self.bursts:
            trigger = find_trigger(burst, self.local_events)
            if trigger:
                explained += 1
                triggers[trigger["type"]] += 1
            else:
                # Try wider window
                trigger_wide = find_trigger(burst, self.local_events, CORRELATION_WINDOW_WIDE_MS)
                if trigger_wide:
                    explained += 1
                    triggers[trigger_wide["type"] + " (wide)"] += 1
                else:
                    unexplained += 1

        total = len(self.bursts)
        return {
            "label": "BASELINE (all events)",
            "total_bursts": total,
            "explained": explained,
            "unexplained": unexplained,
            "explanation_rate": round(explained / max(total, 1) * 100, 1),
            "triggers": dict(triggers),
        }

    def run_without(self, remove_type):
        """Run with one event type removed — does the model still hold?"""
        filtered = [e for e in self.local_events if e.get("type") != remove_type]
        removed_count = len(self.local_events) - len(filtered)

        explained = 0
        unexplained = 0
        newly_orphaned = []
        triggers = Counter()

        for i, burst in enumerate(self.bursts):
            # Check with full set first
            full_trigger = find_trigger(burst, self.local_events)

            # Now check without the removed type
            filtered_trigger = find_trigger(burst, filtered)

            if filtered_trigger:
                explained += 1
                triggers[filtered_trigger["type"]] += 1
            else:
                # Try wider
                filtered_wide = find_trigger(burst, filtered, CORRELATION_WINDOW_WIDE_MS)
                if filtered_wide:
                    explained += 1
                    triggers[filtered_wide["type"] + " (wide)"] += 1
                else:
                    unexplained += 1
                    # Was it explained before?
                    if full_trigger:
                        newly_orphaned.append({
                            "burst_index": i + 1,
                            "burst_size": len(burst),
                            "was_explained_by": full_trigger["type"],
                            "delta_ms": full_trigger["delta_ms"],
                            "endpoints": [e.get("path", "?") for e in burst],
                        })

        total = len(self.bursts)
        return {
            "removed_type": remove_type,
            "removed_count": removed_count,
            "total_bursts": total,
            "explained": explained,
            "unexplained": unexplained,
            "newly_orphaned": len(newly_orphaned),
            "orphaned_details": newly_orphaned,
            "explanation_rate": round(explained / max(total, 1) * 100, 1),
            "triggers": dict(triggers),
        }

    def run_with_nothing(self):
        """Run with ZERO local events — pure network-only analysis."""
        return {
            "label": "NO LOCAL EVENTS",
            "total_bursts": len(self.bursts),
            "explained": 0,
            "unexplained": len(self.bursts),
            "explanation_rate": 0,
            "triggers": {},
        }

    def run_all_shadows(self):
        """Run baseline + all single-removal scenarios."""
        results = {
            "baseline": self.run_baseline(),
            "no_events": self.run_with_nothing(),
            "removals": {},
        }

        for event_type in self.local_types:
            results["removals"][event_type] = self.run_without(event_type)

        # Rank event types by causal importance
        importance = []
        baseline_explained = results["baseline"]["explained"]
        for event_type, removal in results["removals"].items():
            orphaned = removal["newly_orphaned"]
            drop = baseline_explained - removal["explained"]
            importance.append({
                "type": event_type,
                "orphaned_bursts": orphaned,
                "explanation_drop": drop,
                "drop_pct": round(drop / max(baseline_explained, 1) * 100, 1),
            })

        importance.sort(key=lambda x: -x["orphaned_bursts"])
        results["importance_ranking"] = importance

        return results


# ═══════════════════════════════════════════════════════════════════
#  REPORT WRITER
# ═══════════════════════════════════════════════════════════════════
def write_report(results, bursts):
    L = []
    w = L.append

    baseline = results["baseline"]
    no_events = results["no_events"]
    ranking = results["importance_ranking"]

    # ─── BASIC MODE ───────────────────────────────────────────────
    w("# 👻 SHADOW RUN — Causal Elimination Report")
    w(f"**Generated**: {datetime.datetime.now().isoformat()}")
    w(f"**Bursts Analyzed**: {baseline['total_bursts']}")
    w(f"**Local Event Types**: {len(results['removals'])}")
    w("")

    # ─── Plain English Summary ────────────────────────────────────
    w("---")
    w("")
    w("## 💬 Plain English Summary")
    w("")

    if baseline["explanation_rate"] > 90:
        w(f"**{baseline['explanation_rate']}% of network bursts** are explained by local user events. "
          "Almost all network activity is directly caused by something you did.")
    elif baseline["explanation_rate"] > 70:
        w(f"**{baseline['explanation_rate']}% of network bursts** are explained by local user events. "
          "Most activity is user-driven, but some bursts have no visible local trigger.")
    elif baseline["explanation_rate"] > 40:
        w(f"Only **{baseline['explanation_rate']}%** of network bursts are explained by local events. "
          "A significant portion of traffic occurs without any visible user action.")
    else:
        w(f"Only **{baseline['explanation_rate']}%** of network bursts are explained by local events. "
          "Most traffic is **not** triggered by your actions.")

    w("")
    w(f"**{baseline['unexplained']} bursts** remain unexplained by any local event.")
    w("")

    # Most important trigger
    if ranking and ranking[0]["orphaned_bursts"] > 0:
        top = ranking[0]
        w(f"The most causally important event type is **{top['type']}** — removing it "
          f"leaves {top['orphaned_bursts']} bursts unexplained "
          f"({top['drop_pct']}% drop in explanations).")
    elif ranking:
        w("No single event type is critical — bursts are explained by multiple "
          "overlapping triggers. This suggests robust interactive behavior.")
    w("")

    # ─── Causal Importance Ranking ────────────────────────────────
    w("---")
    w("")
    w("## 🏆 Causal Importance Ranking")
    w("")
    w("*Which local events are most important for explaining network traffic?*")
    w("")
    w("| Rank | Event Type | Orphaned If Removed | Explanation Drop |")
    w("|------|-----------|--------------------|-----------------:|")

    for i, item in enumerate(ranking):
        bar = "█" * min(item["orphaned_bursts"], 20)
        w(f"| {i+1} | **{item['type']}** | {item['orphaned_bursts']} bursts | "
          f"-{item['drop_pct']}% {bar} |")

    # ─── Shadow Scenarios ─────────────────────────────────────────
    w("")
    w("---")
    w("")
    w("## 👻 Shadow Scenarios")
    w("")
    w("*What happens when we remove each event type?*")
    w("")

    # Baseline
    w(f"### BASELINE (all events)")
    w(f"- Explained: **{baseline['explained']}/{baseline['total_bursts']}** ({baseline['explanation_rate']}%)")
    w(f"- Unexplained: **{baseline['unexplained']}**")
    w(f"- Triggers: {json.dumps(baseline['triggers'])}")
    w("")

    # Each removal
    for event_type in sorted(results["removals"].keys()):
        r = results["removals"][event_type]
        icon = "🔴" if r["newly_orphaned"] > 3 else "🟡" if r["newly_orphaned"] > 0 else "🟢"
        w(f"### {icon} Without `{event_type}` ({r['removed_count']} events removed)")
        w(f"- Explained: **{r['explained']}/{r['total_bursts']}** ({r['explanation_rate']}%)")
        w(f"- Unexplained: **{r['unexplained']}**")
        w(f"- Newly orphaned: **{r['newly_orphaned']}** bursts")
        if r["orphaned_details"]:
            w(f"- Orphaned bursts:")
            for orph in r["orphaned_details"][:5]:
                eps = ", ".join(f"`{e}`" for e in orph["endpoints"][:3])
                w(f"  - Burst #{orph['burst_index']} ({orph['burst_size']} requests) "
                  f"was {orph['delta_ms']}ms after {orph['was_explained_by']} → {eps}")
        w("")

    # No events at all
    w(f"### ⚫ Without ANY local events")
    w(f"- Explained: **0/{no_events['total_bursts']}** (0%)")
    w(f"- All {no_events['total_bursts']} bursts are orphaned")
    w("")

    # ─── Causality Verdict ────────────────────────────────────────
    w("---")
    w("")
    w("## ⚖️ Causality Verdict")
    w("")

    if baseline["explanation_rate"] > 90 and baseline["unexplained"] <= 2:
        w("**STRONG CAUSAL LINK** — Nearly all network activity is directly explained by "
          "local user events. The application behaves as an interactive service that responds "
          "to your actions. No evidence of autonomous background surveillance.")
    elif baseline["explanation_rate"] > 70:
        w("**MODERATE CAUSAL LINK** — Most network activity correlates with user events, "
          "but some bursts occur without visible local triggers. This may indicate "
          "background processes (keepalive, model sync) that are separate from "
          "user-triggered requests.")
    elif baseline["explanation_rate"] > 40:
        w("**WEAK CAUSAL LINK** — Less than half of network activity can be attributed "
          "to user actions. The application has significant autonomous behavior. "
          "Further investigation is warranted.")
    else:
        w("**NO CAUSAL LINK** — Network activity is largely independent of user actions. "
          "The application operates autonomously. This pattern is inconsistent with "
          "purely interactive behavior and warrants deep inspection.")

    w("")

    # Redundancy check
    single_point = [r for r in ranking if r["orphaned_bursts"] > baseline["total_bursts"] * 0.3]
    if single_point:
        w(f"⚠️ **Single point of causality**: Removing `{single_point[0]['type']}` alone "
          f"breaks {single_point[0]['drop_pct']}% of explanations. The model may be "
          f"over-attributing to one event type.")
    elif ranking and all(r["orphaned_bursts"] == 0 for r in ranking):
        w("✅ **Robust attribution**: No single event type removal breaks the model. "
          "Bursts are explained by overlapping triggers.")

    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(L))

    return results


# ═══════════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════════
def main():
    print()
    print("╔" + "═"*58 + "╗")
    print("║  👻 THE SHADOW RUN — Causal Elimination Simulator         ║")
    print("╠" + "═"*58 + "╣")
    print("║  Replays captured logs and removes event types to test    ║")
    print("║  whether the behavioral model still explains traffic.     ║")
    print("╚" + "═"*58 + "╝")
    print()

    # Load data
    print(f"  Loading network events from {TIMELINE_FILE}...")
    network = load_jsonl(TIMELINE_FILE)
    print(f"  → {len(network)} events")

    print(f"  Loading local events from {SENTINEL_FILE}...")
    local = load_jsonl(SENTINEL_FILE)
    print(f"  → {len(local)} events")

    if not network:
        print("\n  ❌ No network events found. Run The Oracle first.")
        print(f"     Expected: {TIMELINE_FILE}")
        return

    if not local:
        print("\n  ⚠️  No local events found. Running without Sentinel data.")
        print("     The shadow run will show 0% baseline explanation.")
        print("     Run sentinel.py alongside Oracle for meaningful results.")
        print()

    # Run shadow analysis
    shadow = ShadowRun(network, local)

    print(f"\n  Detected {len(shadow.bursts)} network bursts")
    print(f"  Local event types: {shadow.local_types or ['(none)']}")
    print()

    print("  Running baseline...")
    print("  Running shadow scenarios...")
    results = shadow.run_all_shadows()

    print()
    write_report(results, shadow.bursts)

    # Console summary
    baseline = results["baseline"]
    print(f"  {'='*50}")
    print(f"  BASELINE: {baseline['explained']}/{baseline['total_bursts']} bursts explained "
          f"({baseline['explanation_rate']}%)")
    print(f"  UNEXPLAINED: {baseline['unexplained']} bursts")
    if results["importance_ranking"]:
        top = results["importance_ranking"][0]
        print(f"  TOP PREDICTOR: {top['type']} (removing it orphans {top['orphaned_bursts']} bursts)")
    print(f"  Report: {REPORT_FILE}")
    print(f"  {'='*50}")


if __name__ == "__main__":
    main()
