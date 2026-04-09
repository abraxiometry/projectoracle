"""
BASELINE FORGE — Session Baseline Generator & Verifier

Forked from The Forge of Axiometry's BaselineForge.js

Generates a "prime baseline" by fingerprinting session signatures,
then verifies future sessions against it. Detects behavioral drift
across application updates, sessions, or time.

Usage:
  python baseline.py --generate          # lock current session as baseline
  python baseline.py --verify            # compare current session to baseline
  python baseline.py --compare a.json b.json  # diff two signatures

No external dependencies. Pure Python stdlib.
"""

import os
import sys
import json
import hashlib
import datetime

# ─── CONFIG ───────────────────────────────────────────────────────
OUTPUT_DIR = r"D:\Project X Google\behavior_log"
SIGNATURE_FILE = os.path.join(OUTPUT_DIR, "session_signature.json")
BASELINE_FILE = os.path.join(OUTPUT_DIR, "prime_baseline.json")
DRIFT_REPORT = os.path.join(OUTPUT_DIR, "drift_report.md")

os.makedirs(OUTPUT_DIR, exist_ok=True)


# ─── Jaccard Similarity (forked from RewriteWorker.js) ────────────
def tokenize(s):
    """Tokenize a string into a set of meaningful lowercase tokens.
    Splits on non-alphanumeric boundaries, discards single chars."""
    import re
    return set(t for t in re.split(r'[^a-z0-9]+', s.lower()) if len(t) > 1)


def jaccard_similarity(set_a, set_b):
    """Jaccard similarity between two sets. Returns [0, 1]."""
    if not set_a and not set_b:
        return 1.0
    intersection = set_a & set_b
    union = set_a | set_b
    return len(intersection) / len(union) if union else 0.0


# ═══════════════════════════════════════════════════════════════════
#  GENERATE BASELINE
# ═══════════════════════════════════════════════════════════════════
def generate_baseline(signature_path=SIGNATURE_FILE, baseline_path=BASELINE_FILE):
    """Lock the current session signature as the prime baseline."""
    if not os.path.exists(signature_path):
        print(f"[BASELINE] ❌ No session signature found: {signature_path}")
        print("[BASELINE]    Run The Oracle first to generate a session signature.")
        return None

    sig = json.load(open(signature_path, "r"))

    baseline = {
        "label": "PRIME_SOVEREIGN_BASELINE",
        "version": "1.0",
        "generatedAt": datetime.datetime.now().isoformat(),
        "sourceSignature": signature_path,
        "modules": {}
    }

    # Fingerprint each endpoint
    endpoints = sig.get("endpoints", {})
    for path, data in endpoints.items():
        content = json.dumps(data, sort_keys=True)
        h = hashlib.sha256(content.encode()).hexdigest()
        baseline["modules"][path] = {
            "hash": h,
            "count": data.get("count", 0),
            "avg_interval": data.get("avg_interval"),
        }
        print(f"[BASELINE] ✅ {path}: {h[:16]}...")

    # Fingerprint classifications
    classifications = sig.get("classifications", {})
    baseline["classifications"] = classifications
    baseline["classifications_hash"] = hashlib.sha256(
        json.dumps(classifications, sort_keys=True).encode()
    ).hexdigest()

    # Fingerprint verdict
    verdict = sig.get("verdict", {})
    baseline["verdict"] = {
        "verdict": verdict.get("verdict", ""),
        "trust_score": verdict.get("trust_score", 0),
        "trust_label": verdict.get("trust_label", ""),
    }

    # Store overall fingerprint
    baseline["fingerprint"] = sig.get("fingerprint", "")

    # Save
    with open(baseline_path, "w") as f:
        json.dump(baseline, f, indent=2)

    print(f"\n[BASELINE] ⚔️  Prime baseline locked: {len(baseline['modules'])} endpoints fingerprinted.")
    print(f"[BASELINE] Saved: {baseline_path}")
    return baseline


# ═══════════════════════════════════════════════════════════════════
#  VERIFY BASELINE
# ═══════════════════════════════════════════════════════════════════
def verify_baseline(signature_path=SIGNATURE_FILE, baseline_path=BASELINE_FILE):
    """Compare current session signature against the prime baseline."""
    if not os.path.exists(baseline_path):
        print("[BASELINE] ❌ No baseline found. Run --generate first.")
        return None

    if not os.path.exists(signature_path):
        print(f"[BASELINE] ❌ No session signature found: {signature_path}")
        return None

    baseline = json.load(open(baseline_path, "r"))
    sig = json.load(open(signature_path, "r"))

    passed = 0
    drifted = 0
    new_endpoints = 0
    removed_endpoints = 0
    drift_details = []

    current_endpoints = sig.get("endpoints", {})
    baseline_modules = baseline.get("modules", {})

    # Check each baseline endpoint
    for path, bl_data in baseline_modules.items():
        if path not in current_endpoints:
            removed_endpoints += 1
            drift_details.append({
                "endpoint": path,
                "status": "REMOVED",
                "message": f"Endpoint no longer active",
            })
            continue

        curr_data = current_endpoints[path]
        curr_hash = hashlib.sha256(json.dumps(curr_data, sort_keys=True).encode()).hexdigest()

        if curr_hash != bl_data["hash"]:
            drifted += 1
            # Compute what changed
            changes = []
            if curr_data.get("count", 0) != bl_data.get("count", 0):
                changes.append(f"count: {bl_data['count']} → {curr_data.get('count', 0)}")
            if curr_data.get("avg_interval") != bl_data.get("avg_interval"):
                changes.append(f"avg_interval: {bl_data['avg_interval']} → {curr_data.get('avg_interval')}")

            drift_details.append({
                "endpoint": path,
                "status": "DRIFTED",
                "prime_hash": bl_data["hash"][:16],
                "current_hash": curr_hash[:16],
                "changes": changes,
            })
            print(f"[BASELINE] ❌ DRIFT: {path}")
            for c in changes:
                print(f"           {c}")
        else:
            passed += 1
            print(f"[BASELINE] ✅ {path}: SOVEREIGN")

    # Check for new endpoints
    for path in current_endpoints:
        if path not in baseline_modules:
            new_endpoints += 1
            drift_details.append({
                "endpoint": path,
                "status": "NEW",
                "message": "Endpoint not in baseline",
            })
            print(f"[BASELINE] ⚠️  NEW: {path}")

    # Classification drift
    bl_classifications = baseline.get("classifications", {})
    curr_classifications = sig.get("classifications", {})
    class_drift = []
    for behavior in set(list(bl_classifications.keys()) + list(curr_classifications.keys())):
        bl_count = bl_classifications.get(behavior, 0)
        curr_count = curr_classifications.get(behavior, 0)
        if bl_count != curr_count:
            ratio = curr_count / max(bl_count, 1)
            class_drift.append({
                "behavior": behavior,
                "baseline": bl_count,
                "current": curr_count,
                "ratio": round(ratio, 2),
            })

    # Verdict drift
    bl_verdict = baseline.get("verdict", {})
    curr_verdict = sig.get("verdict", {})
    verdict_changed = bl_verdict.get("trust_label") != curr_verdict.get("trust_label")

    # Overall result
    is_sovereign = drifted == 0 and new_endpoints == 0 and removed_endpoints == 0

    result = {
        "sovereign": is_sovereign,
        "passed": passed,
        "drifted": drifted,
        "new_endpoints": new_endpoints,
        "removed_endpoints": removed_endpoints,
        "drift_details": drift_details,
        "class_drift": class_drift,
        "verdict_changed": verdict_changed,
    }

    # Write drift report
    write_drift_report(result, baseline, sig)

    # Console summary
    print(f"\n[BASELINE] Results: {passed} sovereign, {drifted} drifted, "
          f"{new_endpoints} new, {removed_endpoints} removed")

    if is_sovereign:
        print("[BASELINE] ✅ ALL MODULES MATCH PRIME BASELINE — SOVEREIGNTY CONFIRMED")
    else:
        print("[BASELINE] ❌ SOVEREIGNTY BREACH — baseline does not match current session")

    return result


# ═══════════════════════════════════════════════════════════════════
#  COMPARE TWO SIGNATURES
# ═══════════════════════════════════════════════════════════════════
def compare_signatures(sig_a_path, sig_b_path):
    """Compare two arbitrary session signatures."""
    sig_a = json.load(open(sig_a_path, "r"))
    sig_b = json.load(open(sig_b_path, "r"))

    eps_a = set(sig_a.get("endpoints", {}).keys())
    eps_b = set(sig_b.get("endpoints", {}).keys())

    similarity = jaccard_similarity(eps_a, eps_b)

    print(f"\n[COMPARE] Signature A: {sig_a_path}")
    print(f"[COMPARE] Signature B: {sig_b_path}")
    print(f"[COMPARE] Endpoint Jaccard similarity: {similarity:.2f}")
    print(f"[COMPARE] Endpoints only in A: {eps_a - eps_b or '(none)'}")
    print(f"[COMPARE] Endpoints only in B: {eps_b - eps_a or '(none)'}")
    print(f"[COMPARE] Shared endpoints: {eps_a & eps_b or '(none)'}")

    # Classification similarity
    class_a = tokenize(" ".join(sig_a.get("classifications", {}).keys()))
    class_b = tokenize(" ".join(sig_b.get("classifications", {}).keys()))
    class_sim = jaccard_similarity(class_a, class_b)
    print(f"[COMPARE] Classification similarity: {class_sim:.2f}")

    # Fingerprint match
    fp_a = sig_a.get("fingerprint", "?")
    fp_b = sig_b.get("fingerprint", "?")
    print(f"[COMPARE] Fingerprint match: {'✅ YES' if fp_a == fp_b else '❌ NO'}")
    print(f"          A: {fp_a}")
    print(f"          B: {fp_b}")

    return {
        "endpoint_similarity": similarity,
        "classification_similarity": class_sim,
        "fingerprint_match": fp_a == fp_b,
    }


# ═══════════════════════════════════════════════════════════════════
#  DRIFT REPORT
# ═══════════════════════════════════════════════════════════════════
def write_drift_report(result, baseline, sig):
    L = []
    w = L.append

    is_sov = result["sovereign"]
    icon = "✅" if is_sov else "❌"

    w(f"# {icon} Drift Detection Report")
    w(f"**Generated**: {datetime.datetime.now().isoformat()}")
    w(f"**Baseline**: {baseline.get('generatedAt', '?')}")
    w("")

    # Verdict
    w("---")
    w("")
    if is_sov:
        w("## ✅ SOVEREIGNTY CONFIRMED")
        w("")
        w("The current session matches the prime baseline. No behavioral drift detected.")
    else:
        w("## ❌ SOVEREIGNTY BREACH")
        w("")
        w("The current session does NOT match the prime baseline. Behavioral drift detected.")
    w("")

    # Summary
    w(f"| Metric | Value |")
    w(f"|--------|-------|")
    w(f"| Sovereign (unchanged) | {result['passed']} |")
    w(f"| Drifted | {result['drifted']} |")
    w(f"| New endpoints | {result['new_endpoints']} |")
    w(f"| Removed endpoints | {result['removed_endpoints']} |")
    w(f"| Verdict changed | {'⚠️ YES' if result['verdict_changed'] else '✅ No'} |")
    w("")

    # Drift details
    if result["drift_details"]:
        w("## 📋 Drift Details")
        w("")
        for d in result["drift_details"]:
            status_icon = {"DRIFTED": "❌", "NEW": "⚠️", "REMOVED": "🔴"}.get(d["status"], "·")
            w(f"### {status_icon} `{d['endpoint']}` — {d['status']}")
            if "changes" in d:
                for c in d["changes"]:
                    w(f"- {c}")
            if "message" in d:
                w(f"- {d['message']}")
            w("")

    # Classification drift
    if result["class_drift"]:
        w("## 📊 Classification Drift")
        w("")
        w("| Behavior | Baseline | Current | Ratio |")
        w("|----------|----------|---------|-------|")
        for c in result["class_drift"]:
            ratio_icon = "🔴" if c["ratio"] > 2 or c["ratio"] < 0.5 else "🟡" if c["ratio"] != 1.0 else "🟢"
            w(f"| {c['behavior']} | {c['baseline']} | {c['current']} | {ratio_icon} {c['ratio']}x |")
        w("")

    with open(DRIFT_REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(L))

    print(f"[BASELINE] Report: {DRIFT_REPORT}")


# ═══════════════════════════════════════════════════════════════════
#  CLI
# ═══════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    args = sys.argv[1:]

    if "--generate" in args:
        generate_baseline()
    elif "--verify" in args:
        result = verify_baseline()
        if result and not result["sovereign"]:
            sys.exit(1)
    elif "--compare" in args:
        idx = args.index("--compare")
        if len(args) > idx + 2:
            compare_signatures(args[idx + 1], args[idx + 2])
        else:
            print("Usage: python baseline.py --compare <sig_a.json> <sig_b.json>")
    else:
        print("Usage:")
        print("  python baseline.py --generate    # lock current session as baseline")
        print("  python baseline.py --verify      # compare current session to baseline")
        print("  python baseline.py --compare a.json b.json  # diff two signatures")
