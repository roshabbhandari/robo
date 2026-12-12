# Voice Provider Configuration

## AgentRouter reasoning

The voice pipeline sends recognized text and recent in-memory turns to the configured OpenAI-compatible chat-completions endpoint:

```dotenv
AGENTROUTER_BASE_URL=https://co.agentrouter.org/v1
AGENTROUTER_MODEL=deepseek-v4-flash
AGENTROUTER_API_KEY=configure-locally
```

AgentRouter remains the reasoning provider; no local conversational fallback is implemented. The earlier HTTP 401 was recorded against the legacy endpoint; the current `https://co.agentrouter.org/v1` endpoint and account access still need a fresh authenticated catalog and chat test. Keep credentials local and do not enable voice until both tests succeed. Do not assume usage is free or unlimited.

This implementation has not verified or integrated an AgentRouter speech/audio route. AgentRouter is used only for text reasoning.

## Speech recognition

```dotenv
STT_PROVIDER=faster-whisper
STT_MODEL=tiny
STT_LANGUAGE=auto
STT_VAD_FILTER=true
STT_TIMEOUT_SECONDS=60
```

Faster-Whisper runs locally for transcription and may download its model when first used. It is not a substitute for the configured AgentRouter reasoning model. Input is mono, signed 16-bit PCM; firmware sends 16 kHz audio.

## Speech synthesis and audio conversion

```dotenv
TTS_PROVIDER=edge-tts
TTS_VOICE=en-US-AriaNeural
TTS_RATE=+0%
TTS_VOLUME=1.0
```

Edge TTS requires internet and returns MP3, which PyAV converts to mono 16 kHz PCM for the ESP32. Provider access, commercial rights, pricing, and quotas were not verified in this task; check the provider's current terms before use. The configured Edge voice does not support Nepali in this implementation, so Nepali output returns text with an explicit audio error.

Install optional packages with:

```powershell
python -m pip install -r backend\requirements-voice.txt
```

## Privacy and retention

Microphone uploads are processed in memory and never written to disk by this pipeline. Conversation text is held in memory up to `CONVERSATION_TTL_SECONDS` (default 3600); synthesized PCM is held in memory for up to 120 seconds. Voice remains disabled by default.
