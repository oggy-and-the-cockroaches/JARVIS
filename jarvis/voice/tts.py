"""Text-to-Speech using edge-tts with offline pyttsx3 (Windows SAPI5) fallback and barge-in stop."""

from __future__ import annotations

import asyncio
import ctypes
import os
import tempfile
import threading


class VoiceSpeaker:
    """Speaks JARVIS responses aloud with non-blocking playback and instant stop()."""

    def __init__(self, voice: str = "en-US-GuyNeural") -> None:
        self.voice = voice
        self._lock = threading.Lock()
        self._speaking = False
        self._stop_requested = False
        self._thread: threading.Thread | None = None
        self._alias = "jarvis_tts"

    def is_speaking(self) -> bool:
        """Return True while TTS synthesis or playback is active."""
        with self._lock:
            return self._speaking

    def stop(self) -> None:
        """Interrupt active speech playback immediately."""
        with self._lock:
            self._stop_requested = True
            self._speaking = False
        try:
            winmm = ctypes.windll.winmm
            winmm.mciSendStringW(f"stop {self._alias}", None, 0, None)
            winmm.mciSendStringW(f"close {self._alias}", None, 0, None)
        except Exception:
            pass

    def speak(self, text: str) -> None:
        """Speak text synchronously (blocking until finished or stopped)."""
        self.speak_async(text)
        if self._thread is not None:
            self._thread.join()

    def speak_async(self, text: str) -> None:
        """Start speaking text in a background thread so the caller can interrupt it."""
        clean = text.strip()
        if not clean:
            return
        self.stop()
        with self._lock:
            self._stop_requested = False
            self._speaking = True
        self._thread = threading.Thread(target=self._run_speak, args=(clean,), daemon=True)
        self._thread.start()

    def _run_speak(self, text: str) -> None:
        try:
            self._speak_edge_tts(text)
        except Exception:
            if not self._stop_requested:
                self._speak_pyttsx3(text)
        finally:
            with self._lock:
                self._speaking = False

    def _speak_edge_tts(self, text: str) -> None:
        import edge_tts

        async def _synth(out_path: str) -> None:
            communicate = edge_tts.Communicate(text, self.voice)
            await communicate.save(out_path)

        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            asyncio.run(_synth(tmp_path))
            if self._stop_requested:
                return
            self._play_mp3_mci(tmp_path)
        finally:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    def _play_mp3_mci(self, path: str) -> None:
        import time

        winmm = ctypes.windll.winmm
        winmm.mciSendStringW(f'open "{path}" type mpegvideo alias {self._alias}', None, 0, None)
        try:
            winmm.mciSendStringW(f"play {self._alias}", None, 0, None)
            buf = ctypes.create_unicode_buffer(64)
            while not self._stop_requested:
                winmm.mciSendStringW(f"status {self._alias} mode", buf, 64, None)
                if buf.value.strip().lower() not in {"playing", "seeking"}:
                    break
                time.sleep(0.05)
        finally:
            winmm.mciSendStringW(f"stop {self._alias}", None, 0, None)
            winmm.mciSendStringW(f"close {self._alias}", None, 0, None)

    @staticmethod
    def _speak_pyttsx3(text: str) -> None:
        import pyttsx3

        engine = pyttsx3.init()
        engine.say(text)
        engine.runAndWait()
