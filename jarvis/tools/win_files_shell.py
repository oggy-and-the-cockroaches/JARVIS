"""File search, organization, and PowerShell execution tools."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

from jarvis.safety.gate import RiskLevel
from jarvis.tools.registry import ToolRegistry


def search_files(directory: str, pattern: str = "*", max_results: int = 25) -> dict[str, Any]:
    """Search for files matching a glob pattern inside directory."""
    base = Path(directory).expanduser()
    if not base.exists() or not base.is_dir():
        return {"ok": False, "error": f"Directory not found: {directory}"}

    results: list[str] = []
    for path in base.rglob(pattern):
        results.append(str(path))
        if len(results) >= max_results:
            break
    return {"ok": True, "count": len(results), "files": results}


def move_or_organize_file(src: str, dst: str) -> dict[str, Any]:
    """Move or rename a file/folder from src to dst."""
    src_path = Path(src).expanduser()
    dst_path = Path(dst).expanduser()
    if not src_path.exists():
        return {"ok": False, "error": f"Source not found: {src}"}
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    final_path = shutil.move(str(src_path), str(dst_path))
    return {"ok": True, "moved_to": str(final_path)}


def run_powershell(command: str, timeout_seconds: int = 30) -> dict[str, Any]:
    """Execute a PowerShell command and return stdout, stderr, and exit code."""
    completed = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_seconds,
    )
    return {
        "ok": completed.returncode == 0,
        "returncode": completed.returncode,
        "stdout": (completed.stdout or "").strip(),
        "stderr": (completed.stderr or "").strip(),
    }


def register_files_shell_tools(registry: ToolRegistry) -> None:
    """Register file and PowerShell tools."""
    registry.register(
        name="search_files",
        description="Search for files matching a glob pattern in a directory.",
        parameters={
            "type": "object",
            "properties": {
                "directory": {"type": "string"},
                "pattern": {"type": "string"},
                "max_results": {"type": "integer", "minimum": 1, "maximum": 100},
            },
            "required": ["directory"],
        },
        risk=RiskLevel.SAFE,
        handler=search_files,
    )
    registry.register(
        name="move_or_organize_file",
        description="Move or rename a file or folder from src to dst.",
        parameters={
            "type": "object",
            "properties": {
                "src": {"type": "string"},
                "dst": {"type": "string"},
            },
            "required": ["src", "dst"],
        },
        risk=RiskLevel.DESTRUCTIVE,
        handler=move_or_organize_file,
    )
    registry.register(
        name="run_powershell",
        description="Run a PowerShell command on Windows and return stdout/stderr.",
        parameters={
            "type": "object",
            "properties": {
                "command": {"type": "string"},
                "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 120},
            },
            "required": ["command"],
        },
        risk=RiskLevel.DESTRUCTIVE,
        handler=run_powershell,
    )
