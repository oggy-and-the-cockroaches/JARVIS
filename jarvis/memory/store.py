"""SQLite-backed persistent memory (facts/preferences) and multi-step routines."""

from __future__ import annotations

from contextlib import contextmanager
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any, Iterator


def default_db_path() -> Path:
    """Return .jarvis/jarvis.db next to JARVIS.exe when frozen, or in CWD."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / ".jarvis" / "jarvis.db"
    return Path(".jarvis/jarvis.db")


class MemoryStore:
    """Stores persistent user facts and named tool routines in SQLite."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS facts (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS routines (
                    name TEXT PRIMARY KEY,
                    description TEXT NOT NULL,
                    steps_json TEXT NOT NULL,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    def set_fact(self, key: str, value: str) -> None:
        norm_key = key.strip().lower()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO facts (key, value, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=CURRENT_TIMESTAMP
                """,
                (norm_key, value.strip()),
            )

    def get_all_facts(self) -> dict[str, str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT key, value FROM facts ORDER BY key").fetchall()
        return {row["key"]: row["value"] for row in rows}

    def delete_fact(self, key: str) -> bool:
        norm_key = key.strip().lower()
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM facts WHERE key = ?", (norm_key,))
            return cur.rowcount > 0

    def save_routine(self, name: str, description: str, steps: list[dict[str, Any]]) -> None:
        norm_name = name.strip().lower()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO routines (name, description, steps_json, updated_at)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(name) DO UPDATE SET
                    description=excluded.description,
                    steps_json=excluded.steps_json,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (norm_name, description.strip(), json.dumps(steps)),
            )

    def get_routine(self, name: str) -> dict[str, Any] | None:
        norm_name = name.strip().lower()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT name, description, steps_json FROM routines WHERE name = ?",
                (norm_name,),
            ).fetchone()
        if row is None:
            return None
        return {
            "name": row["name"],
            "description": row["description"],
            "steps": json.loads(row["steps_json"]),
        }

    def list_routines(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT name, description, steps_json FROM routines ORDER BY name").fetchall()
        return [
            {
                "name": row["name"],
                "description": row["description"],
                "steps": json.loads(row["steps_json"]),
            }
            for row in rows
        ]

    def delete_routine(self, name: str) -> bool:
        norm_name = name.strip().lower()
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM routines WHERE name = ?", (norm_name,))
            return cur.rowcount > 0
