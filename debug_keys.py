#!/usr/bin/env python3
"""Debug script to see what key events your Mac produces."""

import sys
import time
import threading

print("=" * 50)
print("  Key Event Debugger")
print("=" * 50)
print()
print("  Press Shift, fn, or any key to see events.")
print("  Press Ctrl+C to exit.")
print()

try:
    from Quartz import (
        CGEventTapCreate,
        CGEventGetFlags,
        CGEventGetType,
        kCGEventFlagsChanged,
        kCGEventKeyDown,
        kCGEventKeyUp,
        kCGSessionEventTap,
        kCGHeadInsertEventTap,
        kCGEventTapOptionListenOnly,
        CFMachPortCreateRunLoopSource,
        CFRunLoopGetCurrent,
        CFRunLoopAddSource,
        CFRunLoopRun,
        kCFRunLoopCommonModes,
    )
    print("✅ Quartz imported OK")
except ImportError:
    print("❌ Quartz import failed!")
    sys.exit(1)

SHIFT_FLAG = 0x20000
FN_FLAG = 0x800000
CTRL_FLAG = 0x40000
CMD_FLAG = 0x100000
ALT_FLAG = 0x80000

last_flags = [0]

def event_callback(proxy, event_type, event, refcon):
    flags = CGEventGetFlags(event)
    now = time.strftime("%H:%M:%S")
    
    if event_type == kCGEventFlagsChanged:
        changed = flags ^ last_flags[0]
        last_flags[0] = flags
        
        mods = []
        if flags & SHIFT_FLAG: mods.append("SHIFT")
        if flags & FN_FLAG: mods.append("FN")
        if flags & CTRL_FLAG: mods.append("CTRL")
        if flags & CMD_FLAG: mods.append("CMD")
        if flags & ALT_FLAG: mods.append("ALT")
        
        changed_names = []
        if changed & SHIFT_FLAG: changed_names.append("SHIFT")
        if changed & FN_FLAG: changed_names.append("FN")
        if changed & CTRL_FLAG: changed_names.append("CTRL")
        if changed & CMD_FLAG: changed_names.append("CMD")
        if changed & ALT_FLAG: changed_names.append("ALT")
        
        mod_str = "+".join(mods) if mods else "(none)"
        chg_str = "+".join(changed_names) if changed_names else "?"
        
        print(f"  [{now}] FLAGS_CHANGED | active: {mod_str} | changed: {chg_str} | raw: 0x{flags:08X}")
    
    elif event_type == kCGEventKeyDown:
        print(f"  [{now}] KEY_DOWN | raw_flags: 0x{flags:08X}")
    
    elif event_type == kCGEventKeyUp:
        print(f"  [{now}] KEY_UP | raw_flags: 0x{flags:08X}")
    
    return event

# Listen for flags changed + key down + key up
event_mask = (1 << kCGEventFlagsChanged) | (1 << kCGEventKeyDown) | (1 << kCGEventKeyUp)

tap = CGEventTapCreate(
    kCGSessionEventTap,
    kCGHeadInsertEventTap,
    kCGEventTapOptionListenOnly,
    event_mask,
    event_callback,
    None,
)

if tap is None:
    print("❌ Failed to create event tap!")
    print("   Go to: System Settings → Privacy & Security → Accessibility")
    print("   Add your Terminal app to the list.")
    sys.exit(1)

print("✅ Event tap created OK")
print()
print("--- Listening for events (press keys now) ---")
print()

source = CFMachPortCreateRunLoopSource(None, tap, 0)
CFRunLoopAddSource(CFRunLoopGetCurrent(), source, kCFRunLoopCommonModes)

try:
    CFRunLoopRun()
except KeyboardInterrupt:
    print("\nDone.")
