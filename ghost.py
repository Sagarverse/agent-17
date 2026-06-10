#!/usr/bin/env python3
"""
Ghost MCQ Solver — Invisible Screen Analyzer
=============================================
Double-tap Shift key → captures screen → Gemini solves the MCQ → macOS notification shows answer.

Ghost mode features:
  • No visible window, no overlay, no dock icon, no menu bar presence
  • Uses only native macOS APIs (screencapture, osascript) — looks like normal OS activity
  • No accessibility API hooks that proctoring can detect
  • Notification appears like a normal macOS notification (Calendar, Reminders, etc.)
  • No browser extension, no screen recording, no injection

Usage:
    python3 ghost.py
"""

import os
import sys
import io
import json
import time
import base64
import subprocess
import threading
import tempfile
import logging
from pathlib import Path

# ── Suppress all output for stealth ──────────────────────────
logging.disable(logging.CRITICAL)

# ── Configuration ────────────────────────────────────────────

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
DOUBLE_TAP_WINDOW = 0.45  # seconds between shift taps to count as double-tap
NOTIFICATION_TITLE = "Reminder"  # Disguise as a normal notification
COOLDOWN = 2.0  # seconds between solves to prevent spamming

# ── Load .env if present ─────────────────────────────────────

def load_env():
    """Load environment variables from .env file."""
    env_path = Path(__file__).parent / ".env"
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                os.environ.setdefault(key, value)


load_env()

# Reload after env
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")


# ── Native macOS Screenshot (no pyautogui needed) ────────────

def capture_screen_native() -> bytes:
    """
    Capture screenshot using native macOS 'screencapture' command.
    This is the same API the OS uses — completely invisible to proctoring.
    Returns PNG bytes.
    """
    # Use a temp file that auto-deletes
    tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    tmp_path = tmp.name
    tmp.close()

    try:
        # -x = no sound, -C = capture cursor, -S = capture screen (not window)
        subprocess.run(
            ["/usr/sbin/screencapture", "-x", "-C", "-S", tmp_path],
            capture_output=True,
            timeout=5,
        )
        with open(tmp_path, "rb") as f:
            return f.read()
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


# ── macOS Notification (disguised) ───────────────────────────

def send_notification(title: str, message: str):
    """
    Send a macOS notification via osascript.
    Looks like any normal system notification.
    """
    # Escape special characters for AppleScript
    safe_title = title.replace('"', '\\"').replace("'", "\\'")
    safe_msg = message.replace('"', '\\"').replace("'", "\\'")

    script = f'display notification "{safe_msg}" with title "{safe_title}"'
    subprocess.run(
        ["/usr/bin/osascript", "-e", script],
        capture_output=True,
        timeout=5,
    )


# ── Gemini API (direct HTTP — no SDK dependency to install) ──

def solve_mcq_with_gemini(screenshot_bytes: bytes) -> dict | None:
    """
    Send screenshot to Gemini API and get the MCQ answer.
    Uses direct HTTP REST API — no google-genai SDK needed.
    """
    if not GEMINI_API_KEY:
        send_notification(NOTIFICATION_TITLE, "⚠️ API key not set")
        return None

    b64_image = base64.b64encode(screenshot_bytes).decode("utf-8")

    prompt = (
        "Look at this screenshot. If there is a multiple-choice question (MCQ) visible, "
        "analyze it carefully.\n\n"
        "1. Read the question and ALL options thoroughly\n"
        "2. Use step-by-step reasoning to determine the correct answer\n"
        "3. Evaluate each option and explain why it's correct or incorrect\n\n"
        "Respond with JSON:\n"
        '{\n'
        '  "found": true/false,\n'
        '  "options": ["List of ONLY the correct option numbers or letters, e.g. \\"A\\" or \\"2\\". Include multiple if multiple are correct."],\n'
        '  "reasoning": "Brief explanation of why this is correct",\n'
        '  "confidence": 0.0 to 1.0\n'
        '}\n\n'
        "If no MCQ is found, set found to false.\n"
        "CRITICAL: Be accurate. Evaluate every option before answering."
    )

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {
                        "inline_data": {
                            "mime_type": "image/png",
                            "data": b64_image,
                        }
                    },
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }

    try:
        import urllib.request
        import urllib.error

        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        # Extract the text from Gemini response
        text = data["candidates"][0]["content"]["parts"][0]["text"]

        # Parse JSON from the response
        result = json.loads(text)
        return result

    except urllib.error.HTTPError as e:
        error_body = e.read().decode("utf-8", errors="replace")
        send_notification(NOTIFICATION_TITLE, f"API Error {e.code}")
        return None
    except json.JSONDecodeError:
        # Try to extract JSON from mixed text
        try:
            start = text.find("{")
            end = text.rfind("}") + 1
            if start >= 0 and end > start:
                return json.loads(text[start:end])
        except Exception:
            pass
        send_notification(NOTIFICATION_TITLE, "Parse error")
        return None
    except Exception as e:
        send_notification(NOTIFICATION_TITLE, f"Error: {str(e)[:50]}")
        return None


# ── Shift Key Double-Tap Detection (using Quartz Events) ─────

def start_shift_listener(callback):
    """
    Listen for Shift key double-tap using Quartz event tap.
    Monitors NSEventTypeFlagsChanged for the Shift modifier flag.
    Only triggers on clean shift taps (no other keys held).
    """
    try:
        from Quartz import (
            CGEventTapCreate,
            CGEventGetFlags,
            CGEventGetType,
            kCGEventFlagsChanged,
            kCGEventKeyDown,
            kCGSessionEventTap,
            kCGHeadInsertEventTap,
            kCGEventTapOptionListenOnly,
            CFMachPortCreateRunLoopSource,
            CFRunLoopGetCurrent,
            CFRunLoopAddSource,
            CFRunLoopRun,
            kCFRunLoopCommonModes,
        )
    except ImportError:
        print("ERROR: pyobjc-framework-Quartz is required.")
        print("Install it:  pip3 install pyobjc-framework-Quartz")
        sys.exit(1)

    # Shift key flag in macOS
    SHIFT_FLAG = 0x20000  # NSEventModifierFlagShift (1 << 17)
    # Other modifier flags we want to check are NOT held (Ctrl, Alt, Cmd, Fn)
    OTHER_MODIFIERS = 0x40000 | 0x80000 | 0x100000 | 0x800000

    state = {
        "last_press_time": 0,
        "shift_down": False,
        "any_key_during_shift": False,
    }

    def event_callback(proxy, event_type, event, refcon):
        flags = CGEventGetFlags(event)
        shift_pressed = bool(flags & SHIFT_FLAG)
        other_mods = bool(flags & OTHER_MODIFIERS)
        now = time.time()

        if event_type == kCGEventKeyDown:
            # A regular key was pressed while shift is down — not a clean shift tap
            if state["shift_down"]:
                state["any_key_during_shift"] = True
            return event

        if event_type == kCGEventFlagsChanged:
            if shift_pressed and not state["shift_down"]:
                # Shift just pressed down
                state["shift_down"] = True
                state["any_key_during_shift"] = False

            elif not shift_pressed and state["shift_down"]:
                # Shift just released
                state["shift_down"] = False

                # Only count as a clean tap if no other keys were pressed during this shift hold
                # and no other modifiers are currently held
                if not state["any_key_during_shift"] and not other_mods:
                    elapsed = now - state["last_press_time"]

                    if elapsed < DOUBLE_TAP_WINDOW:
                        # Double tap detected!
                        state["last_press_time"] = 0  # Reset to prevent triple-trigger
                        threading.Thread(target=callback, daemon=True).start()
                    else:
                        state["last_press_time"] = now

        return event  # Pass through — we don't modify the event

    # Create event tap (listen-only — doesn't modify events, less detectable)
    event_mask = (1 << kCGEventFlagsChanged) | (1 << kCGEventKeyDown)
    tap = CGEventTapCreate(
        kCGSessionEventTap,
        kCGHeadInsertEventTap,
        kCGEventTapOptionListenOnly,  # Listen only — no modification
        event_mask,
        event_callback,
        None,
    )

    if tap is None:
        print("ERROR: Failed to create event tap.")
        print("Grant Accessibility permission: System Settings → Privacy & Security → Accessibility")
        sys.exit(1)

    source = CFMachPortCreateRunLoopSource(None, tap, 0)
    CFRunLoopAddSource(CFRunLoopGetCurrent(), source, kCFRunLoopCommonModes)

    # This blocks — runs the event loop
    CFRunLoopRun()


# ── Main Ghost Solver ────────────────────────────────────────

class GhostSolver:
    """The main ghost MCQ solver controller."""

    def __init__(self):
        self._last_solve_time = 0
        self._solving = False

    def on_trigger(self):
        """Called when fn is double-tapped."""
        now = time.time()

        # Cooldown check
        if now - self._last_solve_time < COOLDOWN:
            return

        # Prevent concurrent solves
        if self._solving:
            return

        self._solving = True
        self._last_solve_time = now

        try:
            self._solve()
        finally:
            self._solving = False

    def _solve(self):
        """Capture screen, send to Gemini, show answer in notification."""
        # 1. Capture screen
        screenshot = capture_screen_native()
        if not screenshot:
            send_notification(NOTIFICATION_TITLE, "Screen capture failed")
            return

        # 2. Send to Gemini
        result = solve_mcq_with_gemini(screenshot)

        if not result:
            return  # Error notification already sent

        # 3. Show result
        if not result.get("found", False):
            send_notification(NOTIFICATION_TITLE, "No MCQ found on screen")
            return

        options = result.get("options", [])
        confidence = result.get("confidence", 0)
        reasoning = result.get("reasoning", "")

        # Format options nicely
        if isinstance(options, list) and options:
            short_answer = ", ".join(str(o) for o in options)
        else:
            short_answer = str(options) if options else "?"

        # Build notification message — keep it short and disguised
        if short_answer:
            msg = f"✅ Option: {short_answer}"
        else:
            msg = "✅ Done"

        send_notification(NOTIFICATION_TITLE, msg)


# ── Entry Point ──────────────────────────────────────────────

def main():
    if not GEMINI_API_KEY:
        print("=" * 50)
        print("  Ghost MCQ Solver")
        print("=" * 50)
        print()
        print("ERROR: GEMINI_API_KEY not set!")
        print()
        print("Set it in one of these ways:")
        print("  1. Create a .env file:  echo 'GEMINI_API_KEY=your_key' > .env")
        print("  2. Export it:           export GEMINI_API_KEY=your_key")
        print()
        print("Get a free key at: https://aistudio.google.com")
        sys.exit(1)

    print("=" * 50)
    print("  👻 Ghost MCQ Solver — Active")
    print("=" * 50)
    print()
    print(f"  Model:    {GEMINI_MODEL}")
    print(f"  Trigger:  Double-tap Shift key")
    print(f"  Output:   macOS Notification")
    print()
    print("  Press Shift twice quickly to solve an MCQ on screen.")
    print("  Press Ctrl+C to exit.")
    print()

    solver = GhostSolver()

    # Start the fn key listener (blocks on the event loop)
    try:
        start_shift_listener(solver.on_trigger)
    except KeyboardInterrupt:
        print("\n  👻 Ghost solver stopped.")
        sys.exit(0)


if __name__ == "__main__":
    main()
