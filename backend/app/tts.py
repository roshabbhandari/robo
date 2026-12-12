"""Text-to-speech providers for GORKHE's voice pipeline."""
from __future__ import annotations

import asyncio
import io
import logging
import time
from dataclasses import dataclass
from typing import Optional

log = logging.getLogger("gorkhe.tts")


class TTSError(RuntimeError):
    """Base text-to-speech error."""


class TTSNotConfiguredError(TTSError):
    """No supported text-to-speech provider is configured."""


class TTSProviderUnavailableError(TTSError):
    """The selected text-to-speech provider is unavailable."""


@dataclass
class TTSResult:
    audio_bytes: bytes
    format: str
    sample_rate: int
    channels: int = 1
    voice: str = ""
    language: str = ""
    latency_ms: int = 0
    error: str | None = None
    provider: str = ""

    @property
    def ok(self) -> bool:
        return self.error is None and bool(self.audio_bytes)


class TTSProvider:
    name = "base"

    async def synthesize(
        self,
        text: str,
        *,
        voice: str | None = None,
        language: str = "en",
        rate: str | None = None,
        volume: float = 1.0,
    ) -> TTSResult:
        raise NotImplementedError


class EdgeTTSProvider(TTSProvider):
    """Microsoft Edge online neural voices, returned as MP3 audio."""

    name = "edge-tts"

    def __init__(
        self,
        voice: str = "en-US-AriaNeural",
        rate: str = "+0%",
        volume: float = 1.0,
    ) -> None:
        self.default_voice = voice
        self.default_rate = rate
        self.default_volume = volume
        self._edge_tts = None

    async def _provider(self):
        if self._edge_tts is None:
            try:
                import edge_tts
            except ImportError as exc:
                raise TTSProviderUnavailableError(
                    "edge-tts is not installed; install backend/requirements-voice.txt."
                ) from exc
            self._edge_tts = edge_tts
        return self._edge_tts

    async def synthesize(
        self,
        text: str,
        *,
        voice: str | None = None,
        language: str = "en",
        rate: str | None = None,
        volume: float = 1.0,
    ) -> TTSResult:
        if not text.strip():
            return TTSResult(b"", "mp3", 0, error="empty text", provider=self.name)
        if language.lower().startswith("ne"):
            return TTSResult(
                b"",
                "mp3",
                0,
                error="The configured Edge TTS provider has no Nepali voice.",
                provider=self.name,
            )
        start = time.monotonic()
        try:
            edge_tts = await self._provider()
            selected_voice = voice or self.default_voice
            if language.lower().startswith("hi") and voice is None:
                selected_voice = "hi-IN-SwaraNeural"
            volume_percent = round((max(0.0, min(volume, 2.0)) - 1.0) * 100)
            communicate = edge_tts.Communicate(
                text,
                voice=selected_voice,
                rate=rate or self.default_rate,
                volume=f"{volume_percent:+d}%",
            )
            chunks: list[bytes] = []
            async for chunk in communicate.stream():
                if chunk.get("type") == "audio":
                    chunks.append(chunk["data"])
            audio = b"".join(chunks)
            if not audio:
                raise TTSProviderUnavailableError(
                    "Edge TTS returned no audio data."
                )
            return TTSResult(
                audio,
                "mp3",
                0,
                voice=selected_voice,
                language=language,
                latency_ms=int((time.monotonic() - start) * 1000),
                provider=self.name,
            )
        except TTSProviderUnavailableError:
            raise
        except Exception as exc:
            raise TTSProviderUnavailableError(f"Edge TTS failed: {exc}") from exc


class GTTSProvider(TTSProvider):
    """Optional gTTS provider for languages supported by its upstream service."""

    name = "gtts"

    async def synthesize(
        self,
        text: str,
        *,
        voice: str | None = None,
        language: str = "en",
        rate: str | None = None,
        volume: float = 1.0,
    ) -> TTSResult:
        if not text.strip():
            return TTSResult(b"", "mp3", 0, error="empty text", provider=self.name)
        start = time.monotonic()

        def generate() -> bytes:
            try:
                from gtts import gTTS
            except ImportError as exc:
                raise TTSProviderUnavailableError(
                    "gTTS is not installed."
                ) from exc
            output = io.BytesIO()
            gTTS(text=text, lang=language).write_to_fp(output)
            return output.getvalue()

        try:
            audio = await asyncio.to_thread(generate)
            if not audio:
                raise TTSProviderUnavailableError("gTTS returned no audio data.")
            return TTSResult(
                audio,
                "mp3",
                0,
                voice=voice or "default",
                language=language,
                latency_ms=int((time.monotonic() - start) * 1000),
                provider=self.name,
            )
        except TTSProviderUnavailableError:
            raise
        except Exception as exc:
            raise TTSProviderUnavailableError(f"gTTS failed: {exc}") from exc


def create_tts_provider(provider: str | None, settings) -> Optional[TTSProvider]:
    if not provider:
        return None
    providers = {
        "edge-tts": EdgeTTSProvider,
        "gtts": GTTSProvider,
    }
    key = provider.strip().lower().replace("_", "-")
    provider_type = providers.get(key)
    if provider_type is None:
        raise TTSNotConfiguredError(
            f"Unsupported TTS provider '{provider}'. "
            f"Available: {', '.join(sorted(providers))}."
        )
    if key == "gtts":
        return provider_type()
    return provider_type(
        voice=getattr(settings, "tts_voice", "en-US-AriaNeural"),
        rate=getattr(settings, "tts_rate", "+0%"),
        volume=getattr(settings, "tts_volume", 1.0),
    )


__all__ = [
    "TTSError",
    "TTSNotConfiguredError",
    "TTSProviderUnavailableError",
    "TTSResult",
    "TTSProvider",
    "EdgeTTSProvider",
    "GTTSProvider",
    "create_tts_provider",
]
