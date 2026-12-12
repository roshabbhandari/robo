# Voice and Audio Diagnostics

## Status endpoint

Open `GET /api/voice/status` in the dashboard or call it from a local/authorized client. Interpret the fields conservatively:

- `disabled`: `VOICE_ENABLED` is false.
- `stt_unavailable`: STT provider is unset or unsupported.
- `waiting_for_microphone`: firmware has not reported its capture task as active.
- `text_only`: the system may transcribe and reason, but no TTS provider is configured.
- `configured_unverified`: software providers and the firmware task are configured; this is not proof of provider access or a physical audio test.
- `microphone_status`: distinguishes a running capture task from observed input energy.
- `ai_credentials_configured`: only indicates that a value exists. It does not confirm that AgentRouter accepts it.

## Diagnose the pipeline in order

1. Confirm firmware build and boot logs report I2S channels initialized.
2. Confirm status reports the capture task. Speak at normal distance and verify input energy is observed; GPIO telemetry alone is insufficient.
3. Check backend logs and the `POST /api/voice/audio` response for STT failures or “No speech was detected.” The energy threshold and the eight-second limit are firmware settings.
4. Confirm AgentRouter accepts the configured key with an authenticated, real chat request. A previous real attempt returned HTTP 401; model access remains unverified until this succeeds.
5. Confirm the response includes `audio_url`. An `audio_error` means the backend has text but cannot provide sound.
6. Request the returned `/api/voice/speech/{id}.pcm` promptly; the transient audio expires after 120 seconds.
7. Verify MAX98357A supply, common ground, data wiring, speaker connection, volume, and actual sound. Never ground the amplifier's speaker output terminals.

## Tested and untested

Mock-based tests cover transcript flow, conversation context, PCM conversion, and honest AI-provider error propagation. The ESP32-S3 profile compiles. No physical microphone, amplifier, voice quality, shared-clock behavior, wake-word detection, or live AgentRouter response has been verified.

Microphone input and synthesized speech are processed in memory; user audio is not saved to disk. The recognized transcript is sent to AgentRouter, and the reply text is sent to the configured cloud TTS provider. Review provider privacy and usage terms before enabling the service.
