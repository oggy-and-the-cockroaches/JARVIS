"""Safety gate for classifying and confirming Windows API tool calls."""

from __future__ import annotations

from enum import Enum
from typing import Any, Callable
from jarvis.config import SafetyMode


class RiskLevel(str, Enum):
    """Risk classification for each registered tool."""

    SAFE = "SAFE"
    MODERATE = "MODERATE"
    DESTRUCTIVE = "DESTRUCTIVE"


ConfirmFn = Callable[[str, dict[str, Any], RiskLevel], bool]


def default_cli_confirm(tool_name: str, args: dict[str, Any], risk: RiskLevel) -> bool:
    """Prompt the user on stdin to confirm a gated tool call."""
    print(f"\n[SAFETY GATE - {risk.value}] Tool: {tool_name}")
    print(f"Arguments: {args}")
    try:
        answer = input("Allow execution? [y/N]: ").strip().lower()
    except EOFError:
        return False
    return answer in {"y", "yes"}


class SafetyGate:
    """Evaluates whether a tool call can auto-execute or needs user confirmation."""

    def __init__(
        self,
        mode: SafetyMode = SafetyMode.MODERATE,
        confirm_fn: ConfirmFn | None = None,
    ) -> None:
        self.mode = mode
        self.confirm_fn = confirm_fn or default_cli_confirm

    def requires_confirmation(self, risk: RiskLevel) -> bool:
        """Return True when the given risk level requires explicit approval."""
        if self.mode == SafetyMode.AUTONOMOUS:
            return False
        if self.mode == SafetyMode.STRICT:
            return True
        if self.mode == SafetyMode.SAFE:
            return risk != RiskLevel.SAFE
        # MODERATE: SAFE and MODERATE auto-execute; DESTRUCTIVE asks.
        return risk == RiskLevel.DESTRUCTIVE

    def authorize(self, tool_name: str, args: dict[str, Any], risk: RiskLevel) -> bool:
        """Return True if execution is permitted."""
        if not self.requires_confirmation(risk):
            return True
        return bool(self.confirm_fn(tool_name, args, risk))
