"""Win32 Window & Application Control tools (user32 / kernel32 / ShellExecute)."""

from __future__ import annotations

import ctypes
import subprocess
import webbrowser
from typing import Any

from jarvis.safety.gate import RiskLevel
from jarvis.tools.registry import ToolRegistry

COMMON_APPS: dict[str, str] = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "paint": "mspaint.exe",
    "explorer": "explorer.exe",
    "cmd": "cmd.exe",
    "powershell": "powershell.exe",
    "terminal": "wt.exe",
    "task manager": "taskmgr.exe",
    "settings": "ms-settings:",
    "edge": "msedge.exe",
    "chrome": "chrome.exe",
    "vscode": "code",
}


def _find_windows_by_query(title_query: str) -> list[dict[str, Any]]:
    """Find visible top-level windows whose title contains title_query (case-insensitive)."""
    import win32gui
    import win32process
    import psutil

    query = title_query.strip().lower()
    matches: list[dict[str, Any]] = []

    def enum_cb(hwnd: int, _extra: Any) -> None:
        if not win32gui.IsWindowVisible(hwnd):
            return
        title = win32gui.GetWindowText(hwnd)
        if not title:
            return
        if query and query not in title.lower():
            return
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        proc_name = ""
        try:
            proc_name = psutil.Process(pid).name()
        except Exception:
            pass
        matches.append({"hwnd": hwnd, "title": title, "pid": pid, "process": proc_name})

    win32gui.EnumWindows(enum_cb, None)
    return matches


def list_windows() -> dict[str, Any]:
    """List all visible top-level windows."""
    windows = _find_windows_by_query("")
    return {"ok": True, "count": len(windows), "windows": windows[:50]}


def focus_window(title_query: str) -> dict[str, Any]:
    """Restore and bring a matching window to the foreground."""
    import win32con
    import win32gui

    matches = _find_windows_by_query(title_query)
    if not matches:
        return {"ok": False, "error": f"No visible window matching '{title_query}'."}

    target = matches[0]
    hwnd = target["hwnd"]
    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    try:
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        # Windows foreground lock fallback: briefly attach/alt-key nudge
        ctypes.windll.user32.keybd_event(0x12, 0, 0, 0)
        ctypes.windll.user32.keybd_event(0x12, 0, 2, 0)
        win32gui.SetForegroundWindow(hwnd)
    return {"ok": True, "focused": target}


def manage_window(title_query: str, action: str) -> dict[str, Any]:
    """Minimize, maximize, restore, or snap a matching window left/right."""
    import win32con
    import win32gui

    matches = _find_windows_by_query(title_query)
    if not matches:
        return {"ok": False, "error": f"No visible window matching '{title_query}'."}

    hwnd = matches[0]["hwnd"]
    act = action.strip().lower()

    if act == "minimize":
        win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
    elif act == "maximize":
        win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
    elif act == "restore":
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    elif act in {"snap_left", "snap_right"}:
        screen_w = ctypes.windll.user32.GetSystemMetrics(0)
        screen_h = ctypes.windll.user32.GetSystemMetrics(1)
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        x = 0 if act == "snap_left" else screen_w // 2
        win32gui.MoveWindow(hwnd, x, 0, screen_w // 2, screen_h - 40, True)
    else:
        return {"ok": False, "error": f"Unsupported action '{action}'."}

    return {"ok": True, "window": matches[0], "action": act}


def launch_app(app_name_or_path: str) -> dict[str, Any]:
    """Launch an application or URL by friendly name, executable, or URI."""
    target = COMMON_APPS.get(app_name_or_path.strip().lower(), app_name_or_path.strip())
    if target.startswith(("http://", "https://")):
        webbrowser.open(target)
        return {"ok": True, "opened_url": target}
    if target.startswith("ms-"):
        import os

        os.startfile(target)  # noqa: S606
        return {"ok": True, "launched": target}

    proc = subprocess.Popen(target, shell=False)
    return {"ok": True, "launched": target, "pid": proc.pid}


def open_url(url: str) -> dict[str, Any]:
    """Open a website URL in the user's default Windows web browser."""
    target = url.strip()
    if not target:
        return {"ok": False, "error": "URL cannot be empty."}
    if not target.startswith(("http://", "https://")):
        target = f"https://{target}"
    opened = webbrowser.open(target, new=2)
    return {"ok": bool(opened), "opened_url": target}


def close_window(title_query: str) -> dict[str, Any]:
    """Send WM_CLOSE to the first matching window."""
    import win32con
    import win32gui

    matches = _find_windows_by_query(title_query)
    if not matches:
        return {"ok": False, "error": f"No visible window matching '{title_query}'."}

    target = matches[0]
    win32gui.PostMessage(target["hwnd"], win32con.WM_CLOSE, 0, 0)
    return {"ok": True, "closed": target}


def register_window_tools(registry: ToolRegistry) -> None:
    """Register Win32 window and app management tools."""
    registry.register(
        name="list_windows",
        description="List currently open visible Windows desktop windows with titles and process names.",
        parameters={"type": "object", "properties": {}},
        risk=RiskLevel.SAFE,
        handler=list_windows,
    )
    registry.register(
        name="focus_window",
        description="Bring a window matching title_query to the foreground.",
        parameters={
            "type": "object",
            "properties": {"title_query": {"type": "string", "description": "Substring of the window title."}},
            "required": ["title_query"],
        },
        risk=RiskLevel.MODERATE,
        handler=focus_window,
    )
    registry.register(
        name="manage_window",
        description="Minimize, maximize, restore, snap_left, or snap_right a matching window.",
        parameters={
            "type": "object",
            "properties": {
                "title_query": {"type": "string", "description": "Substring of the window title."},
                "action": {
                    "type": "string",
                    "enum": ["minimize", "maximize", "restore", "snap_left", "snap_right"],
                },
            },
            "required": ["title_query", "action"],
        },
        risk=RiskLevel.MODERATE,
        handler=manage_window,
    )
    registry.register(
        name="launch_app",
        description="Launch a Windows application by common name (e.g. notepad, calc, explorer, settings, chrome) or path.",
        parameters={
            "type": "object",
            "properties": {"app_name_or_path": {"type": "string"}},
            "required": ["app_name_or_path"],
        },
        risk=RiskLevel.MODERATE,
        handler=launch_app,
    )
    registry.register(
        name="open_url",
        description="Open a website URL visibly in the user's default web browser.",
        parameters={
            "type": "object",
            "properties": {"url": {"type": "string", "description": "Website URL to open in browser."}},
            "required": ["url"],
        },
        risk=RiskLevel.MODERATE,
        handler=open_url,
    )
    registry.register(
        name="close_window",
        description="Close a window matching title_query.",
        parameters={
            "type": "object",
            "properties": {"title_query": {"type": "string"}},
            "required": ["title_query"],
        },
        risk=RiskLevel.DESTRUCTIVE,
        handler=close_window,
    )
