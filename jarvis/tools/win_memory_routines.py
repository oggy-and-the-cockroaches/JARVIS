"""Persistent Memory and Named Routine tools."""

from __future__ import annotations

from typing import Any

from jarvis.memory.store import MemoryStore
from jarvis.safety.gate import RiskLevel
from jarvis.tools.registry import ToolRegistry


def register_memory_routine_tools(registry: ToolRegistry, store: MemoryStore) -> None:
    """Register memory (facts/preferences) and routine macro tools."""

    def remember_fact(key: str, value: str) -> dict[str, Any]:
        store.set_fact(key, value)
        return {"ok": True, "remembered": {key.strip().lower(): value.strip()}}

    def recall_facts() -> dict[str, Any]:
        facts = store.get_all_facts()
        return {"ok": True, "count": len(facts), "facts": facts}

    def forget_fact(key: str) -> dict[str, Any]:
        removed = store.delete_fact(key)
        return {"ok": removed, "key": key.strip().lower()}

    def save_routine(name: str, description: str, steps: list[dict[str, Any]]) -> dict[str, Any]:
        store.save_routine(name, description, steps)
        return {"ok": True, "routine": name.strip().lower(), "step_count": len(steps)}

    def list_routines() -> dict[str, Any]:
        routines = store.list_routines()
        return {"ok": True, "count": len(routines), "routines": routines}

    def run_routine(name: str) -> dict[str, Any]:
        routine = store.get_routine(name)
        if routine is None:
            return {"ok": False, "error": f"Routine '{name}' not found."}
        results = []
        for step in routine["steps"]:
            tool_name = step.get("tool", "")
            tool_args = step.get("args", {}) or {}
            res = registry.execute(tool_name, tool_args)
            results.append({"tool": tool_name, "args": tool_args, "result": res})
        return {"ok": True, "routine": routine["name"], "results": results}

    def delete_routine(name: str) -> dict[str, Any]:
        removed = store.delete_routine(name)
        return {"ok": removed, "routine": name.strip().lower()}

    registry.register(
        name="remember_fact",
        description="Save a persistent user preference or fact (e.g. key='preferred_browser', value='chrome').",
        parameters={
            "type": "object",
            "properties": {"key": {"type": "string"}, "value": {"type": "string"}},
            "required": ["key", "value"],
        },
        risk=RiskLevel.MODERATE,
        handler=remember_fact,
    )
    registry.register(
        name="recall_facts",
        description="Retrieve all saved persistent user facts and preferences.",
        parameters={"type": "object", "properties": {}},
        risk=RiskLevel.SAFE,
        handler=recall_facts,
    )
    registry.register(
        name="forget_fact",
        description="Delete a saved fact by key.",
        parameters={
            "type": "object",
            "properties": {"key": {"type": "string"}},
            "required": ["key"],
        },
        risk=RiskLevel.MODERATE,
        handler=forget_fact,
    )
    registry.register(
        name="save_routine",
        description=(
            "Save a named multi-step routine macro. Each step has 'tool' (tool name) and 'args' (dict). "
            "Example: [{'tool': 'launch_app', 'args': {'app_name_or_path': 'vscode'}}, {'tool': 'set_volume', 'args': {'level': 30}}]."
        ),
        parameters={
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "description": {"type": "string"},
                "steps": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "tool": {"type": "string"},
                            "args": {"type": "object"},
                        },
                        "required": ["tool"],
                    },
                },
            },
            "required": ["name", "description", "steps"],
        },
        risk=RiskLevel.MODERATE,
        handler=save_routine,
    )
    registry.register(
        name="list_routines",
        description="List all saved multi-step routines.",
        parameters={"type": "object", "properties": {}},
        risk=RiskLevel.SAFE,
        handler=list_routines,
    )
    registry.register(
        name="run_routine",
        description="Execute a saved multi-step routine by name.",
        parameters={
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
        },
        risk=RiskLevel.MODERATE,
        handler=run_routine,
    )
    registry.register(
        name="delete_routine",
        description="Delete a saved routine by name.",
        parameters={
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
        },
        risk=RiskLevel.MODERATE,
        handler=delete_routine,
    )
