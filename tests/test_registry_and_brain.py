"""Unit tests for ToolRegistry and GeminiBrain tool-calling loop."""

import sys
import types
import unittest
from dataclasses import dataclass
from typing import Any

from jarvis.brain.gemini_brain import GeminiBrain
from jarvis.config import SafetyMode
from jarvis.safety.gate import RiskLevel, SafetyGate
from jarvis.tools.registry import ToolRegistry


@dataclass
class _FakeFunctionCall:
    name: str
    args: dict[str, Any]


@dataclass
class _FakeCandidate:
    content: Any


@dataclass
class _FakeResponse:
    function_calls: list[_FakeFunctionCall]
    text: str = ""
    candidates: list[_FakeCandidate] | None = None


class _FakeModels:
    def __init__(self, responses: list[_FakeResponse]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def generate_content(self, **kwargs: Any) -> _FakeResponse:
        self.calls.append(kwargs)
        return self._responses.pop(0)


class _FakeClient:
    def __init__(self, responses: list[_FakeResponse]) -> None:
        self.models = _FakeModels(responses)


def _install_fake_google_genai() -> None:
    """Provide minimal google.genai.types stubs only if google-genai is not installed."""
    try:
        import google.genai  # noqa: F401
        return
    except ImportError:
        pass
    google_mod = sys.modules.setdefault("google", types.ModuleType("google"))
    genai_mod = types.ModuleType("google.genai")
    types_mod = types.ModuleType("google.genai.types")

    class _StubObj:
        def __init__(self, **kwargs: Any) -> None:
            for k, v in kwargs.items():
                setattr(self, k, v)

    class _StubPart:
        @staticmethod
        def from_bytes(data: bytes, mime_type: str) -> dict[str, Any]:
            return {"inline_data": {"data": data, "mime_type": mime_type}}

    types_mod.FunctionDeclaration = _StubObj  # type: ignore[attr-defined]
    types_mod.Tool = _StubObj  # type: ignore[attr-defined]
    types_mod.GenerateContentConfig = _StubObj  # type: ignore[attr-defined]
    types_mod.Part = _StubPart  # type: ignore[attr-defined]
    genai_mod.types = types_mod  # type: ignore[attr-defined]
    google_mod.genai = genai_mod  # type: ignore[attr-defined]
    sys.modules["google.genai"] = genai_mod
    sys.modules["google.genai.types"] = types_mod


class TestRegistryAndBrain(unittest.TestCase):
    def setUp(self) -> None:
        _install_fake_google_genai()

    def test_registry_executes_and_gates_tools(self) -> None:
        gate = SafetyGate(mode=SafetyMode.MODERATE, confirm_fn=lambda *_: False)
        registry = ToolRegistry(gate)
        registry.register(
            name="echo",
            description="Echo text",
            parameters={"type": "object", "properties": {"text": {"type": "string"}}},
            risk=RiskLevel.SAFE,
            handler=lambda text: {"ok": True, "echo": text},
        )
        registry.register(
            name="danger",
            description="Dangerous op",
            parameters={"type": "object", "properties": {}},
            risk=RiskLevel.DESTRUCTIVE,
            handler=lambda: {"ok": True},
        )

        self.assertEqual(registry.execute("echo", {"text": "hi"}), {"ok": True, "echo": "hi"})
        denied = registry.execute("danger", {})
        self.assertFalse(denied["ok"])
        self.assertTrue(denied["denied"])
        self.assertFalse(registry.execute("missing_tool", {})["ok"])

    def test_gemini_brain_multi_step_tool_loop(self) -> None:
        gate = SafetyGate(mode=SafetyMode.MODERATE)
        registry = ToolRegistry(gate)
        registry.register(
            name="get_battery",
            description="Get battery",
            parameters={"type": "object", "properties": {}},
            risk=RiskLevel.SAFE,
            handler=lambda: {"ok": True, "percent": 85},
        )

        fake_client = _FakeClient(
            [
                _FakeResponse(function_calls=[_FakeFunctionCall(name="get_battery", args={})]),
                _FakeResponse(function_calls=[], text="Battery is at 85%."),
            ]
        )
        logged: list[tuple[str, str]] = []
        brain = GeminiBrain(
            api_key="test-key",
            client=fake_client,
            on_turn=lambda q, r: logged.append((q, r.text)),
        )
        turn = brain.chat("How is my battery?", registry.schemas(), registry.execute)

        self.assertEqual(turn.text, "Battery is at 85%.")
        self.assertEqual(logged, [("How is my battery?", "Battery is at 85%.")])
        self.assertEqual(len(turn.tool_calls), 1)
        self.assertEqual(turn.tool_calls[0].name, "get_battery")
        self.assertEqual(turn.tool_calls[0].result, {"ok": True, "percent": 85})

    def test_gemini_brain_preserves_candidate_content_with_thought_signature(self) -> None:
        gate = SafetyGate(mode=SafetyMode.MODERATE)
        registry = ToolRegistry(gate)
        registry.register(
            name="ping",
            description="Ping",
            parameters={"type": "object", "properties": {}},
            risk=RiskLevel.SAFE,
            handler=lambda: {"ok": True},
        )

        sentinel_content = {"role": "model", "parts": [{"function_call": {"name": "ping", "args": {}}, "thought_signature": "sig123"}]}
        fake_client = _FakeClient(
            [
                _FakeResponse(
                    function_calls=[_FakeFunctionCall(name="ping", args={})],
                    candidates=[_FakeCandidate(content=sentinel_content)],
                ),
                _FakeResponse(function_calls=[], text="Pong."),
            ]
        )
        brain = GeminiBrain(api_key="test-key", client=fake_client)
        turn = brain.chat("ping", registry.schemas(), registry.execute)

        self.assertEqual(turn.text, "Pong.")
        self.assertIn(sentinel_content, brain._history)

    def test_gemini_brain_attaches_multimodal_image_without_bloating_json(self) -> None:
        gate = SafetyGate(mode=SafetyMode.AUTONOMOUS)
        registry = ToolRegistry(gate)
        registry.register(
            name="capture_screen",
            description="Capture screen",
            parameters={"type": "object", "properties": {}},
            risk=RiskLevel.SAFE,
            handler=lambda: {
                "ok": True,
                "width": 100,
                "height": 100,
                "_image_bytes": b"\xff\xd8\xff\xe0fakejpeg",
                "_image_mime": "image/jpeg",
            },
        )

        fake_client = _FakeClient(
            [
                _FakeResponse(function_calls=[_FakeFunctionCall(name="capture_screen", args={})]),
                _FakeResponse(function_calls=[], text="I see your screen."),
            ]
        )
        brain = GeminiBrain(api_key="test-key", client=fake_client)
        turn = brain.chat("What is on my screen?", registry.schemas(), registry.execute)

        self.assertEqual(turn.text, "I see your screen.")
        # The user turn with function_response should have 2 parts: function_response + image Part
        tool_reply_turn = brain._history[2]
        self.assertEqual(len(tool_reply_turn["parts"]), 2)
        self.assertNotIn("_image_bytes", tool_reply_turn["parts"][0]["function_response"]["response"])

    def test_gemini_brain_retries_on_transient_503(self) -> None:
        class _Transient503(Exception):
            status_code = 503

        class _FlakyModels:
            def __init__(self) -> None:
                self.attempts = 0

            def generate_content(self, **_kwargs: Any) -> _FakeResponse:
                self.attempts += 1
                if self.attempts < 3:
                    raise _Transient503("503 UNAVAILABLE")
                return _FakeResponse(function_calls=[], text="Recovered.")

        class _FlakyClient:
            def __init__(self) -> None:
                self.models = _FlakyModels()

        gate = SafetyGate(mode=SafetyMode.AUTONOMOUS)
        registry = ToolRegistry(gate)
        client = _FlakyClient()
        brain = GeminiBrain(api_key="test-key", client=client)

        from unittest.mock import patch

        with patch("jarvis.brain.gemini_brain.time.sleep", return_value=None):
            turn = brain.chat("hello", registry.schemas(), registry.execute)

        self.assertEqual(turn.text, "Recovered.")
        self.assertEqual(client.models.attempts, 3)


if __name__ == "__main__":
    unittest.main()
