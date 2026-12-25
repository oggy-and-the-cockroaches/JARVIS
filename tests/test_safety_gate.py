"""Unit tests for SafetyGate."""

import unittest
from jarvis.config import SafetyMode
from jarvis.safety.gate import RiskLevel, SafetyGate


class TestSafetyGate(unittest.TestCase):
    def test_moderate_mode_auto_approves_safe_and_moderate(self) -> None:
        prompts: list[str] = []
        gate = SafetyGate(
            mode=SafetyMode.MODERATE,
            confirm_fn=lambda name, _args, _risk: (prompts.append(name), False)[1],
        )
        self.assertTrue(gate.authorize("list_windows", {}, RiskLevel.SAFE))
        self.assertTrue(gate.authorize("set_volume", {"level": 50}, RiskLevel.MODERATE))
        self.assertEqual(prompts, [])

    def test_moderate_mode_gates_destructive(self) -> None:
        gate_deny = SafetyGate(mode=SafetyMode.MODERATE, confirm_fn=lambda *_: False)
        self.assertFalse(gate_deny.authorize("run_powershell", {"command": "dir"}, RiskLevel.DESTRUCTIVE))

        gate_allow = SafetyGate(mode=SafetyMode.MODERATE, confirm_fn=lambda *_: True)
        self.assertTrue(gate_allow.authorize("run_powershell", {"command": "dir"}, RiskLevel.DESTRUCTIVE))

    def test_safe_mode_gates_moderate_and_destructive(self) -> None:
        gate = SafetyGate(mode=SafetyMode.SAFE, confirm_fn=lambda *_: False)
        self.assertTrue(gate.authorize("get_system_status", {}, RiskLevel.SAFE))
        self.assertFalse(gate.authorize("set_volume", {"level": 20}, RiskLevel.MODERATE))
        self.assertFalse(gate.authorize("close_window", {"title_query": "Notepad"}, RiskLevel.DESTRUCTIVE))

    def test_strict_mode_gates_everything(self) -> None:
        gate = SafetyGate(mode=SafetyMode.STRICT, confirm_fn=lambda *_: False)
        self.assertFalse(gate.authorize("get_system_status", {}, RiskLevel.SAFE))

    def test_autonomous_mode_never_prompts(self) -> None:
        prompts: list[str] = []
        gate = SafetyGate(
            mode=SafetyMode.AUTONOMOUS,
            confirm_fn=lambda name, _args, _risk: (prompts.append(name), False)[1],
        )
        self.assertTrue(gate.authorize("get_system_status", {}, RiskLevel.SAFE))
        self.assertTrue(gate.authorize("set_volume", {"level": 50}, RiskLevel.MODERATE))
        self.assertTrue(gate.authorize("run_powershell", {"command": "dir"}, RiskLevel.DESTRUCTIVE))
        self.assertEqual(prompts, [])


if __name__ == "__main__":
    unittest.main()
