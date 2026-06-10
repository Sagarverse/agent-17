# 👻 Ghost MCQ Solver

An invisible, lightweight, and stealthy multiple-choice question (MCQ) solver for macOS. By monitoring screen content and utilizing the Google Gemini API, it provides correct answers on-demand via native, disguised system notifications.

---

## ✨ Key Features & "Ghost" Architecture

Unlike typical automation tools, the Ghost MCQ Solver is designed to run in complete background stealth mode:
- **No GUI Footprint**: No dock icons, window instances, overlays, or menu bar status items are created.
- **Native OS Commands**: Bypasses screen recording permissions by using the native macOS utility `/usr/sbin/screencapture` (which replicates standard OS behaviors and doesn't hook into browser or window-manager processes).
- **Disguised Notifications**: Delivers answers through macOS native notification banners (via `osascript`), appearing as standard system/calendar reminders.
- **Listen-Only Input Tap**: Uses a clean Quartz event listener (`kCGEventTapOptionListenOnly`) to detect a **double-tap of the Shift key**. It does not intercept, modify, or block your keystrokes, ensuring zero interference with normal system behavior.
- **Format-optimized Outputs**: Delivers only the correct option indicators (e.g., `A, C`) to keep notification text short, discrete, and direct.

---

## 🛠️ Installation & Setup

### 1. Prerequisites
- **macOS** (since it utilizes Quartz APIs, native screencapture, and AppleScript notifications).
- **Python 3.x**

### 2. Dependencies
Install the required macOS-specific Python bindings:
```bash
pip3 install pyobjc-framework-Quartz
```

### 3. Clone & Prepare
1. Place the files in your directory:
   - `ghost.py` (The main script)
   - `debug_keys.py` (An optional script to test key/flag detection)
2. Create a `.env` file by copying the template:
   ```bash
   cp .env.example .env
   ```
3. Open `.env` and set your Gemini API key:
   ```env
   GEMINI_API_KEY=AIzaSy...
   ```
   *You can get a free key from [Google AI Studio](https://aistudio.google.com).*

---

## 🚀 Usage

### Running the script
Start the script in the terminal:
```bash
python3 ghost.py
```

### Triggering the Solver
1. Position the MCQ on your screen.
2. **Double-tap the Shift key** quickly (within a 0.45s window).
3. The script will:
   - Perform a native screen capture in the background.
   - Send the image to the Gemini API.
   - Deliver a standard macOS notification banner containing the correct option(s):
     ```
     Reminder: ✅ Option: A, C
     ```

---

## 🔍 Debugging Keystrokes
If the double-tap detection does not seem to trigger:
1. Run the key debugger:
   ```bash
   python3 debug_keys.py
   ```
2. Press `Shift` and watch the printed flags in the console. Ensure your terminal has **Accessibility** permissions:
   - Go to **System Settings** → **Privacy & Security** → **Accessibility**.
   - Make sure your terminal app (e.g., Terminal, iTerm2, or VS Code) is turned **ON**.

---

## 📄 License
This project is for educational and study assistance purposes only.
