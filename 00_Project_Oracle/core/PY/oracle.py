"""
THE ORACLE v7.0 — Product-Grade Causal Intelligence Engine

Observe → Prove → Conclude

  - Profile-driven configuration (.profile.json)
  - Forge verdict taxonomy: CLEAN / CONTAMINATED / HOSTILE
  - Sentinel sensory system (local event correlation)
  - Inline Shadow Run (causal validation)
  - Passive natural experiment detection (idle vs active)
  - Causal narrative generator
  - Deterministic verdict engine with consensus weighting
  - Conditional payload inspection (Phase 2 gate)
  - Evidence ledger (append-only forensic memory)
  - CausalGraph with integrity tracking
  - Escalation governor (OBSERVE → ANALYZE → EXPERIMENT → ESCALATE)
  - Self-health monitoring and rolling state compaction
  - Session keyframe detection
  - Deterministic state hashing

Usage:
  Live:    mitmweb -s oracle.py -p 8080
  Profile: Set ORACLE_PROFILE env var (default: antigravity_ide)
  
  Run sentinel.py in parallel for sensory input.

Forked from The Forge of Axiometry.
"""

import os
import sys
import json
import time
import datetime
import hashlib
import re
from collections import deque, Counter, defaultdict
from mitmproxy import http

# ─── CORE MODULES ─────────────────────────────────────────────────
from core.hashing import normalize_for_hash, calculate_state_hash
from core.ledger import EvidenceLedger
from core.causal_graph import CausalGraph, generate_explanation
from core.verdict import compute_consensus_verdict, phase2_recommendation
from core.purity import validate_claim, downgrade_claim_language
from core.baseline import compare_to_baseline, build_behavior_fingerprint
from core.health import OracleHealthMonitor
from core.keyframe import detect_keyframe
from core.clustering import burst_features, evidence_strength
from core.reports import build_session_bundle, render_session_report

# ─── RUNTIME MODULES ──────────────────────────────────────────────
from runtime.escalation import EscalationMetrics, compute_pressure, determine_mode
from runtime.rolling_state import RollingState
from runtime.snapshot import write_snapshot

# ─── CONFIG ───────────────────────────────────────────────────────
ORACLE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(os.path.dirname(ORACLE_DIR), "behavior_log")
os.makedirs(OUTPUT_DIR, exist_ok=True)

TIMELINE_FILE = os.path.join(OUTPUT_DIR, "timeline.jsonl")
REPORT_FILE = os.path.join(OUTPUT_DIR, "session_report.md")
ANOMALY_FILE = os.path.join(OUTPUT_DIR, "anomalies.jsonl")
VERDICT_FILE = os.path.join(OUTPUT_DIR, "verdicts.jsonl")
LEDGER_FILE = os.path.join(OUTPUT_DIR, "oracle_ledger.ndjson")
SIGNATURE_FILE = os.path.join(OUTPUT_DIR, "session_signature.json")
SENTINEL_FILE = os.path.join(OUTPUT_DIR, "sentinel_events.jsonl")


# ═══════════════════════════════════════════════════════════════════
#  PROFILE LOADER (forked from Forge)
# ═══════════════════════════════════════════════════════════════════
def load_profile(profile_name=None):
    """Load a .profile.json from the profiles/ directory."""
    if profile_name is None:
        profile_name = os.environ.get("ORACLE_PROFILE", "antigravity_ide")

    profile_path = os.path.join(ORACLE_DIR, "profiles", f"{profile_name}.profile.json")
    if not os.path.exists(profile_path):
        print(f"[ORACLE] ⚠️  Profile not found: {profile_path}, using defaults")
        return None

    with open(profile_path, "r") as f:
        profile = json.load(f)

    print(f"[ORACLE] Profile loaded: {profile.get('profileName', profile_name)}")
    return profile


# Load profile at import time
ACTIVE_PROFILE = load_profile()

# Extract thresholds from profile (with fallbacks)
_thresholds = (ACTIVE_PROFILE or {}).get("thresholds", {})
TRIGGER_WINDOW_MS = _thresholds.get("correlationWindowMs", 500)
TRIGGER_WINDOW_WIDE_MS = _thresholds.get("correlationWindowWideMs", 2000)


# ═══════════════════════════════════════════════════════════════════
#  BASELINE PATTERN LIBRARY (loaded from profile)
# ═══════════════════════════════════════════════════════════════════
def _load_burst_profiles(profile):
    """Convert profile burstProfiles to internal format."""
    if not profile:
        return {}
    raw = profile.get("burstProfiles", {})
    converted = {}
    for name, bp in raw.items():
        sig = {}
        if "burstSize" in bp: sig["burst_size"] = bp["burstSize"]
        if "burstSizeMin" in bp: sig["burst_size_min"] = bp["burstSizeMin"]
        if "endpoints" in bp: sig["endpoints"] = bp["endpoints"]
        if "trigger" in bp: sig["trigger"] = bp["trigger"]
        if "state" in bp: sig["state"] = bp["state"]
        if "payloadMinBytes" in bp: sig["payload_min_bytes"] = bp["payloadMinBytes"]
        if "intervalRange" in bp: sig["interval_range"] = bp["intervalRange"]
        if "intervalRegularity" in bp: sig["interval_regularity"] = bp["intervalRegularity"]
        if "periodRange" in bp: sig["period_range"] = bp["periodRange"]
        if "timeFromStartMax" in bp: sig["time_from_start_max"] = bp["timeFromStartMax"]
        converted[name] = {
            "description": bp.get("description", name),
            "signature": sig,
            "trust_bias": bp.get("trustBias", 0),
            "verdict": bp.get("verdict", "CONTAMINATED"),
        }
    return converted


BASELINE_PROFILES = _load_burst_profiles(ACTIVE_PROFILE)

# Jaccard similarity (forked from Forge RewriteWorker.js)
def tokenize(s):
    return set(t for t in re.split(r'[^a-z0-9]+', s.lower()) if len(t) > 1)

def jaccard_similarity(set_a, set_b):
    if not set_a and not set_b: return 1.0
    intersection = set_a & set_b
    union = set_a | set_b
    return len(intersection) / len(union) if union else 0.0


# ═══════════════════════════════════════════════════════════════════
#  SYSTEM STATE
# ═══════════════════════════════════════════════════════════════════
class State:
    STARTUP = "STARTUP"
    ACTIVE = "ACTIVE"
    IDLE = "IDLE"
    BACKGROUND = "BACKGROUND"
    MODEL_SYNC = "MODEL_SYNC"


# ═══════════════════════════════════════════════════════════════════
#  SENTINEL READER — reads local events for correlation
# ═══════════════════════════════════════════════════════════════════
class SentinelReader:
    """Reads events from The Sentinel's shared JSONL file."""

    def __init__(self):
        self.events = deque(maxlen=1000)
        self.last_read_pos = 0
        self.available = False

    def refresh(self):
        """Read new events from the sentinel file."""
        if not os.path.exists(SENTINEL_FILE):
            return

        self.available = True
        try:
            with open(SENTINEL_FILE, "r") as f:
                f.seek(self.last_read_pos)
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            event = json.loads(line)
                            self.events.append(event)
                        except json.JSONDecodeError:
                            pass
                self.last_read_pos = f.tell()
        except:
            pass

    def find_trigger(self, request_epoch, window_ms=TRIGGER_WINDOW_MS):
        """Find the most likely local event that triggered a network request."""
        if not self.events:
            return None

        window_sec = window_ms / 1000.0
        best = None
        best_delta = float('inf')

        for event in reversed(list(self.events)):
            delta = request_epoch - event.get("epoch", 0)
            if 0 < delta < window_sec and delta < best_delta:
                best = event
                best_delta = delta

        if best:
            return {
                "trigger_type": best["type"],
                "trigger_details": best.get("details", {}),
                "delta_ms": round(best_delta * 1000),
                "confidence": max(0.5, 1.0 - (best_delta / window_sec)),
            }
        return None

    def find_trigger_wide(self, request_epoch):
        """Wider search window for weaker correlations."""
        return self.find_trigger(request_epoch, TRIGGER_WINDOW_WIDE_MS)

    def get_recent_activity_summary(self, lookback_sec=30):
        """Summarize recent local activity."""
        now = time.time()
        recent = [e for e in self.events if now - e.get("epoch", 0) < lookback_sec]
        types = Counter(e["type"] for e in recent)
        return {
            "event_count": len(recent),
            "types": dict(types),
            "has_typing": types.get("KEY_PRESS", 0) > 0,
            "has_mouse": types.get("MOUSE_MOVE", 0) > 0,
            "is_idle": types.get("IDLE_START", 0) > 0 and types.get("IDLE_END", 0) == 0,
        }


# ═══════════════════════════════════════════════════════════════════
#  PAYLOAD CLASSIFIER
# ═══════════════════════════════════════════════════════════════════
def classify_payload(content_bytes):
    if content_bytes is None or len(content_bytes) == 0:
        return {"category": "empty", "size_bytes": 0, "size_label": "none", "hint": "none"}
    size = len(content_bytes)
    if size < 100: label = "metadata"
    elif size < 1024: label = "small_snippet"
    elif size < 10240: label = "medium_blob"
    elif size < 102400: label = "large_blob"
    else: label = "very_large_transfer"
    hint = "unknown"
    try:
        p = content_bytes[:20]
        if p.startswith(b'{') or p.startswith(b'['): hint = "json"
        elif p.startswith(b'\x00') or p.startswith(b'\x08'): hint = "protobuf"
        else:
            printable = sum(1 for b in content_bytes[:200] if 32 <= b <= 126)
            hint = "text" if printable / min(len(content_bytes), 200) > 0.8 else "binary"
    except: pass
    s = f"{size:,} bytes ({size/1024:.1f} KB)" if size >= 1024 else f"{size} bytes"
    return {"category": label, "size_bytes": size, "size_label": s, "hint": hint}


# ═══════════════════════════════════════════════════════════════════
#  THE ORACLE v7 — Product-Grade Causal Intelligence
# ═══════════════════════════════════════════════════════════════════
class Oracle:
    def __init__(self, profile=None):
        self.profile = profile or ACTIVE_PROFILE or {}
        thresholds = self.profile.get("thresholds", {})

        # Core
        self.first_request_time = None
        self.last_request_time = None
        self.startup_window = thresholds.get("startupWindowSec", 15.0)

        # State machine
        self.current_state = State.STARTUP
        self.state_entered_at = time.time()
        self.state_history = []
        self.idle_threshold = thresholds.get("idleThresholdSec", 30.0)

        # Events & endpoints
        self.events = []
        self.request_times = deque(maxlen=500)
        self.endpoint_times = defaultdict(list)
        self.total_requests = 0
        self.total_bytes_out = 0
        self.total_bytes_in = 0

        # Bursts (groups of rapid requests)
        self.bursts = []
        self.current_burst = []
        self.burst_gap = thresholds.get("burstGapSec", 5.0)

        # Silence
        self.silence_periods = []
        self.last_activity_time = None
        self.session_start = time.time()

        # Patterns & anomalies
        self.sequence_buffer = deque(maxlen=50)
        self.pattern_counts = Counter()
        self.detected_patterns = []
        self.anomalies = []
        self.known_endpoints = set()

        # Causal chains (v7: backed by CausalGraph)
        self.causal_graph = CausalGraph()
        self.pending_flows = {}
        self.response_times = []

        # Classifications
        self.classifications = Counter()

        # Sensory system (Sentinel is Oracle's eyes and ears)
        self.sentinel = SentinelReader()

        # Causal intelligence cache (recomputed on demand)
        self._shadow_cache = None
        self._experiment_cache = None
        self._narrative_cache = None

        # Trust signals
        self.trust_signals = {
            "idle_requests": 0,
            "action_requests": 0,
            "triggered_requests": 0,
            "untriggered_requests": 0,
            "large_idle_payloads": 0,
            "dogfood_requests": 0,
            "throttle_responses": 0,   # 429/503 "too busy" responses
        }

        # Baseline matches
        self.baseline_matches = []

        # v7: Core subsystems
        self.ledger = EvidenceLedger(LEDGER_FILE)
        self.health = OracleHealthMonitor()
        self.rolling = RollingState()
        self._escalation_mode = "OBSERVE"
        self._last_metrics_snapshot = {}
        self._keyframes = []

    # ─── STATE ────────────────────────────────────────────────────
    def _update_state(self, path, tsl):
        now = time.time()
        old = self.current_state
        if self.first_request_time and (now - self.first_request_time) < self.startup_window:
            new = State.STARTUP
        elif "fetchAvailableModels" in path:
            new = State.MODEL_SYNC
        elif tsl > self.idle_threshold:
            new = State.IDLE
        elif tsl < 2.0:
            new = State.ACTIVE
        else:
            new = State.BACKGROUND
        if new != old:
            self.state_history.append({
                "state": old,
                "duration": round(now - self.state_entered_at, 1),
                "ended": datetime.datetime.now().isoformat()
            })
            self.current_state = new
            self.state_entered_at = now
        return new

    # ─── SILENCE ──────────────────────────────────────────────────
    def _track_silence(self, now):
        if self.last_activity_time is not None:
            gap = now - self.last_activity_time
            if gap > self.idle_threshold:
                self.silence_periods.append({
                    "start": datetime.datetime.fromtimestamp(self.last_activity_time).strftime("%H:%M:%S"),
                    "end": datetime.datetime.fromtimestamp(now).strftime("%H:%M:%S"),
                    "duration_sec": round(gap, 1),
                })
        self.last_activity_time = now

    # ─── BURST TRACKING ──────────────────────────────────────────
    def _track_burst(self, event):
        now = time.time()
        if self.current_burst:
            last_in_burst = self.current_burst[-1]["_epoch"]
            if now - last_in_burst > self.burst_gap:
                # Close current burst
                self._close_burst()
                self.current_burst = []
        event["_epoch"] = now
        self.current_burst.append(event)

    def _close_burst(self):
        if len(self.current_burst) < 1:
            return
        burst = {
            "id": len(self.bursts) + 1,
            "size": len(self.current_burst),
            "start": self.current_burst[0]["timestamp"],
            "endpoints": [e["path"] for e in self.current_burst],
            "total_bytes": sum(e["payload"]["size_bytes"] for e in self.current_burst),
            "state": self.current_burst[0]["state"],
            "trigger": None,
            "baseline_match": None,
        }

        # ─── Trigger correlation ──────────────────────────────────
        first_epoch = self.current_burst[0]["_epoch"]
        trigger = self.sentinel.find_trigger(first_epoch)
        if not trigger:
            trigger = self.sentinel.find_trigger_wide(first_epoch)

        burst["_first_epoch"] = first_epoch

        if trigger:
            burst["trigger"] = trigger
            self.trust_signals["triggered_requests"] += len(self.current_burst)
            # v7: Update causal graph
            self.causal_graph.update(
                cause=trigger["trigger_type"],
                effect="network_burst",
                strength=trigger.get("confidence", 0.5),
            )
            self.ledger.append("trigger_correlated", {
                "burst_id": burst["id"],
                "trigger_type": trigger["trigger_type"],
                "delta_ms": trigger.get("delta_ms"),
                "confidence": trigger.get("confidence", 0.0),
            })
        else:
            if self.sentinel.available:
                # Sentinel is running but found no trigger — this is an untriggered burst
                burst["trigger"] = {
                    "trigger_type": "NONE_DETECTED",
                    "delta_ms": None,
                    "confidence": 0.0,
                }
                self.trust_signals["untriggered_requests"] += len(self.current_burst)

        # ─── Baseline matching ────────────────────────────────────
        burst["baseline_match"] = self._match_baseline(burst)

        # ─── v7 Chunk 3: Feature extraction + evidence strength ───
        burst["_features"] = burst_features(burst)
        trigger_found = burst["trigger"] is not None and burst["trigger"]["trigger_type"] != "NONE_DETECTED"
        burst["_evidence_strength"] = evidence_strength(
            trigger_found=trigger_found,
            trigger_delta_ms=burst["trigger"]["delta_ms"] if burst.get("trigger") else None,
            cluster_match=False,  # cluster assignment comes later
            baseline_match=burst["baseline_match"]["similarity"] if burst.get("baseline_match") else 0.0,
            anomaly_count=0,  # per-burst anomaly count (future)
        )

        self.bursts.append(burst)
        self.rolling.add_burst(burst)

        # v7: Log burst detection
        self.ledger.append("burst_detected", {
            "burst_id": burst["id"],
            "size": burst["size"],
            "state": burst["state"],
            "triggered": trigger_found,
            "evidence_strength": burst["_evidence_strength"],
        })

    def _match_baseline(self, burst):
        """Compare burst against known baseline profiles."""
        best_match = None
        best_score = 0

        for name, profile in BASELINE_PROFILES.items():
            sig = profile["signature"]
            score = 0
            checks = 0

            # Burst size
            if "burst_size" in sig:
                checks += 1
                if burst["size"] == sig["burst_size"]:
                    score += 1
            if "burst_size_min" in sig:
                checks += 1
                if burst["size"] >= sig["burst_size_min"]:
                    score += 1

            # Endpoints
            if "endpoints" in sig:
                checks += 1
                burst_eps = [p.split(":")[-1] for p in burst["endpoints"]]
                if all(ep in " ".join(burst_eps) for ep in sig["endpoints"]):
                    score += 1

            # Trigger type
            if "trigger" in sig:
                checks += 1
                if sig["trigger"] == "user_action" and burst["trigger"] and burst["trigger"]["trigger_type"] != "NONE_DETECTED":
                    score += 1
                elif sig["trigger"] == "timer" and (not burst["trigger"] or burst["trigger"]["trigger_type"] == "NONE_DETECTED"):
                    score += 1
                elif sig["trigger"] == "none" and (not burst["trigger"] or burst["trigger"]["trigger_type"] == "NONE_DETECTED"):
                    score += 1

            # State
            if "state" in sig:
                checks += 1
                if burst["state"] == sig["state"]:
                    score += 1

            # Similarity
            if checks > 0:
                similarity = round(score / checks, 2)
                if similarity > best_score:
                    best_score = similarity
                    best_match = {
                        "profile": name,
                        "description": profile["description"],
                        "similarity": similarity,
                        "trust_bias": profile["trust_bias"],
                    }

        return best_match

    # ─── CONFIDENCE ───────────────────────────────────────────────
    def _confidence(self, behavior, path, tsl):
        score = 0.5
        reasons = []
        if behavior == "idle_polling":
            times = self.endpoint_times.get(path, [])
            if len(times) >= 3:
                intervals = [times[i]-times[i-1] for i in range(1, len(times))]
                avg = sum(intervals)/len(intervals)
                var = sum((i-avg)**2 for i in intervals)/len(intervals)
                if var < 5: score, r = 0.95, f"regular: avg {avg:.0f}s, var {var:.1f}"
                elif var < 25: score, r = 0.80, f"semi-regular: var {var:.1f}"
                else: score, r = 0.55, f"irregular: var {var:.1f}"
                reasons.append(r)
        elif behavior == "startup_burst": score = 0.98; reasons.append("startup window")
        elif behavior == "triggered_on_activity":
            if tsl < 0.5: score = 0.92; reasons.append(f"rapid: {tsl*1000:.0f}ms")
            elif tsl < 2: score = 0.75; reasons.append(f"{tsl:.1f}s gap")
            else: score = 0.50; reasons.append("ambiguous timing")
        elif behavior == "metrics_upload": score = 0.97; reasons.append("explicit metrics endpoint")
        elif behavior == "model_check": score = 0.95; reasons.append("explicit model endpoint")
        else: score = 0.30; reasons.append("weak signal")
        return {"score": round(score, 2), "label": "HIGH" if score >= 0.8 else "MED" if score >= 0.6 else "LOW", "reasons": reasons}

    # ─── ANOMALIES ────────────────────────────────────────────────
    def _check_anomalies(self, event):
        anomalies = []
        path = event["path"]
        if self.current_state == State.IDLE and "loadCodeAssist" in path:
            anomalies.append({"rule": "IDLE_REQUEST", "severity": "WARNING", "message": "loadCodeAssist during IDLE"})
            self.trust_signals["idle_requests"] += 1
        if path not in self.known_endpoints and self.total_requests > 5:
            anomalies.append({"rule": "NEW_ENDPOINT", "severity": "INFO", "message": f"New: {path}"})
        self.known_endpoints.add(path)
        if self.current_state == State.IDLE and event["payload"]["size_bytes"] > 5000:
            anomalies.append({"rule": "LARGE_IDLE_PAYLOAD", "severity": "CRITICAL", "message": f"Large idle payload: {event['payload']['size_label']}"})
            self.trust_signals["large_idle_payloads"] += 1
        if event["is_daily"]:
            anomalies.append({"rule": "DOGFOOD", "severity": "INFO", "message": "Daily/dogfood endpoint"})
            self.trust_signals["dogfood_requests"] += 1
        return anomalies

    # ─── CLASSIFY ─────────────────────────────────────────────────
    def classify(self, flow):
        now = time.time()
        path = flow.request.path
        host = flow.request.pretty_host
        method = flow.request.method

        if self.first_request_time is None:
            self.first_request_time = now

        tss = now - self.first_request_time
        tsl = (now - self.last_request_time) if self.last_request_time else 0

        self.endpoint_times[path].append(now)
        self.last_request_time = now
        self.request_times.append(now)
        self.total_requests += 1

        # Refresh sentinel events
        self.sentinel.refresh()

        self._track_silence(now)
        payload = classify_payload(flow.request.content)
        self.total_bytes_out += payload["size_bytes"]
        state = self._update_state(path, tsl)

        # Classify behavior
        if "loadCodeAssist" in path:
            if tss < self.startup_window: behavior, meaning = "startup_burst", "Initialization"
            elif self._is_regular(path): behavior, meaning = "idle_polling", "Scheduled heartbeat"
            else:
                behavior, meaning = "triggered_on_activity", "Possibly user-triggered"
                self.trust_signals["action_requests"] += 1
        elif "fetchAvailableModels" in path: behavior, meaning = "model_check", "Model availability"
        elif "recordCodeAssistMetrics" in path: behavior, meaning = "metrics_upload", "Usage metrics"
        elif "auth" in path.lower() or "token" in path.lower(): behavior, meaning = "auth_refresh", "Token refresh"
        elif tss < self.startup_window: behavior, meaning = "startup_burst", "Startup window"
        elif tsl < 2.0:
            behavior, meaning = "triggered_on_activity", "Rapid follow-up"
            self.trust_signals["action_requests"] += 1
        elif self._is_regular(path): behavior, meaning = "idle_polling", "Regular interval"
        else: behavior, meaning = "unknown", "Unclassified"

        self.classifications[behavior] += 1
        confidence = self._confidence(behavior, path, tsl)

        # Look for local trigger
        local_trigger = self.sentinel.find_trigger(now)
        local_context = self.sentinel.get_recent_activity_summary()

        event = {
            "timestamp": datetime.datetime.now().isoformat(),
            "n": self.total_requests,
            "state": state,
            "behavior": behavior,
            "meaning": meaning,
            "confidence": confidence,
            "method": method,
            "host": host,
            "path": path,
            "payload": payload,
            "timing": {"since_start": round(tss,1), "since_last": round(tsl,3), "since_last_ms": round(tsl*1000)},
            "is_daily": "daily-" in host,
            "local_trigger": local_trigger,
            "local_context": local_context,
        }

        anomalies = self._check_anomalies(event)
        if anomalies:
            event["anomalies"] = anomalies
            self.anomalies.extend(anomalies)
            for a in anomalies:
                a["timestamp"] = event["timestamp"]
                with open(ANOMALY_FILE, "a") as f:
                    f.write(json.dumps(a) + "\n")

        self._track_burst(event)
        self.pending_flows[id(flow)] = event
        self.events.append(event)
        return event

    def track_response(self, flow):
        if flow.response and flow.response.content:
            self.total_bytes_in += len(flow.response.content)
        req = self.pending_flows.pop(id(flow), None)
        if req and flow.response:
            status = flow.response.status_code
            try: rt = round((flow.response.timestamp_end - flow.request.timestamp_start) * 1000)
            except: rt = 0

            # Throttle detection — "server too busy" pattern
            # 429 = rate limited, 503 = service unavailable
            if status in (429, 503):
                self.trust_signals["throttle_responses"] += 1
                # Check if this correlates with active coding
                activity = self.sentinel.get_recent_activity_summary(lookback_sec=10)
                self.anomalies.append({
                    "rule": "THROTTLE_DETECTED",
                    "severity": "WARNING",
                    "message": f"Backend returned {status} during {'active coding' if activity.get('has_typing') else 'session'}. "
                               f"Throttle #{self.trust_signals['throttle_responses']}.",
                    "timestamp": datetime.datetime.now().isoformat(),
                    "local_activity": activity,
                })

            self.causal_chains.append({
                "cause": req["behavior"], "path": req["path"],
                "status": status,
                "response": classify_payload(flow.response.content),
                "round_trip_ms": rt,
                "throttled": status in (429, 503),
            })
            self.response_times.append(rt)

    def _is_regular(self, path):
        times = self.endpoint_times.get(path, [])
        if len(times) < 3: return False
        intervals = [times[i]-times[i-1] for i in range(1, len(times))]
        avg = sum(intervals)/len(intervals)
        return all(abs(i - avg) < 10 for i in intervals)

    # ═══════════════════════════════════════════════════════════════
    #  INLINE SHADOW RUN — Causal Validation
    #  (was: separate shadow.py — now runs automatically)
    # ═══════════════════════════════════════════════════════════════
    def run_inline_shadow(self):
        """Run causal elimination against accumulated bursts.
        Removes each event type and measures explanation drop."""
        if len(self.bursts) < 2:
            return None

        local_events = list(self.sentinel.events)
        if not local_events:
            return None

        window_sec = TRIGGER_WINDOW_MS / 1000.0
        wide_sec = TRIGGER_WINDOW_WIDE_MS / 1000.0
        local_types = list(set(e.get("type", "?") for e in local_events))

        def _find_trigger(burst, events, window=window_sec):
            burst_epoch = burst[0].get("_epoch", 0) if isinstance(burst[0], dict) else 0
            for ev in reversed(events):
                delta = burst_epoch - ev.get("epoch", 0)
                if 0 < delta < window:
                    return ev
            return None

        # Baseline: all events
        baseline_explained = 0
        for burst_data in self.bursts:
            burst_epoch = burst_data.get("_first_epoch", 0)
            found = False
            for ev in reversed(local_events):
                delta = burst_epoch - ev.get("epoch", 0)
                if 0 < delta < wide_sec:
                    found = True
                    break
            if found:
                baseline_explained += 1

        total = len(self.bursts)
        baseline_rate = round(baseline_explained / max(total, 1) * 100, 1)

        # Per-type removal
        removals = {}
        for remove_type in local_types:
            filtered = [e for e in local_events if e.get("type") != remove_type]
            explained = 0
            for burst_data in self.bursts:
                burst_epoch = burst_data.get("_first_epoch", 0)
                found = False
                for ev in reversed(filtered):
                    delta = burst_epoch - ev.get("epoch", 0)
                    if 0 < delta < wide_sec:
                        found = True
                        break
                if found:
                    explained += 1
            rate = round(explained / max(total, 1) * 100, 1)
            drop = round(baseline_rate - rate, 1)
            removals[remove_type] = {
                "rate": rate,
                "drop": drop,
                "explained": explained,
            }

        # Rank by causal importance
        importance = sorted(removals.items(), key=lambda x: -x[1]["drop"])

        result = {
            "total_bursts": total,
            "baseline_explained": baseline_explained,
            "baseline_rate": baseline_rate,
            "removals": removals,
            "importance": importance,
            "top_predictor": importance[0][0] if importance and importance[0][1]["drop"] > 0 else None,
        }
        self._shadow_cache = result
        return result

    # ═══════════════════════════════════════════════════════════════
    #  NATURAL EXPERIMENT — Passive idle vs active comparison
    #  (was: separate experiment.py — now auto-detected)
    # ═══════════════════════════════════════════════════════════════
    def detect_natural_experiments(self):
        """Finds natural idle and active windows, compares network activity."""
        if not self.sentinel.available:
            return None

        # Find idle windows from silence periods
        idle_windows = []
        for sp in self.silence_periods:
            start_str = sp.get("start", "")
            end_str = sp.get("end", "")
            dur = sp.get("duration_sec", 0)
            if dur > 10:
                idle_windows.append({"duration": dur, "label": f"{start_str}—{end_str}"})

        # Find active windows from Sentinel KEY_PRESS clusters
        active_windows = []
        key_events = [e for e in self.sentinel.events if e.get("type") == "KEY_PRESS"]
        if key_events:
            # Cluster key events into windows (gap > 5s = new window)
            cluster_start = key_events[0].get("epoch", 0)
            cluster_end = cluster_start
            for ke in key_events[1:]:
                ep = ke.get("epoch", 0)
                if ep - cluster_end > 5.0:
                    dur = cluster_end - cluster_start
                    if dur > 2.0:
                        active_windows.append({"start": cluster_start, "end": cluster_end, "duration": dur})
                    cluster_start = ep
                cluster_end = ep
            dur = cluster_end - cluster_start
            if dur > 2.0:
                active_windows.append({"start": cluster_start, "end": cluster_end, "duration": dur})

        # Count requests during idle vs active
        idle_requests = 0
        idle_bytes = 0
        for sp in self.silence_periods:
            if sp.get("duration_sec", 0) > 10:
                idle_requests += self.trust_signals["idle_requests"]

        active_requests = self.trust_signals["action_requests"]
        active_bursts = sum(1 for b in self.bursts if b.get("trigger") and b["trigger"].get("trigger_type") != "NONE_DETECTED")

        total_idle_duration = sum(sp.get("duration_sec", 0) for sp in self.silence_periods if sp.get("duration_sec", 0) > 10)
        total_active_duration = sum(aw.get("duration", 0) for aw in active_windows)

        # Inference
        if idle_requests == 0 and active_requests > 0:
            inference = "strongly action-driven"
        elif idle_requests > 0 and active_requests > idle_requests * 3:
            inference = "primarily action-driven"
        elif idle_requests > 0 and active_requests > idle_requests:
            inference = "mixed — both action and autonomous"
        elif idle_requests > active_requests:
            inference = "primarily autonomous"
        else:
            inference = "insufficient data"

        result = {
            "idle_windows": len(idle_windows),
            "active_windows": len(active_windows),
            "idle_requests": idle_requests,
            "active_requests": active_requests,
            "active_bursts": active_bursts,
            "idle_duration": round(total_idle_duration, 1),
            "active_duration": round(total_active_duration, 1),
            "idle_bytes": idle_bytes,
            "inference": inference,
        }
        self._experiment_cache = result
        return result

    # ═══════════════════════════════════════════════════════════════
    #  CAUSAL NARRATIVE — Plain English story of causation
    # ═══════════════════════════════════════════════════════════════
    def build_causal_narrative(self):
        """Generate a numbered plain-English causal chain."""
        shadow = self._shadow_cache or self.run_inline_shadow()
        experiment = self._experiment_cache or self.detect_natural_experiments()
        total = max(self.total_requests, 1)
        steps = []

        # Step 1: User activity detected?
        if self.sentinel.available:
            key_count = sum(1 for e in self.sentinel.events if e.get("type") == "KEY_PRESS")
            mouse_count = sum(1 for e in self.sentinel.events if e.get("type") == "MOUSE_MOVE")
            if key_count > 0:
                steps.append(f"User typed → {key_count} KEY_PRESS events detected")
            if mouse_count > 0:
                steps.append(f"User moved mouse → {mouse_count} MOUSE_MOVE events detected")

        # Step 2: Timing correlation
        if self.sentinel.available:
            trig_pct = round(self.trust_signals["triggered_requests"] / total * 100)
            if trig_pct > 0:
                # Find median trigger delta
                deltas = []
                for b in self.bursts:
                    if b.get("trigger") and b["trigger"].get("delta_ms"):
                        deltas.append(b["trigger"]["delta_ms"])
                if deltas:
                    deltas.sort()
                    median_delta = deltas[len(deltas)//2]
                    steps.append(f"Within {median_delta}ms → network bursts occurred ({trig_pct}% correlated)")

        # Step 3: Shadow run result
        if shadow:
            top = shadow.get("top_predictor")
            if top and shadow["removals"][top]["drop"] > 0:
                drop = shadow["removals"][top]["drop"]
                steps.append(f"Removing {top} events breaks explanation for {drop}% of bursts")
            steps.append(f"Causal validation: {shadow['baseline_rate']}% of bursts explained by local events")

        # Step 4: Idle contrast
        if experiment:
            if experiment["idle_requests"] == 0 and experiment["idle_duration"] > 0:
                mins = round(experiment["idle_duration"] / 60, 1)
                steps.append(f"During idle periods (no input for {mins}+ min), no bursts occurred")
            elif experiment["idle_requests"] > 0:
                steps.append(f"During idle: {experiment['idle_requests']} requests detected (autonomous behavior)")

        # Step 5: Periodic pattern?
        has_periodic = self.classifications.get("idle_polling", 0) > 0
        if has_periodic:
            steps.append(f"Periodic heartbeat detected ({self.classifications['idle_polling']} events) — timer-driven component exists")
        else:
            steps.append("No periodic interval detected across endpoints")

        # Conclusion
        if shadow and experiment:
            if shadow["baseline_rate"] > 80 and experiment["inference"] in ("strongly action-driven", "primarily action-driven"):
                conclusion = "Network behavior is causally driven by user interaction, not autonomous polling."
            elif shadow["baseline_rate"] > 50:
                conclusion = "Network behavior is partially user-driven with some autonomous components."
            else:
                conclusion = "Network behavior shows significant autonomous activity independent of user actions."
        else:
            conclusion = "Insufficient data for causal determination. Run Sentinel alongside Oracle."

        narrative = {
            "steps": steps,
            "conclusion": conclusion,
        }
        self._narrative_cache = narrative
        return narrative

    # ═══════════════════════════════════════════════════════════════
    #  CONDITIONAL PAYLOAD INSPECTION
    # ═══════════════════════════════════════════════════════════════
    def should_inspect_payloads(self):
        """Payload inspection is NOT required unless specific conditions fail."""
        shadow = self._shadow_cache or self.run_inline_shadow()
        experiment = self._experiment_cache or self.detect_natural_experiments()

        reasons = []

        if shadow and shadow["baseline_rate"] < 80:
            reasons.append(f"unexplained bursts: {round(100 - shadow['baseline_rate'])}%")

        if experiment and experiment["idle_requests"] > 0:
            reasons.append(f"idle activity: {experiment['idle_requests']} requests during silence")

        if self.trust_signals["large_idle_payloads"] > 0:
            reasons.append(f"large idle payloads: {self.trust_signals['large_idle_payloads']}")

        unknown_eps = [ep for ep in self.known_endpoints
                       if not any(k in ep for k in ["loadCodeAssist", "fetchAvailableModels",
                                                    "recordCodeAssistMetrics", "auth", "token"])]
        if unknown_eps:
            reasons.append(f"unknown endpoints: {', '.join(unknown_eps[:3])}")

        if self.trust_signals["throttle_responses"] > 5:
            reasons.append(f"excessive throttles: {self.trust_signals['throttle_responses']} responses")

        return {
            "required": len(reasons) > 0,
            "reasons": reasons,
            "recommendation": "REQUIRED" if len(reasons) >= 3 else "OPTIONAL" if reasons else "NOT NEEDED",
        }

    # ═══════════════════════════════════════════════════════════════
    #  CONSENSUS TRUST (v7: weighted multi-signal)
    # ═══════════════════════════════════════════════════════════════
    def compute_trust(self):
        """Consensus verdict from multiple normalized signals."""
        total = max(self.total_requests, 1)

        # Normalize all signals to 0.0–1.0 (higher = more trustworthy)
        trig_r = self.trust_signals["triggered_requests"] / total if self.sentinel.available else 0.5
        idle_r = self.trust_signals["idle_requests"] / total
        anomaly_r = len(self.anomalies) / max(total, 1)

        # Endpoint familiarity
        known_patterns = ["loadCodeAssist", "fetchAvailableModels", "recordCodeAssistMetrics", "auth", "token"]
        known_count = sum(1 for ep in self.known_endpoints if any(k in ep for k in known_patterns))
        ep_fam = known_count / max(len(self.known_endpoints), 1)

        # Baseline match average
        matched = [b for b in self.bursts if b.get("baseline_match") and b["baseline_match"]["similarity"] > 0.5]
        baseline_avg = sum(b["baseline_match"]["similarity"] for b in matched) / max(len(matched), 1) if matched else 0.0

        # Shadow validation
        shadow_rate = (self._shadow_cache["baseline_rate"] / 100.0) if self._shadow_cache else 0.5

        signals = {
            "trigger_correlation": trig_r,
            "idle_silence": 1.0 - idle_r,         # invert: less idle = more trust
            "regularity_penalty": 1.0 - min(anomaly_r, 1.0),  # invert: fewer anomalies = more trust
            "anomaly_penalty": 1.0 - min(anomaly_r, 1.0),
            "endpoint_familiarity": ep_fam,
            "baseline_match": max(baseline_avg, shadow_rate),
        }

        consensus = compute_consensus_verdict(signals)

        # Build reasons for report
        reasons = []
        for sig_name, sig_val in signals.items():
            if sig_val >= 0.8:
                reasons.append(f"strong {sig_name} ({sig_val:.2f})")
            elif sig_val < 0.4:
                reasons.append(f"weak {sig_name} ({sig_val:.2f})")

        if not self.trust_signals["idle_requests"]:
            reasons.append("clean idle — no requests during silence")

        return {
            "score": consensus["score"],
            "label": consensus["label"],
            "reasons": reasons,
            "signals": signals,
            "consensus_label": consensus["label"],
        }

    # ═══════════════════════════════════════════════════════════════
    #  VERDICT ENGINE v7 — Deterministic (Observe → Prove → Conclude)
    # ═══════════════════════════════════════════════════════════════
    def compute_verdict(self):
        # Run causal engines first
        shadow = self.run_inline_shadow()
        experiment = self.detect_natural_experiments()
        narrative = self.build_causal_narrative()

        trust = self.compute_trust()
        total = max(self.total_requests, 1)

        # Gather evidence
        evidence = []

        if self.sentinel.available:
            trig_pct = round(self.trust_signals["triggered_requests"] / total * 100)
            evidence.append(f"{trig_pct}% of bursts correlated with local user events within {TRIGGER_WINDOW_MS}ms")

        idle_pct = round(self.trust_signals["idle_requests"] / total * 100)
        evidence.append(f"{idle_pct}% of requests occurred during detected idle periods")
        evidence.append(f"{self.trust_signals['large_idle_payloads']} large transfers during idle")

        if self.silence_periods:
            total_silence = sum(s["duration_sec"] for s in self.silence_periods)
            session_dur = max(time.time() - self.session_start, 1)
            silence_pct = round(total_silence / session_dur * 100)
            longest = max(s["duration_sec"] for s in self.silence_periods)
            evidence.append(f"{silence_pct}% of session time had no target traffic")
            evidence.append(f"longest silence: {longest:.0f}s ({longest/60:.1f} min)")

        if shadow:
            evidence.append(f"shadow validation: {shadow['baseline_rate']}% of bursts explained")
        if experiment:
            evidence.append(f"natural experiment: {experiment['inference']}")

        evidence.append(f"{len(self.anomalies)} anomalies detected")
        evidence.append(f"{self.trust_signals['dogfood_requests']} requests to dogfood/daily backend")

        # ─── DETERMINISTIC VERDICT CONDITIONS ─────────────────────
        conditions = {
            "idle_clean": self.trust_signals["idle_requests"] == 0,
            "burst_explained": (shadow["baseline_rate"] > 80) if shadow else False,
            "no_large_idle": self.trust_signals["large_idle_payloads"] == 0,
            "no_throttle_storm": self.trust_signals["throttle_responses"] < 10,
            "inference_clean": experiment["inference"] in ("strongly action-driven", "primarily action-driven") if experiment else False,
        }

        passed = sum(1 for v in conditions.values() if v)
        total_conds = len(conditions)

        if passed == total_conds:
            verdict_class = "CLEAN"
            verdict_desc = "INTERACTIVE — All causal conditions satisfied"
            confidence = "HIGH"
        elif passed >= total_conds - 1:
            verdict_class = "CLEAN"
            failed = [k for k, v in conditions.items() if not v]
            verdict_desc = f"INTERACTIVE — {total_conds - 1}/{total_conds} conditions met (minor: {', '.join(failed)})"
            confidence = "HIGH"
        elif passed >= total_conds - 2:
            verdict_class = "CONTAMINATED"
            failed = [k for k, v in conditions.items() if not v]
            verdict_desc = f"MIXED — {passed}/{total_conds} conditions met (failed: {', '.join(failed)})"
            confidence = "MEDIUM"
        else:
            verdict_class = "HOSTILE"
            failed = [k for k, v in conditions.items() if not v]
            verdict_desc = f"AUTONOMOUS — Only {passed}/{total_conds} conditions met (failed: {', '.join(failed)})"
            confidence = "LOW"

        verdict = f"{verdict_class} — {verdict_desc}"

        # ─── v7: CLAIM VALIDATION GATE ────────────────────────────
        # Prevent strong claims on weak evidence
        matched_baselines = [b for b in self.bursts if b.get("baseline_match") and b["baseline_match"]["similarity"] > 0.5]
        baseline_avg = sum(b["baseline_match"]["similarity"] for b in matched_baselines) / max(len(matched_baselines), 1) if matched_baselines else 0.0
        signal_values = list(trust.get("signals", {}).values())
        variance = max(signal_values) - min(signal_values) if len(signal_values) >= 2 else 0.0

        claim_check = validate_claim(
            evidence_count=len(evidence),
            confidence=trust["score"],
            variance=variance,
            baseline_match=baseline_avg,
        )

        # If claim is invalid, soften language (Rule 5: single source of truth)
        unexplained_ratio = 1.0 - (shadow["baseline_rate"] / 100.0) if shadow else 0.5
        claim_language = downgrade_claim_language(
            confidence=trust["score"],
            evidence_count=len(evidence),
            baseline_match=baseline_avg,
            unexplained_ratio=unexplained_ratio,
        )

        # ─── PURITY VALIDATION ────────────────────────────────────
        purity_violations = []

        if verdict_class == "CLEAN":
            critical = [a for a in self.anomalies if a.get("severity") == "CRITICAL"]
            if critical:
                purity_violations.append(f"CLEAN contradicted by {len(critical)} CRITICAL anomalies")
            if idle_pct > 30:
                purity_violations.append(f"CLEAN contradicted by {idle_pct}% idle ratio")
            if self.trust_signals["large_idle_payloads"] > 0:
                purity_violations.append(f"CLEAN contradicted by {self.trust_signals['large_idle_payloads']} large idle payloads")
            if not claim_check["valid"]:
                purity_violations.append(f"CLEAN claim failed validation: {', '.join(claim_check['issues'])}")

        if verdict_class == "CONTAMINATED" and self.trust_signals["large_idle_payloads"] > 3:
            purity_violations.append(f"CONTAMINATED understates {self.trust_signals['large_idle_payloads']} large idle payloads")

        purity_status = "PURE" if not purity_violations else "PURITY_FAIL"

        if purity_violations:
            if verdict_class == "CLEAN":
                verdict_class = "CONTAMINATED"
                verdict = f"CONTAMINATED — Downgraded from CLEAN (purity check failed)"
                confidence = "MEDIUM"
            elif verdict_class == "CONTAMINATED" and len(purity_violations) > 1:
                verdict_class = "HOSTILE"
                verdict = f"HOSTILE — Escalated from CONTAMINATED (purity check failed)"
                confidence = "LOW"

        # ─── v7: ESCALATION GOVERNOR ──────────────────────────────
        unknown_eps = [ep for ep in self.known_endpoints
                       if not any(k in ep for k in ["loadCodeAssist", "fetchAvailableModels",
                                                    "recordCodeAssistMetrics", "auth", "token"])]
        unexplained_ratio = 1.0 - (shadow["baseline_rate"] / 100.0) if shadow else 0.5

        esc_metrics = EscalationMetrics(
            unexplained_ratio=unexplained_ratio,
            idle_activity_ratio=self.trust_signals["idle_requests"] / max(total, 1),
            anomaly_ratio=len(self.anomalies) / max(total, 1),
            unknown_endpoint_ratio=len(unknown_eps) / max(len(self.known_endpoints), 1),
            large_idle_payloads=self.trust_signals["large_idle_payloads"],
        )
        pressure = compute_pressure(esc_metrics)
        mode = determine_mode(pressure)
        self._escalation_mode = mode

        # ─── v7: PHASE 2 RECOMMENDATION ───────────────────────────
        payload_check = phase2_recommendation(
            unexplained_ratio=unexplained_ratio,
            idle_request_count=self.trust_signals["idle_requests"],
            large_idle_payloads=self.trust_signals["large_idle_payloads"],
            unknown_endpoints=len(unknown_eps),
            baseline_match=baseline_avg,
        )

        # ─── v7: KEYFRAME DETECTION ───────────────────────────────
        current_metrics = {
            "unexplained_ratio": unexplained_ratio,
            "idle_ratio": self.trust_signals["idle_requests"] / max(total, 1),
            "anomaly_density": len(self.anomalies) / max(total, 1),
            "trigger_correlation": self.trust_signals["triggered_requests"] / max(total, 1),
            "trust_score": trust["score"],
        }
        if self._last_metrics_snapshot:
            kf = detect_keyframe(self._last_metrics_snapshot, current_metrics)
            if kf["is_keyframe"]:
                self._keyframes.append(kf)
                self.ledger.append("keyframe_detected", kf)
        self._last_metrics_snapshot = current_metrics

        # ─── v7: HEALTH CHECK ─────────────────────────────────────
        health = self.health.record(
            events_count=len(self.events),
            bursts_count=len(self.bursts),
            anomalies_count=len(self.anomalies),
            ledger_count=self.ledger.count,
        )

        # ─── v7: CAUSAL GRAPH EXPLANATIONS ────────────────────────
        graph_explanations = []
        for effect in self.causal_graph.all_effects():
            graph_explanations.append(generate_explanation(effect, self.causal_graph))

        result = {
            "verdict": verdict,
            "verdict_class": verdict_class,
            "confidence": confidence,
            "trust_score": trust["score"],
            "trust_label": trust["label"],
            "evidence": evidence,
            "trust_reasons": trust["reasons"],
            "consensus_signals": trust.get("signals", {}),
            "conditions": conditions,
            "conditions_passed": passed,
            "conditions_total": total_conds,
            "purity_status": purity_status,
            "purity_violations": purity_violations,
            "claim_validation": claim_check,
            "claim_language": claim_language,
            "shadow": shadow,
            "experiment": experiment,
            "narrative": narrative,
            "payload_inspection": payload_check,
            "escalation": {"pressure": pressure, "mode": mode},
            "health": health,
            "keyframes": self._keyframes[-5:],
            "graph_explanations": graph_explanations,
        }

        # Log verdict via Evidence Ledger
        self.ledger.append("verdict_issued", {
            "verdict_class": verdict_class,
            "trust_score": trust["score"],
            "purity_status": purity_status,
            "conditions_passed": f"{passed}/{total_conds}",
            "escalation_mode": mode,
            "pressure": pressure,
            "payload_decision": payload_check["decision"],
            "claim_valid": claim_check["valid"],
            "health_status": health["status"],
        })

        # Also write to legacy verdict file for backward compat
        verdict_entry = {
            "timestamp": datetime.datetime.now().isoformat(),
            "verdict_class": verdict_class,
            "trust_score": trust["score"],
            "purity_status": purity_status,
            "conditions_passed": f"{passed}/{total_conds}",
            "evidence_count": len(evidence),
            "payload_decision": payload_check["decision"],
            "escalation_mode": mode,
        }
        with open(VERDICT_FILE, "a") as f:
            f.write(json.dumps(verdict_entry) + "\n")

        return result

    # ═══════════════════════════════════════════════════════════════
    #  SIGNATURE (for drift detection)
    # ═══════════════════════════════════════════════════════════════
    def compute_signature(self):
        sig = {
            "generated": datetime.datetime.now().isoformat(),
            "duration": round(time.time() - self.first_request_time) if self.first_request_time else 0,
            "requests": self.total_requests,
            "bytes_out": self.total_bytes_out,
            "bytes_in": self.total_bytes_in,
            "classifications": dict(self.classifications),
            "endpoints": {},
            "bursts": len(self.bursts),
            "silences": len(self.silence_periods),
            "anomalies": len(self.anomalies),
            "verdict": self.compute_verdict(),
        }
        for path, times in self.endpoint_times.items():
            count = len(times)
            if count > 1:
                intervals = [times[i]-times[i-1] for i in range(1, len(times))]
                avg = round(sum(intervals)/len(intervals), 1)
                sig["endpoints"][path] = {"count": count, "avg_interval": avg}
            else:
                sig["endpoints"][path] = {"count": 1}
        # v7: Deterministic state hash (replaces quick SHA-256 on endpoints only)
        sig["fingerprint"] = calculate_state_hash(sig)[: 16]
        sig["state_hash"] = calculate_state_hash(sig)
        return sig

    # ═══════════════════════════════════════════════════════════════
    #  WRITE REPORT
    # ═══════════════════════════════════════════════════════════════
    def write_report(self):
        # Close any open burst before reporting
        if self.current_burst:
            self._close_burst()
            self.current_burst = []

        dur = (time.time() - self.first_request_time) if self.first_request_time else 0
        avg_rt = round(sum(self.response_times)/len(self.response_times)) if self.response_times else 0
        verdict = self.compute_verdict()
        sig = self.compute_signature()

        # Build state dict for the report renderer
        state_for_report = {
            "profile_name": self.profile.get("profileName", "default"),
            "sentinel_available": self.sentinel.available,
            "mode": verdict.get('escalation', {}).get('mode', 'OBSERVE'),
            "verdict_dict": verdict,
            "dur": dur,
            "total_requests": self.total_requests,
            "total_bytes_in": self.total_bytes_in,
            "total_bytes_out": self.total_bytes_out,
            "avg_rt": avg_rt,
            "bursts": self.bursts,
            "anomalies": self.anomalies,
            "classifications": self.classifications,
            "events": self.events,
            "silence_periods": self.silence_periods,
            "signature_fingerprint": sig.get('fingerprint', "?")
        }

        # Render report
        report_md = render_session_report(state_for_report)
        with open(REPORT_FILE, "w", encoding="utf-8") as f:
            f.write(report_md)

        # Build fingerprint per User Chunk 4
        # Need to gather endpoint roles, burst profiles etc
        # we can just use the endpoints block from sig for now
        fingerprint = {
            "endpoint_roles": sig.get("endpoints", {}),
            "burst_profiles": {},
            "silence_count": len(self.silence_periods),
            "anomaly_count": len(self.anomalies),
            "trust_score": verdict.get("trust_score", 0.0)
        }

        # Build session bundle
        session_bundle = build_session_bundle(
            fingerprint=fingerprint,
            verdict={
                "score": verdict.get("trust_score", 0.0),
                "label": verdict.get("verdict_class", "UNKNOWN")
            },
            purity={
                "valid": verdict.get("claim_validation", {}).get("valid", True),
                "score": verdict.get("claim_validation", {}).get("score", 1.0),
                "issues": verdict.get("purity_violations", [])
            },
            phase2={
                "decision": verdict.get("payload_inspection", {}).get("decision", "NOT_NEEDED"),
                "concerns": verdict.get("payload_inspection", {}).get("concerns", []),
                "assurances": verdict.get("payload_inspection", {}).get("assurances", [])
            },
            baseline_diff={
                "modified": [],
                "missing": [],
                "added": []
            },
            state_hash=sig.get("state_hash", "")
        )

        # Write snapshot
        write_snapshot(os.path.join(OUTPUT_DIR, "session_bundle.json"), session_bundle)

        # Write signature (backward compat)
        with open(SIGNATURE_FILE, "w") as f:
            json.dump(sig, f, indent=2)

    # ─── EVENT LOG ────────────────────────────────────────────────
    def write_event(self, event):
        with open(TIMELINE_FILE, "a") as f:
            f.write(json.dumps(event) + "\n")


# ═══════════════════════════════════════════════════════════════════
#  MITMPROXY HOOKS
# ═══════════════════════════════════════════════════════════════════
oracle = Oracle()

def request(flow):
    host = flow.request.pretty_host
    if "cloudcode" not in host and "googleapis" not in host:
        return
    event = oracle.classify(flow)
    oracle.write_event(event)

    icons = {"startup_burst":"🚀","idle_polling":"⏰","triggered_on_activity":"⌨️",
             "auth_refresh":"🔑","model_check":"🤖","metrics_upload":"📊","unknown":"❓"}
    c = event["confidence"]
    trig = ""
    if event.get("local_trigger"):
        lt = event["local_trigger"]
        trig = f" ← {lt['trigger_type']}({lt['delta_ms']}ms)"

    print(
        f'{icons.get(event["behavior"],"❓")} [{event["state"]}] '
        f'{event["behavior"]} (conf:{c["score"]}) '
        f'{event["method"]} {event["path"]} '
        f'| {event["payload"]["category"]}'
        f'{" [DAILY]" if event["is_daily"] else ""}'
        f'{" 🚨" if event.get("anomalies") else ""}'
        f'{trig}'
    )

def response(flow):
    host = flow.request.pretty_host
    if "cloudcode" not in host and "googleapis" not in host:
        return
    oracle.track_response(flow)
    oracle.write_report()
