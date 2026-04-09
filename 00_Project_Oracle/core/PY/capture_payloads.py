"""
SOVEREIGN PAYLOAD CAPTURE
Intercepts HTTPS traffic to Google Cloud Code endpoints and logs
the full request/response payloads to a file for forensic analysis.

Usage: mitmdump -s capture_payloads.py -p 8888
Then set HTTPS_PROXY=http://127.0.0.1:8888
"""
import json
import os
import datetime
from mitmproxy import http

OUTPUT_DIR = r"D:\Project X Google\captured_payloads"
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Targets we care about
TARGETS = [
    "cloudcode-pa.googleapis.com",
    "daily-cloudcode-pa.googleapis.com",
]

capture_count = 0

def request(flow: http.HTTPFlow) -> None:
    global capture_count
    host = flow.request.pretty_host
    
    if not any(t in host for t in TARGETS):
        return
    
    capture_count += 1
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{timestamp}_{capture_count}_{host.replace('.', '_')}"
    
    # Log request
    req_data = {
        "timestamp": str(datetime.datetime.now()),
        "capture_number": capture_count,
        "direction": "REQUEST",
        "method": flow.request.method,
        "url": flow.request.pretty_url,
        "host": host,
        "path": flow.request.path,
        "headers": dict(flow.request.headers),
        "content_length": len(flow.request.content) if flow.request.content else 0,
        "content_type": flow.request.headers.get("content-type", "unknown"),
    }
    
    # Try to decode body
    if flow.request.content:
        try:
            req_data["body_text"] = flow.request.content.decode("utf-8", errors="replace")
        except:
            req_data["body_hex"] = flow.request.content[:2000].hex()
    
    filepath = os.path.join(OUTPUT_DIR, f"REQ_{filename}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(req_data, f, indent=2, ensure_ascii=False)
    
    print(f"[CAPTURED] REQ #{capture_count}: {flow.request.method} {flow.request.path} -> {host} ({len(flow.request.content) if flow.request.content else 0} bytes)")


def response(flow: http.HTTPFlow) -> None:
    host = flow.request.pretty_host
    
    if not any(t in host for t in TARGETS):
        return
    
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{timestamp}_{host.replace('.', '_')}"
    
    resp_data = {
        "timestamp": str(datetime.datetime.now()),
        "direction": "RESPONSE",
        "status_code": flow.response.status_code,
        "url": flow.request.pretty_url,
        "host": host,
        "headers": dict(flow.response.headers),
        "content_length": len(flow.response.content) if flow.response.content else 0,
        "content_type": flow.response.headers.get("content-type", "unknown"),
    }
    
    if flow.response.content:
        try:
            resp_data["body_text"] = flow.response.content.decode("utf-8", errors="replace")
        except:
            resp_data["body_hex"] = flow.response.content[:2000].hex()
    
    filepath = os.path.join(OUTPUT_DIR, f"RESP_{filename}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(resp_data, f, indent=2, ensure_ascii=False)
    
    print(f"[CAPTURED] RESP: {flow.response.status_code} <- {flow.request.path} ({len(flow.response.content) if flow.response.content else 0} bytes)")
