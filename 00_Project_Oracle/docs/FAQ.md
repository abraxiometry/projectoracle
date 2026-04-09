# Frequently Asked Questions

## General

### What is The Oracle?
A behavioral intelligence engine that tells you whether an application is trustworthy
by analyzing its network behavior — without decrypting any traffic.

### Do I need to decrypt HTTPS traffic?
No. The Oracle's entire design is built to provide verdicts without payload inspection.
It analyzes timing, frequency, payload sizes, endpoints, and correlates them with
your local actions. If the verdict is "CLEAN" or "NOT NEEDED," you're done.

### Does The Oracle modify my system?
No. It reads network traffic (via proxy) and local input events (via Win32 API).
It writes only to the `behavior_log/` directory. No system files are touched.

### Does The Oracle phone home?
No. Zero network calls. Pure local execution. The code is open — verify it yourself.

---

## The Sentinel

### Is the Sentinel a keylogger?
No. The Sentinel detects whether a key is pressed, not which key. It calls
`GetAsyncKeyState()` which returns a boolean per virtual key code. It does not
record keystrokes, passwords, or text content. It records: "a key was pressed at
timestamp X" — nothing more.

### Does the Sentinel see my passwords?
No. It does not capture key identity, only key timing.

### Can I run The Oracle without the Sentinel?
Yes. The Oracle works standalone. Without Sentinel data, trigger correlation
won't be available, but classification, anomaly detection, and verdicts still work.

---

## Verdicts

### What do the verdict levels mean?
- **CLEAN** — Behavior matches known-good patterns. No concerns.
- **CONTAMINATED** — Some behavior doesn't match expected patterns. Minor concerns.
- **HOSTILE** — Behavior significantly deviates from expectations. Investigate.

### What does the trust score measure?
It's a 0.0–1.0 rating of how well the observed behavior matches expected patterns:
- Penalizes: idle requests, large idle payloads, unknown endpoints, dogfood routing
- Rewards: clean silence, action-driven traffic, known endpoint patterns

### What does "Phase 2 Recommendation" mean?
After running controlled experiments, The Oracle tells you whether payload decryption
(Phase 2) would provide additional useful evidence, or whether the behavioral evidence
is already sufficient.

---

## Profiles

### What is a profile?
A JSON file that defines what "normal" looks like for a specific application.
It contains known endpoints, expected behavior patterns, and thresholds.

### Can I create my own profile?
Yes. Copy `profiles/generic_electron.profile.json`, rename it, and edit the
`targetHosts`, `knownEndpoints`, and `burstProfiles` to match your target app.

### How do I know which profile to use?
Use `antigravity_ide.profile.json` for Google's Antigravity IDE.
Use `generic_electron.profile.json` for any other Electron app.
Create a new one for anything else.

---

## Experiments

### How long do experiments take?
- Quick mode (idle + typing): ~75 seconds
- Full suite (all 5 tests): ~7 minutes
- Extended idle test alone: 5 minutes

### Can experiments affect my work?
No. They only observe traffic during controlled conditions.
The idle test asks you to do nothing. The typing test asks you to type randomly.
Nothing is modified.

---

## Troubleshooting

### The Oracle shows zero events
See [TROUBLESHOOTING.md](TROUBLESHOOTING.md)

### mitmproxy won't start
See [TROUBLESHOOTING.md](TROUBLESHOOTING.md)

### The trust score seems wrong
Scores are only meaningful with sufficient data. Run at least 10 minutes of
capture with both active and idle periods before trusting the score.
