"""Windows System Status, Brightness (WMI), Clipboard, and Toast Notification tools."""

from __future__ import annotations

from typing import Any

from jarvis.safety.gate import RiskLevel
from jarvis.tools.registry import ToolRegistry


def get_system_status() -> dict[str, Any]:
    """Return CPU %, RAM usage, disk usage, and battery status."""
    import psutil

    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("C:\\")
    battery = psutil.sensors_battery()
    battery_info = None
    if battery is not None:
        battery_info = {
            "percent": round(battery.percent, 1),
            "plugged_in": bool(battery.power_plugged),
        }

    return {
        "ok": True,
        "cpu_percent": psutil.cpu_percent(interval=0.2),
        "ram_percent": mem.percent,
        "ram_used_gb": round(mem.used / (1024**3), 2),
        "ram_total_gb": round(mem.total / (1024**3), 2),
        "disk_c_percent": disk.percent,
        "battery": battery_info,
    }


def set_brightness(level: int) -> dict[str, Any]:
    """Set internal display brightness (0-100) via WMI."""
    import wmi

    clamped = max(0, min(100, int(level)))
    c = wmi.WMI(namespace="wmi")
    methods = c.WmiMonitorBrightnessMethods()
    if not methods:
        return {"ok": False, "error": "No WMI-controllable display found."}
    methods[0].WmiSetBrightness(clamped, 0)
    return {"ok": True, "brightness": clamped}


def get_clipboard() -> dict[str, Any]:
    """Read text from the Windows clipboard."""
    import win32clipboard

    win32clipboard.OpenClipboard()
    try:
        if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
            text = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
        else:
            text = ""
    finally:
        win32clipboard.CloseClipboard()
    return {"ok": True, "text": text}


def set_clipboard(text: str) -> dict[str, Any]:
    """Write text to the Windows clipboard."""
    import win32clipboard

    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardText(text, win32clipboard.CF_UNICODETEXT)
    finally:
        win32clipboard.CloseClipboard()
    return {"ok": True, "length": len(text)}


def send_notification(title: str, message: str) -> dict[str, Any]:
    """Display a native Windows Toast notification."""
    from winotify import Notification

    toast = Notification(app_id="JARVIS", title=title, msg=message)
    toast.show()
    return {"ok": True, "title": title, "message": message}


def register_system_tools(registry: ToolRegistry) -> None:
    """Register system status, brightness, clipboard, and notification tools."""
    registry.register(
        name="get_system_status",
        description="Get CPU, RAM, C: drive usage, and battery status.",
        parameters={"type": "object", "properties": {}},
        risk=RiskLevel.SAFE,
        handler=get_system_status,
    )
    registry.register(
        name="set_brightness",
        description="Set screen brightness between 0 and 100 on supported laptops/displays.",
        parameters={
            "type": "object",
            "properties": {"level": {"type": "integer", "minimum": 0, "maximum": 100}},
            "required": ["level"],
        },
        risk=RiskLevel.MODERATE,
        handler=set_brightness,
    )
    registry.register(
        name="get_clipboard",
        description="Read the current text contents of the Windows clipboard.",
        parameters={"type": "object", "properties": {}},
        risk=RiskLevel.SAFE,
        handler=get_clipboard,
    )
    registry.register(
        name="set_clipboard",
        description="Copy text to the Windows clipboard.",
        parameters={
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
        risk=RiskLevel.MODERATE,
        handler=set_clipboard,
    )
    registry.register(
        name="send_notification",
        description="Show a native Windows Toast notification.",
        parameters={
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "message": {"type": "string"},
            },
            "required": ["title", "message"],
        },
        risk=RiskLevel.MODERATE,
        handler=send_notification,
    )
