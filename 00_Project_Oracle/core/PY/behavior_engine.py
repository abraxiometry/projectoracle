"""
SOVEREIGN BEHAVIOR ENGINE v1.0
Translates raw network signals into human-readable behavior classifications.

Converts mitmproxy traffic into plain English:
  "idle polling"
  "triggered on typing"
  "startup burst"
  "auth refresh"
  "model check"
  "metrics upload"

Usage: mitmdump -s behavior_engine.py -p 8080
   or: mitmweb -s behavior_engine.py -p 8080
"""

import os
import json
import time
import datetime
from collections import deque
from mitmproxy import http

# ─── CONFIG ───────────────────────────────────────────────────────
OUTPUT_DIR = r"D:\Project X Google\behavior_log"
os.makedirs(OUTPUT_DIR, exist_ok=True)

LOG_FILE = os.path.join(OUTPUT_DIR, "behavior_timeline.jsonl")
SUMMARY_FILE = os.path.join(OUTPUT_DIR, "behavior_summary.md")

# ─── STATE ────────────────────────────────────────────────────────
class BehaviorEngine:
    def __init__(self):
        self.events = []
        self.request_times = deque(maxlen=200)
        self.endpoint_history = {}   # endpoint -> list of timestamps
        self.startup_window = 15.0   # seconds after first request = "startup"
        self.burst_threshold = 2.0   # seconds between requests = "burst"
        self.poll_tolerance = 5.0    # seconds tolerance for regular intervals
        self.first_request_time = None
        self.last_request_time = None
        self.total_bytes_out = 0
        self.total_bytes_in = 0
        self.total_requests = 0
        self.classifications = {
            "startup_burst": 0,
            "idle_polling": 0,
            "triggered_on_activity": 0,
            "auth_refresh": 0,
            "model_check": 0,
            "metrics_upload": 0,
            "unknown": 0,
        }

    def classify(self, flow: http.HTTPFlow) -> dict:
        """Classify a single request into human behavior."""
        now = time.time()
        url = flow.request.pretty_url
        path = flow.request.path
        host = flow.request.pretty_host
        method = flow.request.method
        content_len = len(flow.request.content) if flow.request.content else 0

        # Track timing
        if self.first_request_time is None:
            self.first_request_time = now

        time_since_start = now - self.first_request_time
        time_since_last = (now - self.last_request_time) if self.last_request_time else 0

        # Track per-endpoint history
        if path not in self.endpoint_history:
            self.endpoint_history[path] = []
        self.endpoint_history[path].append(now)

        self.last_request_time = now
        self.request_times.append(now)
        self.total_requests += 1
        self.total_bytes_out += content_len

        # ─── CLASSIFICATION LOGIC ─────────────────────────────────

        # 1. Endpoint-based classification (strongest signal)
        if "loadCodeAssist" in path:
            if time_since_start < self.startup_window:
                behavior = "startup_burst"
                meaning = "IDE just launched — loading AI code assist on startup"
            elif self._is_regular_interval(path):
                behavior = "idle_polling"
                meaning = "Scheduled heartbeat — fires whether you're typing or not"
            else:
                behavior = "triggered_on_activity"
                meaning = "Code assist request — possibly triggered by your editing"

        elif "fetchAvailableModels" in path:
            behavior = "model_check"
            meaning = "Checking which AI models are available"

        elif "recordCodeAssistMetrics" in path:
            behavior = "metrics_upload"
            meaning = "Uploading usage metrics — what you accepted/rejected"

        elif "auth" in path.lower() or "token" in path.lower() or "oauth" in path.lower():
            behavior = "auth_refresh"
            meaning = "Refreshing authentication token"

        elif "onboarding" in path.lower():
            behavior = "startup_burst"
            meaning = "Onboarding check — first-run or session initialization"

        elif "credits" in path.lower():
            behavior = "model_check"
            meaning = "Checking credit balance for AI usage"

        # 2. Timing-based classification (fallback)
        elif time_since_start < self.startup_window:
            behavior = "startup_burst"
            meaning = "Request within startup window — initialization"

        elif time_since_last < self.burst_threshold:
            behavior = "triggered_on_activity"
            meaning = "Rapid follow-up request — likely triggered by user action"

        elif self._is_regular_interval(path):
            behavior = "idle_polling"
            meaning = "Regular interval pattern — automated polling"

        else:
            behavior = "unknown"
            meaning = "Unclassified request — needs manual review"

        self.classifications[behavior] += 1

        # ─── BUILD EVENT ──────────────────────────────────────────
        event = {
            "timestamp": datetime.datetime.now().isoformat(),
            "behavior": behavior,
            "meaning": meaning,
            "method": method,
            "host": host,
            "path": path,
            "bytes_out": content_len,
            "time_since_start_sec": round(time_since_start, 1),
            "time_since_last_sec": round(time_since_last, 1),
            "is_daily_endpoint": "daily-" in host,
        }

        self.events.append(event)
        return event

    def _is_regular_interval(self, path: str) -> bool:
        """Detect if an endpoint fires on a regular schedule."""
        times = self.endpoint_history.get(path, [])
        if len(times) < 3:
            return False
        intervals = [times[i] - times[i-1] for i in range(1, len(times))]
        if not intervals:
            return False
        avg = sum(intervals) / len(intervals)
        # Check if all intervals are within tolerance of the average
        return all(abs(i - avg) < self.poll_tolerance for i in intervals)

    def track_response(self, flow: http.HTTPFlow):
        """Track response size."""
        if flow.response and flow.response.content:
            self.total_bytes_in += len(flow.response.content)

    def write_event(self, event: dict):
        """Append event to the timeline log."""
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(event) + "\n")

    def write_summary(self):
        """Write a human-readable summary."""
        duration = (time.time() - self.first_request_time) if self.first_request_time else 0

        lines = [
            "# BEHAVIOR ENGINE — Live Summary",
            f"**Generated**: {datetime.datetime.now().isoformat()}",
            f"**Capture Duration**: {round(duration)} seconds",
            f"**Total Requests**: {self.total_requests}",
            f"**Total Bytes Sent**: {self.total_bytes_out:,}",
            f"**Total Bytes Received**: {self.total_bytes_in:,}",
            "",
            "## Behavior Classification",
            "",
            "| Behavior | Count | Meaning |",
            "|----------|-------|---------|",
        ]

        meanings = {
            "startup_burst": "Initialization — fires once at launch",
            "idle_polling": "Automated heartbeat — fires on schedule, no user action",
            "triggered_on_activity": "Possibly triggered by editing or user action",
            "auth_refresh": "OAuth token refresh",
            "model_check": "Checking available AI models",
            "metrics_upload": "Uploading behavioral metrics to Google",
            "unknown": "Unclassified — needs review",
        }

        for behavior, count in sorted(self.classifications.items(), key=lambda x: -x[1]):
            if count > 0:
                lines.append(f"| **{behavior}** | {count} | {meanings.get(behavior, '')} |")

        # Endpoint frequency table
        lines.extend([
            "",
            "## Endpoint Frequency",
            "",
            "| Endpoint | Calls | Avg Interval |",
            "|----------|-------|-------------|",
        ])

        for path, times in sorted(self.endpoint_history.items(), key=lambda x: -len(x[1])):
            count = len(times)
            if count > 1:
                intervals = [times[i] - times[i-1] for i in range(1, len(times))]
                avg_interval = round(sum(intervals) / len(intervals), 1)
                lines.append(f"| `{path}` | {count} | {avg_interval}s |")
            else:
                lines.append(f"| `{path}` | {count} | — |")

        # Daily endpoint flag
        daily_events = [e for e in self.events if e.get("is_daily_endpoint")]
        if daily_events:
            lines.extend([
                "",
                "## ⚠️ DAILY/DOGFOOD ENDPOINT TRAFFIC",
                f"**{len(daily_events)} requests** routed to `daily-cloudcode-pa.googleapis.com`",
            ])

        lines.append("")
        lines.append("## Full Timeline (last 20 events)")
        lines.append("")
        for event in self.events[-20:]:
            ts = event["timestamp"].split("T")[1][:8]
            lines.append(
                f"- `{ts}` **{event['behavior']}** → "
                f"`{event['method']} {event['path']}` "
                f"({event['bytes_out']} bytes) — {event['meaning']}"
            )

        with open(SUMMARY_FILE, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))


# ─── MITMPROXY HOOKS ─────────────────────────────────────────────
engine = BehaviorEngine()

def request(flow: http.HTTPFlow) -> None:
    host = flow.request.pretty_host
    # Only process Google Cloud Code traffic
    if "cloudcode" not in host and "googleapis" not in host:
        return

    event = engine.classify(flow)
    engine.write_event(event)

    # Print human-readable output
    icon = {
        "startup_burst": "🚀",
        "idle_polling": "⏰",
        "triggered_on_activity": "⌨️",
        "auth_refresh": "🔑",
        "model_check": "🤖",
        "metrics_upload": "📊",
        "unknown": "❓",
    }.get(event["behavior"], "❓")

    daily_flag = " [DAILY/DOGFOOD]" if event["is_daily_endpoint"] else ""
    print(
        f'{icon} {event["behavior"]}: '
        f'{event["method"]} {event["path"]} '
        f'({event["bytes_out"]} bytes){daily_flag} '
        f'— {event["meaning"]}'
    )

def response(flow: http.HTTPFlow) -> None:
    host = flow.request.pretty_host
    if "cloudcode" not in host and "googleapis" not in host:
        return
    engine.track_response(flow)
    # Update summary after every response
    engine.write_summary()
