"""Screen Vision tools: capture full screen or active window for multimodal Gemini analysis."""

from __future__ import annotations

import io
from typing import Any

from jarvis.safety.gate import RiskLevel
from jarvis.tools.registry import ToolRegistry


def _get_capture_region(target: str) -> dict[str, int] | None:
    """Return an mss monitor/region dict for 'active_window', or None for full primary screen."""
    if target.strip().lower() != "active_window":
        return None
    import win32gui

    hwnd = win32gui.GetForegroundWindow()
    if not hwnd:
        return None
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    width = max(1, right - left)
    height = max(1, bottom - top)
    return {"left": left, "top": top, "width": width, "height": height}


def capture_screen(target: str = "full") -> dict[str, Any]:
    """Capture the screen or active window as a compressed JPEG for Gemini vision."""
    import mss
    from PIL import Image

    region = _get_capture_region(target)
    with mss.mss() as sct:
        monitor = region if region is not None else sct.monitors[1]
        raw = sct.grab(monitor)
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")

    max_width = 1600
    if img.width > max_width:
        ratio = max_width / img.width
        img = img.resize((max_width, max(1, int(img.height * ratio))), Image.Resampling.LANCZOS)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return {
        "ok": True,
        "target": target,
        "width": img.width,
        "height": img.height,
        "_image_bytes": buf.getvalue(),
        "_image_mime": "image/jpeg",
    }


def register_vision_tools(registry: ToolRegistry) -> None:
    """Register screen capture / vision tools."""
    registry.register(
        name="capture_screen",
        description=(
            "Capture a screenshot of the full primary screen or the active_window so JARVIS can see "
            "what is currently on screen (errors, UI layout, text, images)."
        ),
        parameters={
            "type": "object",
            "properties": {
                "target": {
                    "type": "string",
                    "enum": ["full", "active_window"],
                    "description": "Capture 'full' primary monitor or just 'active_window'.",
                }
            },
        },
        risk=RiskLevel.SAFE,
        handler=capture_screen,
    )
