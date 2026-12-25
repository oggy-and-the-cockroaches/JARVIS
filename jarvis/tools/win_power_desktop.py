"""Windows Power, Virtual Desktops, Dark/Light Theme, and Network Status tools."""

from __future__ import annotations

import ctypes
import subprocess
import winreg
from typing import Any

from jarvis.safety.gate import RiskLevel
from jarvis.tools.registry import ToolRegistry

_PERSONALIZE_SUBKEY = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"


def lock_workstation() -> dict[str, Any]:
    """Lock the Windows workstation immediately."""
    ok = bool(ctypes.windll.user32.LockWorkStation())
    return {"ok": ok}


def sleep_pc() -> dict[str, Any]:
    """Put the Windows PC to sleep via powrprof.dll."""
    rc = ctypes.windll.powrprof.SetSuspendState(False, True, False)
    return {"ok": bool(rc)}


def toggle_dark_mode(enabled: bool) -> dict[str, Any]:
    """Enable or disable Windows Dark Mode for apps and system UI."""
    value = 0 if enabled else 1
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _PERSONALIZE_SUBKEY, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, "AppsUseLightTheme", 0, winreg.REG_DWORD, value)
        winreg.SetValueEx(key, "SystemUsesLightTheme", 0, winreg.REG_DWORD, value)
    # Broadcast WM_SETTINGCHANGE so Explorer & apps refresh theme
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "ImmersiveColorSet", 2, 1000, None)
    return {"ok": True, "dark_mode": bool(enabled)}


def virtual_desktop(action: str) -> dict[str, Any]:
    """Control Windows 10/11 Virtual Desktops: next, previous, new, or close."""
    act = action.strip().lower()
    combos: dict[str, list[int]] = {
        "next": [0x5B, 0x11, 0x27],      # Win + Ctrl + Right
        "previous": [0x5B, 0x11, 0x25],  # Win + Ctrl + Left
        "new": [0x5B, 0x11, 0x44],       # Win + Ctrl + D
        "close": [0x5B, 0x11, 0x73],     # Win + Ctrl + F4
    }
    vks = combos.get(act)
    if vks is None:
        return {"ok": False, "error": f"Unsupported virtual desktop action: {action}"}

    user32 = ctypes.windll.user32
    for vk in vks:
        user32.keybd_event(vk, 0, 0, 0)
    for vk in reversed(vks):
        user32.keybd_event(vk, 0, 2, 0)
    return {"ok": True, "action": act}


def get_network_status() -> dict[str, Any]:
    """Return active network interfaces and Wi-Fi SSID/signal info."""
    import psutil

    stats = psutil.net_if_stats()
    active_ifaces = [
        {"name": name, "speed_mbps": info.speed}
        for name, info in stats.items()
        if info.isup
    ]
    wifi_info = ""
    try:
        res = subprocess.run(
            ["netsh", "wlan", "show", "interfaces"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        if res.returncode == 0:
            wifi_info = (res.stdout or "").strip()
    except Exception:
        pass
    return {"ok": True, "active_interfaces": active_ifaces, "wifi_details": wifi_info}


def register_power_desktop_tools(registry: ToolRegistry) -> None:
    """Register power, theme, virtual desktop, and network tools."""
    registry.register(
        name="lock_workstation",
        description="Lock the Windows screen immediately.",
        parameters={"type": "object", "properties": {}},
        risk=RiskLevel.DESTRUCTIVE,
        handler=lock_workstation,
    )
    registry.register(
        name="sleep_pc",
        description="Put the Windows PC to sleep.",
        parameters={"type": "object", "properties": {}},
        risk=RiskLevel.DESTRUCTIVE,
        handler=sleep_pc,
    )
    registry.register(
        name="toggle_dark_mode",
        description="Switch Windows Dark Mode on (enabled=true) or Light Mode on (enabled=false).",
        parameters={
            "type": "object",
            "properties": {"enabled": {"type": "boolean"}},
            "required": ["enabled"],
        },
        risk=RiskLevel.MODERATE,
        handler=toggle_dark_mode,
    )
    registry.register(
        name="virtual_desktop",
        description="Switch or manage Windows virtual desktops: next, previous, new, or close.",
        parameters={
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["next", "previous", "new", "close"]}
            },
            "required": ["action"],
        },
        risk=RiskLevel.MODERATE,
        handler=virtual_desktop,
    )
    registry.register(
        name="get_network_status",
        description="Get active network interfaces and Wi-Fi connection status.",
        parameters={"type": "object", "properties": {}},
        risk=RiskLevel.SAFE,
        handler=get_network_status,
    )
