"""Speech-to-text providers for GORKHE's voice pipeline."""
from __future__ import annotations

import asyncio
import threading
from dataclasses import dataclass
from typing import Optional

class STTError(RuntimeError):
    """Base speech-recognition error."""


class STTNotConfiguredError(STTError):
    """No supported speech-recognition provider is configured."""


class STTProviderUnavailableError(STTError):
    """The selected speech-recognition provider is unavailable."""


@dataclass
class STTResult:
    text: str
    language: str
    confidence: float | None = None
    latency_ms: int = 0


class STTProvider:
    name = "base"

    async def transcribe(
        self, pcm16: bytes, sample_rate: int, language: str = "auto"
    ) -> STTResult:
        raise NotImplementedError


class FasterWhisperSTT(STTProvider):
    """Local Faster-Whisper transcription; it does not replace AgentRouter reasoning."""

    name = "faster-whisper"

    def __init__(
        self,
        model_name: str = "tiny",
        vad_filter: bool = True,
        timeout_seconds: int = 60,
    ) -> None:
        self.model_name = model_name
        self.vad_filter = vad_filter
        self.timeout_seconds = timeout_seconds
        self._model = None
        self._model_lock = threading.Lock()

    def _load_model(self):
        if self._model is not None:
            return self._model
        with self._model_lock:
            if self._model is None:
                try:
                    from faster_whisper import WhisperModel
                except ImportError as exc:
                    raise STTProviderUnavailableError(
                        "faster-whisper is not installed; install backend/requirements-voice.txt."
                    ) from exc
                try:
                    self._model = WhisperModel(
                        self.model_name, device="auto", compute_type="int8"
                    )
                except Exception as exc:
                    raise STTProviderUnavailableError(
                        f"Could not load Faster-Whisper model '{self.model_name}': {exc}"
                    ) from exc
        return self._model

    def _transcribe_sync(self, audio: np.ndarray, language: str) -> STTResult:
        model = self._load_model()
        try:
            segments, info = model.transcribe(
                audio,
                language=None if language.lower() in ("", "auto") else language,
                vad_filter=self.vad_filter,
            )
            text = " ".join(segment.text.strip() for segment in segments).strip()
            detected_language = getattr(info, "language", None) or language
            confidence = getattr(info, "language_probability", None)
            return STTResult(
                text=text,
                language=detected_language,
                confidence=float(confidence) if confidence is not None else None,
            )
        except STTError:
            raise
        except Exception as exc:
            raise STTProviderUnavailableError(
                f"Faster-Whisper transcription failed: {exc}"
            ) from exc

    async def transcribe(
        self, pcm16: bytes, sample_rate: int, language: str = "auto"
    ) -> STTResult:
        try:
            import numpy as np
        except ImportError as exc:
            raise STTProviderUnavailableError(
                "NumPy is required for voice processing; install backend/requirements-voice.txt."
            ) from exc
        if not pcm16 or len(pcm16) % 2:
            raise STTError("Audio must be non-empty, mono, signed 16-bit PCM.")
        if not 8000 <= sample_rate <= 48000:
            raise STTError("Audio sample rate must be between 8 kHz and 48 kHz.")
        audio = np.frombuffer(pcm16, dtype="<i2").astype(np.float32) / 32768.0
        if sample_rate != 16000:
            audio = _resample(audio, sample_rate, 16000)
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self._transcribe_sync, audio, language),
                timeout=self.timeout_seconds,
            )
        except asyncio.TimeoutError as exc:
            raise STTProviderUnavailableError(
                f"Speech recognition exceeded {self.timeout_seconds} seconds."
            ) from exc


def create_stt_provider(provider: str | None, settings) -> Optional[STTProvider]:
    if not provider:
        return None
    if provider.strip().lower().replace("_", "-") != "faster-whisper":
        raise STTNotConfiguredError(
            f"Unsupported STT provider '{provider}'. Configure faster-whisper."
        )
    return FasterWhisperSTT(
        model_name=getattr(settings, "stt_model", "tiny"),
        vad_filter=getattr(settings, "stt_vad_filter", True),
        timeout_seconds=getattr(settings, "stt_timeout_seconds", 60),
    )


def _resample(audio, from_rate: int, to_rate: int):
    import numpy as np

    if from_rate == to_rate or audio.size == 0:
        return audio
    out_len = max(1, int(round(audio.size * to_rate / from_rate)))
    old_positions = np.arange(audio.size, dtype=np.float64) / from_rate
    new_positions = np.arange(out_len, dtype=np.float64) / to_rate
    return np.interp(new_positions, old_positions, audio).astype(np.float32)


__all__ = [
    "STTError",
    "STTNotConfiguredError",
    "STTProviderUnavailableError",
    "STTResult",
    "STTProvider",
    "FasterWhisperSTT",
    "create_stt_provider",
]
