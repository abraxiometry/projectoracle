"""
THE EXPERIMENTER — Controlled Behavioral Experiments

Guides the user through structured mini-experiments and
compares network behavior across conditions automatically.

Experiments:
  1. IDLE TEST     — do nothing for 60s
  2. TYPING TEST   — type continuously for 15s
  3. FOCUS TEST    — alt-tab away and back
  4. STARTUP TEST  — cold launch app
  5. FILE OPEN     — open a file, no edits

Reads Sentinel events + network timeline to compute deltas.

Usage: python experiment.py
       (interactive — prompts you through each test)

Requires: Sentinel + Oracle running in parallel.
"""

import os
import sys
import json
import time
import datetime
from collections import defaultdict

# ─── CONFIG ───────────────────────────────────────────────────────
OUTPUT_DIR = r"D:\Project X Google\behavior_log"
SENTINEL_FILE = os.path.join(OUTPUT_DIR, "sentinel_events.jsonl")
TIMELINE_FILE = os.path.join(OUTPUT_DIR, "timeline.jsonl")
RESULTS_FILE = os.path.join(OUTPUT_DIR, "experiment_results.md")
os.makedirs(OUTPUT_DIR, exist_ok=True)


# ─── Helpers ──────────────────────────────────────────────────────
def read_events_since(filepath, since_epoch):
    """Read JSONL events that occurred after a given timestamp."""
    events = []
    if not os.path.exists(filepath):
        return events
    with open(filepath, "r") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
                epoch = e.get("epoch") or datetime.datetime.fromisoformat(e["timestamp"]).timestamp()
                if epoch >= since_epoch:
                    events.append(e)
            except:
                pass
    return events


def countdown(seconds, message=""):
    """Visual countdown in terminal."""
    for i in range(seconds, 0, -1):
        sys.stdout.write(f"\r  ⏱️  {message} {i}s remaining...  ")
        sys.stdout.flush()
        time.sleep(1)
    sys.stdout.write(f"\r  ✅  {message} Complete!                    \n")


def summarize_network_events(events):
    """Compute summary stats for network events."""
    if not events:
        return {
            "count": 0, "bursts": 0, "bytes_out": 0,
            "endpoints": {}, "behaviors": {},
        }
    endpoints = defaultdict(int)
    behaviors = defaultdict(int)
    bytes_out = 0
    for e in events:
        path = e.get("path", "?")
        endpoints[path] += 1
        behaviors[e.get("behavior", "?")] += 1
        bytes_out += e.get("payload", {}).get("size_bytes", 0)

    # Count bursts (groups separated by > 5s)
    burst_count = 1
    for i in range(1, len(events)):
        t1 = datetime.datetime.fromisoformat(events[i-1]["timestamp"]).timestamp()
        t2 = datetime.datetime.fromisoformat(events[i]["timestamp"]).timestamp()
        if t2 - t1 > 5.0:
            burst_count += 1

    return {
        "count": len(events),
        "bursts": burst_count,
        "bytes_out": bytes_out,
        "endpoints": dict(endpoints),
        "behaviors": dict(behaviors),
    }


def summarize_local_events(events):
    """Compute summary of sentinel events."""
    types = defaultdict(int)
    for e in events:
        types[e.get("type", "?")] += 1
    return {
        "count": len(events),
        "types": dict(types),
    }


# ═══════════════════════════════════════════════════════════════════
#  EXPERIMENTS
# ═══════════════════════════════════════════════════════════════════
EXPERIMENTS = [
    {
        "id": "idle",
        "name": "IDLE TEST",
        "icon": "💤",
        "instruction": "Do NOTHING. Don't touch keyboard or mouse. Just wait.",
        "duration": 60,
        "description": "Measures baseline traffic when you are completely inactive.",
        "expect": "Zero or minimal requests if behavior is purely interactive.",
    },
    {
        "id": "typing",
        "name": "TYPING TEST",
        "icon": "⌨️",
        "instruction": "Type continuously in any open file. Random characters are fine.",
        "duration": 15,
        "description": "Measures traffic triggered by active coding.",
        "expect": "Bursts correlated with typing if behavior is interactive.",
    },
    {
        "id": "focus",
        "name": "FOCUS TEST",
        "icon": "🪟",
        "instruction": "Alt-Tab AWAY from the IDE for 20 seconds, then Alt-Tab BACK.",
        "duration": 30,
        "description": "Measures behavior on focus loss and regain.",
        "expect": "Possible burst on regaining focus (session rehydration).",
    },
    {
        "id": "file_open",
        "name": "FILE OPEN TEST",
        "icon": "📂",
        "instruction": "Open a NEW file in the IDE. Don't type anything after opening.",
        "duration": 20,
        "description": "Measures traffic triggered by opening a file.",
        "expect": "Possible burst for context loading. Then silence.",
    },
    {
        "id": "idle_long",
        "name": "EXTENDED IDLE TEST",
        "icon": "😴",
        "instruction": "Do NOTHING for 5 minutes. Go get coffee.",
        "duration": 300,
        "description": "Measures whether heartbeat polling exists on a timer.",
        "expect": "If periodic polling exists, you'll see regular bursts.",
    },
]


# ═══════════════════════════════════════════════════════════════════
#  EXPERIMENT RUNNER
# ═══════════════════════════════════════════════════════════════════
class ExperimentRunner:
    def __init__(self):
        self.results = []

    def run_experiment(self, exp):
        """Run a single experiment."""
        print(f"\n{'='*60}")
        print(f"  {exp['icon']}  EXPERIMENT: {exp['name']}")
        print(f"{'='*60}")
        print(f"  {exp['description']}")
        print(f"  Expected: {exp['expect']}")
        print(f"  Duration: {exp['duration']}s")
        print(f"\n  📋 INSTRUCTION: {exp['instruction']}")
        print()

        input("  Press ENTER when ready to begin...")
        print()

        # Record start
        start_epoch = time.time()
        start_time = datetime.datetime.now().isoformat()

        # Countdown
        countdown(exp["duration"], exp["name"])

        # Record end
        end_epoch = time.time()
        end_time = datetime.datetime.now().isoformat()

        # Collect events during the window
        network_events = read_events_since(TIMELINE_FILE, start_epoch)
        # Filter to only events within our window
        network_events = [e for e in network_events
                         if datetime.datetime.fromisoformat(e["timestamp"]).timestamp() <= end_epoch]

        local_events = read_events_since(SENTINEL_FILE, start_epoch)
        local_events = [e for e in local_events if e.get("epoch", 0) <= end_epoch]

        # Summarize
        net_summary = summarize_network_events(network_events)
        local_summary = summarize_local_events(local_events)

        result = {
            "experiment": exp["id"],
            "name": exp["name"],
            "duration": exp["duration"],
            "start": start_time,
            "end": end_time,
            "network": net_summary,
            "local": local_summary,
            "requests_per_min": round(net_summary["count"] / max(exp["duration"] / 60, 0.1), 2),
        }

        self.results.append(result)

        # Print immediate result
        print(f"\n  {'─'*40}")
        print(f"  📊 {exp['name']} RESULTS:")
        print(f"  {'─'*40}")
        print(f"  Network requests:  {net_summary['count']}")
        print(f"  Bursts:            {net_summary['bursts']}")
        print(f"  Bytes out:         {net_summary['bytes_out']:,}")
        print(f"  Requests/min:      {result['requests_per_min']}")
        print(f"  Local events:      {local_summary['count']}")
        if net_summary['endpoints']:
            print(f"  Endpoints hit:     {', '.join(net_summary['endpoints'].keys())}")
        print()

        return result

    def run_all(self):
        """Run all experiments interactively."""
        print()
        print("╔" + "═"*58 + "╗")
        print("║  🔬 THE EXPERIMENTER — Controlled Behavioral Testing      ║")
        print("╠" + "═"*58 + "╣")
        print("║  This will guide you through a series of mini-experiments  ║")
        print("║  to definitively determine how the IDE behaves.            ║")
        print("║                                                            ║")
        print("║  Requirements:                                             ║")
        print("║    • Sentinel running (python sentinel.py)                 ║")
        print("║    • Oracle running (mitmweb -s oracle.py -p 8080)         ║")
        print("║    • IDE launched through the proxy                        ║")
        print("╚" + "═"*58 + "╝")
        print()

        # Check which experiments to run
        print("  Available experiments:")
        for i, exp in enumerate(EXPERIMENTS):
            print(f"    {i+1}. {exp['icon']} {exp['name']} ({exp['duration']}s) — {exp['description']}")
        print(f"    A. Run ALL experiments")
        print(f"    Q. Quick mode (idle + typing only)")
        print()

        choice = input("  Select (1-5, A, or Q): ").strip().upper()

        if choice == "A":
            selected = EXPERIMENTS
        elif choice == "Q":
            selected = [EXPERIMENTS[0], EXPERIMENTS[1]]  # idle + typing
        elif choice.isdigit() and 1 <= int(choice) <= len(EXPERIMENTS):
            selected = [EXPERIMENTS[int(choice) - 1]]
        else:
            print("  Invalid choice.")
            return

        # Run selected experiments
        for exp in selected:
            self.run_experiment(exp)

        # Compute deltas and write report
        self.write_report()

    # ═══════════════════════════════════════════════════════════════
    #  PREFLIGHT DECISION ENGINE
    # ═══════════════════════════════════════════════════════════════
    def compute_preflight(self):
        """Decide whether Phase 2 (payload inspection) is needed."""
        concerns = []
        assurances = []

        idle_results = [r for r in self.results if "idle" in r["experiment"]]
        active_results = [r for r in self.results if r["experiment"] == "typing"]

        # Check 1: Large transfers during idle
        for r in idle_results:
            if r["network"]["bytes_out"] > 5000:
                concerns.append(
                    f"Large outbound transfer during idle: {r['network']['bytes_out']:,} bytes "
                    f"in {r['duration']}s of inactivity"
                )
            elif r["network"]["bytes_out"] == 0:
                assurances.append("No data sent during idle periods")
            else:
                assurances.append(f"Only {r['network']['bytes_out']:,} bytes sent during idle (minimal)")

        # Check 2: Idle request count
        for r in idle_results:
            if r["network"]["count"] > 5:
                concerns.append(
                    f"{r['network']['count']} requests during {r['duration']}s idle "
                    f"— unexplained periodic activity"
                )
            elif r["network"]["count"] == 0:
                assurances.append(f"Zero requests during {r['duration']}s idle — clean silence")

        # Check 3: Unknown endpoints
        all_endpoints = set()
        known = {"loadCodeAssist", "fetchAvailableModels", "recordCodeAssistMetrics"}
        for r in self.results:
            for ep in r["network"]["endpoints"]:
                clean = ep.split(":")[-1] if ":" in ep else ep
                all_endpoints.add(clean)
        unknown = all_endpoints - known
        if unknown:
            concerns.append(f"Unknown endpoints detected: {', '.join(unknown)}")
        else:
            assurances.append("All endpoints match known patterns")

        # Check 4: Delta between active and idle
        if idle_results and active_results:
            idle_rpm = idle_results[0]["requests_per_min"]
            active_rpm = active_results[0]["requests_per_min"]
            if abs(active_rpm - idle_rpm) < 0.5 and idle_rpm > 0.5:
                concerns.append(
                    f"Traffic rate unchanged between typing ({active_rpm} req/min) and "
                    f"idle ({idle_rpm} req/min) — suggests automated polling"
                )
            elif idle_rpm == 0:
                assurances.append("Traffic is strongly action-driven (zero when idle)")
            else:
                assurances.append(
                    f"Clear delta between typing ({active_rpm} req/min) and "
                    f"idle ({idle_rpm} req/min)"
                )

        # Check 5: Burst sizes
        max_bytes = max((r["network"]["bytes_out"] for r in self.results), default=0)
        if max_bytes > 50000:
            concerns.append(f"Large outbound transfer observed: {max_bytes:,} bytes")
        else:
            assurances.append(f"All outbound transfers small (max {max_bytes:,} bytes)")

        # Decision
        if len(concerns) == 0:
            decision = "NOT NEEDED"
            confidence = "High"
            summary = (
                "Based on controlled experiments, this application's network behavior "
                "is consistent with normal interactive service patterns. No unexplained "
                "activity was detected. Payload inspection is unnecessary."
            )
        elif len(concerns) <= 1 and len(assurances) >= 3:
            decision = "OPTIONAL"
            confidence = "Medium"
            summary = (
                "One minor concern was identified, but overall behavior is largely "
                "consistent with expected patterns. Payload inspection would provide "
                "additional confidence but is not critical."
            )
        elif len(concerns) >= 3:
            decision = "RECOMMENDED"
            confidence = "High"
            summary = (
                "Multiple unexplained behaviors were detected during controlled testing. "
                "Payload inspection is recommended to determine whether data beyond "
                "expected parameters is being transmitted."
            )
        else:
            decision = "WORTH CONSIDERING"
            confidence = "Medium"
            summary = (
                "Some unexplained behavior was detected. Payload inspection would "
                "help clarify whether this is benign or concerning."
            )

        return {
            "decision": decision,
            "confidence": confidence,
            "summary": summary,
            "concerns": concerns,
            "assurances": assurances,
        }

    # ═══════════════════════════════════════════════════════════════
    #  REPORT WRITER
    # ═══════════════════════════════════════════════════════════════
    def write_report(self):
        """Generate report: plain language first, technical detail below."""
        L = []
        w = L.append

        preflight = self.compute_preflight()
        idle_results = [r for r in self.results if "idle" in r["experiment"]]
        active_results = [r for r in self.results if r["experiment"] == "typing"]

        # ══════════════════════════════════════════════════════════
        #  BASIC MODE — Plain language summary (always shown first)
        # ══════════════════════════════════════════════════════════
        w("# 🔬 EXPERIMENT RESULTS")
        w(f"**Generated**: {datetime.datetime.now().isoformat()}")
        w("")

        # ─── Preflight Decision (the headline) ───────────────────
        icon = {"NOT NEEDED": "🟢", "OPTIONAL": "🔵", "WORTH CONSIDERING": "🟡", "RECOMMENDED": "🔴"}.get(preflight["decision"], "⚪")
        w("---")
        w("")
        w(f"## {icon} PHASE 2 RECOMMENDATION: {preflight['decision']}")
        w(f"**Confidence**: {preflight['confidence']}")
        w("")
        w(f"> {preflight['summary']}")
        w("")

        if preflight["assurances"]:
            w("**Why you can relax:**")
            for a in preflight["assurances"]:
                w(f"- ✅ {a}")
            w("")

        if preflight["concerns"]:
            w("**Why you might investigate:**")
            for c in preflight["concerns"]:
                w(f"- ⚠️ {c}")
            w("")

        # ─── Plain English: What We Observed ─────────────────────
        w("---")
        w("")
        w("## 💬 What We Observed (Plain English)")
        w("")

        for r in self.results:
            if r["network"]["count"] == 0:
                w(f"**{r['name']}**: Complete silence. The app did not make a single "
                  f"network request during {r['duration']}s of "
                  f"{'inactivity' if 'idle' in r['experiment'] else 'this condition'}. ✅")
            elif r["requests_per_min"] < 0.5:
                w(f"**{r['name']}**: Minimal activity — {r['network']['count']} requests "
                  f"over {r['duration']}s. This is consistent with background keepalive, "
                  f"not active data collection.")
            elif r["requests_per_min"] > 5:
                expected = "typing" in r["experiment"]
                if expected:
                    w(f"**{r['name']}**: Active traffic — {r['network']['count']} requests "
                      f"over {r['duration']}s. This is expected: the app is providing "
                      f"code assistance in response to your typing.")
                else:
                    w(f"**{r['name']}**: ⚠️ Heavy traffic — {r['network']['count']} requests "
                      f"over {r['duration']}s. This is unexpected for an idle period and "
                      f"warrants further investigation.")
            else:
                w(f"**{r['name']}**: Moderate activity — {r['network']['count']} requests "
                  f"over {r['duration']}s.")
            w("")

        # ─── Counterfactual: What Changed? ───────────────────────
        if idle_results and active_results:
            idle = idle_results[0]
            active = active_results[0]
            delta_rpm = round(active["requests_per_min"] - idle["requests_per_min"], 2)

            w("---")
            w("")
            w("## 🧪 What Changed When You Acted?")
            w("")
            if idle["network"]["count"] == 0 and active["network"]["count"] > 0:
                w("The app was **completely silent** when you did nothing, and only started "
                  "talking to the network when you typed. This is the strongest possible "
                  "evidence that traffic is driven by your actions, not background surveillance.")
            elif abs(delta_rpm) < 0.5:
                w("The app talked to the network at **the same rate** whether you were typing "
                  "or doing nothing. This means the traffic is automated — it happens on a "
                  "schedule regardless of your activity.")
            elif delta_rpm > 2.0:
                w(f"Typing produced **{delta_rpm:.1f} more requests per minute** than idle. "
                  "Most of the traffic is driven by your actions, though some baseline "
                  "activity exists.")
            elif delta_rpm > 0.5:
                w(f"Typing produced **{delta_rpm:.1f} more requests per minute** than idle. "
                  "The traffic is a mix of action-driven and background activity.")
            w("")

            w("**What did NOT happen when you did nothing?**")
            if idle["network"]["count"] == 0:
                w("- No requests at all. Complete silence. ✅")
            else:
                w(f"- {idle['network']['count']} requests still fired during idle")
                if idle["network"]["bytes_out"] < 1000:
                    w(f"- But total data sent was tiny ({idle['network']['bytes_out']} bytes) — likely metadata only")
            w("")

        # ══════════════════════════════════════════════════════════
        #  INVESTIGATOR MODE — Technical detail (below the fold)
        # ══════════════════════════════════════════════════════════
        w("---")
        w("")
        w("# 🔍 INVESTIGATOR MODE — Technical Detail")
        w("")

        # ─── Comparison Table ─────────────────────────────────────
        w("## 📊 Comparative Results")
        w("")
        w("| Experiment | Duration | Requests | Bursts | Bytes Out | Req/min | Local Events |")
        w("|-----------|----------|----------|--------|-----------|---------|-------------|")
        for r in self.results:
            w(f"| **{r['name']}** | {r['duration']}s | {r['network']['count']} | "
              f"{r['network']['bursts']} | {r['network']['bytes_out']:,} | "
              f"{r['requests_per_min']} | {r['local']['count']} |")

        # ─── Delta Table ──────────────────────────────────────────
        if idle_results and active_results:
            idle = idle_results[0]
            active = active_results[0]
            delta_rpm = round(active["requests_per_min"] - idle["requests_per_min"], 2)
            delta_bursts = active["network"]["bursts"] - idle["network"]["bursts"]
            w("")
            w("## 🧪 Counterfactual Delta")
            w("")
            w(f"| Metric | Idle | Typing | Delta |")
            w(f"|--------|------|--------|-------|")
            w(f"| Requests/min | {idle['requests_per_min']} | {active['requests_per_min']} | **{delta_rpm:+.2f}** |")
            w(f"| Bursts | {idle['network']['bursts']} | {active['network']['bursts']} | **{delta_bursts:+d}** |")
            w(f"| Bytes out | {idle['network']['bytes_out']:,} | {active['network']['bytes_out']:,} | — |")

        # ─── Per-Experiment Details ───────────────────────────────
        w("")
        w("## 📋 Per-Experiment Detail")
        w("")
        for r in self.results:
            w(f"### {r['name']}")
            w(f"- **Duration**: {r['duration']}s")
            w(f"- **Window**: {r['start']} → {r['end']}")
            w(f"- **Requests**: {r['network']['count']} ({r['requests_per_min']} req/min)")
            w(f"- **Bursts**: {r['network']['bursts']}")
            w(f"- **Bytes out**: {r['network']['bytes_out']:,}")
            if r['network']['endpoints']:
                w(f"- **Endpoints**: {json.dumps(r['network']['endpoints'])}")
            if r['network']['behaviors']:
                w(f"- **Behaviors**: {json.dumps(r['network']['behaviors'])}")
            if r['local']['types']:
                w(f"- **Local events**: {json.dumps(r['local']['types'])}")
            w("")

        with open(RESULTS_FILE, "w", encoding="utf-8") as f:
            f.write("\n".join(L))

        # Console summary
        print(f"\n{'='*60}")
        print(f"  {icon} PHASE 2 RECOMMENDATION: {preflight['decision']}")
        print(f"  Confidence: {preflight['confidence']}")
        print(f"  {preflight['summary'][:70]}...")
        print(f"  Report: {RESULTS_FILE}")
        print(f"{'='*60}")


# ═══════════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    runner = ExperimentRunner()
    runner.run_all()
