"""Abstract BrainProvider interface so the LLM backend can be swapped later."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class ToolCallRecord:
    """Represents a single tool invocation requested by the brain."""

    name: str
    arguments: dict[str, Any]
    result: dict[str, Any] | None = None


@dataclass
class BrainTurnResult:
    """Result of processing one user turn through the brain."""

    text: str
    tool_calls: list[ToolCallRecord] = field(default_factory=list)


ToolExecutor = Callable[[str, dict[str, Any]], dict[str, Any]]


class BrainProvider(ABC):
    """Interface for any AI brain (cloud Gemini, local Ollama, or hybrid)."""

    @abstractmethod
    def chat(
        self,
        user_input: str,
        tool_schemas: list[dict[str, Any]],
        execute_tool: ToolExecutor,
    ) -> BrainTurnResult:
        """Process user input, invoke tools as needed, and return a final reply."""
        raise NotImplementedError

    @abstractmethod
    def reset(self) -> None:
        """Clear conversation history."""
        raise NotImplementedError
