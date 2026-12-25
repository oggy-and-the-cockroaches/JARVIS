"""Configuration loading and validation for JARVIS."""

from __future__ import annotations

import os
import sys
from enum import Enum
from pathlib import Path
from dotenv import load_dotenv
from pydantic import BaseModel, Field


class SafetyMode(str, Enum):
    """Controls which tool risk levels auto-execute without user confirmation."""

    SAFE = "SAFE"
    MODERATE = "MODERATE"
    STRICT = "STRICT"
    AUTONOMOUS = "AUTONOMOUS"


class Settings(BaseModel):
    """Application settings loaded from environment variables."""

    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-2.5-flash")
    safety_mode: SafetyMode = Field(default=SafetyMode.AUTONOMOUS)
    voice_enabled: bool = Field(default=True)
    tts_voice: str = Field(default="en-US-GuyNeural")
    whisper_model: str = Field(default="base.en")

    @classmethod
    def load(cls, env_path: str | Path | None = None) -> "Settings":
        """Load settings from .env and process environment."""
        if env_path is None and getattr(sys, "frozen", False):
            exe_env = Path(sys.executable).resolve().parent / ".env"
            bundled_env = Path(getattr(sys, "_MEIPASS", "")) / ".env"
            if exe_env.exists():
                env_path = exe_env
            elif bundled_env.exists():
                env_path = bundled_env
        load_dotenv(dotenv_path=env_path)
        raw_mode = os.getenv("JARVIS_SAFETY_MODE", "AUTONOMOUS").strip().upper()
        try:
            safety_mode = SafetyMode(raw_mode)
        except ValueError:
            safety_mode = SafetyMode.AUTONOMOUS

        voice_raw = os.getenv("JARVIS_VOICE_ENABLED", "true").strip().lower()
        return cls(
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
            safety_mode=safety_mode,
            voice_enabled=voice_raw in {"1", "true", "yes", "on"},
            tts_voice=os.getenv("JARVIS_TTS_VOICE", "en-US-GuyNeural").strip(),
            whisper_model=os.getenv("JARVIS_WHISPER_MODEL", "base.en").strip(),
        )
