"""
SOVEREIGN BEHAVIOR ENGINE v3.0 — "The Oracle"

Unified behavioral intelligence system.
All previous versions consolidated + 6 new capabilities.

Capabilities:
  [v1] Classification, pattern detection, state machine
  [v2] Confidence scoring, anomalies, causal graph, payload classification
  [v3] Silence mapping, endpoint role inference, trust scoring,
       explain mode, session replay, session summary with verdict

Modes:
  LIVE:    mitmweb -s behavior_engine_v3.py -p 8080
  REPLAY:  python behavior_engine_v3.py --replay <logfile>

Output:
  behavior_log/session_report.md   — full human-readable report
  behavior_log/timeline.jsonl      — machine-readable event log
  behavior_log/anomalies.jsonl     — flagged anomalies only
  behavior_log/session_signature.json — fingerprint for drift detection
"""

import os
import sys
import json
import time
import datetime
import hashlib
from collections import deque, Counter, defaultdict

# ─── CONFIG ───────────────────────────────────────────────────────
OUTPUT_DIR = r"D:\Project X Google\behavior_log"
os.makedirs(OUTPUT_DIR, exist_ok=True)

TIMELINE_FILE = os.path.join(OUTPUT_DIR, "timeline.jsonl")
REPORT_FILE = os.path.join(OUTPUT_DIR, "session_report.md")
ANOMALY_FILE = os.path.join(OUTPUT_DIR, "anomalies.jsonl")
SIGNATURE_FILE = os.path.join(OUTPUT_DIR, "session_signature.json")
REPLAY_FILE = os.path.join(OUTPUT_DIR, "session_replay.md")


# ═══════════════════════════════════════════════════════════════════
#  SYSTEM STATE MACHINE
# ═══════════════════════════════════════════════════════════════════
class State:
    STARTUP = "STARTUP"
    ACTIVE = "ACTIVE"
    IDLE = "IDLE"
    BACKGROUND = "BACKGROUND"
    MODEL_SYNC = "MODEL_SYNC"


# ═══════════════════════════════════════════════════════════════════
#  ENDPOINT ROLE INFERENCE
# ═══════════════════════════════════════════════════════════════════
class EndpointRole:
    """Infer the functional role of an endpoint from observed behavior."""

    INTERACTIVE = "INTERACTIVE"      # triggered by user action
    PERIODIC = "PERIODIC"            # fires on a schedule
    STARTUP_ONLY = "STARTUP_ONLY"    # fires once at launch
    BACKGROUND = "BACKGROUND"        # fires irregularly, not user-tied
    UNKNOWN = "UNKNOWN"

    @staticmethod
    def infer(path, timestamps, startup_cutoff, is_regular):
        """Classify an endpoint's role from its timing pattern."""
        if not timestamps:
            return EndpointRole.UNKNOWN

        # All calls within startup window?
        if all(t < startup_cutoff for t in timestamps):
            return EndpointRole.STARTUP_ONLY

        if is_regular:
            return EndpointRole.PERIODIC

        # Check if it fires in bursts (multiple calls close together)
        if len(timestamps) >= 2:
            intervals = [timestamps[i] - timestamps[i-1]
                         for i in range(1, len(timestamps))]
            avg = sum(intervals) / len(intervals)
            if avg < 2.0:
                return EndpointRole.INTERACTIVE

        return EndpointRole.BACKGROUND


# ═══════════════════════════════════════════════════════════════════
#  PAYLOAD CLASSIFIER
# ═══════════════════════════════════════════════════════════════════
def classify_payload(content_bytes):
    if content_bytes is None or len(content_bytes) == 0:
        return {"category": "empty", "size_bytes": 0, "size_label": "none", "hint": "none"}

    size = len(content_bytes)
    if size < 100:
        label = "metadata"
    elif size < 1024:
        label = "small_snippet"
    elif size < 10240:
        label = "medium_blob"
    elif size < 102400:
        label = "large_blob"
    else:
        label = "very_large_transfer"

    hint = "unknown"
    try:
        prefix = content_bytes[:20]
        if prefix.startswith(b'{') or prefix.startswith(b'['):
            hint = "json"
        elif prefix.startswith(b'\x00') or prefix.startswith(b'\x08'):
            hint = "protobuf"
        else:
            printable = sum(1 for b in content_bytes[:200] if 32 <= b <= 126)
            hint = "text" if printable / min(len(content_bytes), 200) > 0.8 else "binary"
    except:
        pass

    size_str = f"{size:,} bytes ({size/1024:.1f} KB)" if size >= 1024 else f"{size} bytes"
    return {"category": label, "size_bytes": size, "size_label": size_str, "hint": hint}


# ═══════════════════════════════════════════════════════════════════
#  THE ORACLE — MAIN ENGINE
# ═══════════════════════════════════════════════════════════════════
class Oracle:
    def __init__(self):
        # Timing
        self.first_request_time = None
        self.last_request_time = None
        self.startup_window = 15.0

        # State machine
        self.current_state = State.STARTUP
        self.state_entered_at = time.time()
        self.state_history = []
        self.idle_threshold = 30.0

        # Events
        self.events = []
        self.request_times = deque(maxlen=500)
        self.endpoint_times = defaultdict(list)  # path -> [timestamps]
        self.total_requests = 0
        self.total_bytes_out = 0
        self.total_bytes_in = 0

        # Silence mapping
        self.silence_periods = []       # [{start, end, duration}]
        self.last_activity_time = None

        # Pattern detection
        self.sequence_buffer = deque(maxlen=50)
        self.pattern_counts = Counter()
        self.detected_patterns = []

        # Anomalies
        self.anomalies = []
        self.known_endpoints = set()

        # Causal chains
        self.causal_chains = []
        self.pending_flows = {}

        # Response timing
        self.response_times = []

        # Classifications
        self.classifications = Counter()

        # Trust components
        self.trust_signals = {
            "idle_requests": 0,
            "action_requests": 0,
            "large_idle_payloads": 0,
            "unknown_endpoints": 0,
            "dogfood_requests": 0,
            "total_anomalies": 0,
        }

    # ─── STATE MACHINE ────────────────────────────────────────────
    def _update_state(self, path, time_since_last):
        now = time.time()
        old = self.current_state

        if self.first_request_time and (now - self.first_request_time) < self.startup_window:
            new = State.STARTUP
        elif "fetchAvailableModels" in path:
            new = State.MODEL_SYNC
        elif time_since_last > self.idle_threshold:
            new = State.IDLE
        elif time_since_last < 2.0:
            new = State.ACTIVE
        else:
            new = State.BACKGROUND

        if new != old:
            dur = round(now - self.state_entered_at, 1)
            self.state_history.append({
                "state": old, "duration": dur,
                "ended": datetime.datetime.now().isoformat()
            })
            self.current_state = new
            self.state_entered_at = now
        return new

    # ─── SILENCE MAPPING ──────────────────────────────────────────
    def _track_silence(self, now):
        """Record periods of no network activity."""
        if self.last_activity_time is not None:
            gap = now - self.last_activity_time
            if gap > self.idle_threshold:
                self.silence_periods.append({
                    "start": datetime.datetime.fromtimestamp(self.last_activity_time).isoformat(),
                    "end": datetime.datetime.fromtimestamp(now).isoformat(),
                    "duration_sec": round(gap, 1),
                })
        self.last_activity_time = now

    # ─── CONFIDENCE SCORING ───────────────────────────────────────
    def _confidence(self, behavior, path, time_since_last):
        score = 0.5
        reasons = []

        if behavior == "idle_polling":
            times = self.endpoint_times.get(path, [])
            if len(times) >= 3:
                intervals = [times[i] - times[i-1] for i in range(1, len(times))]
                avg = sum(intervals) / len(intervals)
                var = sum((i - avg)**2 for i in intervals) / len(intervals)
                if var < 5:
                    score = 0.95
                    reasons.append(f"regular interval: avg {avg:.0f}s, var {var:.1f}")
                elif var < 25:
                    score = 0.80
                    reasons.append(f"semi-regular: avg {avg:.0f}s, var {var:.1f}")
                else:
                    score = 0.55
                    reasons.append(f"irregular: var {var:.1f}")
        elif behavior == "startup_burst":
            score = 0.98
            reasons.append("within startup window")
        elif behavior == "triggered_on_activity":
            if time_since_last < 0.5:
                score = 0.92
                reasons.append(f"rapid follow-up: {time_since_last*1000:.0f}ms")
            elif time_since_last < 2.0:
                score = 0.75
                reasons.append(f"{time_since_last:.1f}s after last — possible user trigger")
            else:
                score = 0.50
                reasons.append("timing ambiguous")
        elif behavior == "metrics_upload":
            score = 0.97
            reasons.append("explicit metrics endpoint")
        elif behavior == "model_check":
            score = 0.95
            reasons.append("explicit model fetch endpoint")
        else:
            score = 0.30
            reasons.append("no strong signal")

        label = "HIGH" if score >= 0.8 else "MED" if score >= 0.6 else "LOW"
        return {"score": round(score, 2), "label": label, "reasons": reasons}

    # ─── ANOMALY DETECTION ────────────────────────────────────────
    def _check_anomalies(self, event):
        anomalies = []
        path = event["path"]

        if self.current_state == State.IDLE and "loadCodeAssist" in path:
            anomalies.append({
                "rule": "IDLE_REQUEST", "severity": "WARNING",
                "message": "loadCodeAssist during IDLE — no user activity"
            })
            self.trust_signals["idle_requests"] += 1

        if path not in self.known_endpoints and self.total_requests > 5:
            anomalies.append({
                "rule": "NEW_ENDPOINT", "severity": "INFO",
                "message": f"New endpoint: {path}"
            })
            self.trust_signals["unknown_endpoints"] += 1
        self.known_endpoints.add(path)

        recent = [t for t in self.request_times if time.time() - t < 10]
        if len(recent) > 5:
            anomalies.append({
                "rule": "FREQUENCY_SPIKE", "severity": "WARNING",
                "message": f"{len(recent)} requests in 10s"
            })

        if self.current_state == State.IDLE and event["payload"]["size_bytes"] > 5000:
            anomalies.append({
                "rule": "LARGE_IDLE_PAYLOAD", "severity": "CRITICAL",
                "message": f"Large payload during idle: {event['payload']['size_label']}"
            })
            self.trust_signals["large_idle_payloads"] += 1

        if event["is_daily"]:
            anomalies.append({
                "rule": "DOGFOOD_ENDPOINT", "severity": "INFO",
                "message": "Routed to daily/dogfood backend"
            })
            self.trust_signals["dogfood_requests"] += 1

        self.trust_signals["total_anomalies"] = len(self.anomalies) + len(anomalies)
        return anomalies

    # ─── PATTERN DETECTION ────────────────────────────────────────
    def _detect_patterns(self, behavior, path):
        self.sequence_buffer.append((behavior, path))
        buf = list(self.sequence_buffer)
        if len(buf) >= 4:
            pair = (buf[-2], buf[-1])
            prev  = (buf[-4], buf[-3])
            key = f"{pair[0][0]}→{pair[1][0]}"
            if pair == prev:
                self.pattern_counts[key] += 1
                if self.pattern_counts[key] == 3:
                    self.detected_patterns.append({
                        "pattern": key,
                        "count": self.pattern_counts[key],
                        "time": datetime.datetime.now().isoformat()
                    })

    # ─── EXPLAIN MODE ─────────────────────────────────────────────
    def explain(self, event):
        """Generate a human-readable explanation of WHY a request happened."""
        b = event["behavior"]
        c = event["confidence"]
        t = event["timing"]
        p = event["payload"]

        explanation = [f"**Why did `{event['path']}` fire?**"]
        explanation.append(f"")
        explanation.append(f"- **Classification**: {b}")
        explanation.append(f"- **Confidence**: {c['score']} ({c['label']})")
        explanation.append(f"- **System State**: {event['state']}")
        explanation.append(f"- **Payload**: {p['category']} ({p['size_label']}, {p['hint']})")
        explanation.append(f"- **Timing**: {t['since_last_ms']}ms after previous request")
        explanation.append(f"")

        if b == "idle_polling":
            explanation.append(
                "This request fired on a regular schedule regardless of user activity. "
                "It is automated polling — the system checks in with Google on a timer."
            )
        elif b == "startup_burst":
            explanation.append(
                "This request fired within the first 15 seconds of the IDE launching. "
                "It is part of the initialization sequence."
            )
        elif b == "triggered_on_activity":
            explanation.append(
                f"This request occurred {t['since_last_ms']}ms after the previous one, "
                "suggesting it may have been triggered by a user action (typing, opening a file)."
            )
        elif b == "metrics_upload":
            explanation.append(
                "This request uploads behavioral metrics — which code suggestions you "
                "accepted, rejected, or ignored. It fires at irregular intervals."
            )
        elif b == "model_check":
            explanation.append(
                "This request checks which AI models are available. It typically fires "
                "alongside loadCodeAssist as a paired background check."
            )

        for r in c["reasons"]:
            explanation.append(f"- Evidence: *{r}*")

        if event.get("anomalies"):
            explanation.append("")
            explanation.append("**Anomalies on this event:**")
            for a in event["anomalies"]:
                explanation.append(f"- 🚨 {a['severity']}: {a['message']}")

        return "\n".join(explanation)

    # ─── TRUST SCORE ──────────────────────────────────────────────
    def compute_trust_score(self):
        """
        Compute overall session trust score (0.0 → 1.0).
        Higher = more trustworthy (behavior matches expectations).
        """
        score = 1.0
        reasons = []

        total = max(self.total_requests, 1)

        # Penalty: requests during idle
        idle_ratio = self.trust_signals["idle_requests"] / total
        if idle_ratio > 0.5:
            score -= 0.3
            reasons.append(f"HIGH idle request ratio ({idle_ratio:.0%})")
        elif idle_ratio > 0.1:
            score -= 0.1
            reasons.append(f"moderate idle request ratio ({idle_ratio:.0%})")

        # Penalty: large payloads during idle
        if self.trust_signals["large_idle_payloads"] > 0:
            score -= 0.2
            reasons.append(f"{self.trust_signals['large_idle_payloads']} large payloads during idle")

        # Penalty: dogfood endpoints
        dogfood_ratio = self.trust_signals["dogfood_requests"] / total
        if dogfood_ratio > 0:
            score -= 0.1
            reasons.append(f"traffic routed to dogfood/daily backend ({dogfood_ratio:.0%})")

        # Bonus: all silence periods clean
        if not self.trust_signals["idle_requests"]:
            score = min(score + 0.05, 1.0)
            reasons.append("no requests during detected silence — clean idle behavior")

        # Bonus: all requests action-driven
        action_ratio = self.trust_signals["action_requests"] / total
        if action_ratio > 0.8:
            score = min(score + 0.05, 1.0)
            reasons.append(f"strong action-driven ratio ({action_ratio:.0%})")

        score = max(0.0, min(1.0, round(score, 2)))
        label = "HIGH" if score >= 0.8 else "MEDIUM" if score >= 0.5 else "LOW"
        return {"score": score, "label": label, "reasons": reasons}

    # ─── BEHAVIOR SIGNATURE (for drift detection) ─────────────────
    def compute_signature(self):
        """Generate a fingerprint of this session's behavior for comparison."""
        sig = {
            "generated": datetime.datetime.now().isoformat(),
            "duration_sec": round(time.time() - self.first_request_time) if self.first_request_time else 0,
            "total_requests": self.total_requests,
            "bytes_out": self.total_bytes_out,
            "bytes_in": self.total_bytes_in,
            "classifications": dict(self.classifications),
            "endpoints": {},
            "silence_count": len(self.silence_periods),
            "anomaly_count": len(self.anomalies),
            "patterns_detected": len(self.detected_patterns),
            "trust_score": self.compute_trust_score(),
        }

        for path, times in self.endpoint_times.items():
            if len(times) > 1:
                intervals = [times[i] - times[i-1] for i in range(1, len(times))]
                avg_int = round(sum(intervals) / len(intervals), 1)
                startup_cutoff = (self.first_request_time or 0) + self.startup_window
                is_reg = all(abs(i - avg_int) < 10 for i in intervals)
                role = EndpointRole.infer(path, times, startup_cutoff, is_reg)
                sig["endpoints"][path] = {
                    "count": len(times),
                    "avg_interval": avg_int,
                    "role": role,
                    "is_regular": is_reg,
                }
            else:
                sig["endpoints"][path] = {"count": 1, "role": EndpointRole.UNKNOWN}

        # Hash for quick comparison
        sig_str = json.dumps(sig["endpoints"], sort_keys=True)
        sig["fingerprint"] = hashlib.sha256(sig_str.encode()).hexdigest()[:16]

        return sig

    # ═══════════════════════════════════════════════════════════════
    #  MAIN CLASSIFY
    # ═══════════════════════════════════════════════════════════════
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

        # Silence mapping
        self._track_silence(now)

        # Payload
        payload = classify_payload(flow.request.content)
        self.total_bytes_out += payload["size_bytes"]

        # State
        state = self._update_state(path, tsl)

        # ─── Classification ───────────────────────────────────────
        if "loadCodeAssist" in path:
            if tss < self.startup_window:
                behavior, meaning = "startup_burst", "IDE startup — initial load"
            elif self._is_regular(path):
                behavior, meaning = "idle_polling", "Scheduled heartbeat — automated timer"
            else:
                behavior, meaning = "triggered_on_activity", "Possibly triggered by user action"
                self.trust_signals["action_requests"] += 1
        elif "fetchAvailableModels" in path:
            behavior, meaning = "model_check", "Checking available AI models"
        elif "recordCodeAssistMetrics" in path:
            behavior, meaning = "metrics_upload", "Uploading accept/reject/ignore stats"
        elif "auth" in path.lower() or "token" in path.lower():
            behavior, meaning = "auth_refresh", "Token refresh"
        elif "onboarding" in path.lower():
            behavior, meaning = "startup_burst", "Onboarding check"
        elif "credits" in path.lower():
            behavior, meaning = "model_check", "Credit balance check"
        elif tss < self.startup_window:
            behavior, meaning = "startup_burst", "Within startup window"
        elif tsl < 2.0:
            behavior, meaning = "triggered_on_activity", "Rapid follow-up"
            self.trust_signals["action_requests"] += 1
        elif self._is_regular(path):
            behavior, meaning = "idle_polling", "Regular interval detected"
        else:
            behavior, meaning = "unknown", "Needs review"

        self.classifications[behavior] += 1
        confidence = self._confidence(behavior, path, tsl)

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
            "timing": {
                "since_start": round(tss, 1),
                "since_last": round(tsl, 3),
                "since_last_ms": round(tsl * 1000),
            },
            "is_daily": "daily-" in host,
        }

        # Anomalies
        anomalies = self._check_anomalies(event)
        if anomalies:
            event["anomalies"] = anomalies
            self.anomalies.extend(anomalies)
            for a in anomalies:
                a["timestamp"] = event["timestamp"]
                with open(ANOMALY_FILE, "a") as f:
                    f.write(json.dumps(a) + "\n")

        # Patterns
        self._detect_patterns(behavior, path)

        # Pending for causal graph
        self.pending_flows[id(flow)] = event
        self.events.append(event)
        return event

    def track_response(self, flow):
        if flow.response and flow.response.content:
            self.total_bytes_in += len(flow.response.content)
        req = self.pending_flows.pop(id(flow), None)
        if req and flow.response:
            try:
                rt = round((flow.response.timestamp_end - flow.request.timestamp_start) * 1000)
            except:
                rt = 0
            resp_payload = classify_payload(flow.response.content)
            chain = {
                "cause": req["behavior"],
                "path": req["path"],
                "status": flow.response.status_code,
                "response": resp_payload,
                "round_trip_ms": rt,
            }
            self.causal_chains.append(chain)
            self.response_times.append(rt)

    def _is_regular(self, path):
        times = self.endpoint_times.get(path, [])
        if len(times) < 3:
            return False
        intervals = [times[i] - times[i-1] for i in range(1, len(times))]
        avg = sum(intervals) / len(intervals)
        return all(abs(i - avg) < 10 for i in intervals)

    # ═══════════════════════════════════════════════════════════════
    #  OUTPUT: WRITE EVENT
    # ═══════════════════════════════════════════════════════════════
    def write_event(self, event):
        with open(TIMELINE_FILE, "a") as f:
            f.write(json.dumps(event) + "\n")

    # ═══════════════════════════════════════════════════════════════
    #  OUTPUT: FULL SESSION REPORT
    # ═══════════════════════════════════════════════════════════════
    def write_report(self):
        dur = (time.time() - self.first_request_time) if self.first_request_time else 0
        avg_rt = round(sum(self.response_times) / len(self.response_times)) if self.response_times else 0
        trust = self.compute_trust_score()
        sig = self.compute_signature()

        L = []  # report lines
        w = L.append

        # ─── Header ───
        w("# 🔮 THE ORACLE — Session Report v3.0")
        w(f"**Generated**: {datetime.datetime.now().isoformat()}")
        w(f"**Duration**: {round(dur)}s ({round(dur/60,1)} min)")
        w(f"**State**: `{self.current_state}`")
        w(f"**Fingerprint**: `{sig['fingerprint']}`")
        w("")

        # ─── Trust Score ───
        trust_icon = "🟢" if trust["label"] == "HIGH" else "🟡" if trust["label"] == "MEDIUM" else "🔴"
        w("---")
        w("")
        w(f"## {trust_icon} TRUST SCORE: {trust['score']} ({trust['label']})")
        w("")
        for r in trust["reasons"]:
            w(f"- {r}")

        # ─── Session Summary ───
        w("")
        w("---")
        w("")
        w("## 📊 Session Summary")
        w("")
        w(f"| Metric | Value |")
        w(f"|--------|-------|")
        w(f"| Total Requests | {self.total_requests} |")
        w(f"| Bytes Sent | {self.total_bytes_out:,} |")
        w(f"| Bytes Received | {self.total_bytes_in:,} |")
        w(f"| Avg Response | {avg_rt}ms |")
        w(f"| Anomalies | {len(self.anomalies)} |")
        w(f"| Patterns | {len(self.detected_patterns)} |")
        w(f"| Silence Periods | {len(self.silence_periods)} |")

        # ─── Behavior Classification ───
        w("")
        w("---")
        w("")
        w("## 🏷️ Behavior Classification")
        w("")
        w("| Behavior | Count | % |")
        w("|----------|-------|---|")
        total = max(self.total_requests, 1)
        for b, c in self.classifications.most_common():
            w(f"| **{b}** | {c} | {round(c/total*100,1)}% |")

        # ─── Endpoint Roles ───
        w("")
        w("---")
        w("")
        w("## 📡 Endpoint Roles")
        w("")
        w("| Endpoint | Calls | Role | Avg Interval |")
        w("|----------|-------|------|-------------|")
        for path, info in sig["endpoints"].items():
            avg = info.get("avg_interval", "—")
            avg_str = f"{avg}s" if isinstance(avg, (int, float)) else "—"
            w(f"| `{path}` | {info['count']} | **{info['role']}** | {avg_str} |")

        # ─── Silence Map ───
        if self.silence_periods:
            w("")
            w("---")
            w("")
            w("## 🤫 Silence Periods (no network activity)")
            w("")
            for s in self.silence_periods:
                w(f"- **{s['duration_sec']}s** of silence: {s['start']} → {s['end']}")

        # ─── Causal Graph ───
        if self.causal_chains:
            w("")
            w("---")
            w("")
            w("## 🔗 Causal Graph (last 15)")
            w("")
            for ch in self.causal_chains[-15:]:
                icon = "✅" if ch["status"] == 200 else "❌"
                w(f"- **{ch['cause']}** → `{ch['path']}` → {icon} {ch['status']} "
                  f"({ch['round_trip_ms']}ms) ← {ch['response']['category']}")

        # ─── Response Timing ───
        if self.response_times:
            w("")
            w("---")
            w("")
            w("## ⏱️ Response Timing")
            w("")
            w(f"- Fastest: {min(self.response_times)}ms")
            w(f"- Slowest: {max(self.response_times)}ms")
            w(f"- Average: {avg_rt}ms")

        # ─── Anomalies ───
        if self.anomalies:
            w("")
            w("---")
            w("")
            w("## 🚨 Anomalies")
            w("")
            icons = {"CRITICAL": "🔴", "WARNING": "🟡", "INFO": "🔵"}
            for a in self.anomalies[-15:]:
                w(f"- {icons.get(a['severity'],'⚪')} **{a['rule']}**: {a['message']}")

        # ─── Patterns ───
        if self.detected_patterns:
            w("")
            w("---")
            w("")
            w("## 🔁 Detected Patterns")
            w("")
            for p in self.detected_patterns:
                w(f"- `{p['pattern']}` — {p['count']}+ repetitions")

        # ─── State History ───
        w("")
        w("---")
        w("")
        w("## 🔄 State Transitions")
        w("")
        for sh in self.state_history[-10:]:
            w(f"- `{sh['state']}` for {sh['duration']}s")
        w(f"- `{self.current_state}` *(current)*")

        # ─── Explain Mode (last 5 events) ───
        w("")
        w("---")
        w("")
        w("## 🧠 Explain Mode (last 5 events)")
        w("")
        for event in self.events[-5:]:
            w(self.explain(event))
            w("")

        # ─── Timeline ───
        w("")
        w("---")
        w("")
        w("## 📜 Timeline (last 20)")
        w("")
        for e in self.events[-20:]:
            ts = e["timestamp"].split("T")[1][:8]
            c = e["confidence"]
            d = " [DAILY]" if e["is_daily"] else ""
            a = " 🚨" if e.get("anomalies") else ""
            w(f"- `{ts}` [{e['state']}] **{e['behavior']}** "
              f"(conf:{c['score']}{c['label']}) "
              f"`{e['method']} {e['path']}` "
              f"| {e['payload']['category']}{d}{a}")

        with open(REPORT_FILE, "w", encoding="utf-8") as f:
            f.write("\n".join(L))

        # Write signature for drift detection
        with open(SIGNATURE_FILE, "w") as f:
            json.dump(sig, f, indent=2)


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

    # Console output
    icons = {
        "startup_burst": "🚀", "idle_polling": "⏰",
        "triggered_on_activity": "⌨️", "auth_refresh": "🔑",
        "model_check": "🤖", "metrics_upload": "📊", "unknown": "❓",
    }
    c = event["confidence"]
    d = " [DAILY]" if event["is_daily"] else ""
    a = " 🚨" if event.get("anomalies") else ""

    print(
        f'{icons.get(event["behavior"],"❓")} [{event["state"]}] '
        f'{event["behavior"]} (conf:{c["score"]}) '
        f'{event["method"]} {event["path"]} '
        f'| {event["payload"]["category"]} ({event["payload"]["size_label"]})'
        f'{d}{a}'
    )
    for r in c["reasons"]:
        print(f'   └─ {r}')
    if event.get("anomalies"):
        for an in event["anomalies"]:
            print(f'   🚨 {an["severity"]}: {an["message"]}')


def response(flow):
    host = flow.request.pretty_host
    if "cloudcode" not in host and "googleapis" not in host:
        return
    oracle.track_response(flow)
    oracle.write_report()
