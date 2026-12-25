"""Central tool registry with schema export and SafetyGate enforcement."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from jarvis.safety.gate import RiskLevel, SafetyGate

ToolHandler = Callable[..., dict[str, Any]]


@dataclass
class RegisteredTool:
    """Metadata and handler for a single JARVIS tool."""

    name: str
    description: str
    parameters: dict[str, Any]
    risk: RiskLevel
    handler: ToolHandler


class ToolRegistry:
    """Registers Windows API tools and dispatches calls through SafetyGate."""

    def __init__(self, safety_gate: SafetyGate) -> None:
        self.safety_gate = safety_gate
        self._tools: dict[str, RegisteredTool] = {}

    def register(
        self,
        name: str,
        description: str,
        parameters: dict[str, Any],
        risk: RiskLevel,
        handler: ToolHandler,
    ) -> None:
        """Register a tool by name."""
        self._tools[name] = RegisteredTool(
            name=name,
            description=description,
            parameters=parameters,
            risk=risk,
            handler=handler,
        )

    def schemas(self) -> list[dict[str, Any]]:
        """Return JSON-schema definitions for all registered tools."""
        return [
            {
                "name": t.name,
                "description": f"[{t.risk.value}] {t.description}",
                "parameters": t.parameters,
            }
            for t in self._tools.values()
        ]

    def execute(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        """Authorize and execute a registered tool."""
        tool = self._tools.get(name)
        if tool is None:
            return {"ok": False, "error": f"Unknown tool: {name}"}

        args = arguments or {}
        if not self.safety_gate.authorize(name, args, tool.risk):
            return {
                "ok": False,
                "denied": True,
                "error": f"User denied execution of {name} ({tool.risk.value}).",
            }

        try:
            return tool.handler(**args)
        except TypeError as exc:
            return {"ok": False, "error": f"Invalid arguments for {name}: {exc}"}
        except Exception as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
