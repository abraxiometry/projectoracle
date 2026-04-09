"""
THE SENTINEL — Local System Event Monitor

Captures local user activity and writes timestamped events:
  - Keyboard activity (any key pressed)
  - Mouse movement (significant distance)
  - Active window changes (focus switches)  
  - Idle detection (no input for N seconds)

Writes events to a shared JSONL file that The Oracle reads
for trigger correlation.

Uses the Forge's pendingTimers debounce pattern — each event type
has its own timer that coalesces rapid-fire signals into single events.

Usage: python sentinel.py
       (runs in background, Ctrl+C to stop)

Requirements: Windows only (uses ctypes for Win32 API)
Forked from The Forge of Axiometry (Sentinel.js debounce pattern).
"""

import os
import sys
import json
import time
import ctypes
import ctypes.wintypes
import datetime
import threading
from collections import deque

# ─── CONFIG ───────────────────────────────────────────────────────
SENTINEL_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(os.path.dirname(SENTINEL_DIR), "behavior_log")
EVENTS_FILE = os.path.join(OUTPUT_DIR, "sentinel_events.jsonl")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Thresholds
MOUSE_MOVE_THRESHOLD = 50      # pixels of movement to count as "moved"
IDLE_THRESHOLD = 10.0           # seconds with no input = idle
POLL_INTERVAL = 0.1             # how often to check (100ms)
DEBOUNCE_MS = 75                # debounce window (forked from Forge: WATCH_DEBOUNCE_MS)

# ─── Win32 API ────────────────────────────────────────────────────
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint),
        ("dwTime", ctypes.c_uint),
    ]


def get_cursor_pos():
    pt = POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def get_foreground_window_title():
    hwnd = user32.GetForegroundWindow()
    length = user32.GetWindowTextLengthW(hwnd)
    if length == 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def get_idle_duration():
    """Get seconds since last user input (keyboard or mouse)."""
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    user32.GetLastInputInfo(ctypes.byref(lii))
    millis = kernel32.GetTickCount() - lii.dwTime
    return millis / 1000.0


def is_any_key_pressed():
    """Check if any key is currently pressed."""
    for vk in range(1, 255):
        if user32.GetAsyncKeyState(vk) & 0x8000:
            return True
    return False


# ═══════════════════════════════════════════════════════════════════
#  DEBOUNCED EVENT EMITTER (forked from Forge Sentinel.js)
#
#  The Forge pattern: pendingTimers Map + schedulePathCheck()
#  Each event type gets its own timer. If the same type fires again
#  within DEBOUNCE_MS, the old timer is cancelled and a new one starts.
#  The event only emits once the debounce window closes.
# ═══════════════════════════════════════════════════════════════════
class DebouncedEmitter:
    """Forge-style debounced event emitter using pendingTimers pattern."""

    def __init__(self, debounce_ms=DEBOUNCE_MS):
        self.debounce_sec = debounce_ms / 1000.0
        self.pending_timers = {}      # key → threading.Timer
        self.pending_details = {}     # key → latest details
        self.lock = threading.Lock()
        self.event_count = 0
        self.recent_events = deque(maxlen=100)

    def schedule(self, event_type, details=None):
        """Schedule an event emission. If the same type fires again
        within the debounce window, the previous timer is cancelled
        and details are updated to the latest values."""
        key = event_type

        with self.lock:
            # Cancel existing timer for this event type
            existing = self.pending_timers.get(key)
            if existing:
                existing.cancel()

            # Store latest details
            self.pending_details[key] = details or {}

            # Start new timer
            timer = threading.Timer(
                self.debounce_sec,
                self._fire,
                args=[key, event_type]
            )
            timer.daemon = True
            timer.start()
            self.pending_timers[key] = timer

    def _fire(self, key, event_type):
        """Actually emit the event after debounce window closes."""
        with self.lock:
            details = self.pending_details.pop(key, {})
            self.pending_timers.pop(key, None)

        self.event_count += 1
        event = {
            "timestamp": datetime.datetime.now().isoformat(),
            "epoch": time.time(),
            "type": event_type,
            "details": details,
            "n": self.event_count,
        }
        self.recent_events.append(event)

        # Write to shared JSONL (append-only ledger pattern)
        with open(EVENTS_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(event) + "\n")

        # Console output
        icons = {
            "KEY_PRESS": "⌨️",
            "MOUSE_MOVE": "🖱️",
            "WINDOW_FOCUS": "🪟",
            "IDLE_START": "💤",
            "IDLE_END": "⏰",
        }
        icon = icons.get(event_type, "·")
        ts = datetime.datetime.now().strftime("%H:%M:%S.%f")[:12]
        detail_str = ""
        if details:
            if "title" in details:
                detail_str = f" → {details['title'][:60]}"
            elif "duration" in details:
                detail_str = f" ({details['duration']}s)"

        print(f"  {icon} [{ts}] {event_type}{detail_str}")

    def shutdown(self):
        """Cancel all pending timers (forked from Forge shutdown())."""
        with self.lock:
            for timer in self.pending_timers.values():
                timer.cancel()
            self.pending_timers.clear()
            self.pending_details.clear()


# ═══════════════════════════════════════════════════════════════════
#  SENTINEL ENGINE
# ═══════════════════════════════════════════════════════════════════
class Sentinel:
    def __init__(self):
        self.last_mouse_pos = get_cursor_pos()
        self.last_window_title = get_foreground_window_title()
        self.last_mouse_event_time = 0
        self.was_idle = False
        self.idle_start = None
        self.running = True

        # Debounced emitter (Forge pattern)
        self.emitter = DebouncedEmitter(DEBOUNCE_MS)

    def check_keyboard(self):
        """Detect keyboard activity — debounced."""
        if is_any_key_pressed():
            self.emitter.schedule("KEY_PRESS")

    def check_mouse(self):
        """Detect significant mouse movement — debounced."""
        x, y = get_cursor_pos()
        lx, ly = self.last_mouse_pos
        dist = ((x - lx)**2 + (y - ly)**2) ** 0.5

        if dist > MOUSE_MOVE_THRESHOLD:
            now = time.time()
            if now - self.last_mouse_event_time > 0.5:
                self.last_mouse_event_time = now
                self.last_mouse_pos = (x, y)
                self.emitter.schedule("MOUSE_MOVE", {"distance": round(dist)})
        elif dist > 5:
            self.last_mouse_pos = (x, y)

    def check_window(self):
        """Detect active window changes — debounced."""
        title = get_foreground_window_title()
        if title != self.last_window_title and title:
            prev = self.last_window_title
            self.last_window_title = title
            self.emitter.schedule("WINDOW_FOCUS", {
                "title": title,
                "previous": prev[:60]
            })

    def check_idle(self):
        """Detect idle start/end transitions — immediate (not debounced)."""
        idle_secs = get_idle_duration()

        if idle_secs > IDLE_THRESHOLD and not self.was_idle:
            self.was_idle = True
            self.idle_start = time.time()
            # Idle transitions fire immediately — no debounce
            self.emitter._fire("__idle_start__", "IDLE_START")

        elif idle_secs < 2.0 and self.was_idle:
            duration = round(time.time() - self.idle_start, 1) if self.idle_start else 0
            self.was_idle = False
            self.idle_start = None
            self.emitter._fire("__idle_end__", "IDLE_END")

    def run(self):
        """Main polling loop with debounced event emission."""
        print()
        print("╔" + "═"*58 + "╗")
        print("║  THE SENTINEL — Local Event Monitor                      ║")
        print("║  Debounce: Forge pendingTimers pattern                    ║")
        print("╠" + "═"*58 + "╣")
        print(f"║  Output: {EVENTS_FILE[:48].ljust(48)} ║")
        print(f"║  Poll: {POLL_INTERVAL*1000:.0f}ms | Debounce: {DEBOUNCE_MS}ms | Idle: {IDLE_THRESHOLD}s          ║")
        print("║  Press Ctrl+C to stop                                    ║")
        print("╚" + "═"*58 + "╝")
        print()

        tick = 0
        window_check_mod = max(1, int(0.5 / POLL_INTERVAL))

        try:
            while self.running:
                self.check_keyboard()
                self.check_mouse()
                self.check_idle()

                # Check window less frequently
                if tick % window_check_mod == 0:
                    self.check_window()

                tick += 1
                time.sleep(POLL_INTERVAL)

        except KeyboardInterrupt:
            self.emitter.shutdown()
            print(f"\n{'='*60}")
            print(f"Sentinel stopped. {self.emitter.event_count} events captured.")
            print(f"{'='*60}")


# ═══════════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    sentinel = Sentinel()
    sentinel.run()
