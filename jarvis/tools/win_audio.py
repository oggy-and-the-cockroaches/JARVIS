"""Windows Core Audio COM (pycaw) & Media Key tools."""

from __future__ import annotations

import ctypes
from typing import Any

from jarvis.safety.gate import RiskLevel
from jarvis.tools.registry import ToolRegistry

MEDIA_VK_CODES: dict[str, int] = {
    "play_pause": 0xB3,
    "next": 0xB0,
    "previous": 0xB1,
    "stop": 0xB2,
}


def _get_endpoint_volume() -> Any:
    """Acquire the Windows Core Audio IAudioEndpointVolume COM interface."""
    from ctypes import POINTER, cast
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

    devices = AudioUtilities.GetSpeakers()
    interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return cast(interface, POINTER(IAudioEndpointVolume))


def get_volume() -> dict[str, Any]:
    """Get current master volume percentage (0-100) and mute state."""
    vol = _get_endpoint_volume()
    scalar = vol.GetMasterVolumeLevelScalar()
    muted = bool(vol.GetMute())
    return {"ok": True, "volume": round(scalar * 100), "muted": muted}


def set_volume(level: int) -> dict[str, Any]:
    """Set master volume percentage (0-100)."""
    clamped = max(0, min(100, int(level)))
    vol = _get_endpoint_volume()
    vol.SetMasterVolumeLevelScalar(clamped / 100.0, None)
    return {"ok": True, "volume": clamped}


def set_mute(muted: bool) -> dict[str, Any]:
    """Mute or unmute master audio."""
    vol = _get_endpoint_volume()
    vol.SetMute(1 if muted else 0, None)
    return {"ok": True, "muted": bool(muted)}


def media_control(action: str) -> dict[str, Any]:
    """Send a Windows media virtual key (play_pause, next, previous, stop)."""
    vk = MEDIA_VK_CODES.get(action.strip().lower())
    if vk is None:
        return {"ok": False, "error": f"Unknown media action: {action}"}
    user32 = ctypes.windll.user32
    user32.keybd_event(vk, 0, 0, 0)
    user32.keybd_event(vk, 0, 2, 0)
    return {"ok": True, "action": action}


def _get_audio_sessions() -> list[Any]:
    """Return active Windows audio sessions via pycaw."""
    from pycaw.pycaw import AudioUtilities

    return [s for s in AudioUtilities.GetAllSessions() if s.Process is not None]


def list_audio_sessions() -> dict[str, Any]:
    """List applications that currently have an active Windows audio session."""
    sessions = []
    for session in _get_audio_sessions():
        vol = session.SimpleAudioVolume
        sessions.append(
            {
                "app": session.Process.name(),
                "pid": session.Process.pid,
                "volume": round(vol.GetMasterVolume() * 100),
                "muted": bool(vol.GetMute()),
            }
        )
    return {"ok": True, "count": len(sessions), "sessions": sessions}


def set_app_volume(app_name: str, level: int) -> dict[str, Any]:
    """Set volume (0-100) for all audio sessions matching app_name."""
    query = app_name.strip().lower()
    clamped = max(0, min(100, int(level)))
    updated: list[str] = []
    for session in _get_audio_sessions():
        pname = session.Process.name()
        if query in pname.lower():
            session.SimpleAudioVolume.SetMasterVolume(clamped / 100.0, None)
            updated.append(pname)
    if not updated:
        return {"ok": False, "error": f"No active audio session matching '{app_name}'."}
    return {"ok": True, "updated_apps": updated, "volume": clamped}


def set_app_mute(app_name: str, muted: bool) -> dict[str, Any]:
    """Mute or unmute all audio sessions matching app_name."""
    query = app_name.strip().lower()
    updated: list[str] = []
    for session in _get_audio_sessions():
        pname = session.Process.name()
        if query in pname.lower():
            session.SimpleAudioVolume.SetMute(1 if muted else 0, None)
            updated.append(pname)
    if not updated:
        return {"ok": False, "error": f"No active audio session matching '{app_name}'."}
    return {"ok": True, "updated_apps": updated, "muted": bool(muted)}


def register_audio_tools(registry: ToolRegistry) -> None:
    """Register Core Audio and media playback tools."""
    registry.register(
        name="get_volume",
        description="Get the current Windows master speaker volume (0-100) and mute state.",
        parameters={"type": "object", "properties": {}},
        risk=RiskLevel.SAFE,
        handler=get_volume,
    )
    registry.register(
        name="set_volume",
        description="Set the Windows master speaker volume between 0 and 100.",
        parameters={
            "type": "object",
            "properties": {"level": {"type": "integer", "minimum": 0, "maximum": 100}},
            "required": ["level"],
        },
        risk=RiskLevel.MODERATE,
        handler=set_volume,
    )
    registry.register(
        name="set_mute",
        description="Mute or unmute Windows master audio.",
        parameters={
            "type": "object",
            "properties": {"muted": {"type": "boolean"}},
            "required": ["muted"],
        },
        risk=RiskLevel.MODERATE,
        handler=set_mute,
    )
    registry.register(
        name="media_control",
        description="Control media playback: play_pause, next, previous, or stop.",
        parameters={
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["play_pause", "next", "previous", "stop"]}
            },
            "required": ["action"],
        },
        risk=RiskLevel.MODERATE,
        handler=media_control,
    )
    registry.register(
        name="list_audio_sessions",
        description="List apps currently playing or holding Windows audio sessions with their volume and mute state.",
        parameters={"type": "object", "properties": {}},
        risk=RiskLevel.SAFE,
        handler=list_audio_sessions,
    )
    registry.register(
        name="set_app_volume",
        description="Set the volume (0-100) for a specific app (e.g. chrome, spotify, vlc).",
        parameters={
            "type": "object",
            "properties": {
                "app_name": {"type": "string"},
                "level": {"type": "integer", "minimum": 0, "maximum": 100},
            },
            "required": ["app_name", "level"],
        },
        risk=RiskLevel.MODERATE,
        handler=set_app_volume,
    )
    registry.register(
        name="set_app_mute",
        description="Mute or unmute a specific app's audio session.",
        parameters={
            "type": "object",
            "properties": {
                "app_name": {"type": "string"},
                "muted": {"type": "boolean"},
            },
            "required": ["app_name", "muted"],
        },
        risk=RiskLevel.MODERATE,
        handler=set_app_mute,
    )
