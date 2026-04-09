# Troubleshooting

## Common Issues

---

### mitmproxy: command not found

**Cause**: mitmproxy is installed but not on PATH.

**Fix**: Use the full path:
```powershell
& "C:\Users\<you>\AppData\Local\Python\pythoncore-3.14-64\Scripts\mitmweb.exe" -s oracle.py -p 8080
```

Or add the Scripts directory to PATH:
```powershell
$env:PATH += ";C:\Users\<you>\AppData\Local\Python\pythoncore-3.14-64\Scripts"
```

---

### Oracle shows zero captured events

**Possible causes**:

1. **App not routed through proxy**
   - The app must be launched FROM the terminal where `HTTPS_PROXY` is set
   - Opening the app from Start Menu / taskbar won't route through the proxy
   - Fix: Set env vars, then launch from that same terminal

2. **Certificate pinning**
   - Some apps reject proxy certificates
   - You'll see TLS errors in mitmweb
   - This means the app is secure — it's actually a good sign
   - The Oracle can still see connection attempts (domains, timing)

3. **Wrong port**
   - Verify mitmweb is on port 8080: `netstat -an | findstr 8080`

4. **App uses different transport**
   - Some apps use WebSocket, gRPC, or custom protocols
   - mitmproxy handles HTTP/HTTPS/HTTP2 — not raw TCP

---

### Sentinel: access denied / permission error

**Cause**: Win32 API calls may require normal user permissions.

**Fix**: Run PowerShell as your normal user (NOT administrator).
Running as admin can actually cause issues with `GetForegroundWindow()`.

---

### Sentinel: high CPU usage

**Cause**: Default poll interval is 100ms.

**Fix**: Edit `sentinel.py`, increase `POLL_INTERVAL`:
```python
POLL_INTERVAL = 0.25  # 250ms instead of 100ms
```

---

### Experiment shows no network events but app is running

**Possible causes**:

1. **Timeline file doesn't exist yet**
   - Oracle must be running and capturing before experiments work
   - Check: `ls behavior_log/timeline.jsonl`

2. **App isn't making requests during the experiment window**
   - The heartbeat interval may be > 60 seconds
   - Try the Extended Idle test (5 minutes)

---

### Shadow run: 0% baseline explanation

**Cause**: No sentinel events in the log file.

**Fix**: Run `python sentinel.py` alongside Oracle during capture.
The shadow run needs both network events AND local events to correlate.

---

### Trust score is unexpectedly low

**Common reasons**:
- Dogfood/daily endpoints detected (automatic -0.1 penalty)
- Requests observed during classified idle periods
- Insufficient data (run longer)

**Debugging**: Check the "Trust Reasoning" section in `session_report.md`.
Every score component explains why.

---

### Profiles not loading

**Cause**: Profile JSON syntax error.

**Fix**: Validate your profile:
```powershell
python -c "import json; json.load(open('profiles/your.profile.json'))"
```

---

## Getting Help

1. Check the FAQ: `docs/FAQ.md`
2. Check the axioms: `FOUNDING_AXIOMS.md` — if a feature contradicts an axiom, it's a bug
3. Read the report outputs — they're designed to be self-explanatory
