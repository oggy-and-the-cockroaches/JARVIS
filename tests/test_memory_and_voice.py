"""Unit tests for JSON MemoryStore, Routines, and Wake-Word Extraction."""

import tempfile
import unittest
from pathlib import Path

from jarvis.config import SafetyMode
from jarvis.memory.store import MemoryStore
from jarvis.safety.gate import RiskLevel, SafetyGate
from jarvis.tools.registry import ToolRegistry
from jarvis.tools.win_memory_routines import register_memory_routine_tools
from jarvis.voice.stt import extract_wake_command
from jarvis.voice.tts import VoiceSpeaker


class TestMemoryAndVoice(unittest.TestCase):
    def test_memory_store_facts_and_routines(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mem_path = Path(tmp) / "memory.json"
            store = MemoryStore(mem_path)
            store.set_fact("Browser", "Chrome")
            self.assertEqual(store.get_all_facts(), {"browser": "Chrome"})
            self.assertTrue(mem_path.exists())

            reloaded = MemoryStore(mem_path)
            self.assertEqual(reloaded.get_all_facts(), {"browser": "Chrome"})
            self.assertTrue(reloaded.delete_fact("browser"))
            self.assertEqual(reloaded.get_all_facts(), {})

            reloaded.save_routine(
                "Study",
                "Open study tools",
                [{"tool": "echo", "args": {"msg": "ready"}}],
            )
            routines = reloaded.list_routines()
            self.assertEqual(len(routines), 1)
            self.assertEqual(routines[0]["name"], "study")
            self.assertTrue(reloaded.delete_routine("study"))
            self.assertIsNone(reloaded.get_routine("study"))

    def test_run_routine_executes_steps_through_registry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = MemoryStore(Path(tmp) / "memory.json")
            registry = ToolRegistry(SafetyGate(mode=SafetyMode.AUTONOMOUS))
            executed: list[str] = []
            registry.register(
                name="step_one",
                description="Step one",
                parameters={"type": "object", "properties": {"x": {"type": "integer"}}},
                risk=RiskLevel.MODERATE,
                handler=lambda x: (executed.append(str(x)), {"ok": True, "x": x})[1],
            )
            register_memory_routine_tools(registry, store)

            registry.execute(
                "save_routine",
                {
                    "name": "coding",
                    "description": "Coding setup",
                    "steps": [{"tool": "step_one", "args": {"x": 42}}],
                },
            )
            res = registry.execute("run_routine", {"name": "coding"})
            self.assertTrue(res["ok"])
            self.assertEqual(executed, ["42"])

    def test_extract_wake_command(self) -> None:
        self.assertEqual(extract_wake_command("Hey Jarvis, open YouTube"), "open YouTube")
        self.assertEqual(extract_wake_command("jarvis set volume to 20"), "set volume to 20")
        self.assertEqual(extract_wake_command("Hi Jarvis what is my battery"), "what is my battery")
        self.assertEqual(extract_wake_command("Hey Jarvis"), "")
        self.assertIsNone(extract_wake_command("open YouTube"))

    def test_training_jsonl_logging_and_image_sanitization(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = MemoryStore(Path(tmp) / "memory.json")
            store.log_interaction(
                user_input="What is on my screen?",
                assistant_reply="I see your desktop.",
                system_prompt="You are JARVIS.",
                model="gemini-2.5-flash",
                tool_calls=[
                    {
                        "name": "capture_screen",
                        "arguments": {"target": "full"},
                        "result": {
                            "ok": True,
                            "width": 1600,
                            "_image_bytes": b"\xff\xd8\xff\xe0binary",
                            "_image_mime": "image/jpeg",
                        },
                    }
                ],
            )
            examples = store.get_training_examples()
            self.assertEqual(len(examples), 1)
            ex = examples[0]
            self.assertEqual(ex["model"], "gemini-2.5-flash")
            self.assertEqual(
                ex["messages"],
                [
                    {"role": "system", "content": "You are JARVIS."},
                    {"role": "user", "content": "What is on my screen?"},
                    {"role": "assistant", "content": "I see your desktop."},
                ],
            )
            self.assertEqual(len(ex["tool_calls"]), 1)
            self.assertNotIn("_image_bytes", ex["tool_calls"][0]["result"])
            self.assertNotIn("_image_mime", ex["tool_calls"][0]["result"])

    def test_voice_speaker_stop_resets_speaking_state(self) -> None:
        speaker = VoiceSpeaker()
        speaker._speaking = True
        speaker.stop()
        self.assertFalse(speaker.is_speaking())
        self.assertTrue(speaker._stop_requested)


if __name__ == "__main__":
    unittest.main()
