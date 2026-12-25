"""Windows UI Automation (UIAutomationCore) & SendInput keyboard tools."""

from __future__ import annotations

import ctypes
from typing import Any

from jarvis.safety.gate import RiskLevel
from jarvis.tools.registry import ToolRegistry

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


def mouse_click(x: int, y: int, button: str = "left", double_click: bool = False) -> dict[str, Any]:
    """Move the cursor to (x, y) screen coordinates and perform a left or right click."""
    btn = button.strip().lower()
    if btn not in {"left", "right"}:
        return {"ok": False, "error": f"Unsupported mouse button: '{button}'"}

    user32 = ctypes.windll.user32
    user32.SetCursorPos(int(x), int(y))
    down_flag, up_flag = (0x0002, 0x0004) if btn == "left" else (0x0008, 0x0010)
    clicks = 2 if double_click else 1
    for _ in range(clicks):
        user32.mouse_event(down_flag, 0, 0, 0, 0)
        user32.mouse_event(up_flag, 0, 0, 0, 0)
    return {"ok": True, "x": int(x), "y": int(y), "button": btn, "double_click": double_click}


def register_uia_tools(registry: ToolRegistry) -> None:
    """Register UI Automation and keyboard input tools."""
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
        name="mouse_click",
        description="Move cursor to screen (x, y) coordinates and left-click or right-click.",
        parameters={
            "type": "object",
            "properties": {
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "button": {"type": "string", "enum": ["left", "right"]},
                "double_click": {"type": "boolean"},
            },
            "required": ["x", "y"],
        },
        risk=RiskLevel.DESTRUCTIVE,
        handler=mouse_click,
    )
