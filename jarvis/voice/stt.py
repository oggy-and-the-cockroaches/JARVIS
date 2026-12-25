"""Push-to-talk and VAD Speech-to-Text using sounddevice + Gemini audio or optional faster-whisper."""

from __future__ import annotations

import io
import re
import threading
import time
import wave
from typing import Any


def extract_wake_command(
    transcript: str,
    wake_words: tuple[str, ...] = ("hey jarvis", "hi jarvis", "ok jarvis", "jarvis"),
) -> str | None:
    """If transcript starts with a wake word, return the trailing command (or '' if wake-only).

    Returns None when no wake word is present.
    """
    text = transcript.strip()
    lowered = text.lower()
    for ww in sorted(wake_words, key=len, reverse=True):
        if lowered == ww or lowered.startswith(f"{ww} ") or lowered.startswith(f"{ww},"):
            remainder = re.sub(rf"^{re.escape(ww)}[\s,.:!?-]*", "", text, flags=re.IGNORECASE).strip()
            return remainder
    return None


class VoiceListener:
    """Records microphone audio (push-to-talk or VAD) and transcribes via faster-whisper or Gemini."""

    def __init__(
        self,
        model_size: str = "base.en",
        sample_rate: int = 16000,
        gemini_api_key: str = "",
        gemini_model: str = "gemini-2.5-flash",
    ) -> None:
        self.model_size = model_size
        self.sample_rate = sample_rate
        self.gemini_api_key = gemini_api_key
        self.gemini_model = gemini_model
        self._whisper_model: Any | None = None

    @staticmethod
    def _to_wav_bytes(audio_float32: Any, sample_rate: int) -> bytes:
        import numpy as np

        pcm16 = (np.clip(audio_float32, -1.0, 1.0) * 32767).astype(np.int16)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(pcm16.tobytes())
        return buf.getvalue()

    def _transcribe_with_whisper(self, audio: Any) -> str:
        if self._whisper_model is None:
            from faster_whisper import WhisperModel

            self._whisper_model = WhisperModel(self.model_size, device="cpu", compute_type="int8")
        segments, _ = self._whisper_model.transcribe(audio, beam_size=1)
        return " ".join(seg.text.strip() for seg in segments).strip()

    def _transcribe_with_gemini(self, wav_bytes: bytes) -> str:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.gemini_api_key)
        delay = 1.0
        while True:
            try:
                response = client.models.generate_content(
                    model=self.gemini_model,
                    contents=[
                        types.Part.from_bytes(data=wav_bytes, mime_type="audio/wav"),
                        "Transcribe the spoken audio exactly. Return only the transcript text, nothing else.",
                    ],
                )
                return (getattr(response, "text", None) or "").strip()
            except Exception as exc:
                msg = str(exc).upper()
                status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
                is_transient = (
                    status in {429, 500, 502, 503, 504}
                    or any(tok in msg for tok in ("503", "429", "500", "502", "504", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "TIMED OUT", "CONNECTION"))
                )
                if not is_transient:
                    raise
                time.sleep(delay)
                delay = min(delay * 2.0, 10.0)

    def transcribe_audio(self, audio: Any) -> str:
        """Transcribe a 1-D float32 numpy array using faster-whisper or Gemini."""
        try:
            return self._transcribe_with_whisper(audio)
        except ImportError:
            if not self.gemini_api_key:
                raise RuntimeError(
                    "Neither faster-whisper nor GEMINI_API_KEY is available for voice transcription."
                )
            wav_bytes = self._to_wav_bytes(audio, self.sample_rate)
            return self._transcribe_with_gemini(wav_bytes)

    def listen_push_to_talk(self) -> str:
        """Wait for Enter to start, record until Enter again, then transcribe."""
        import numpy as np
        import sounddevice as sd

        input("Press [Enter] to start speaking...")
        frames: list[Any] = []
        stop_event = threading.Event()

        def callback(indata: Any, _frame_count: int, _time_info: Any, _status: Any) -> None:
            if not stop_event.is_set():
                frames.append(indata.copy())

        with sd.InputStream(samplerate=self.sample_rate, channels=1, dtype="float32", callback=callback):
            input("Listening... Press [Enter] to stop.")
            stop_event.set()

        if not frames:
            return ""
        audio = np.concatenate(frames, axis=0).flatten()
        return self.transcribe_audio(audio)

    def listen_vad(
        self,
        energy_threshold: float = 0.015,
        silence_seconds: float = 1.2,
        max_seconds: float = 15.0,
    ) -> str:
        """Automatically record a spoken utterance using RMS energy VAD and transcribe it."""
        import numpy as np
        import sounddevice as sd

        chunk_frames = int(self.sample_rate * 0.1)
        recorded: list[Any] = []
        speech_started = False
        last_voice_time = time.monotonic()
        start_time = time.monotonic()

        with sd.InputStream(samplerate=self.sample_rate, channels=1, dtype="float32", blocksize=chunk_frames) as stream:
            while (time.monotonic() - start_time) < max_seconds:
                data, _ = stream.read(chunk_frames)
                rms = float(np.sqrt(np.mean(np.square(data))))
                if rms >= energy_threshold:
                    speech_started = True
                    last_voice_time = time.monotonic()
                    recorded.append(data.copy())
                elif speech_started:
                    recorded.append(data.copy())
                    if (time.monotonic() - last_voice_time) >= silence_seconds:
                        break

        if not recorded:
            return ""
        audio = np.concatenate(recorded, axis=0).flatten()
        return self.transcribe_audio(audio)
