# JARVIS v1 — Windows AI Control System

A modular AI desktop control system for Windows powered by the **Gemini API** (with a swappable `BrainProvider` interface) and **Windows API** (Win32, Core Audio COM, UI Automation, WMI, Clipboard, Toast Notifications).

## Setup

1. Create and activate a virtual environment:
   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   ```
2. Install dependencies:
   ```powershell
   pip install -e ".[dev]"
   ```
3. Configure your API key:
   ```powershell
   Copy-Item .env.example .env
   # Edit .env and set GEMINI_API_KEY
   ```

## Usage

- **CLI Mode:**
  ```powershell
  python -m jarvis --mode cli
  ```
- **Voice Mode (Push-to-Talk + TTS):**
  ```powershell
  python -m jarvis --mode voice
  ```

## Safety Modes

- `MODERATE` (default): `SAFE` and `MODERATE` Windows actions execute automatically; `DESTRUCTIVE` actions (closing apps/processes, moving files, UI clicking/typing, PowerShell) require explicit confirmation.
- `SAFE`: Only read-only actions auto-execute.
- `STRICT`: Every tool call requires confirmation.
