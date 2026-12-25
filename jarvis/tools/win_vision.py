"""Screen Vision tools: capture full screen or active window for multimodal Gemini analysis."""

from __future__ import annotations

import ctypes
import io
import threading
from typing import Any

from jarvis.safety.gate import RiskLevel
from jarvis.tools.registry import ToolRegistry

_CAPTURE_LOCK = threading.Lock()
_LAST_CAPTURE: dict[str, Any] | None = None


def ensure_dpi_aware() -> None:
    """Enable Per-Monitor V2 DPI awareness so screen capture and mouse coords match 1:1."""
    try:
        user32 = ctypes.windll.user32
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
        if hasattr(user32, "SetProcessDpiAwarenessContext"):
            if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
                return
        if hasattr(user32, "SetProcessDPIAware"):
            user32.SetProcessDPIAware()
    except Exception:
        pass


def get_last_capture_meta() -> dict[str, Any] | None:
    """Return metadata from the most recent capture_screen call."""
    with _CAPTURE_LOCK:
        return dict(_LAST_CAPTURE) if _LAST_CAPTURE is not None else None


def map_capture_point(x: int | float, y: int | float) -> tuple[int, int]:
    """Map (x, y) from the last captured image coordinates to physical screen coordinates."""
    meta = get_last_capture_meta()
    if meta is None:
        return int(round(x)), int(round(y))
    screen_x = meta["origin_x"] + float(x) * meta["scale_x"]
    screen_y = meta["origin_y"] + float(y) * meta["scale_y"]
    return int(round(screen_x)), int(round(screen_y))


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
    global _LAST_CAPTURE
    import mss
    from PIL import Image

    ensure_dpi_aware()
    region = _get_capture_region(target)
    with mss.mss() as sct:
        monitor = region if region is not None else sct.monitors[1]
        raw = sct.grab(monitor)
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")

    orig_width, orig_height = img.width, img.height
    max_width = 1920
    if img.width > max_width:
        ratio = max_width / img.width
        img = img.resize((max_width, max(1, int(img.height * ratio))), Image.Resampling.LANCZOS)

    scale_x = orig_width / img.width
    scale_y = orig_height / img.height
    origin_x = int(monitor.get("left", 0))
    origin_y = int(monitor.get("top", 0))

    with _CAPTURE_LOCK:
        _LAST_CAPTURE = {
            "target": target,
            "origin_x": origin_x,
            "origin_y": origin_y,
            "orig_width": orig_width,
            "orig_height": orig_height,
            "width": img.width,
            "height": img.height,
            "scale_x": scale_x,
            "scale_y": scale_y,
        }

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return {
        "ok": True,
        "target": target,
        "width": img.width,
        "height": img.height,
        "origin_x": origin_x,
        "origin_y": origin_y,
        "scale_x": round(scale_x, 4),
        "scale_y": round(scale_y, 4),
        "note": "Use coordinate_space='screenshot' in mouse tools when passing coordinates read from this image.",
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
