"""JSON-backed persistent memory (facts/preferences) and multi-step routines."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any
import uuid


def default_memory_path() -> Path:
    """Return .jarvis/memory.json next to JARVIS.exe when frozen, or in CWD."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / ".jarvis" / "memory.json"
    return Path(".jarvis/memory.json")


class MemoryStore:
    """Stores persistent user facts and named tool routines in a JSON file."""

    def __init__(
        self,
        path: str | Path | None = None,
        training_path: str | Path | None = None,
    ) -> None:
        self.path = Path(path) if path is not None else default_memory_path()
        self.training_path = (
            Path(training_path)
            if training_path is not None
            else self.path.with_name("training_data.jsonl")
        )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.training_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_file()

    def _init_file(self) -> None:
        with self._lock:
            if not self.path.exists():
                self._write_data({"facts": {}, "routines": {}})

    def _read_data(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"facts": {}, "routines": {}}
        raw = self.path.read_text(encoding="utf-8").strip()
        if not raw:
            return {"facts": {}, "routines": {}}
        data = json.loads(raw)
        if not isinstance(data, dict):
            return {"facts": {}, "routines": {}}
        facts = data.get("facts")
        routines = data.get("routines")
        return {
            "facts": dict(facts) if isinstance(facts, dict) else {},
            "routines": dict(routines) if isinstance(routines, dict) else {},
        }

    def _write_data(self, data: dict[str, Any]) -> None:
        fd, tmp_name = tempfile.mkstemp(
            dir=str(self.path.parent),
            prefix=f".{self.path.stem}_",
            suffix=".tmp",
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, ensure_ascii=False)
            os.replace(tmp_name, self.path)
        except Exception:
            if os.path.exists(tmp_name):
                try:
                    os.remove(tmp_name)
                except OSError:
                    pass
            raise

    def set_fact(self, key: str, value: str) -> None:
        norm_key = key.strip().lower()
        with self._lock:
            data = self._read_data()
            data["facts"][norm_key] = value.strip()
            self._write_data(data)

    def get_all_facts(self) -> dict[str, str]:
        with self._lock:
            data = self._read_data()
            return dict(sorted(data["facts"].items()))

    def delete_fact(self, key: str) -> bool:
        norm_key = key.strip().lower()
        with self._lock:
            data = self._read_data()
            if norm_key not in data["facts"]:
                return False
            del data["facts"][norm_key]
            self._write_data(data)
            return True

    def save_routine(self, name: str, description: str, steps: list[dict[str, Any]]) -> None:
        norm_name = name.strip().lower()
        with self._lock:
            data = self._read_data()
            data["routines"][norm_name] = {
                "name": norm_name,
                "description": description.strip(),
                "steps": list(steps),
            }
            self._write_data(data)

    def get_routine(self, name: str) -> dict[str, Any] | None:
        norm_name = name.strip().lower()
        with self._lock:
            data = self._read_data()
            routine = data["routines"].get(norm_name)
            if not isinstance(routine, dict):
                return None
            return {
                "name": routine["name"],
                "description": routine["description"],
                "steps": list(routine["steps"]),
            }

    def list_routines(self) -> list[dict[str, Any]]:
        with self._lock:
            data = self._read_data()
            return [
                {
                    "name": r["name"],
                    "description": r["description"],
                    "steps": list(r["steps"]),
                }
                for _, r in sorted(data["routines"].items())
                if isinstance(r, dict)
            ]

    def delete_routine(self, name: str) -> bool:
        norm_name = name.strip().lower()
        with self._lock:
            data = self._read_data()
            if norm_name not in data["routines"]:
                return False
            del data["routines"][norm_name]
            self._write_data(data)
            return True

    @staticmethod
    def _sanitize_tool_calls(tool_calls: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
        """Strip binary image payloads from tool results before saving training JSONL."""
        if not tool_calls:
            return []
        cleaned_calls: list[dict[str, Any]] = []
        for tc in tool_calls:
            res = tc.get("result")
            if isinstance(res, dict):
                res = {k: v for k, v in res.items() if k not in {"_image_bytes", "_image_mime"}}
            cleaned_calls.append(
                {
                    "name": tc.get("name", ""),
                    "arguments": tc.get("arguments", {}) or {},
                    "result": res,
                }
            )
        return cleaned_calls

    def log_interaction(
        self,
        user_input: str,
        assistant_reply: str,
        system_prompt: str = "",
        model: str = "",
        tool_calls: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Append one question/response turn in ChatML JSONL format for model training."""
        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": user_input})
        messages.append({"role": "assistant", "content": assistant_reply})

        record: dict[str, Any] = {
            "id": uuid.uuid4().hex,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "model": model,
            "messages": messages,
            "tool_calls": self._sanitize_tool_calls(tool_calls),
        }
        line = json.dumps(record, ensure_ascii=False, default=str) + "\n"
        with self._lock:
            with self.training_path.open("a", encoding="utf-8") as fh:
                fh.write(line)
        return record

    def get_training_examples(self) -> list[dict[str, Any]]:
        """Read all logged training examples from training_data.jsonl."""
        with self._lock:
            if not self.training_path.exists():
                return []
            lines = self.training_path.read_text(encoding="utf-8").splitlines()
            return [json.loads(line) for line in lines if line.strip()]
