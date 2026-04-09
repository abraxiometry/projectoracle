"""
Report Block Templating + Session Bundle

Use for: making Oracle's output consistent and readable.

Report blocks are pure functions — they render, never compute.
Session bundles are the canonical exportable analysis object.
"""

from collections import Counter
from typing import Any


# ═══════════════════════════════════════════════════════════════════
#  REPORT BLOCKS (pure rendering, no computation)
# ═══════════════════════════════════════════════════════════════════

def render_verdict_block(verdict: dict, purity: dict, phase2: dict) -> str:
    """Render the verdict section of a report."""
    lines = []
    lines.append(f"## Verdict: {verdict.get('label', verdict.get('verdict_class', '?'))}")
    lines.append(f"- Score: {verdict.get('score', verdict.get('trust_score', '?'))}")
    lines.append(f"- Claim validity: {'valid' if purity.get('valid') else 'downgraded'}")
    lines.append(f"- Phase 2 recommendation: {phase2.get('decision', '?')}")
    if purity.get("issues"):
        lines.append(f"- Issues: {', '.join(purity['issues'])}")
    return "\n".join(lines)


def render_baseline_block(diff: dict) -> str:
    """Render baseline comparison section."""
    lines = ["## Baseline Comparison"]
    lines.append(f"- Modified: {len(diff.get('modified', []))}")
    lines.append(f"- Missing: {len(diff.get('missing', []))}")
    lines.append(f"- Added: {len(diff.get('added', []))}")
    if diff.get("is_match"):
        lines.append("- Status: ✅ Matches baseline")
    else:
        lines.append(f"- Status: ⚠️ Drift detected ({diff.get('drift_count', '?')} changes)")
    return "\n".join(lines)


def render_escalation_block(escalation: dict) -> str:
    """Render escalation governor section."""
    mode_icons = {"OBSERVE": "👁️", "ANALYZE": "🔍", "EXPERIMENT": "🧪", "ESCALATE": "🚨"}
    mode = escalation.get("mode", "OBSERVE")
    icon = mode_icons.get(mode, "⚪")
    lines = [f"## Escalation: {icon} {mode}"]
    lines.append(f"- Pressure: {escalation.get('pressure', '?')}")
    return "\n".join(lines)


def render_health_block(health: dict) -> str:
    """Render health monitor section."""
    status_icons = {"OK": "🟢", "WARNING": "🟡", "CRITICAL": "🔴"}
    status = health.get("status", "OK")
    icon = status_icons.get(status, "⚪")
    lines = [f"## Health: {icon} {status}"]
    lines.append(f"- Load: {health.get('load', '?')}")
    lines.append(f"- Message: {health.get('message', '')}")
    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════
#  EXPERIMENT COMPARISON
# ═══════════════════════════════════════════════════════════════════

def compare_experiments(results: list[dict]) -> dict:
    """Compare idle/typing/focus experiment results in one place."""
    by_name = {r["experiment"]: r for r in results}

    idle = by_name.get("idle")
    typing = by_name.get("typing")
    focus = by_name.get("focus")

    summary = {
        "idle_requests_per_min": idle["requests_per_min"] if idle else None,
        "typing_requests_per_min": typing["requests_per_min"] if typing else None,
        "focus_requests_per_min": focus["requests_per_min"] if focus else None,
        "typing_minus_idle": None,
        "focus_minus_idle": None,
    }

    if idle and typing:
        summary["typing_minus_idle"] = round(
            typing["requests_per_min"] - idle["requests_per_min"], 2
        )

    if idle and focus:
        summary["focus_minus_idle"] = round(
            focus["requests_per_min"] - idle["requests_per_min"], 2
        )

    return summary


# ═══════════════════════════════════════════════════════════════════
#  SESSION BUNDLE (canonical exportable analysis object)
# ═══════════════════════════════════════════════════════════════════

def build_session_bundle(
    fingerprint: dict,
    verdict: dict,
    purity: dict,
    phase2: dict,
    baseline_diff: dict,
    state_hash: str,
) -> dict:
    """Build the canonical session bundle.
    
    This object is:
      - hashable
      - snapshot-able
      - replay-able
      - report-able
    """
    return {
        "state_hash": state_hash,
        "fingerprint": fingerprint,
        "verdict": verdict,
        "purity": purity,
        "phase2": phase2,
        "baseline_diff": baseline_diff,
    }


# ═══════════════════════════════════════════════════════════════════
#  LEDGER REDUCER
# ═══════════════════════════════════════════════════════════════════

def reduce_ledger(records: list[dict]) -> dict:
    """Rebuild a session summary from recorded ledger events only.
    
    Useful for audit mode and debugging partial runs.
    """
    counts: Counter = Counter()
    for rec in records:
        counts[rec.get("type", "unknown")] += 1

    return {
        "record_count": len(records),
        "counts": dict(counts),
        "has_verdict": counts.get("verdict_issued", 0) > 0,
        "has_phase2": counts.get("phase2_recommendation", 0) > 0,
        "has_keyframes": counts.get("keyframe_detected", 0) > 0,
    }


# ═══════════════════════════════════════════════════════════════════
#  FULL REPORT RENDERER
# ═══════════════════════════════════════════════════════════════════

def render_session_report(state: dict) -> str:
    """Render the full markdown report from raw session state.
    
    Extracts all formatting logic out of Oracle runtime.
    State must contain: profile_name, sentinel_available, mode,
    verdict_dict, dur, total_requests, total_bytes_in/out, avg_rt,
    bursts, anomalies, classifications, events, silence_periods,
    signature_fingerprint.
    """
    L = []
    w = L.append
    v = state["verdict_dict"]

    verdict_icon = {"CLEAN": "✅", "CONTAMINATED": "⚠️", "HOSTILE": "☠️"}.get(v.get("verdict_class", ""), "⚪")
    conf_icon = {"HIGH": "🟢", "MEDIUM": "🟡", "LOW": "🔴"}.get(v.get("confidence", "⚪"), "⚪")

    w(f"# 🔮 THE ORACLE v7.0 — Product-Grade Causal Intelligence Report")
    w(f"**Profile**: `{state['profile_name']}` | **Sensory**: {'✅ Online' if state['sentinel_available'] else '❌ Offline'} | **Mode**: `{state['mode']}`")
    w("")
    w("---")
    w("")
    w(f"## {verdict_icon} {conf_icon} VERDICT: {v.get('verdict')}")
    w(f"**Confidence**: {v.get('confidence')} | **Trust Score**: {v.get('trust_score')} ({v.get('trust_label')})")
    
    purity_status = v.get('purity_status', 'N/A')
    purity_icon = "✅" if purity_status == "PURE" else "⚠️"
    w(f"**Purity**: {purity_icon} `{purity_status}` | **Fingerprint**: `{state['signature_fingerprint']}`")
    w("")

    # Conditions table
    conditions = v.get("conditions", {})
    if conditions:
        w("### Verdict Conditions")
        w("| Condition | Status |")
        w("|-----------|--------|")
        for cond, passed in conditions.items():
            icon = "✅" if passed else "❌"
            w(f"| {cond} | {icon} |")
        w(f"| **Total** | **{v.get('conditions_passed', '?')}/{v.get('conditions_total', '?')}** |")
        w("")

    # Purity violations
    if v.get("purity_violations"):
        w("### ⚠️ Purity Violations")
        for pv in v["purity_violations"]:
            w(f"- 🔴 {pv}")
        w("")

    w("### Evidence")
    for e in v.get("evidence", []):
        w(f"- {e}")
    w("")
    w("### Trust Reasoning")
    for r in v.get("trust_reasons", []):
        w(f"- {r}")

    # Causal Narrative
    narrative = v.get("narrative")
    if narrative:
        w("")
        w("---")
        w("")
        w("## 🧬 Causal Narrative")
        w("")
        for i, step in enumerate(narrative["steps"], 1):
            w(f"{i}. {step}")
        w("")
        w(f"**Conclusion**: {narrative['conclusion']}")

    # Causal Validation
    shadow = v.get("shadow")
    if shadow:
        w("")
        w("---")
        w("")
        w("## 👻 Causal Validation (Inline Shadow Run)")
        w("")
        w(f"**Baseline**: {shadow['baseline_rate']}% of {shadow['total_bursts']} bursts explained by local events")
        w("")
        w("| Scenario | Explanation Rate | Drop |")
        w("|----------|:----------------:|:----:|")
        w(f"| All events (baseline) | {shadow['baseline_rate']}% | — |")
        for etype, data in shadow.get("importance", []):
            icon = "🔴" if data["drop"] > 20 else "🟡" if data["drop"] > 5 else "🟢"
            w(f"| Without `{etype}` | {data['rate']}% | {icon} -{data['drop']}% |")
        w("")
        if shadow.get("top_predictor"):
            tp = shadow["top_predictor"]
            drop = shadow["removals"][tp]["drop"]
            w(f"**Top predictor**: `{tp}` — removing it breaks {drop}% of explanations")

    # Natural Experiment
    experiment = v.get("experiment")
    if experiment:
        w("")
        w("---")
        w("")
        w("## 🔬 Natural Experiment (Passive)")
        w("")
        w("| Condition | Requests | Duration |")
        w("|-----------|:--------:|:--------:|")
        w(f"| Idle windows | {experiment['idle_requests']} | {experiment['idle_duration']}s |")
        w(f"| Active windows | {experiment['active_requests']} | {experiment['active_duration']}s |")
        w(f"| Active bursts | {experiment['active_bursts']} | — |")
        w("")
        inference_icon = "✅" if "action-driven" in experiment["inference"] else "⚠️"
        w(f"**Inference**: {inference_icon} Traffic is **{experiment['inference']}**")

    # Payload Inspection
    payload = v.get("payload_inspection")
    if payload:
        w("")
        w("---")
        w("")
        rec_icon = {"NOT NEEDED": "✅", "OPTIONAL": "🟡", "REQUIRED": "🔴", "RECOMMENDED": "🔴"}.get(payload.get("decision", ""), "⚪")
        w(f"## 🔍 Payload Inspection: {rec_icon} {payload.get('decision', 'UNKNOWN')}")
        w("")
        if payload.get("concerns"):
            w("Inspection triggered because:")
            for c in payload["concerns"]:
                w(f"- ❌ {c}")
        else:
            w("All causal conditions satisfied. Payload inspection is not required.")
            w("The causal narrative provides sufficient evidence without decrypting traffic.")

    # Silence Report
    w("")
    w("---")
    w("")
    w("## 🤫 Silence Report")
    w("")
    silences = state.get("silence_periods", [])
    if silences:
        total_silence = sum(s["duration_sec"] for s in silences)
        session_dur = max(state.get("dur", 1), 1)
        silence_pct = round(total_silence / session_dur * 100)
        longest = max(silences, key=lambda s: s["duration_sec"])
        avg_silence = round(total_silence / len(silences), 1)
        w(f"| Metric | Value |")
        w(f"|--------|-------|")
        w(f"| Quietness | **{silence_pct}%** of time had no target traffic |")
        w(f"| Longest silence | **{longest['duration_sec']}s** ({longest['duration_sec']/60:.1f} min) |")
        w(f"| Average silence | **{avg_silence}s** |")
        w(f"| Periods | **{len(silences)}** |")
        w(f"| Total | **{total_silence:.0f}s** ({total_silence/60:.1f} min) |")
    else:
        w("No significant silence periods detected — traffic is continuous.")

    # Burst Analysis
    w("")
    w("---")
    w("")
    w("## 💥 Burst Analysis (last 20)")
    w("")
    for burst in state.get("bursts", [])[-20:]:
        trigger_str = ""
        if burst.get("trigger"):
            t = burst["trigger"]
            if t["trigger_type"] == "NONE_DETECTED":
                trigger_str = "⚠️ No local trigger"
            else:
                trigger_str = f"✅ {t['trigger_type']} ({t['delta_ms']}ms, conf:{t['confidence']:.2f})"
        else:
            trigger_str = "— (Sensory offline)"

        baseline_str = ""
        if burst.get("baseline_match"):
            bm = burst["baseline_match"]
            baseline_str = f"\n  - 📋 **{bm['profile']}** (sim: {bm['similarity']})"

        w(f"### Burst #{burst['id']} ({burst['size']} req, {burst.get('total_bytes', 0)} bytes)")
        w(f"- State: `{burst['state']}` | Trigger: {trigger_str}")
        ep_list = ", ".join(f"`{e}`" for e in burst.get("endpoints", []))
        w(f"- Endpoints: {ep_list}")
        if baseline_str:
            w(baseline_str)
        w("")

    # Session Summary
    w("---")
    w("")
    w("## 📊 Session Summary")
    w("")
    w(f"| Metric | Value |")
    w(f"|--------|-------|")
    dur = state.get("dur", 0)
    w(f"| Duration | {round(dur)}s ({round(dur/60,1)} min) |")
    w(f"| Total Requests | {state.get('total_requests', 0)} |")
    w(f"| Bytes Sent | {state.get('total_bytes_out', 0):,} |")
    w(f"| Bytes Received | {state.get('total_bytes_in', 0):,} |")
    w(f"| Avg Response | {state.get('avg_rt', 0)}ms |")
    w(f"| Bursts | {len(state.get('bursts', []))} |")
    w(f"| Anomalies | {len(state.get('anomalies', []))} |")

    # Classifications
    w("")
    w("## 🏷️ Classifications")
    w("")
    w("| Behavior | Count | % |")
    w("|----------|-------|---|")
    total = max(state.get("total_requests", 1), 1)
    for b, c in Counter(state.get("classifications", {})).most_common():
        w(f"| {b} | {c} | {round(c/total*100,1)}% |")

    # Anomalies
    anomalies = state.get("anomalies", [])
    if anomalies:
        w("")
        w("## 🚨 Anomalies")
        w("")
        for a in anomalies[-15:]:
            icon = {"CRITICAL":"🔴","WARNING":"🟡","INFO":"🔵"}.get(a.get("severity", ""), "⚪")
            w(f"- {icon} **{a['rule']}**: {a['message']}")

    # Timeline
    events = state.get("events", [])
    w("")
    w("## 📜 Timeline (last 15)")
    w("")
    for e in events[-15:]:
        ts = e["timestamp"].split("T")[1][:8] if "T" in e["timestamp"] else e["timestamp"]
        c = e.get("confidence", {})
        trig = ""
        if e.get("local_trigger"):
            lt = e["local_trigger"]
            trig = f" ← {lt['trigger_type']} ({lt.get('delta_ms', '?')}ms)"
        w(f"- `{ts}` [{e.get('state', '?')}] **{e.get('behavior', '?')}** (conf:{c.get('score', '?')}) `{e.get('path', '?')}`{trig}")

    return "\n".join(L)
