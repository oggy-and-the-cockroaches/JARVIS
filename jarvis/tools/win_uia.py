"""Windows UI Automation (UIAutomationCore) & SendInput keyboard/mouse tools."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import time
from typing import Any

from jarvis.safety.gate import RiskLevel
from jarvis.tools.registry import ToolRegistry
from jarvis.tools.win_vision import ensure_dpi_aware, map_capture_point

INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x01000
WHEEL_DELTA = 120


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.wintypes.LONG),
        ("dy", ctypes.wintypes.LONG),
        ("mouseData", ctypes.wintypes.DWORD),
        ("dwFlags", ctypes.wintypes.DWORD),
        ("time", ctypes.wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.wintypes.DWORD),
        ("union", _INPUT_UNION),
    ]


def _send_mouse_flags(flags: int, mouse_data: int = 0) -> None:
    """Dispatch a Win32 SendInput mouse event."""
    inp = _INPUT(
        type=INPUT_MOUSE,
        union=_INPUT_UNION(
            mi=_MOUSEINPUT(
                dx=0,
                dy=0,
                mouseData=ctypes.wintypes.DWORD(mouse_data).value,
                dwFlags=flags,
                time=0,
                dwExtraInfo=None,
            )
        ),
    )
    ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))


def _resolve_coords(x: int, y: int, coordinate_space: str) -> tuple[int, int] | None:
    """Resolve coordinates in either 'screen' or 'screenshot' space."""
    space = coordinate_space.strip().lower()
    if space == "screen":
        return int(x), int(y)
    if space == "screenshot":
        return map_capture_point(x, y)
    return None


def _move_cursor_physical(x: int, y: int) -> None:
    """Move cursor to physical screen coordinates with DPI awareness enabled."""
    ensure_dpi_aware()
    ctypes.windll.user32.SetCursorPos(int(x), int(y))
    time.sleep(0.02)


VK_MAP: dict[str, int] = {
    "ctrl": 0x11,
    "control": 0x11,
    "alt": 0x12,
    "shift": 0x10,
    "win": 0x5B,
    "enter": 0x0D,
    "return": 0x0D,
    "tab": 0x09,
    "esc": 0x1B,
    "escape": 0x1B,
    "space": 0x20,
    "backspace": 0x08,
    "delete": 0x2E,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pgup": 0x21,
    "pagedown": 0x22,
    "pgdn": 0x22,
    "insert": 0x2D,
    "apps": 0x5D,
    "menu": 0x5D,
    **{f"f{i}": 0x6F + i for i in range(1, 13)},
}


def inspect_active_ui(max_depth: int = 3) -> dict[str, Any]:
    """Inspect interactive UI Automation controls in the current foreground window."""
    import uiautomation as auto

    root = auto.GetForegroundControl()
    if root is None:
        return {"ok": False, "error": "No foreground control found."}

    controls: list[dict[str, Any]] = []

    def walk(ctrl: Any, depth: int) -> None:
        if depth > max_depth or len(controls) >= 60:
            return
        name = (ctrl.Name or "").strip()
        ctype = ctrl.ControlTypeName or ""
        if name:
            controls.append({"name": name, "type": ctype, "depth": depth})
        for child in ctrl.GetChildren():
            walk(child, depth + 1)

    walk(root, 0)
    return {"ok": True, "window": root.Name, "controls": controls}


def click_ui_element(name: str, control_type: str | None = None) -> dict[str, Any]:
    """Find and invoke/click a UI element by Name in the foreground window."""
    import uiautomation as auto

    root = auto.GetForegroundControl()
    if root is None:
        return {"ok": False, "error": "No foreground control found."}

    kwargs: dict[str, Any] = {"Name": name, "searchDepth": 6}
    if control_type:
        kwargs["ControlType"] = getattr(auto.ControlType, control_type, None)

    target = root.Control(**{k: v for k, v in kwargs.items() if v is not None})
    if not target.Exists(maxSearchSeconds=2.0):
        return {"ok": False, "error": f"UI element '{name}' not found."}

    try:
        target.GetInvokePattern().Invoke()
    except Exception:
        target.Click()
    return {"ok": True, "clicked": name}


def type_text(text: str) -> dict[str, Any]:
    """Type Unicode text into the active window using uiautomation SendKeys."""
    import uiautomation as auto

    auto.SendKeys(text, waitTime=0.02)
    return {"ok": True, "typed_length": len(text)}


def press_hotkey(keys: list[str]) -> dict[str, Any]:
    """Press a combination of keys simultaneously (e.g. ['ctrl', 'c'])."""
    user32 = ctypes.windll.user32
    vks: list[int] = []
    for k in keys:
        kl = k.strip().lower()
        if kl in VK_MAP:
            vks.append(VK_MAP[kl])
        elif len(kl) == 1:
            vks.append(ord(kl.upper()))
        else:
            return {"ok": False, "error": f"Unsupported key: '{k}'"}

    for vk in vks:
        user32.keybd_event(vk, 0, 0, 0)
    for vk in reversed(vks):
        user32.keybd_event(vk, 0, 2, 0)
    return {"ok": True, "keys": keys}


_BUTTON_FLAGS: dict[str, tuple[int, int]] = {
    "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
    "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
}


def mouse_move(
    x: int,
    y: int,
    coordinate_space: str = "screen",
) -> dict[str, Any]:
    """Move the cursor to (x, y) coordinates."""
    resolved = _resolve_coords(x, y, coordinate_space)
    if resolved is None:
        return {"ok": False, "error": f"Unsupported coordinate_space: '{coordinate_space}'"}
    px, py = resolved
    _move_cursor_physical(px, py)
    return {"ok": True, "x": px, "y": py}


def mouse_click(
    x: int,
    y: int,
    button: str = "left",
    double_click: bool = False,
    coordinate_space: str = "screen",
) -> dict[str, Any]:
    """Move the cursor to (x, y) and perform a left, right, or middle click."""
    btn = button.strip().lower()
    flags = _BUTTON_FLAGS.get(btn)
    if flags is None:
        return {"ok": False, "error": f"Unsupported mouse button: '{button}'"}

    resolved = _resolve_coords(x, y, coordinate_space)
    if resolved is None:
        return {"ok": False, "error": f"Unsupported coordinate_space: '{coordinate_space}'"}

    px, py = resolved
    _move_cursor_physical(px, py)
    down_flag, up_flag = flags
    clicks = 2 if double_click else 1
    for idx in range(clicks):
        _send_mouse_flags(down_flag)
        time.sleep(0.01)
        _send_mouse_flags(up_flag)
        if idx + 1 < clicks:
            time.sleep(0.05)
    return {"ok": True, "x": px, "y": py, "button": btn, "double_click": double_click}


def mouse_scroll(
    clicks: int = 3,
    direction: str = "down",
    x: int | None = None,
    y: int | None = None,
    coordinate_space: str = "screen",
) -> dict[str, Any]:
    """Scroll the mouse wheel up, down, left, or right (optionally at (x, y))."""
    dir_norm = direction.strip().lower()
    if dir_norm not in {"up", "down", "left", "right"}:
        return {"ok": False, "error": f"Unsupported scroll direction: '{direction}'"}

    if x is not None and y is not None:
        resolved = _resolve_coords(x, y, coordinate_space)
        if resolved is None:
            return {"ok": False, "error": f"Unsupported coordinate_space: '{coordinate_space}'"}
        _move_cursor_physical(resolved[0], resolved[1])

    steps = max(1, abs(int(clicks)))
    if dir_norm in {"up", "down"}:
        delta = WHEEL_DELTA if dir_norm == "up" else -WHEEL_DELTA
        flag = MOUSEEVENTF_WHEEL
    else:
        delta = WHEEL_DELTA if dir_norm == "right" else -WHEEL_DELTA
        flag = MOUSEEVENTF_HWHEEL

    for _ in range(steps):
        _send_mouse_flags(flag, mouse_data=delta)
        time.sleep(0.01)
    return {"ok": True, "direction": dir_norm, "clicks": steps}


def mouse_drag(
    start_x: int,
    start_y: int,
    end_x: int,
    end_y: int,
    button: str = "left",
    duration_ms: int = 250,
    coordinate_space: str = "screen",
) -> dict[str, Any]:
    """Press and drag the mouse from (start_x, start_y) to (end_x, end_y)."""
    btn = button.strip().lower()
    flags = _BUTTON_FLAGS.get(btn)
    if flags is None:
        return {"ok": False, "error": f"Unsupported mouse button: '{button}'"}

    start_pt = _resolve_coords(start_x, start_y, coordinate_space)
    end_pt = _resolve_coords(end_x, end_y, coordinate_space)
    if start_pt is None or end_pt is None:
        return {"ok": False, "error": f"Unsupported coordinate_space: '{coordinate_space}'"}

    sx, sy = start_pt
    ex, ey = end_pt
    down_flag, up_flag = flags

    _move_cursor_physical(sx, sy)
    _send_mouse_flags(down_flag)
    time.sleep(0.02)

    steps = max(5, min(40, int(duration_ms) // 15))
    step_delay = max(0.005, (max(50, int(duration_ms)) / 1000.0) / steps)
    for i in range(1, steps + 1):
        nx = int(round(sx + (ex - sx) * (i / steps)))
        ny = int(round(sy + (ey - sy) * (i / steps)))
        ctypes.windll.user32.SetCursorPos(nx, ny)
        time.sleep(step_delay)

    _send_mouse_flags(up_flag)
    return {"ok": True, "start": [sx, sy], "end": [ex, ey], "button": btn}


def register_uia_tools(registry: ToolRegistry) -> None:
    """Register UI Automation, keyboard, and mouse input tools."""
    registry.register(
        name="inspect_active_ui",
        description="Inspect interactive UI elements (buttons, menus, text fields) in the active window.",
        parameters={
            "type": "object",
            "properties": {"max_depth": {"type": "integer", "minimum": 1, "maximum": 6}},
        },
        risk=RiskLevel.SAFE,
        handler=inspect_active_ui,
    )
    registry.register(
        name="click_ui_element",
        description="Click or invoke a named UI element in the active window.",
        parameters={
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "control_type": {"type": "string"},
            },
            "required": ["name"],
        },
        risk=RiskLevel.DESTRUCTIVE,
        handler=click_ui_element,
    )
    registry.register(
        name="type_text",
        description="Type text into the currently focused window.",
        parameters={
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
        risk=RiskLevel.DESTRUCTIVE,
        handler=type_text,
    )
    registry.register(
        name="press_hotkey",
        description="Press a keyboard shortcut such as ['ctrl', 'c'], ['shift', 'f10'], or ['apps'].",
        parameters={
            "type": "object",
            "properties": {"keys": {"type": "array", "items": {"type": "string"}}},
            "required": ["keys"],
        },
        risk=RiskLevel.DESTRUCTIVE,
        handler=press_hotkey,
    )
    registry.register(
        name="mouse_move",
        description="Move the mouse cursor to (x, y). Use coordinate_space='screenshot' when coordinates come from capture_screen.",
        parameters={
            "type": "object",
            "properties": {
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "coordinate_space": {"type": "string", "enum": ["screen", "screenshot"]},
            },
            "required": ["x", "y"],
        },
        risk=RiskLevel.MODERATE,
        handler=mouse_move,
    )
    registry.register(
        name="mouse_click",
        description="Move cursor to (x, y) and left-, right-, or middle-click. Use coordinate_space='screenshot' when coordinates come from capture_screen.",
        parameters={
            "type": "object",
            "properties": {
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "button": {"type": "string", "enum": ["left", "right", "middle"]},
                "double_click": {"type": "boolean"},
                "coordinate_space": {"type": "string", "enum": ["screen", "screenshot"]},
            },
            "required": ["x", "y"],
        },
        risk=RiskLevel.DESTRUCTIVE,
        handler=mouse_click,
    )
    registry.register(
        name="mouse_scroll",
        description="Scroll the mouse wheel up, down, left, or right (optionally at x, y).",
        parameters={
            "type": "object",
            "properties": {
                "clicks": {"type": "integer", "minimum": 1, "maximum": 50},
                "direction": {"type": "string", "enum": ["up", "down", "left", "right"]},
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "coordinate_space": {"type": "string", "enum": ["screen", "screenshot"]},
            },
        },
        risk=RiskLevel.MODERATE,
        handler=mouse_scroll,
    )
    registry.register(
        name="mouse_drag",
        description="Click and drag from (start_x, start_y) to (end_x, end_y). Use coordinate_space='screenshot' for capture_screen coords.",
        parameters={
            "type": "object",
            "properties": {
                "start_x": {"type": "integer"},
                "start_y": {"type": "integer"},
                "end_x": {"type": "integer"},
                "end_y": {"type": "integer"},
                "button": {"type": "string", "enum": ["left", "right", "middle"]},
                "duration_ms": {"type": "integer", "minimum": 50, "maximum": 3000},
                "coordinate_space": {"type": "string", "enum": ["screen", "screenshot"]},
            },
            "required": ["start_x", "start_y", "end_x", "end_y"],
        },
        risk=RiskLevel.DESTRUCTIVE,
        handler=mouse_drag,
    )
