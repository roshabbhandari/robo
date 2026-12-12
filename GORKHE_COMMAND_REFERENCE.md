# GORKHE Command Reference

## Conversational voice

The robot captures speech automatically using firmware voice activity detection when the voice pipeline and microphone task are enabled. There is no wake-word recognition or voice-triggered robot movement in this implementation.

Voice processing is configured with `VOICE_ENABLED`, `STT_PROVIDER`, and `TTS_PROVIDER`. Conversation context is held in memory for `CONVERSATION_TTL_SECONDS`. Voice requests use AgentRouter for reasoning; provider errors are reported rather than replaced with locally fabricated answers.

## Voice API

- `GET /api/voice/status` — reports configured providers, firmware capture-task state, and whether input energy has been observed. Configured credentials do not imply successful authentication.
- `POST /api/voice/audio` — accepts mono signed 16-bit PCM with `Content-Type: application/octet-stream`; set `X-Audio-Sample-Rate: 16000`, optional `X-Audio-Language: auto|en|ne|hi`, and optional `X-Conversation-Id`. Uploads are limited to 320,000 bytes.
- `GET /api/voice/speech/{id}.pcm` — retrieves transient synthesized 16 kHz mono PCM. The data expires from memory after 120 seconds.

The audio endpoint returns a transcript, AgentRouter response, conversation ID, and either a transient audio URL or an explicit `audio_error`. Invalid audio, unavailable STT, and AgentRouter failures use non-success HTTP responses.

## Existing controls

- AI chat: `POST /api/ai/chat` with `{"message":"..."}`.
- Music: use the dashboard Music Center or `/api/music` routes.
- Sensors: use the dashboard diagnostics or existing sensor-query intent.
- Automation: use the Automation Studio or `/api/automations`.
- Weather: `GET /api/weather?location=...`.
- Emergency stop: `POST /api/emergency-stop`.

Conversational voice currently does not call these robot-control endpoints.
