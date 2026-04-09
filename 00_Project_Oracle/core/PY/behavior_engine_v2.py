"""
SOVEREIGN BEHAVIOR ENGINE v2.0
Full behavioral intelligence system for IDE traffic analysis.

Features:
  1. Confidence scoring on every classification
  2. Pattern repetition detection
  3. State machine (STARTUP → ACTIVE → IDLE → BACKGROUND)
  4. Anomaly detection (simple rule-based)
  5. Payload size classification
  6. Causal graph (cause → effect mapping)
  7. Time-to-response metrics
  8. Full session summary

Usage: mitmweb -s behavior_engine_v2.py -p 8080
"""

import os
import json
import time
import datetime
from collections import deque, Counter
from mitmproxy import http

# ─── CONFIG ───────────────────────────────────────────────────────
OUTPUT_DIR = r"D:\Project X Google\behavior_log"
os.makedirs(OUTPUT_DIR, exist_ok=True)

TIMELINE_FILE = os.path.join(OUTPUT_DIR, "behavior_timeline_v2.jsonl")
SUMMARY_FILE = os.path.join(OUTPUT_DIR, "behavior_summary_v2.md")
ANOMALY_FILE = os.path.join(OUTPUT_DIR, "anomalies.jsonl")
CAUSAL_FILE = os.path.join(OUTPUT_DIR, "causal_graph.md")


# ═══════════════════════════════════════════════════════════════════
# STATE MACHINE
# ═══════════════════════════════════════════════════════════════════
class SystemState:
    STARTUP = "STARTUP"
    ACTIVE_TYPING = "ACTIVE_TYPING"
    IDLE = "IDLE"
    MODEL_SYNC = "MODEL_SYNC"
    BACKGROUND = "BACKGROUND"


# ═══════════════════════════════════════════════════════════════════
# PAYLOAD CLASSIFIER
# ═══════════════════════════════════════════════════════════════════
def classify_payload(content_bytes):
    """Classify payload without decoding content."""
    if content_bytes is None or len(content_bytes) == 0:
        return {"category": "empty", "size_bytes": 0, "size_label": "none"}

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

    # Try to detect content type from bytes
    content_hint = "unknown"
    try:
        prefix = content_bytes[:20]
        if prefix.startswith(b'{') or prefix.startswith(b'['):
            content_hint = "json"
        elif prefix.startswith(b'\x00') or prefix.startswith(b'\x08'):
            content_hint = "protobuf"
        elif prefix.startswith(b'PK'):
            content_hint = "zip/archive"
        elif b'HTTP' in prefix:
            content_hint = "http"
        else:
            # Check if mostly printable ASCII
            printable = sum(1 for b in content_bytes[:200] if 32 <= b <= 126)
            if printable / min(len(content_bytes), 200) > 0.8:
                content_hint = "text"
            else:
                content_hint = "binary"
    except:
        pass

    return {
        "category": label,
        "size_bytes": size,
        "size_label": f"{size:,} bytes ({size/1024:.1f} KB)" if size >= 1024 else f"{size} bytes",
        "content_hint": content_hint,
    }


# ═══════════════════════════════════════════════════════════════════
# MAIN ENGINE
# ═══════════════════════════════════════════════════════════════════
class BehaviorEngineV2:
    def __init__(self):
        # ─── Timing ───
        self.first_request_time = None
        self.last_request_time = None
        self.startup_window = 15.0

        # ─── State Machine ───
        self.current_state = SystemState.STARTUP
        self.state_entered_at = time.time()
        self.state_history = []
        self.idle_threshold = 30.0  # seconds with no request = IDLE

        # ─── Events ───
        self.events = []
        self.request_times = deque(maxlen=500)
        self.endpoint_history = {}  # path -> list of timestamps
        self.total_requests = 0
        self.total_bytes_out = 0
        self.total_bytes_in = 0

        # ─── Pattern Detection ───
        self.sequence_buffer = deque(maxlen=50)
        self.detected_patterns = []
        self.pattern_counts = Counter()

        # ─── Anomalies ───
        self.anomalies = []
        self.known_endpoints = set()

        # ─── Causal Graph ───
        self.causal_chains = []
        self.pending_requests = {}  # flow.id -> event

        # ─── Response Timing ───
        self.response_times = []

        # ─── Classifications ───
        self.classifications = Counter()

    # ─── STATE MACHINE ────────────────────────────────────────────
    def update_state(self, path: str, time_since_last: float):
        """Transition the system state based on observed behavior."""
        old_state = self.current_state
        now = time.time()

        if self.first_request_time and (now - self.first_request_time) < self.startup_window:
            new_state = SystemState.STARTUP
        elif "fetchAvailableModels" in path:
            new_state = SystemState.MODEL_SYNC
        elif time_since_last > self.idle_threshold:
            new_state = SystemState.IDLE
        elif time_since_last < 2.0:
            new_state = SystemState.ACTIVE_TYPING
        else:
            new_state = SystemState.BACKGROUND

        if new_state != old_state:
            duration = round(now - self.state_entered_at, 1)
            self.state_history.append({
                "state": old_state,
                "duration_sec": duration,
                "ended_at": datetime.datetime.now().isoformat(),
            })
            self.current_state = new_state
            self.state_entered_at = now

        return new_state

    # ─── CONFIDENCE SCORING ───────────────────────────────────────
    def compute_confidence(self, behavior: str, path: str, time_since_last: float) -> dict:
        """Compute confidence score and reasoning for a classification."""
        confidence = 0.5
        reasons = []

        if behavior == "idle_polling":
            times = self.endpoint_history.get(path, [])
            if len(times) >= 3:
                intervals = [times[i] - times[i-1] for i in range(1, len(times))]
                avg = sum(intervals) / len(intervals)
                variance = sum((i - avg) ** 2 for i in intervals) / len(intervals)
                if variance < 5.0:
                    confidence = 0.95
                    reasons.append(f"regular interval detected: avg {avg:.0f}s, variance {variance:.1f}")
                elif variance < 25.0:
                    confidence = 0.80
                    reasons.append(f"semi-regular interval: avg {avg:.0f}s, variance {variance:.1f}")
                else:
                    confidence = 0.55
                    reasons.append(f"irregular timing: variance {variance:.1f}")

        elif behavior == "startup_burst":
            confidence = 0.98
            reasons.append("occurred within startup window")

        elif behavior == "triggered_on_activity":
            if time_since_last < 0.5:
                confidence = 0.92
                reasons.append(f"followed previous request by {time_since_last*1000:.0f}ms — likely rapid sequence")
            elif time_since_last < 2.0:
                confidence = 0.75
                reasons.append(f"occurred {time_since_last:.1f}s after last request — possible user trigger")
            else:
                confidence = 0.50
                reasons.append("timing ambiguous — could be automated or user-triggered")

        elif behavior == "metrics_upload":
            confidence = 0.97
            reasons.append("endpoint explicitly named 'recordCodeAssistMetrics'")

        elif behavior == "model_check":
            confidence = 0.95
            reasons.append("endpoint explicitly named 'fetchAvailableModels'")

        elif behavior == "auth_refresh":
            confidence = 0.90
            reasons.append("auth/token path detected")

        else:
            confidence = 0.30
            reasons.append("no strong signal — default classification")

        return {
            "score": round(confidence, 2),
            "reasons": reasons,
            "label": "HIGH" if confidence >= 0.8 else "MEDIUM" if confidence >= 0.6 else "LOW",
        }

    # ─── ANOMALY DETECTION ────────────────────────────────────────
    def check_anomalies(self, event: dict) -> list:
        """Check for anomalous behavior using simple rules."""
        anomalies = []
        path = event["path"]

        # Rule 1: Request during IDLE state
        if self.current_state == SystemState.IDLE and "loadCodeAssist" in path:
            anomalies.append({
                "rule": "IDLE_REQUEST",
                "severity": "WARNING",
                "message": f"loadCodeAssist fired during IDLE state — no user activity detected",
                "timestamp": event["timestamp"],
                "path": path,
            })

        # Rule 2: New/unknown endpoint
        if path not in self.known_endpoints:
            if self.total_requests > 5:  # don't flag during startup
                anomalies.append({
                    "rule": "NEW_ENDPOINT",
                    "severity": "INFO",
                    "message": f"First time seeing endpoint: {path}",
                    "timestamp": event["timestamp"],
                    "path": path,
                })
            self.known_endpoints.add(path)

        # Rule 3: Frequency spike (more than 5 requests in 10 seconds)
        recent = [t for t in self.request_times if time.time() - t < 10.0]
        if len(recent) > 5:
            anomalies.append({
                "rule": "FREQUENCY_SPIKE",
                "severity": "WARNING",
                "message": f"{len(recent)} requests in last 10 seconds — possible burst",
                "timestamp": event["timestamp"],
                "path": path,
            })

        # Rule 4: Large payload during idle
        if self.current_state == SystemState.IDLE and event.get("payload", {}).get("size_bytes", 0) > 5000:
            anomalies.append({
                "rule": "LARGE_IDLE_PAYLOAD",
                "severity": "CRITICAL",
                "message": f"Large payload ({event['payload']['size_label']}) sent during IDLE — unexpected",
                "timestamp": event["timestamp"],
                "path": path,
            })

        # Rule 5: Daily/dogfood endpoint hit
        if event.get("is_daily_endpoint"):
            anomalies.append({
                "rule": "DOGFOOD_ENDPOINT",
                "severity": "INFO",
                "message": "Request routed to daily/dogfood backend",
                "timestamp": event["timestamp"],
                "path": path,
            })

        return anomalies

    # ─── PATTERN DETECTION ────────────────────────────────────────
    def detect_patterns(self, behavior: str, path: str):
        """Detect repeating sequences of behavior."""
        self.sequence_buffer.append((behavior, path))

        # Look for repeated pairs
        buf = list(self.sequence_buffer)
        if len(buf) >= 4:
            # Check last 2 vs previous 2
            pair = (buf[-2], buf[-1])
            prev_pair = (buf[-4], buf[-3])
            key = f"{pair[0][0]}:{pair[0][1]} → {pair[1][0]}:{pair[1][1]}"
            if pair == prev_pair:
                self.pattern_counts[key] += 1
                if self.pattern_counts[key] == 3:  # report after 3 repetitions
                    pattern = {
                        "pattern": key,
                        "repetitions": self.pattern_counts[key],
                        "timestamp": datetime.datetime.now().isoformat(),
                    }
                    self.detected_patterns.append(pattern)

    # ─── CLASSIFY REQUEST ─────────────────────────────────────────
    def classify(self, flow: http.HTTPFlow) -> dict:
        now = time.time()
        path = flow.request.path
        host = flow.request.pretty_host
        method = flow.request.method

        if self.first_request_time is None:
            self.first_request_time = now

        time_since_start = now - self.first_request_time
        time_since_last = (now - self.last_request_time) if self.last_request_time else 0

        # Track endpoint history
        if path not in self.endpoint_history:
            self.endpoint_history[path] = []
        self.endpoint_history[path].append(now)

        self.last_request_time = now
        self.request_times.append(now)
        self.total_requests += 1

        # ─── Payload classification ───
        payload_info = classify_payload(flow.request.content)
        self.total_bytes_out += payload_info["size_bytes"]

        # ─── State update ───
        state = self.update_state(path, time_since_last)

        # ─── Behavior classification ───
        if "loadCodeAssist" in path:
            if time_since_start < self.startup_window:
                behavior = "startup_burst"
                meaning = "IDE startup — initial code assist load"
            elif self._is_regular_interval(path):
                behavior = "idle_polling"
                meaning = "Scheduled heartbeat — fires on a timer, not user action"
            else:
                behavior = "triggered_on_activity"
                meaning = "Code assist request — possibly triggered by editing"
        elif "fetchAvailableModels" in path:
            behavior = "model_check"
            meaning = "Checking which AI models are available"
        elif "recordCodeAssistMetrics" in path:
            behavior = "metrics_upload"
            meaning = "Uploading usage metrics (accept/reject/ignore stats)"
        elif "auth" in path.lower() or "token" in path.lower():
            behavior = "auth_refresh"
            meaning = "Authentication token refresh"
        elif "onboarding" in path.lower():
            behavior = "startup_burst"
            meaning = "Onboarding/initialization check"
        elif "credits" in path.lower():
            behavior = "model_check"
            meaning = "Credit balance check"
        elif time_since_start < self.startup_window:
            behavior = "startup_burst"
            meaning = "Within startup window"
        elif time_since_last < 2.0:
            behavior = "triggered_on_activity"
            meaning = "Rapid follow-up — likely user-triggered"
        elif self._is_regular_interval(path):
            behavior = "idle_polling"
            meaning = "Regular interval detected"
        else:
            behavior = "unknown"
            meaning = "Unclassified — needs review"

        self.classifications[behavior] += 1

        # ─── Confidence scoring ───
        confidence = self.compute_confidence(behavior, path, time_since_last)

        # ─── Build event ───
        event = {
            "timestamp": datetime.datetime.now().isoformat(),
            "event_number": self.total_requests,
            "system_state": state,
            "behavior": behavior,
            "meaning": meaning,
            "confidence": confidence,
            "method": method,
            "host": host,
            "path": path,
            "payload": payload_info,
            "timing": {
                "time_since_start_sec": round(time_since_start, 1),
                "time_since_last_sec": round(time_since_last, 3),
                "time_since_last_ms": round(time_since_last * 1000),
            },
            "is_daily_endpoint": "daily-" in host,
        }

        # ─── Anomaly check ───
        event_anomalies = self.check_anomalies(event)
        if event_anomalies:
            event["anomalies"] = event_anomalies
            self.anomalies.extend(event_anomalies)
            for a in event_anomalies:
                with open(ANOMALY_FILE, "a", encoding="utf-8") as f:
                    f.write(json.dumps(a) + "\n")

        # ─── Pattern detection ───
        self.detect_patterns(behavior, path)

        # ─── Store pending for causal graph ───
        self.pending_requests[id(flow)] = event

        self.events.append(event)
        return event

    def track_response(self, flow: http.HTTPFlow):
        """Track response and compute time-to-response."""
        if flow.response and flow.response.content:
            self.total_bytes_in += len(flow.response.content)

        req_event = self.pending_requests.pop(id(flow), None)
        if req_event and flow.response:
            # Response timing
            duration_ms = round((flow.response.timestamp_end - flow.request.timestamp_start) * 1000)
            resp_payload = classify_payload(flow.response.content)

            chain = {
                "cause": req_event["behavior"],
                "request_path": req_event["path"],
                "response_status": flow.response.status_code,
                "response_payload": resp_payload,
                "round_trip_ms": duration_ms,
                "timestamp": datetime.datetime.now().isoformat(),
            }
            self.causal_chains.append(chain)
            self.response_times.append(duration_ms)

    def _is_regular_interval(self, path: str) -> bool:
        times = self.endpoint_history.get(path, [])
        if len(times) < 3:
            return False
        intervals = [times[i] - times[i-1] for i in range(1, len(times))]
        if not intervals:
            return False
        avg = sum(intervals) / len(intervals)
        return all(abs(i - avg) < 10.0 for i in intervals)

    # ─── WRITE TIMELINE EVENT ─────────────────────────────────────
    def write_event(self, event: dict):
        with open(TIMELINE_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(event) + "\n")

    # ─── WRITE FULL SUMMARY ──────────────────────────────────────
    def write_summary(self):
        duration = (time.time() - self.first_request_time) if self.first_request_time else 0
        avg_response = round(sum(self.response_times) / len(self.response_times)) if self.response_times else 0

        lines = [
            "# SOVEREIGN BEHAVIOR ENGINE — Session Report v2.0",
            f"**Generated**: {datetime.datetime.now().isoformat()}",
            f"**Capture Duration**: {round(duration)}s ({round(duration/60, 1)} min)",
            f"**Current State**: `{self.current_state}`",
            "",
            "---",
            "",
            "## 📊 Session Summary",
            "",
            f"| Metric | Value |",
            f"|--------|-------|",
            f"| Total Requests | {self.total_requests} |",
            f"| Total Bytes Sent | {self.total_bytes_out:,} |",
            f"| Total Bytes Received | {self.total_bytes_in:,} |",
            f"| Avg Response Time | {avg_response}ms |",
            f"| Anomalies Detected | {len(self.anomalies)} |",
            f"| Patterns Detected | {len(self.detected_patterns)} |",
            "",
            "---",
            "",
            "## 🏷️ Behavior Classification",
            "",
            "| Behavior | Count | % of Total |",
            "|----------|-------|-----------|",
        ]

        total = max(self.total_requests, 1)
        for behavior, count in self.classifications.most_common():
            pct = round(count / total * 100, 1)
            lines.append(f"| **{behavior}** | {count} | {pct}% |")

        # ─── State History ───
        lines.extend(["", "---", "", "## 🔄 State Transitions", ""])
        for sh in self.state_history[-10:]:
            lines.append(f"- `{sh['state']}` for {sh['duration_sec']}s → ended {sh['ended_at'].split('T')[1][:8]}")
        lines.append(f"- `{self.current_state}` *(current)*")

        # ─── Endpoint Frequency ───
        lines.extend(["", "---", "", "## 📡 Endpoint Frequency", "",
                       "| Endpoint | Calls | Avg Interval |",
                       "|----------|-------|-------------|"])
        for path, times in sorted(self.endpoint_history.items(), key=lambda x: -len(x[1])):
            count = len(times)
            if count > 1:
                intervals = [times[i] - times[i-1] for i in range(1, len(times))]
                avg = round(sum(intervals) / len(intervals), 1)
                lines.append(f"| `{path}` | {count} | {avg}s |")
            else:
                lines.append(f"| `{path}` | {count} | — |")

        # ─── Causal Graph ───
        if self.causal_chains:
            lines.extend(["", "---", "", "## 🔗 Causal Graph (last 10)", ""])
            for chain in self.causal_chains[-10:]:
                status_icon = "✅" if chain["response_status"] == 200 else "❌"
                lines.append(
                    f"- **{chain['cause']}** → `{chain['request_path']}` "
                    f"→ {status_icon} {chain['response_status']} "
                    f"({chain['round_trip_ms']}ms) "
                    f"← {chain['response_payload']['category']} "
                    f"({chain['response_payload']['size_label']})"
                )

        # ─── Response Timing ───
        if self.response_times:
            lines.extend(["", "---", "", "## ⏱️ Response Timing", ""])
            lines.append(f"- **Fastest**: {min(self.response_times)}ms")
            lines.append(f"- **Slowest**: {max(self.response_times)}ms")
            lines.append(f"- **Average**: {avg_response}ms")
            lines.append(f"- **Samples**: {len(self.response_times)}")

        # ─── Anomalies ───
        if self.anomalies:
            lines.extend(["", "---", "", "## 🚨 Anomalies Detected", ""])
            for a in self.anomalies[-10:]:
                icon = {"CRITICAL": "🔴", "WARNING": "🟡", "INFO": "🔵"}.get(a["severity"], "⚪")
                lines.append(f"- {icon} **{a['rule']}**: {a['message']}")

        # ─── Detected Patterns ───
        if self.detected_patterns:
            lines.extend(["", "---", "", "## 🔁 Detected Patterns", ""])
            for p in self.detected_patterns:
                lines.append(f"- `{p['pattern']}` — repeated {p['repetitions']}+ times")

        # ─── Timeline (last 15) ───
        lines.extend(["", "---", "", "## 📜 Timeline (last 15 events)", ""])
        for event in self.events[-15:]:
            ts = event["timestamp"].split("T")[1][:8]
            conf = event["confidence"]
            anom = " 🚨" if event.get("anomalies") else ""
            daily = " [DAILY]" if event["is_daily_endpoint"] else ""
            lines.append(
                f"- `{ts}` [{event['system_state']}] "
                f"**{event['behavior']}** (confidence: {conf['score']}{conf['label']}) "
                f"→ `{event['method']} {event['path']}` "
                f"| payload: {event['payload']['category']} ({event['payload']['size_label']})"
                f"{daily}{anom}"
            )
            if conf['reasons']:
                lines.append(f"  - *{'; '.join(conf['reasons'])}*")

        with open(SUMMARY_FILE, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

        # Also write causal graph separately
        if self.causal_chains:
            with open(CAUSAL_FILE, "w", encoding="utf-8") as f:
                f.write("# Causal Graph\n\n")
                for chain in self.causal_chains:
                    f.write(
                        f"{chain['cause']} → {chain['request_path']} "
                        f"→ {chain['response_status']} ({chain['round_trip_ms']}ms) "
                        f"← {chain['response_payload']['category']}\n"
                    )


# ═══════════════════════════════════════════════════════════════════
# MITMPROXY HOOKS
# ═══════════════════════════════════════════════════════════════════
engine = BehaviorEngineV2()

def request(flow: http.HTTPFlow) -> None:
    host = flow.request.pretty_host
    if "cloudcode" not in host and "googleapis" not in host:
        return

    event = engine.classify(flow)
    engine.write_event(event)

    # ─── Console Output ───
    icons = {
        "startup_burst": "🚀", "idle_polling": "⏰",
        "triggered_on_activity": "⌨️", "auth_refresh": "🔑",
        "model_check": "🤖", "metrics_upload": "📊", "unknown": "❓",
    }
    icon = icons.get(event["behavior"], "❓")
    conf = event["confidence"]
    daily = " [DAILY]" if event["is_daily_endpoint"] else ""
    anom_flag = " 🚨 ANOMALY" if event.get("anomalies") else ""

    print(
        f'{icon} [{event["system_state"]}] {event["behavior"]} '
        f'(conf: {conf["score"]}) '
        f'{event["method"]} {event["path"]} '
        f'| {event["payload"]["category"]} ({event["payload"]["size_label"]})'
        f'{daily}{anom_flag}'
    )
    if conf["reasons"]:
        print(f'   └─ {"; ".join(conf["reasons"])}')
    if event.get("anomalies"):
        for a in event["anomalies"]:
            print(f'   🚨 {a["severity"]}: {a["message"]}')


def response(flow: http.HTTPFlow) -> None:
    host = flow.request.pretty_host
    if "cloudcode" not in host and "googleapis" not in host:
        return
    engine.track_response(flow)
    engine.write_summary()
